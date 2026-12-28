"""Lo que `rayito agent deploy` y `rayito agent detect` hacen antes y después de
llamar al SDK (ADR-029): leer las banderas, aplicarlas al proyecto detectado,
resolver el access token y su fichero, acortar los logs del build y escribir el
informe de la detección y del plan. Sin AWS: cada función es pura o toca sólo
ficheros locales.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from rayito._agent._deploy_plan import AgentDeployPlan
from rayito._agent._detect_report import DetectionReport
from rayito._agent._project_domain import SECRET_LIKE_KEYS, AgentProject
from rayito._agent._secret_env_domain import SecretEnvSource, SecretEnvValue
from rayito._agent._secret_env_project import with_secret_env
from rayito._limits import AGENT_SCALE_IN_AFTER_SECONDS_DEFAULT
from rayito._limits import AGENT_TOKEN_FILE_DEFAULT as AGENT_TOKEN_FILE_NAME
from rayito._models import IdlePolicy, NetworkPolicy
from rayito._payload import generate_access_token
from rayito._pool_backends import JsonFilePoolBackend
from rayito.cli._tokens import TOKEN_ENV_VAR, TokenFileError, read_token_file, write_token_file
from rayito.exceptions import InvalidArgumentException

#: Dónde guarda `rayito agent deploy` el access token de la flota si no se le
#: pasa `--token-file` ni `RAYITO_ACCESS_TOKEN`: un fichero `0600` relativo al
#: directorio desde el que se ejecuta, que el despliegue excluye del código que
#: sube.
AGENT_TOKEN_FILE_DEFAULT: Final = Path(AGENT_TOKEN_FILE_NAME)
#: Dónde guarda `rayito agent deploy` las plazas calientes para que sobrevivan
#: al comando (`JsonFilePoolBackend`, modo 0600, con los tokens de las plazas
#: aparcadas): junto al token y fuera del código que sube.
AGENT_POOL_FILE_DEFAULT: Final = Path(AGENT_TOKEN_FILE_NAME).with_name("agent-pool.json")
TOKEN_DIRECTORY_MODE: Final = 0o700
#: El `.gitignore` que se escribe en el directorio del token y de las plazas:
#: ignora todo, él mismo incluido, para que un `git add .` no suba un secreto.
STATE_DIRECTORY_GITIGNORE: Final = ".gitignore"
STATE_DIRECTORY_GITIGNORE_CONTENT: Final = "*\n"
#: Decimales con los que se imprime un coste en dólares.
USD_DECIMALS: Final = 4
#: Cada cuántas líneas de log del build se imprime una de progreso.
COMPACT_LOG_PROGRESS_LINES: Final = 200
#: Una línea de log con alguno de estos textos siempre se imprime.
COMPACT_LOG_ALERT_MARKERS: Final[tuple[str, ...]] = ("error", "failed", "fatal")
SECRET_FLAG_SEPARATOR: Final = "="
#: Los nombres de `--env` que parecen un secreto: los de `AgentProject.env`
#: más `secret` (`*_SECRET`). Sólo la bandera los rechaza: `AgentProject.env`
#: conserva la regla de 0.16 (`testdata/fleet-recipe/env-rejection.json`).
ENV_FLAG_SECRET_LIKE_KEYS: Final[tuple[str, ...]] = (*SECRET_LIKE_KEYS, "secret")
#: Palabras que, como segmento del nombre de una `--env` (partes separadas
#: por `_`, sin distinguir mayúsculas), también lo marcan como secreto:
#: `DB_PASS`, `GITHUB_PAT`, `SERVICE_CREDENTIAL`.
ENV_FLAG_SECRET_SEGMENTS: Final[tuple[str, ...]] = (
    "pass",
    "passwd",
    "pat",
    "credential",
    "credentials",
)
#: Palabras que marcan un secreto sólo como último segmento (`AUTH`,
#: `X_AUTH`, `BEARER`) o junto a un segmento de `ENV_FLAG_AUTH_COMPANIONS`
#: (`AUTH_HEADER`): `AUTH_MODE`, `AUTH_URL` o `AUTHOR_NAME` son nombres
#: corrientes que no llevan un secreto.
ENV_FLAG_AUTH_SEGMENTS: Final[tuple[str, ...]] = ("auth", "bearer")
#: Los segmentos que, junto a uno de `ENV_FLAG_AUTH_SEGMENTS`, marcan un
#: secreto: `AUTH_TOKEN`, `BEARER_KEY`, `PROXY_AUTH_HEADER`.
ENV_FLAG_AUTH_COMPANIONS: Final[tuple[str, ...]] = ("token", "key", "header")
ENV_NAME_SEGMENT_SEPARATOR: Final = "_"
ENV_LOOKS_SECRET_MESSAGE: Final = (
    "--env no admite secretos ({name} parece uno): usa --secret-env {name}=<secreto> "
    "o --secret-env-from <secreto>"
)
SCALE_IN_AFTER_HELP: Final = (
    "Segundos sin uso tras los que se termina un VM por encima de --min-vms (por defecto, "
    f"el de [scaling] del proyecto o {AGENT_SCALE_IN_AFTER_SECONDS_DEFAULT})."
)
SAVE_RECIPE_HELP: Final = (
    "No guarda la receta de la flota en Parameter Store (por defecto se guarda, sin coste en "
    "el nivel estándar)."
)
RENEW_GATEWAY_KEYS_HELP: Final = (
    "Renueva la clave de corta duración de Bedrock de las pasarelas antes de crear cada VM "
    "(apagado por defecto)."
)
INVOKE_RENEW_GATEWAY_KEYS_HELP: Final = (
    "Con el nombre de una flota, renueva la clave de corta duración de Bedrock de las "
    "pasarelas antes de crear cada VM nuevo, firmada con tus credenciales (apagado por defecto)."
)
RENEW_NEEDS_FLEET_MESSAGE: Final = (
    "--renew-gateway-keys sólo vale con el nombre de una flota: un sandbox suelto no crea VMs"
)
REPLACE_HELP: Final = (
    "Cuando la flota nueva ya arrancó, termina los VMs de un despliegue anterior del mismo "
    "agente (por defecto siguen vivos y facturando)."
)
KEEP_RECIPE_HELP: Final = "Conserva la receta de la flota al pararla."
#: La línea de `rayito agent status` de una flota sin proyecto ni receta: su
#: escalado real no se conoce, así que no se imprime `min`/`max`.
STATUS_UNKNOWN_SCALING: Final = "members: {count} (escalado desconocido: sin proyecto ni receta)"


class CompactBuildLog:
    """El `on_build_logs` por defecto de `rayito agent deploy`: un build de
    imagen escribe cientos de líneas de log, así que sólo se imprimen las que
    avisan de un error, una de progreso cada `COMPACT_LOG_PROGRESS_LINES` y,
    al acabar, un resumen. `--verbose` imprime todas."""

    def __init__(self, emit: Callable[[str], None]) -> None:
        self._emit = emit
        self._lines = 0

    def __call__(self, line: str) -> None:
        self._lines += 1
        lowered = line.lower()
        if any(marker in lowered for marker in COMPACT_LOG_ALERT_MARKERS):
            self._emit(line)
        elif self._lines % COMPACT_LOG_PROGRESS_LINES == 0:
            self._emit(f"construyendo la imagen: {self._lines} líneas de log")

    def finish(self) -> None:
        if self._lines:
            self._emit(f"build: {self._lines} líneas de log (--verbose las imprime todas)")


def env_flag_looks_secret(name: str) -> bool:
    """Si el nombre de una `--env` parece un secreto, sin distinguir
    mayúsculas: una de `ENV_FLAG_SECRET_LIKE_KEYS` entera o como sufijo
    `_<palabra>`, una de `ENV_FLAG_SECRET_SEGMENTS` como segmento, o una de
    `ENV_FLAG_AUTH_SEGMENTS` como último segmento o junto a una de
    `ENV_FLAG_AUTH_COMPANIONS`."""
    lowered = name.lower()
    if any(lowered == word or lowered.endswith(f"_{word}") for word in ENV_FLAG_SECRET_LIKE_KEYS):
        return True
    segments = lowered.split(ENV_NAME_SEGMENT_SEPARATOR)
    if any(word in segments for word in ENV_FLAG_SECRET_SEGMENTS):
        return True
    return _has_auth_segment(segments)


def _has_auth_segment(segments: list[str]) -> bool:
    """Si una de `ENV_FLAG_AUTH_SEGMENTS` es el último segmento, o está junto
    a un segmento de `ENV_FLAG_AUTH_COMPANIONS`."""
    if segments[-1] in ENV_FLAG_AUTH_SEGMENTS:
        return True
    if not any(word in segments for word in ENV_FLAG_AUTH_SEGMENTS):
        return False
    return any(word in segments for word in ENV_FLAG_AUTH_COMPANIONS)


def reject_secret_env_flags(env: Mapping[str, str]) -> None:
    """`InvalidArgumentException` con la primera `--env` que parece un
    secreto, antes de cualquier llamada a AWS. Nunca repite el valor."""
    for name in env:
        if env_flag_looks_secret(name):
            raise InvalidArgumentException(ENV_LOOKS_SECRET_MESSAGE.format(name=name))


def parse_pairs(values: Sequence[str] | None, flag: str) -> dict[str, str]:
    """`K=V` repetibles de una bandera como diccionario. El mensaje de un par
    mal formado no repite el valor: podría ser un secreto mal pegado."""
    pairs: dict[str, str] = {}
    for item in values or ():
        key, separator, value = item.partition(SECRET_FLAG_SEPARATOR)
        if not separator or not key or not value:
            raise InvalidArgumentException(f"{flag}: se esperaba CLAVE=VALOR")
        pairs[key] = value
    return pairs


def idle_policy_of(seconds: int) -> IdlePolicy:
    return IdlePolicy(max_idle_seconds=seconds)


def apply_serve_flags(
    project: AgentProject,
    *,
    max_sessions: int | None,
    idle_seconds: int | None,
    queue: int | None,
    queue_timeout: float | None,
    timeout: float | None,
    port: int | None,
) -> AgentProject:
    """El proyecto con lo que las banderas fijan en `ServeOptions`: sólo lo que
    se pasó (un valor `None` deja el del fichero o el de la detección)."""
    passed: dict[str, Any] = {
        "max_concurrency": max_sessions,
        "idle": None if idle_seconds is None else idle_policy_of(idle_seconds),
        "queue_max": queue,
        "queue_timeout_seconds": queue_timeout,
        "timeout_seconds": timeout,
        "port": port,
    }
    changes = {name: value for name, value in passed.items() if value is not None}
    if not changes:
        return project
    return dataclasses.replace(project, serve=dataclasses.replace(project.serve, **changes))


def apply_project_flags(
    project: AgentProject,
    *,
    memory: int | None,
    env: Mapping[str, str],
    allow_out: Sequence[str],
    secret_env: Mapping[str, SecretEnvValue] | None = None,
    secret_env_from: Sequence[SecretEnvSource] = (),
) -> AgentProject:
    """El proyecto con la memoria, el entorno y las salidas de red de las
    banderas: `--env` se suma al `env` del proyecto y `--allow-out` fija la
    política de salida (conserva el `deny_out` que ya tuviera).
    `--secret-env` y `--secret-env-from` se suman a los del proyecto."""
    result = project
    if memory is not None:
        result = dataclasses.replace(result, memory_mib=memory)
    if env:
        result = dataclasses.replace(result, env={**result.env, **env})
    if allow_out:
        deny_out = () if result.network is None else tuple(result.network.deny_out)
        network = NetworkPolicy(allow_out=tuple(allow_out), deny_out=deny_out)
        result = dataclasses.replace(result, network=network)
    return with_secret_env(result, secret_env or {}, secret_env_from)


def deploy_token(
    token_file: Path | None, environ: Mapping[str, str] = os.environ
) -> tuple[str | None, Path | None]:
    """El token que `deploy` pasa al SDK y el fichero donde queda.

    Con `--token-file`: `RAYITO_ACCESS_TOKEN` o uno nuevo, guardado en el
    fichero antes de crear nada (uno que ya exista es un error y no se toca:
    así un fallo al escribirlo nunca deja un VM huérfano). Sin él, la variable
    de entorno gana y no se escribe nada; si tampoco hay variable, se usa
    `AGENT_TOKEN_FILE_DEFAULT`: se reutiliza si existe (volver a desplegar
    reconecta con la misma flota) y, si no, se crea con modo `0600`."""
    from_environment = environ.get(TOKEN_ENV_VAR) or None
    if token_file is not None:
        token = from_environment or generate_access_token()
        write_token_file(token_file, token)
        return token, token_file
    if from_environment is not None:
        return from_environment, None
    return default_token(AGENT_TOKEN_FILE_DEFAULT), AGENT_TOKEN_FILE_DEFAULT


def token_file_to_discard(
    token_file: Path | None, written_to: Path | None, *, keep_on_failure: bool
) -> Path | None:
    """El `--token-file` que este despliegue acaba de crear y que hay que
    borrar si falla antes de que exista la flota: si se queda, el reintento
    choca con «el fichero de token ya existe». `None` sin `--token-file` (el
    fichero por defecto se reutiliza, no bloquea) o con `keep_on_failure`,
    porque al sandbox conservado sólo se llega con ese token. Un fichero de
    una ejecución anterior nunca llega aquí: `deploy_token` falla antes sin
    tocarlo."""
    if token_file is None or keep_on_failure:
        return None
    return written_to


@contextlib.contextmanager
def discarded_on_failure(path: Path | None) -> Iterator[None]:
    """Borra `path` (el de `token_file_to_discard`) si el bloque termina con
    cualquier excepción, `SystemExit` de `fail()` incluida, y la propaga; uno
    que ya no exista no es un error."""
    try:
        yield
    except BaseException:
        if path is not None:
            path.unlink(missing_ok=True)
        raise


def pool_backend_for(
    warm_vms: int, path: Path = AGENT_POOL_FILE_DEFAULT
) -> JsonFilePoolBackend | None:
    """El respaldo en fichero de las plazas calientes si hay que dejar alguna
    aparcada (`warm_vms > 0`); sin plazas no se crea ni el directorio."""
    if warm_vms == 0:
        return None
    ensure_state_directory(path.parent)
    return JsonFilePoolBackend(path)


def ensure_state_directory(directory: Path) -> None:
    """Crea el directorio del token y de las plazas (modo `0700`) con un
    `.gitignore` que lo ignora todo; uno que ya exista no se toca."""
    directory.mkdir(parents=True, exist_ok=True, mode=TOKEN_DIRECTORY_MODE)
    ignore = directory / STATE_DIRECTORY_GITIGNORE
    if not ignore.exists():
        ignore.write_text(STATE_DIRECTORY_GITIGNORE_CONTENT, encoding="utf-8")


def default_token(path: Path) -> str:
    if path.exists():
        existing = read_token_file(path)
        if existing:
            return existing
        raise TokenFileError(f"el fichero de token está vacío: {path}")
    ensure_state_directory(path.parent)
    token = generate_access_token()
    write_token_file(path, token)
    return token


def format_usd(value: float) -> str:
    return f"${value:.{USD_DECIMALS}f}".replace(".", ",")


def describe_plan(plan: AgentDeployPlan) -> list[str]:
    """El plan en líneas de texto (sin secretos, sin AWS)."""
    scaling = plan.scaling
    cost = plan.cost
    lines = [
        f"agente: {plan.name} (imagen {plan.template}, base {plan.base}, {plan.memory_mib} MiB)",
        f"región: {plan.region or 'la de la cadena de boto3'}",
        (
            f"VMs: mínimo {scaling.min_vms}, máximo {scaling.max_vms}, calientes "
            f"{scaling.warm_vms}, sesiones {scaling.sessions}"
        ),
        f"bucket del artefacto: {_source_label(plan.bucket_source)}",
        f"access token: {_source_label(plan.token_source)}",
        f"recipe: {plan.recipe}",
    ]
    lines.extend(
        f"secreto de la pasarela {item.gateway}: {_source_label(item.source)}"
        for item in plan.secrets
    )
    lines.append(
        f"coste de lista: {format_usd(cost.running_usd_per_hour)}/h por los VMs mínimos; "
        f"plazas aparcadas {format_usd(cost.parked_usd_per_day)}/día; imagen nueva "
        f"{format_usd(cost.image_build_usd)} y {format_usd(cost.image_storage_usd_per_week)}/semana"
    )
    lines.extend(f"nota: {note}" for note in plan.notes)
    return lines


_SOURCE_LABELS: Final[Mapping[str, str]] = {
    "argument": "el argumento",
    "project_file": "el fichero del proyecto",
    "environment": "la variable de entorno",
    "discovered": "se descubrirá el bucket de CDK de la cuenta",
    "generated": "se generará uno nuevo",
    "override": "el de --secret",
    "project": "el del proyecto",
}


def _source_label(source: str) -> str:
    return _SOURCE_LABELS.get(source, source)


def detection_lines(report: DetectionReport | None) -> list[str]:
    """Lo que la detección decidió, en español y sin contenido de ficheros:
    lenguaje, framework, punto de entrada, protocolo, instalación, proveedor y
    avisos."""
    if report is None:
        return []
    lines = [f"detectado {label}: {value}" for label, value in _scalar_fields(report)]
    install = report.install
    if install is not None:
        versions = [v for v in (install.python_version, install.node_version) if v]
        extra = f", versión {' '.join(versions)}" if versions else ""
        lockfile = f" ({install.lockfile})" if install.lockfile else ""
        lines.append(f"detectado instalación: {install.manager}{lockfile}{extra}")
    if report.providers:
        lines.append(
            "detectado proveedor del modelo: " + ", ".join(p.preset for p in report.providers)
        )
    lines += [f"aviso: {warning.detail}" for warning in report.warnings]
    return lines


def _scalar_fields(report: DetectionReport) -> list[tuple[str, str]]:
    fields = (
        ("lenguaje", report.language),
        ("framework", report.framework),
        ("punto de entrada", report.entrypoint),
        ("protocolo", report.protocol),
    )
    return [(label, value) for label, value in fields if value]

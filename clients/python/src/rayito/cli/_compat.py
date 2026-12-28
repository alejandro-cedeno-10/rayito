"""Tabla de compatibilidad SDK ↔ `rayd` (`agent_version`).

Una fila por serie `MAJOR.MINOR` del SDK con el `agent_version` mínimo. Regla
del informe M7 §1: SDKs y `rayd` avanzan `MAJOR.MINOR` en lockstep (el patch
puede divergir). La versión de imagen (`imageVersion`) no entra en la tabla:
es el contador de builds de cada imagen en cada cuenta (`rayito-base` 17.0 y
`rayito-base-poly` 3.0 conviven con el mismo `rayd`, y en una cuenta nueva la
primera es 1.0), mientras que `agent_version` sale del binario dentro de la
imagen y ya prueba de qué tag se construyó. `docs/site/docs/limits.md` lleva
la misma tabla y `tests/unit/cli/test_compat.py` impide que diverjan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

SEMVER_PATTERN = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")

CompatibilityStatus = Literal["OK", "WARN", "FAIL"]


@dataclass(frozen=True)
class CompatibilityRow:
    sdk_series: str
    min_agent_version: str
    note: str


COMPATIBILITY: tuple[CompatibilityRow, ...] = (
    CompatibilityRow(
        "0.1",
        "0.1.0",
        "M6: imds_blocked, hook_anomalies y metadata exigen el rayd del tag rayd-v0.1.0",
    ),
    CompatibilityRow(
        "0.2",
        "0.2.0",
        "M7: Checkpoint/Restore (persist=) y language= exigen el rayd del tag rayd-v0.2.0",
    ),
    CompatibilityRow(
        "0.3",
        "0.3.0",
        "M9: max_lifetime/on_timeout, set_timeout, get_metrics_history, network= y los kernels "
        "Deno exigen el rayd del tag rayd-v0.3.0",
    ),
    CompatibilityRow(
        "0.4",
        "0.4.0",
        "0.4: UnimplementedError único, SetTimeout validado en el dominio y mensajes del agente "
        "en español exigen el rayd del tag rayd-v0.4.0",
    ),
    CompatibilityRow(
        "0.5",
        "0.5.0",
        "0.5: /suspend con sync acotado por sistema de ficheros y las funciones opcionales "
        "(secretos, índice, OTel) se validan con el rayd del tag rayd-v0.5.0",
    ),
    CompatibilityRow(
        "0.6",
        "0.6.0",
        "0.6: ConfigureSandbox y las funciones 0.6 (montajes S3, eventos, OTLP, "
        "pasarela de secretos, start/ready de templates) exigen el rayd del tag rayd-v0.6.0",
    ),
    CompatibilityRow(
        "0.7",
        "0.7.0",
        "0.7: los volúmenes EFS (create(volumes=)) y el endurecimiento del agente (hooks "
        "aislados, persistencia ligada al /run) exigen el rayd del tag rayd-v0.7.0",
    ),
    CompatibilityRow(
        "0.8",
        "0.8.0",
        "0.8: el agente de IA (sbx.agent, AgentTemplate y el warmup de los pools) se valida "
        "con el rayd del tag rayd-v0.8.0",
    ),
    CompatibilityRow(
        "0.9",
        "0.9.0",
        "0.9: connect() recupera sbx.gateways desde ConfigureStatus y el arranque rápido del "
        "agente sin la opción D se validan con el rayd del tag rayd-v0.9.0",
    ),
    CompatibilityRow(
        "0.10",
        "0.10.0",
        "0.10: el timeout y abort() del agente paran todo el árbol de procesos (kill_tree) "
        "y los proveedores del agente se validan con el rayd del tag rayd-v0.10.0",
    ),
    CompatibilityRow(
        "0.11",
        "0.11.0",
        "0.11: el arranque rápido de AgentTemplate (kernel_warmup=False por defecto) y las "
        "claves de artefacto por ejecución se validan con el rayd del tag rayd-v0.11.0",
    ),
    CompatibilityRow(
        "0.12",
        "0.12.0",
        "0.12: el panel de gestión (rayito dashboard y la pila dashboard) se "
        "validan con el rayd del tag rayd-v0.12.0",
    ),
    CompatibilityRow(
        "0.13",
        "0.13.0",
        "0.13: la CLI y el servidor MCP de TypeScript (ADR-027) y el formato de instantes en "
        "UTC de la CLI se validan con el rayd del tag rayd-v0.13.0",
    ),
    CompatibilityRow(
        "0.14",
        "0.14.0",
        "0.14: el despliegue sin configuración de un agente que ya tienes (Strands, Hermes, "
        "LangGraph, OpenCode o propio), sus opciones tipadas de escalado y la CLI rayito agent "
        "se validan con el rayd del tag rayd-v0.14.0",
    ),
    CompatibilityRow(
        "0.15",
        "0.15.0",
        "0.15: rayito setup (preparar una cuenta en un comando) y el despliegue de agentes en "
        "Amazon Bedrock AgentCore Runtime (--target agentcore) se validan con el rayd del tag "
        "rayd-v0.15.0",
    ),
    CompatibilityRow(
        "0.16",
        "0.16.0",
        "0.16: el despliegue agnóstico de agentes (modelo externo opcional, entrada "
        "estructurada y --graph, secretos como variables de entorno y el protocolo "
        "langgraph-api) se valida con el rayd del tag rayd-v0.16.0",
    ),
    CompatibilityRow(
        "0.17",
        "0.17.0",
        "0.17: la receta de flota (connect por nombre), el scale-in real de las VMs extra "
        "y la renovación de claves sólo a petición explícita se validan con el rayd del tag "
        "rayd-v0.17.0",
    ),
    CompatibilityRow(
        "0.18",
        "0.17.0",
        "0.18: domain deploy --tag y el motivo de un despliegue que termina en rollback son "
        "de la CLI; el rayd no cambia y basta el del tag rayd-v0.17.0",
    ),
    CompatibilityRow(
        "1.0",
        "0.17.0",
        "1.0: API pública estable (sólo una MAJOR rompe); el rayd no cambia y basta el del "
        "tag rayd-v0.17.0",
    ),
)


@dataclass(frozen=True)
class Assessment:
    status: CompatibilityStatus
    reason: str
    row: CompatibilityRow | None


def parse_semver(text: str) -> tuple[int, int, int]:
    """`MAJOR.MINOR.PATCH` como enteros; un sufijo de pre-release (`-rc1`,
    `+build`) se ignora; cualquier otra forma es `ValueError`."""
    match = SEMVER_PATTERN.match(text.strip())
    if match is None:
        raise ValueError(f"versión no reconocida: {text!r} (se esperaba MAJOR.MINOR.PATCH)")
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def series_of(version: tuple[int, int, int]) -> str:
    return f"{version[0]}.{version[1]}"


def row_for(sdk_series: str) -> CompatibilityRow | None:
    for row in COMPATIBILITY:
        if row.sdk_series == sdk_series:
            return row
    return None


def assess(sdk_version: str, agent_version: str) -> Assessment:
    """`FAIL` si el agente está por debajo del mínimo de la fila; `WARN` si el
    agente es más nuevo que el SDK en `MAJOR.MINOR` (funciones que el SDK no
    conoce); `OK` si no."""
    try:
        sdk = parse_semver(sdk_version)
        agent = parse_semver(agent_version)
    except ValueError as exc:
        return Assessment("FAIL", str(exc), None)
    row = row_for(series_of(sdk))
    if row is None:
        return Assessment("FAIL", f"sin fila de compatibilidad para el SDK {series_of(sdk)}", None)
    minimum_agent = parse_semver(row.min_agent_version)
    if agent < minimum_agent:
        return Assessment(
            "FAIL",
            f"agent_version {agent_version} por debajo del mínimo {row.min_agent_version} "
            f"del SDK {sdk_version}: publica una imagen desde el tag rayd-v{row.min_agent_version}",
            row,
        )
    if agent[:2] > sdk[:2]:
        return Assessment(
            "WARN",
            f"agent_version {agent_version} es más nuevo que el SDK {sdk_version} "
            f"({series_of(agent)} > {series_of(sdk)}): actualiza el SDK",
            row,
        )
    return Assessment("OK", f"SDK {sdk_version}, agent_version {agent_version}", row)

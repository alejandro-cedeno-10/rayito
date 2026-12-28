"""Los VMs que un despliegue anterior del mismo agente dejó vivos (una imagen,
una flota: la flota nueva los adoptaría al volver a listar). Puro: la flota
lista y termina; este módulo decide qué es un VM anterior y qué pasos se
emiten con `replace_previous` o sin él."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Final

from rayito._agent._deploy_plan import AgentDeployStep
from rayito._agent._fleet_base import MemberListing

STEP_PREVIOUS_MEMBERS_ALIVE: Final = "previous_members_alive"
STEP_PREVIOUS_MEMBERS_REPLACED: Final = "previous_members_replaced"
STEP_PREVIOUS_MEMBER_UNPROVEN: Final = "previous_member_unproven"
STEP_PREVIOUS_MEMBER_NOT_TERMINATED: Final = "previous_member_not_terminated"
STEP_PREVIOUS_LISTING_FAILED: Final = "previous_listing_failed"
#: Los pasos que son avisos (la CLI los añade a `warnings` en `--json`).
PREVIOUS_WARNING_STEPS: Final = frozenset(
    {
        STEP_PREVIOUS_MEMBERS_ALIVE,
        STEP_PREVIOUS_MEMBER_UNPROVEN,
        STEP_PREVIOUS_MEMBER_NOT_TERMINATED,
        STEP_PREVIOUS_LISTING_FAILED,
    }
)

#: Lo que pasó al intentar terminar un VM anterior: si se terminó, o el error.
TerminationOutcome = tuple[MemberListing, bool | Exception]


@dataclass(frozen=True)
class PreviousMembers:
    """Lo que el listado vio antes de arrancar la flota nueva, o la clase del
    error si no se pudo listar."""

    members: tuple[MemberListing, ...] = ()
    failure: str | None = None

    def outside(self, claimed: Collection[str]) -> tuple[MemberListing, ...]:
        """Los anteriores que la flota nueva no usa: una plaza aparcada que su
        pool recuperó del despliegue anterior ya es suya."""
        return tuple(item for item in self.members if item.sandbox_id not in claimed)


def alive_step(members: Sequence[MemberListing]) -> AgentDeployStep:
    return AgentDeployStep(STEP_PREVIOUS_MEMBERS_ALIVE, str(len(members)))


def replacement_steps(outcomes: Sequence[TerminationOutcome]) -> tuple[AgentDeployStep, ...]:
    """Un aviso por cada VM que sigue vivo (sin probar o que falló al
    terminarlo) y, al final, cuántos se terminaron."""
    warnings: list[AgentDeployStep] = []
    for member, outcome in outcomes:
        if not member.proven:
            warnings.append(AgentDeployStep(STEP_PREVIOUS_MEMBER_UNPROVEN, member.sandbox_id))
        elif isinstance(outcome, Exception):
            warnings.append(AgentDeployStep(STEP_PREVIOUS_MEMBER_NOT_TERMINATED, member.sandbox_id))
    terminated = sum(1 for _, outcome in outcomes if outcome is True)
    return (*warnings, AgentDeployStep(STEP_PREVIOUS_MEMBERS_REPLACED, str(terminated)))


__all__ = [
    "PREVIOUS_WARNING_STEPS",
    "STEP_PREVIOUS_LISTING_FAILED",
    "STEP_PREVIOUS_MEMBERS_ALIVE",
    "STEP_PREVIOUS_MEMBERS_REPLACED",
    "STEP_PREVIOUS_MEMBER_NOT_TERMINATED",
    "STEP_PREVIOUS_MEMBER_UNPROVEN",
    "PreviousMembers",
    "TerminationOutcome",
    "alive_step",
    "replacement_steps",
]

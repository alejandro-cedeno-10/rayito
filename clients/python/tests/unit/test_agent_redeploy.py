"""Volver a desplegar un agente con su flota anterior viva: por defecto los VMs
anteriores siguen y se avisa; con `replace_previous` se terminan, sólo los
probados y sólo cuando la flota nueva ya arrancó. Sobre los dobles de
`test_agent_deploy.py`; ninguna prueba llama a AWS."""

from __future__ import annotations

from typing import Any

import pytest

from rayito._agent._deploy_facade import plan_deploy
from rayito._agent._deploy_plan import AgentDeployOptions, AgentDeployStep
from rayito._agent._previous_members import (
    STEP_PREVIOUS_LISTING_FAILED,
    STEP_PREVIOUS_MEMBER_NOT_TERMINATED,
    STEP_PREVIOUS_MEMBER_UNPROVEN,
    STEP_PREVIOUS_MEMBERS_ALIVE,
    STEP_PREVIOUS_MEMBERS_REPLACED,
)
from rayito._agent._scaling_domain import ScalingOptions
from rayito.exceptions import AgentCoreException, RateLimitException, SandboxException
from tests.unit.fake_agent_project import project
from tests.unit.test_agent_deploy import Harness

TEMPLATE = "support-bot"
REPLACE = AgentDeployOptions(replace_previous=True)


@pytest.fixture(params=["sync", "async"])
def harness(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Harness:
    built = Harness(request.param, monkeypatch)
    built.aws.images.add(TEMPLATE)
    return built


def previous_steps(harness: Harness) -> list[AgentDeployStep]:
    return [step for step in harness.steps if step.kind.startswith("previous_")]


def fail_listing(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(kwargs: dict[str, Any]) -> Any:
        raise RateLimitException("limitado")

    monkeypatch.setattr(harness.flav.classes, "_list", refuse)


def test_by_default_the_previous_vms_stay_and_one_step_counts_them(harness: Harness) -> None:
    old = [harness.flav.classes.add(), harness.flav.classes.add(state="SUSPENDED")]

    fleet = harness.deploy()

    assert [sandbox.kills for sandbox in old] == [0, 0]
    assert previous_steps(harness) == [AgentDeployStep(STEP_PREVIOUS_MEMBERS_ALIVE, "2")]
    assert len(fleet.sandbox_ids) == 1


@pytest.mark.parametrize("options", [None, REPLACE], ids=["default", "replace"])
def test_without_previous_vms_there_is_no_step(
    harness: Harness, options: AgentDeployOptions | None
) -> None:
    harness.deploy(options=options)

    assert previous_steps(harness) == []


def test_replace_terminates_the_previous_vms_after_the_new_fleet_started(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = [harness.flav.classes.add(), harness.flav.classes.add(state="SUSPENDED")]
    created_at_kill: list[int] = []
    kill = harness.flav.classes._kill

    def recording_kill(sandbox_id: str) -> bool:
        created_at_kill.append(harness.created_vms)
        return kill(sandbox_id)

    monkeypatch.setattr(harness.flav.classes, "_kill", recording_kill)

    fleet = harness.deploy(options=REPLACE)

    assert created_at_kill == [1, 1]
    assert [sandbox.kills for sandbox in old] == [1, 1]
    assert [sandbox.sandbox_id for sandbox in harness.flav.classes.live] == [*fleet.sandbox_ids]
    assert previous_steps(harness) == [AgentDeployStep(STEP_PREVIOUS_MEMBERS_REPLACED, "2")]


def test_a_failed_start_leaves_the_previous_vms_alone(harness: Harness) -> None:
    old = harness.flav.classes.add()
    harness.flav.classes.create_error = SandboxException("sin capacidad")

    with pytest.raises(SandboxException):
        harness.deploy(options=REPLACE)

    assert old.kills == 0
    assert previous_steps(harness) == []


def test_an_unproven_vm_is_never_terminated(harness: Harness) -> None:
    unreadable = harness.flav.classes.add()
    suspended = harness.flav.classes.add(state="SUSPENDED")
    harness.flav.classes.probe_errors[unreadable.sandbox_id] = SandboxException("sin Health")

    harness.deploy(options=REPLACE)

    assert suspended.kills == 0
    assert previous_steps(harness) == [
        AgentDeployStep(STEP_PREVIOUS_MEMBER_UNPROVEN, suspended.sandbox_id),
        AgentDeployStep(STEP_PREVIOUS_MEMBERS_REPLACED, "0"),
    ]


def test_a_failed_termination_stops_neither_the_deploy_nor_the_others(harness: Harness) -> None:
    broken = harness.flav.classes.add()
    broken.kill_error = SandboxException("no responde")
    healthy = harness.flav.classes.add()

    fleet = harness.deploy(options=REPLACE)

    assert healthy.kills == 1
    assert len(fleet.sandbox_ids) == 1
    assert previous_steps(harness) == [
        AgentDeployStep(STEP_PREVIOUS_MEMBER_NOT_TERMINATED, broken.sandbox_id),
        AgentDeployStep(STEP_PREVIOUS_MEMBERS_REPLACED, "1"),
    ]


def test_a_listing_failure_is_only_a_warning_by_default(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_listing(harness, monkeypatch)

    harness.deploy()

    assert harness.created_vms == 1
    assert previous_steps(harness) == [
        AgentDeployStep(STEP_PREVIOUS_LISTING_FAILED, "RateLimitException")
    ]


def test_a_listing_failure_with_replace_creates_nothing(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    fail_listing(harness, monkeypatch)

    with pytest.raises(RateLimitException):
        harness.deploy(options=REPLACE)

    assert harness.builds == []
    assert harness.created_vms == 0
    assert harness.store.created == []


def test_replace_on_a_first_deploy_without_image_does_not_list_before_the_build(
    harness: Harness,
) -> None:
    harness.aws.images.discard(TEMPLATE)

    harness.deploy(options=REPLACE)

    assert len(harness.flav.classes.listed) == 1


def test_a_recovered_warm_slot_is_not_a_previous_vm(harness: Harness) -> None:
    options = AgentDeployOptions(
        replace_previous=True, scaling=ScalingOptions(min_vms=1, max_vms=2, warm_vms=1)
    )

    harness.deploy(options=options)

    assert [slot.kills for slot in harness.flav.pools[0].parked] == [0]
    assert previous_steps(harness) == []


def test_replace_is_not_supported_on_agentcore() -> None:
    with pytest.raises(AgentCoreException) as caught:
        plan_deploy(project=project(), options=REPLACE, target="agentcore")

    assert caught.value.code == "option_not_supported"
    assert "replace_previous" in str(caught.value)

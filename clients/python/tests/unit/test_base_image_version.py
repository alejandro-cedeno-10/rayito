"""La plataforma devuelve `baseImageVersion` como `mayor.menor` (`4.3`) y
`create`/`update-microvm-image` sólo aceptan la mayor. Los vectores de
`testdata/images/base-version-vectors.json` los comparte el SDK TypeScript."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from rayito import Template, _images
from rayito._templates import _build
from rayito.cli import _publish

from .cli.test_publish import FakeClients, settings
from .test_m15_templates_build import BASE_ARN, BUCKET, _clients_with_base_image

VECTORS = json.loads(
    (Path(__file__).parents[4] / "testdata" / "images" / "base-version-vectors.json").read_text(
        encoding="utf-8"
    )
)
SUBMIT_CALLS = {"create_microvm_image", "update_microvm_image"}


@pytest.mark.parametrize("vector", VECTORS["requestable"], ids=repr)
def test_requestable_base_image_version_keeps_only_the_major(vector: dict[str, str]) -> None:
    assert _images.requestable_base_image_version(vector["echoed"]) == vector["requested"]


@pytest.mark.parametrize("vector", VECTORS["matches"], ids=repr)
def test_base_image_version_matches_by_major(vector: dict[str, Any]) -> None:
    assert (
        _images.base_image_version_matches(vector["echoed"], vector["desired"]) is vector["matches"]
    )


@pytest.mark.parametrize("version", ["4.3", "4", "4.0"])
def test_a_publish_configuration_asks_for_the_major_only(version: str) -> None:
    desired = _publish.desired_configuration(
        FakeClients(), settings(base_image_version=version), "s3://b/k.zip"
    )
    assert desired["baseImageVersion"] == "4"


def test_a_listed_minor_version_is_reused_by_a_publish_of_its_major() -> None:
    desired = {"baseImageVersion": "4", "codeArtifact": {"uri": "s3://b/k.zip"}}
    listed = {**desired, "baseImageVersion": "4.3"}
    assert _images.configuration_matches(listed, desired)
    assert not _images.configuration_matches({**listed, "baseImageVersion": "3.4"}, desired)


@pytest.mark.parametrize(("rebuilt_base", "submits"), [("4.3", 0), ("4.4", 0), ("5.0", 1)])
def test_a_template_over_a_minor_version_base_rebuilds_only_on_a_new_major(
    monkeypatch: pytest.MonkeyPatch, rebuilt_base: str, submits: int
) -> None:
    clients = _clients_with_base_image()
    clients.versions[(BASE_ARN, "1")]["baseImageVersion"] = "4.3"
    monkeypatch.setattr(_build, "_Clients", lambda **_kwargs: clients)
    template = Template().from_base_image()
    handle = _build.build_in_background(template, "mi-template", bucket=BUCKET, context_dir=Path())
    built = clients.versions[(handle.arn, handle.version)]
    assert built["baseImageVersion"] == "4"
    built["baseImageVersion"] = "4.3"
    clients.versions[(BASE_ARN, "1")]["baseImageVersion"] = rebuilt_base
    clients.calls.clear()

    _build.build_in_background(template, "mi-template", bucket=BUCKET, context_dir=Path())

    assert sum(call[0] in SUBMIT_CALLS for call in clients.calls) == submits

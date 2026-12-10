# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from digitalhub.factory.registry import registry
from digitalhub.plugins import Function
from pydantic import ValidationError

import digitalhub_runtime_hydra.entities.function.hydra.entity as hydra_entity_module
from digitalhub_runtime_hydra.entities._commons.enums import EntityKinds
from digitalhub_runtime_hydra.entities.function.hydra.entity import FunctionHydra
from digitalhub_runtime_hydra.entities.function.hydra.models import HydraConfig, HydraSourceCode
from digitalhub_runtime_hydra.entities.function.hydra.spec import FunctionSpecHydra


def test_function_spec_validates_nested_source_and_config_models() -> None:
    spec = registry.get_entity_builder(EntityKinds.FUNCTION_HYDRA.value).build_spec(
        source={"source": "main.py", "handler": "main"},
        config={"path": "config.yaml"},
    )

    assert isinstance(spec.source, HydraSourceCode)
    assert isinstance(spec.config, HydraConfig)


def test_hydra_export_restores_typed_config_after_export(monkeypatch, tmp_path) -> None:
    config = HydraConfig(path="config.yaml", base64="Y29uZmln")
    function = object.__new__(FunctionHydra)
    function.spec = FunctionSpecHydra(
        source={"source": "remote-source", "handler": "main"},
        config=config,
    )
    function._context = Mock(return_value=SimpleNamespace(root=tmp_path))
    monkeypatch.setattr(hydra_entity_module, "write_text", Mock())

    def export(entity):
        assert entity.spec.config.base64 is None
        return "exported"

    monkeypatch.setattr(Function, "export", export)

    assert function.export() == "exported"
    assert function.spec.config is config
    assert config.base64 == "Y29uZmln"


def test_hydra_export_restores_config_when_write_fails(monkeypatch, tmp_path) -> None:
    config = HydraConfig(path="config.yaml", base64="Y29uZmln")
    function = object.__new__(FunctionHydra)
    function.spec = FunctionSpecHydra(
        source={"source": "remote-source", "handler": "main"},
        config=config,
    )
    function._context = Mock(return_value=SimpleNamespace(root=tmp_path))
    monkeypatch.setattr(hydra_entity_module, "write_text", Mock(side_effect=OSError("write failed")))

    with pytest.raises(OSError, match="write failed"):
        function.export()

    assert function.spec.config is config
    assert config.base64 == "Y29uZmln"


def test_hydra_builder_preserves_config_check_with_source_mixin() -> None:
    builder = registry.get_entity_builder(EntityKinds.FUNCTION_HYDRA.value)

    function = builder.build(
        kind=builder.ENTITY_KIND,
        project="project",
        name="function",
        code="print('hello')",
        handler="main",
        init_function="initialize",
        complete_function="complete",
        config={"path": "config.yaml"},
    )

    assert function.spec.source.base64 == "cHJpbnQoJ2hlbGxvJyk="
    assert function.spec.source.init_function == "initialize"
    assert function.spec.source.complete_function == "complete"
    assert function.spec.config.path == "config.yaml"


def test_task_spec_validates_build_instructions() -> None:
    spec = registry.get_entity_builder(EntityKinds.TASK_HYDRA_BUILD.value).build_spec(
        function="function", instructions=["install"]
    )

    assert spec.instructions == ["install"]

    with pytest.raises(ValidationError):
        registry.get_entity_builder(EntityKinds.TASK_HYDRA_BUILD.value).build_spec(
            function="function", instructions=[1]
        )


def test_run_spec_keeps_run_fields_separate_from_task_fields() -> None:
    builder = registry.get_entity_builder(EntityKinds.RUN_HYDRA_JOB.value)
    spec = builder.build_spec(function="function", task="task", inputs={}, parameters={}, config={}, workers=2)

    assert spec.inputs == {}
    assert spec.parameters == {}
    assert spec.workers == 2

    with pytest.raises(TypeError, match="instructions"):
        builder.build_spec(function="function", task="task", instructions=["install"])

    with pytest.raises(TypeError, match="replicas"):
        builder.build_spec(function="function", task="task", replicas=1)


@pytest.mark.parametrize("kind", [EntityKinds.RUN_HYDRA_BUILD])
def test_build_run_status_declares_what_core_writes_after_the_build(kind) -> None:
    status_cls = registry.get_entity_builder(kind.value).ENTITY_STATUS_CLASS

    assert {"outputs", "build"} <= set(status_cls.model_fields)

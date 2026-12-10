# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import digitalhub_runtime_python.utils.outputs as outputs_module
import pytest
from digitalhub.utils.generic_utils import encode_string

from digitalhub_runtime_hydra.runtimes.hydra_runtime import RuntimeHydraJob, RuntimeHydraSubtask


def job_spec(code: str, config: dict | None) -> SimpleNamespace:
    return SimpleNamespace(
        source={"base64": encode_string(code), "handler": "main"},
        config=config,
        parameters=None,
        workers=None,
        function="hydra://project/function:id",
    )


@pytest.fixture
def job(monkeypatch, tmp_path) -> RuntimeHydraJob:
    monkeypatch.setattr(sys, "argv", ["jupyter", "-f", "kernel.json"])
    monkeypatch.setattr(RuntimeHydraJob, "_working_dir", Mock(return_value=tmp_path))
    return RuntimeHydraJob("project")


def test_a_job_with_a_scalar_result_names_it_without_warnings(monkeypatch, job) -> None:
    monkeypatch.setattr(RuntimeHydraJob, "_validate_task", Mock(return_value="job"))
    monkeypatch.setattr(outputs_module, "get_context", Mock(return_value=SimpleNamespace(logged={})))
    warning = Mock()
    monkeypatch.setattr(outputs_module.logger, "warning", warning)
    spec = job_spec("def main(cfg_passthrough=None):\n    return 7\n", {"path": "conf"})
    run = SimpleNamespace(spec=spec, project="project", key="run-key", id="run-id", local_execution=lambda: True)

    status = job.run(run)

    assert status["results"] == {"output_0": 7}
    warning.assert_not_called()


@pytest.mark.parametrize("config", [None, {}])
def test_the_command_line_ignores_the_process_arguments_without_a_config(job, config) -> None:
    job._configure_hydra(
        job_spec("def main(cfg_passthrough=None):\n    return None\n", config), SimpleNamespace(id="run-id")
    )

    assert sys.argv[:3] == ["main", "-m", f"--config-dir={(job.runtime_dir / 'dh_extra_conf').absolute()}"]


def test_a_subtask_fails_when_its_config_is_invalid(monkeypatch) -> None:
    create = Mock(side_effect=ValueError("unsupported type"))
    monkeypatch.setitem(sys.modules, "omegaconf", SimpleNamespace(OmegaConf=SimpleNamespace(create=create)))
    spec = SimpleNamespace(parameters={"cfg_passthrough": object()})

    with pytest.raises(ValueError, match="unsupported type"):
        RuntimeHydraSubtask._compose_args(Mock(), Mock(), spec, "project", True)

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import digitalhub.stores.session as session_module
import digitalhub_runtime_python.utils.outputs as outputs_module
import pytest
from digitalhub.stores.session import Session
from digitalhub.utils.generic_utils import encode_string

from digitalhub_runtime_hydra.runtimes.hydra_runtime import RuntimeHydraJob, RuntimeHydraSubtask

ARGV = ["jupyter", "-f", "kernel.json"]


def job_spec(code: str, config: dict | None) -> SimpleNamespace:
    return SimpleNamespace(
        source={"base64": encode_string(code), "handler": "main"},
        config=config,
        parameters=None,
        workers=None,
        function="hydra://project/function:id",
    )


def job_run(code: str) -> SimpleNamespace:
    spec = job_spec(code, {"path": "conf"})
    return SimpleNamespace(spec=spec, project="project", key="run-key", id="job-id", local_execution=lambda: True)


def subtask_run(job_ref: str | None) -> SimpleNamespace:
    spec = SimpleNamespace(source={"handler": "main"}, parameters={"cfg_passthrough": {"x": 3}}, job_ref=job_ref)
    return SimpleNamespace(spec=spec, project="project", key="subtask-key", local_execution=lambda: True)


@pytest.fixture
def project_root(monkeypatch, tmp_path) -> Path:
    """Give the project a local root in ``tmp_path``, without Core, and replace hydra and omegaconf."""
    root = tmp_path / "root"
    root.mkdir()
    session = Session(transport=Mock(), identity=Mock())
    session.project("project").remember({}, str(root))
    monkeypatch.setattr(session_module, "_session", session)
    monkeypatch.setattr(sys, "argv", list(ARGV))
    monkeypatch.setattr(RuntimeHydraJob, "_validate_task", Mock(return_value="job"))
    monkeypatch.setattr(RuntimeHydraSubtask, "_validate_task", Mock(return_value="subtask"))
    monkeypatch.setattr(outputs_module, "get_context", Mock(return_value=SimpleNamespace(logged={})))
    monkeypatch.setitem(sys.modules, "hydra", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "hydra.core", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "hydra.core.utils", SimpleNamespace(setup_globals=lambda: None))
    monkeypatch.setitem(sys.modules, "omegaconf", SimpleNamespace(OmegaConf=SimpleNamespace(create=dict)))
    return root


def test_a_job_with_a_scalar_result_names_it_without_warnings(monkeypatch, project_root) -> None:
    warning = Mock()
    monkeypatch.setattr(outputs_module.logger, "warning", warning)

    status = RuntimeHydraJob("project").run(job_run("def main(cfg_passthrough=None):\n    return 7\n"))

    assert status["results"] == {"output_0": 7}
    warning.assert_not_called()
    assert list(project_root.iterdir()) == []


def test_a_job_runs_its_source_outside_the_project_root_and_removes_it(project_root) -> None:
    status = RuntimeHydraJob("project").run(job_run("def main(cfg_passthrough=None):\n    return __file__\n"))

    source = Path(status["results"]["output_0"])
    assert not source.is_relative_to(project_root)
    assert not source.parent.exists()


@pytest.mark.parametrize(
    "code",
    [
        "def main(cfg_passthrough=None):\n    return 7\n",
        "def main(cfg_passthrough=None):\n    raise ValueError('boom')\n",
    ],
)
def test_a_job_restores_the_process_arguments(project_root, code) -> None:
    try:
        RuntimeHydraJob("project").run(job_run(code))
    except RuntimeError:
        pass

    assert sys.argv == ARGV


def test_the_subtasks_of_a_job_import_its_source_and_keep_it(monkeypatch, project_root) -> None:
    start = lambda: RuntimeHydraSubtask("project").run(subtask_run("job-id"))["results"]["output_0"]
    monkeypatch.setitem(sys.modules, "launcher_stub", SimpleNamespace(start=start))
    code = (
        "import pathlib\n"
        "import launcher_stub\n\n"
        "def main(cfg_passthrough=None):\n"
        "    if cfg_passthrough is None:\n"
        "        return launcher_stub.start(), pathlib.Path(__file__).exists()\n"
        "    return cfg_passthrough['x'] * 2\n"
    )

    status = RuntimeHydraJob("project").run(job_run(code))

    assert status["results"] == {"output_0": 6, "output_1": True}


def test_a_subtask_without_its_job_fails(project_root) -> None:
    with pytest.raises(RuntimeError, match="job_ref"):
        RuntimeHydraSubtask("project").run(subtask_run(None))


@pytest.mark.parametrize("config", [None, {}])
def test_the_command_line_ignores_the_process_arguments_without_a_config(project_root, tmp_path, config) -> None:
    RuntimeHydraJob("project")._configure_hydra(
        job_spec("def main(cfg_passthrough=None):\n    return None\n", config), SimpleNamespace(id="run-id"), tmp_path
    )

    assert sys.argv[:3] == ["main", "-m", f"--config-dir={(tmp_path / 'dh_extra_conf').absolute()}"]


def test_a_subtask_fails_when_its_config_is_invalid(monkeypatch) -> None:
    create = Mock(side_effect=ValueError("unsupported type"))
    monkeypatch.setitem(sys.modules, "omegaconf", SimpleNamespace(OmegaConf=SimpleNamespace(create=create)))
    spec = SimpleNamespace(parameters={"cfg_passthrough": object()})

    with pytest.raises(ValueError, match="unsupported type"):
        RuntimeHydraSubtask._compose_args(Mock(), Mock(), spec, "project", True)

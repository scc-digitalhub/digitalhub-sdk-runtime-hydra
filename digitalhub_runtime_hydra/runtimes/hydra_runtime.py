# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
import tempfile
import typing
from collections.abc import Callable
from pathlib import Path

import yaml
from digitalhub.plugins import decode_base64_string, fetch_source, get_logger
from digitalhub_runtime_python.plugins import (
    RuntimePythonJob,
    build_new_status,
    import_function_from_source,
    parse_outputs,
    save_function_source,
)

from digitalhub_runtime_hydra.entities.run.hydra_job.spec import RunSpecHydraRunJob
from digitalhub_runtime_hydra.entities.run.hydra_subtask.spec import RunSpecHydraRunSubtask

if typing.TYPE_CHECKING:
    from digitalhub.plugins import Run

logger = get_logger(__file__)


def job_dir(job_id: str) -> Path:
    """
    Directory of a hydra job, where its subtasks import the source from.
    """
    return Path(tempfile.gettempdir()) / f"runtime_hydra_{job_id}"


class RuntimeHydraJob(RuntimePythonJob[RunSpecHydraRunJob]):
    """
    Runtime Hydra Job class.
    """

    def run(self, run: Run[RunSpecHydraRunJob]) -> dict:
        """
        Run function in the directory of the job, then remove it and restore the process arguments.
        """
        logger.info("Validating task.")
        self._validate_task(run)

        logger.info("Starting task.")
        spec = run.spec
        project = run.project
        run_key = run.key

        run_dir = job_dir(run.id)
        run_dir.mkdir(parents=True, exist_ok=True)
        argv = sys.argv
        try:
            logger.info("Configuring execution.")
            fnc, fnc_args = self._configure_hydra(spec, run, run_dir)

            logger.info("Executing run.")
            exec_result = self._execute(fnc, **fnc_args)
            logger.info("Collecting outputs.")
            results = parse_outputs(exec_result, project, run_key)
            status = build_new_status(project, results)
        finally:
            sys.argv = argv
            self._cleanup(run_dir)
        logger.info("Task completed, returning run status.")
        return status

    def _configure_hydra(
        self, spec: RunSpecHydraRunJob, run: Run[RunSpecHydraRunJob], run_dir: Path
    ) -> tuple[Callable, dict]:
        """
        Write the dh launcher config, set the hydra command line and import the function.

        The function is decorated by ``hydra.main``: called with ``cfg_passthrough=None``,
        it runs the multirun, whose jobs the dh launcher executes as subtask runs.
        """
        source_path = save_function_source(run_dir, spec.source or {})

        dh_launcher_config = {
            "defaults": ["dh"],
            "n_jobs": spec.workers if spec.workers is not None else 1,
            "function": spec.function,
            "project_name": self.project,
            "local_execution": True,
        }
        extra_conf_dir = run_dir / "dh_extra_conf" / "hydra" / "launcher"
        extra_conf_dir.mkdir(parents=True, exist_ok=True)
        with open(extra_conf_dir / "dh_launcher.yaml", "w") as outfile:
            yaml.dump(dh_launcher_config, outfile, default_flow_style=False)

        sys.argv = ["main", "-m"]
        config = spec.config or {}
        if "base64" in config:
            (run_dir / "config.yaml").write_text(decode_base64_string(config["base64"]))
            sys.argv += [f"--config-path={run_dir.absolute()}", "--config-name=config"]
        elif "source" in config:
            path = run_dir / "config"
            fetch_source(path, config["source"])
            if "path" in config:
                path = path / config["path"]
            sys.argv.append(f"--config-path={path.absolute()}")
        elif "path" in config:
            sys.argv.append(f"--config-path={(run_dir / config['path']).absolute()}")

        sys.argv += [
            f"--config-dir={(run_dir / 'dh_extra_conf').absolute()}",
            "hydra/launcher=dh_launcher",
            f"hydra.launcher.job_ref={run.id}",
        ]

        if spec.parameters is not None:
            sys.argv += [f"{key}={value}" for key, value in spec.parameters.items()]

        fnc = import_function_from_source(source_path, spec.source or {}, skip_save=True)
        return fnc, {"cfg_passthrough": None}


class RuntimeHydraSubtask(RuntimePythonJob[RunSpecHydraRunSubtask]):
    """
    Runtime Hydra Subtask class.
    """

    def _run_dir(self, run: Run[RunSpecHydraRunSubtask]) -> Path:
        """
        Return the directory of the hydra job of the subtask.
        """
        if run.spec.job_ref is None:
            raise RuntimeError("Hydra subtask without job_ref: it runs only from a hydra job.")
        return job_dir(run.spec.job_ref)

    def _cleanup(self, run_dir: Path) -> None:
        """
        Keep the directory: the other subtasks read the source saved there, and the hydra job removes it.
        """

    def _configure_execution(self, spec: RunSpecHydraRunSubtask, run_dir: Path) -> tuple[Callable, bool]:
        """
        Import the function saved by the hydra job; ``hydra.main`` wraps it, not the ``handler`` decorator.
        """
        from hydra.core.utils import setup_globals

        setup_globals()

        fnc = import_function_from_source(run_dir, spec.source or {}, skip_save=True)
        return fnc, False

    def _compose_args(self, func, spec, project, local_execution):
        """
        Pass the job config, from the ``cfg_passthrough`` parameter, to the ``hydra.main`` function.
        """
        from omegaconf import OmegaConf

        return {"cfg_passthrough": OmegaConf.create((spec.parameters or {}).get("cfg_passthrough", {}))}

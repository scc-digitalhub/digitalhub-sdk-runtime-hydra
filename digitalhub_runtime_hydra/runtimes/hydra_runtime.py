# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import sys
import typing
from collections.abc import Callable

import yaml
from digitalhub.plugins import fetch_source
from digitalhub.utils.generic_utils import decode_base64_string
from digitalhub.utils.logger.logger import get_logger
from digitalhub_runtime_python.runtimes.runtime import RuntimePythonJob
from digitalhub_runtime_python.utils.configuration import (
    import_function_from_source,
    save_function_source,
)
from digitalhub_runtime_python.utils.outputs import build_new_status, parse_outputs

from digitalhub_runtime_hydra.entities.run.hydra_job.spec import RunSpecHydraRunJob
from digitalhub_runtime_hydra.entities.run.hydra_subtask.spec import RunSpecHydraRunSubtask

if typing.TYPE_CHECKING:
    from digitalhub.plugins import Run

logger = get_logger(__file__)


class RuntimeHydraJob(RuntimePythonJob[RunSpecHydraRunJob]):
    """
    Runtime Hydra Job class.
    """

    def run(self, run: Run[RunSpecHydraRunJob]) -> dict:
        """
        Run function, then remove the runtime directory.
        """
        logger.info("Validating task.")
        self._validate_task(run)

        logger.info("Starting task.")
        spec = run.spec
        project = run.project
        run_key = run.key

        try:
            logger.info("Configuring execution.")
            fnc, fnc_args = self._configure_hydra(spec, run)

            logger.info("Executing run.")
            exec_result = self._execute(fnc, **fnc_args)
            logger.info("Collecting outputs.")
            results = parse_outputs(exec_result, project, run_key)
            status = build_new_status(project, results)
        finally:
            self._cleanup()
        logger.info("Task completed, returning run status.")
        return status

    def _configure_hydra(self, spec: RunSpecHydraRunJob, run: Run[RunSpecHydraRunJob]) -> tuple[Callable, dict]:
        """
        Write the dh launcher config, set the hydra command line and import the function.

        The function is decorated by ``hydra.main``: called with ``cfg_passthrough=None``,
        it runs the multirun, whose jobs the dh launcher executes as subtask runs.
        """
        source_path = save_function_source(self.runtime_dir, spec.source or {})

        dh_launcher_config = {
            "defaults": ["dh"],
            "n_jobs": spec.workers if spec.workers is not None else 1,
            "function": spec.function,
            "project_name": self.project,
            "local_execution": True,
        }
        extra_conf_dir = self.runtime_dir / "dh_extra_conf" / "hydra" / "launcher"
        extra_conf_dir.mkdir(parents=True, exist_ok=True)
        with open(extra_conf_dir / "dh_launcher.yaml", "w") as outfile:
            yaml.dump(dh_launcher_config, outfile, default_flow_style=False)

        sys.argv = ["main", "-m"]
        config = spec.config or {}
        if "base64" in config:
            (self.runtime_dir / "config.yaml").write_text(decode_base64_string(config["base64"]))
            sys.argv += [f"--config-path={self.runtime_dir.absolute()}", "--config-name=config"]
        elif "source" in config:
            path = self.runtime_dir / "config"
            fetch_source(path, config["source"])
            if "path" in config:
                path = path / config["path"]
            sys.argv.append(f"--config-path={path.absolute()}")
        elif "path" in config:
            sys.argv.append(f"--config-path={(self.runtime_dir / config['path']).absolute()}")

        sys.argv += [
            f"--config-dir={(self.runtime_dir / 'dh_extra_conf').absolute()}",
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

    def _cleanup(self) -> None:
        """
        Keep the runtime directory: the other subtasks read the source saved there, and the hydra job removes it.
        """

    def _configure_execution(self, spec: RunSpecHydraRunSubtask) -> tuple[Callable, bool]:
        """
        Import the function saved by the hydra job; ``hydra.main`` wraps it, not the ``handler`` decorator.
        """
        from hydra.core.utils import setup_globals

        setup_globals()

        fnc = import_function_from_source(self.runtime_dir, spec.source or {}, skip_save=True)
        return fnc, False

    def _compose_args(self, func, spec, project, local_execution):
        """
        Pass the job config, from the ``cfg_passthrough`` parameter, to the ``hydra.main`` function.
        """
        from omegaconf import OmegaConf

        return {"cfg_passthrough": OmegaConf.create((spec.parameters or {}).get("cfg_passthrough", {}))}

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
from digitalhub_runtime_python.runtimes.runtime import RuntimePython, RuntimePythonJob
from digitalhub_runtime_python.utils.configuration import (
    import_function_from_source,
    save_function_source,
)
from digitalhub_runtime_python.utils.outputs import build_new_status, collect_outputs

from digitalhub_runtime_hydra.entities.run.hydra_job.spec import RunSpecHydraRunJob
from digitalhub_runtime_hydra.entities.run.hydra_subtask.spec import RunSpecHydraRunSubtask

if typing.TYPE_CHECKING:
    from digitalhub.plugins import Run

logger = get_logger(__file__)


class RuntimeHydra(RuntimePython):
    """
    Runtime Hydra class.
    """


class RuntimeHydraJob(RuntimePythonJob[RunSpecHydraRunJob]):
    """
    Runtime Hydra Job class.
    """

    def run(self, run: Run[RunSpecHydraRunJob]) -> dict:
        """
        Run function.

        Returns
        -------
        dict
            Status of the executed run.
        """
        logger.info("Validating task.")
        self._validate_task(run)

        logger.info("Starting task.")
        spec = run.spec
        project = run.project
        run_key = run.key

        logger.info("Configuring execution.")
        fnc, fnc_args = self._configure_hydra(spec, run)

        logger.info("Executing run.")
        exec_result = self._execute(fnc, **fnc_args)
        logger.info("Collecting outputs.")
        named_outputs = self._get_named_outputs(exec_result)
        results = collect_outputs(exec_result, named_outputs, project, run_key)
        status = build_new_status(project, results)

        # Return run status
        logger.info("Task completed, returning run status.")
        return status

    def _configure_hydra(self, spec: RunSpecHydraRunJob, run: Run[RunSpecHydraRunJob]) -> tuple[Callable, dict]:
        args = ["main", "-m"]

        # prepare source code
        source_path = save_function_source(self.runtime_dir, spec.source or {})

        # write runtime config for dh launcher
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

        if spec.config is not None:
            config = spec.config
            # Here we handle a specific situation: main and config are provided and loaded to the runtime_dir
            # In this case we need anticipate the command line arguments overwriting the config path and config name
            if "base64" in config:
                base64_content = config["base64"]
                path = self.runtime_dir
                file_path = path / "config.yaml"
                file_path.write_text(decode_base64_string(base64_content))
                # Call overwriting the launcher and other overwrites
                # but with dh launcher, multirun, run execution attributes, and custom overwrites
                sys.argv = args + [f"--config-path={path.absolute()}", "--config-name=config"]

            # download config to runtime dir
            elif "source" in config:
                path = self.runtime_dir / "config"
                fetch_source(path, config["source"])
                if "path" in config:
                    path = path / config["path"]
                sys.argv = args + [f"--config-path={path.absolute()}"]
            elif "path" in config:
                path = self.runtime_dir / config["path"]
                sys.argv = args + [f"--config-path={path.absolute()}"]

        sys.argv += [
            f"--config-dir={(self.runtime_dir / 'dh_extra_conf').absolute()}",
            "hydra/launcher=dh_launcher",
            f"hydra.launcher.job_ref={run.id}",
        ]

        if spec.parameters is not None:
            sys.argv += [f"{key}={value}" for key, value in spec.parameters.items()]

        # import from source
        fnc = import_function_from_source(
            source_path,
            spec.source or {},
            skip_save=True,
        )
        # treat as not wrapped, as the wrapping is done by hydra.main and we do not need to pass the extra attributes
        return fnc, {"cfg_passthrough": None}


class RuntimeHydraSubtask(RuntimePythonJob[RunSpecHydraRunSubtask]):
    """
    Runtime Hydra Subtask class.
    """

    def _configure_execution(self, spec: RunSpecHydraRunSubtask) -> tuple[Callable, bool]:
        from hydra.core.utils import setup_globals

        setup_globals()

        fnc = import_function_from_source(self.runtime_dir, spec.source or {}, skip_save=True)
        # treat as not wrapped, as the wrapping is done by hydra.main and we do not need to pass the extra attributes
        return fnc, False

    def _compose_args(self, func, spec, project, local_execution):
        # expect to be wrapped with hydra.main, 'cfg_passthrough' is in the parameters, and Omecaconf is present
        from omegaconf import OmegaConf

        cfg = (spec.parameters or {}).get("cfg_passthrough", {})
        try:
            args = {"cfg_passthrough": OmegaConf.create(cfg)}
        except Exception as e:  # noqa: BLE001
            print(f"Failed to convert cfg to container. Exception: {e.__class__}. Error: {e.args}")
            args = {"cfg_passthrough": {}}
        return args

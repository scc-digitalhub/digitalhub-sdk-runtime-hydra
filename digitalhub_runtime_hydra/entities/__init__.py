# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from digitalhub.plugins import (
    Action,
    ExecFamily,
    ExecutableActions,
    FunctionDef,
    RunDef,
    TaskDef,
    TaskSpecFunction,
)
from digitalhub_runtime_python.entities.run._base.entity import RunBaseBuildRun
from digitalhub_runtime_python.entities.run._base.status import RunStatusBaseBuildRun, RunStatusBaseRun
from digitalhub_runtime_python.entities.run.python_job.entity import RunPythonRunJob

from digitalhub_runtime_hydra.entities._commons.enums import Actions, EntityKinds
from digitalhub_runtime_hydra.entities.function.hydra.builder import FunctionHydraBaseBuilder
from digitalhub_runtime_hydra.entities.function.hydra.entity import FunctionHydra
from digitalhub_runtime_hydra.entities.function.hydra.spec import FunctionSpecHydra
from digitalhub_runtime_hydra.entities.run.hydra_build.spec import RunSpecHydraRunBuild
from digitalhub_runtime_hydra.entities.run.hydra_job.spec import RunSpecHydraRunJob
from digitalhub_runtime_hydra.entities.run.hydra_subtask.spec import RunSpecHydraRunSubtask
from digitalhub_runtime_hydra.entities.task.hydra_build.spec import TaskSpecHydraBuild

# Imported on first use: the entities register even when the runtime cannot be
# imported, and the import error is reported when a run executes locally.
RUNTIME_HYDRA_JOB_BUILDER = "digitalhub_runtime_hydra.runtimes.builder:RuntimeHydraJobBuilder"
RUNTIME_HYDRA_SUBTASK_BUILDER = "digitalhub_runtime_hydra.runtimes.builder:RuntimeHydraSubtaskBuilder"

hydra = ExecFamily(
    executable=FunctionDef(
        EntityKinds.FUNCTION_HYDRA, FunctionSpecHydra, entity=FunctionHydra, base=FunctionHydraBaseBuilder
    ),
    actions={
        ExecutableActions.BUILD: Action(
            task=TaskDef(EntityKinds.TASK_HYDRA_BUILD, TaskSpecHydraBuild),
            run=RunDef(
                EntityKinds.RUN_HYDRA_BUILD, RunSpecHydraRunBuild, entity=RunBaseBuildRun, status=RunStatusBaseBuildRun
            ),
        ),
        ExecutableActions.JOB: Action(
            task=TaskDef(EntityKinds.TASK_HYDRA_JOB, TaskSpecFunction),
            run=RunDef(EntityKinds.RUN_HYDRA_JOB, RunSpecHydraRunJob, entity=RunPythonRunJob, status=RunStatusBaseRun),
            runtime_builder=RUNTIME_HYDRA_JOB_BUILDER,
        ),
        Actions.SUBTASK: Action(
            task=TaskDef(EntityKinds.TASK_HYDRA_SUBTASK, TaskSpecFunction),
            run=RunDef(
                EntityKinds.RUN_HYDRA_SUBTASK, RunSpecHydraRunSubtask, entity=RunPythonRunJob, status=RunStatusBaseRun
            ),
            runtime_builder=RUNTIME_HYDRA_SUBTASK_BUILDER,
        ),
    },
)

entity_plugins = (*hydra.plugins(),)

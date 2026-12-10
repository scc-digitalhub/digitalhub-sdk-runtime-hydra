# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

import pytest
from digitalhub.factory.registry import registry
from digitalhub.utils.exceptions import BuilderError
from plugin_contract import check_plugin_package

from digitalhub_runtime_hydra.entities._commons.enums import EntityKinds
from digitalhub_runtime_hydra.runtimes.builder import RuntimeHydraJobBuilder, RuntimeHydraSubtaskBuilder


def test_runtime_honours_the_plugin_contract() -> None:
    check_plugin_package("digitalhub_runtime_hydra", kinds=EntityKinds)


@pytest.mark.parametrize(
    "kind", [EntityKinds.FUNCTION_HYDRA, EntityKinds.TASK_HYDRA_BUILD, EntityKinds.RUN_HYDRA_BUILD]
)
def test_build_kinds_have_no_runtime_in_the_sdk(kind) -> None:
    with pytest.raises(BuilderError, match="its runs execute only in Core"):
        registry.get_runtime_builder(kind.value)


@pytest.mark.parametrize(
    ("kind", "builder"),
    [
        (EntityKinds.TASK_HYDRA_JOB, RuntimeHydraJobBuilder),
        (EntityKinds.RUN_HYDRA_JOB, RuntimeHydraJobBuilder),
        (EntityKinds.TASK_HYDRA_SUBTASK, RuntimeHydraSubtaskBuilder),
        (EntityKinds.RUN_HYDRA_SUBTASK, RuntimeHydraSubtaskBuilder),
    ],
)
def test_job_and_subtask_kinds_have_their_runtime(kind, builder) -> None:
    assert isinstance(registry.get_runtime_builder(kind.value), builder)

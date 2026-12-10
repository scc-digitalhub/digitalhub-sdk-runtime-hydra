# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from digitalhub.utils.generic_utils import decode_base64_string
from digitalhub.utils.io_utils import write_text
from digitalhub_runtime_python.entities.function.python.entity import FunctionPython

from digitalhub_runtime_hydra.entities.function.hydra.spec import FunctionSpecHydra


class FunctionHydra(FunctionPython[FunctionSpecHydra]):
    """
    Hydra function: a Python function with a Hydra configuration.
    """

    def export(self) -> str:
        """
        Export the function to the context folder, writing an inline configuration to ``config.yaml``.

        Returns
        -------
        str
            Exported filepath.
        """
        config = self.spec.config
        if config.base64 is None:
            return super().export()
        self.spec.config = config.model_copy(update={"base64": None})
        try:
            write_text(self._context().root / "config.yaml", decode_base64_string(config.base64))
            return super().export()
        finally:
            self.spec.config = config

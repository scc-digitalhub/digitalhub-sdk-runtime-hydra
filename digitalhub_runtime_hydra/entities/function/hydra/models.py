# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from digitalhub.plugins import SectionModel
from digitalhub_runtime_python.plugins import PythonSourceCode


class HydraSourceCode(PythonSourceCode):
    """Source code model for Hydra functions."""

    complete_function: str | None = None


class HydraConfig(SectionModel):
    """
    Hydra function configuration.
    """

    source: str | None = None
    "Pointer to source code."

    path: str | None = None
    "Config path."

    base64: str | None = None
    "Config (base64 encoded)."

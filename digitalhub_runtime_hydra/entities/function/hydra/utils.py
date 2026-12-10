# SPDX-FileCopyrightText: © 2025 DSLab - Fondazione Bruno Kessler
#
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from pathlib import Path

from digitalhub.utils.exceptions import EntityError
from digitalhub.utils.generic_utils import encode_string, read_source
from digitalhub.utils.uri_utils import has_local_scheme


def config_check(**kwargs) -> dict:
    """
    Replace the config arguments of a hydra function with its ``config`` dict.

    A ``config`` dict replaces the other config arguments. A local ``config_src``
    file is read and encoded in base64; raise EntityError if no config is given
    or the file is missing.
    """
    config_src = kwargs.pop("config_src", None)
    config_base64 = kwargs.pop("config_base64", None)
    config_content = kwargs.pop("config_content", None)
    config_path = kwargs.pop("config_path", None)
    config = kwargs.pop("config", None)
    if config is not None:
        config_src = config.get("source")
        config_base64 = config.get("base64")
        config_content = None
        config_path = config.get("path")

    if config_src is None and config_content is None and config_base64 is None and config_path is None:
        raise EntityError("Config must be provided.")

    checked: dict = {}
    if config_path is not None:
        checked["path"] = config_path
    if config_src is not None:
        if has_local_scheme(config_src):
            path_src = Path(config_src)
            if not path_src.exists():
                raise EntityError(f"Source {config_src} does not exist.")
            if not path_src.is_file():
                raise EntityError(f"Source {config_src} should be a file.")
            checked["base64"] = read_source(config_src)
        else:
            checked["source"] = config_src
    if config_base64 is not None:
        checked["base64"] = config_base64
    if config_content is not None:
        checked["base64"] = encode_string(config_content)

    kwargs["config"] = checked
    return kwargs

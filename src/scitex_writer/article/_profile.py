#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/article/_profile.py

"""Layout profiles: HOW an article is typeset, chosen by configuration.

A profile is a YAML file (``scitex-writer.layout-profile/v1``) naming the
page (paper, columns, font size, margins), fonts, accent colour, heading
style, running header, whether full-width floats are allowed, caption /
出典 labels and the citation style. The bundle says WHAT is printed.

Where profiles come from (first match wins -- project overrides user
overrides package):

1. ``<project>/.scitex/writer/profiles/<name>.yaml``
2. ``$SCITEX_DIR/writer/profiles/<name>.yaml`` (default ``~/.scitex``)
3. the package's built-ins, ``article/profiles/<name>.yaml`` (``paper``,
   ``magazine``)

Every profile is laid over the built-in ``paper`` profile (the package
default), and ``extends: <name>`` lays it over another profile first; a
profile that extends its own name continues the search one scope down, so a
project can tweak the user's or the package's ``magazine``.

Which profile (scitex-config ``PriorityConfig``: direct > config > env >
default):

- direct: the ``profile=`` argument (CLI ``--profile``, MCP / web API
  ``profile``), else the bundle's ``"profile"`` field;
- config: ``article_profile`` in ``<project>/.scitex/writer/config.yaml``,
  else in ``$SCITEX_DIR/writer/config.yaml``;
- env: ``SCITEX_WRITER_ARTICLE_PROFILE``;
- default: ``paper``.

A profile may also be given as a path to a YAML file or as a dict (inline).
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PROFILE_SCHEMA_ID = "scitex-writer.layout-profile/v1"
PROFILE_SCHEMA_PATH = Path(__file__).parent / "schema" / "layout-profile.v1.schema.json"
BUILTIN_DIR = Path(__file__).parent / "profiles"
DEFAULT_PROFILE = "paper"
CONFIG_KEY = "article_profile"
ENV_PREFIX = "SCITEX_WRITER_"
PKG_SHORT = "writer"
#: A profile name: a file stem in a profiles directory, never a path.
PROFILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*")


class ProfileError(ValueError):
    """The profile cannot be found or is invalid."""


@lru_cache(maxsize=1)
def load_profile_schema() -> dict:
    return json.loads(PROFILE_SCHEMA_PATH.read_text(encoding="utf-8"))


def user_scope() -> Path:
    """``$SCITEX_DIR/writer`` (default ``~/.scitex/writer``)."""
    from scitex_config._ecosystem import local_state

    return Path(local_state.user_root()) / PKG_SHORT


def project_scope(
    project_root: str | Path | None = None, start: str | Path | None = None
) -> Path | None:
    """``<project>/.scitex/writer``: from ``project_root``, else found from ``start``.

    Without ``project_root`` the git repository containing ``start`` is the
    project (scitex-config's project-scope walk); none -> no project scope.
    """
    if project_root is not None:
        return Path(project_root) / ".scitex" / PKG_SHORT
    from scitex_config._ecosystem import local_state

    found = local_state.find_project_scope(PKG_SHORT, Path(start) if start else None)
    return Path(found) if found else None


def scopes(
    project_root=None, start=None, builtin_only: bool = False
) -> list[tuple[str, Path]]:
    """``[(scope name, profiles dir)]`` in precedence order (project first)."""
    if builtin_only:
        return [("package", BUILTIN_DIR)]
    out = []
    project = project_scope(project_root, start)
    if project is not None:
        out.append(("project", project / "profiles"))
    out.append(("user", user_scope() / "profiles"))
    out.append(("package", BUILTIN_DIR))
    return out


def _read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as error:
        raise ProfileError(f"{path}: not valid YAML ({error})") from error
    if not isinstance(data, dict):
        raise ProfileError(f"{path}: a profile is a mapping")
    return data


def _load(path: Path) -> dict:
    """A profile file; its ``name`` defaults to the file stem."""
    data = _read_yaml(path)
    data.setdefault("name", Path(path).stem)
    return data


def check_profile(data: dict, where: str = "profile") -> dict:
    from jsonschema import Draft202012Validator

    errors = sorted(
        Draft202012Validator(load_profile_schema()).iter_errors(data),
        key=lambda e: list(e.path),
    )
    if errors:
        raise ProfileError(
            f"{where}: invalid layout profile:\n- "
            + "\n- ".join(
                f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
                for e in errors
            )
        )
    return data


def deep_merge(base: dict, over: dict) -> dict:
    merged = dict(base)
    for key, value in over.items():
        merged[key] = (
            deep_merge(merged[key], value)
            if isinstance(value, dict) and isinstance(merged.get(key), dict)
            else value
        )
    return merged


def check_name(name) -> str:
    """``name`` if it is a plain profile name, else :class:`ProfileError`.

    A name becomes ``<profiles dir>/<name>.yaml``, so it must not carry a
    path: it comes from a bundle, a config file, the environment, an
    ``extends`` or the web API, none of which may reach a file outside the
    profile directories. (A YAML path is passed as the ``profile`` argument.)
    """
    if not isinstance(name, str) or not PROFILE_NAME.fullmatch(name):
        raise ProfileError(
            f"invalid layout profile name {name!r}: use letters, digits, '_', "
            "'-' or '.' (no path; pass a YAML path as the profile argument)"
        )
    return name


def _find(name: str, search: list[tuple[str, Path]]) -> tuple[int, Path]:
    check_name(name)
    for index, (_, directory) in enumerate(search):
        candidate = directory / f"{name}.yaml"
        if candidate.is_file():
            return index, candidate
    looked = ", ".join(str(d) for _, d in search)
    raise ProfileError(f"layout profile {name!r} not found (looked in {looked})")


def _resolve(data: dict, where: str, search: list, below: int, seen: tuple) -> dict:
    """``data`` laid over what it extends (default ``paper``), recursively."""
    check_profile(data, where)
    parent_name = data.get("extends")
    if parent_name is None:
        if data.get("name") == DEFAULT_PROFILE and below >= len(search) - 1:
            return data  # the package's paper: the root of every profile
        parent_name = DEFAULT_PROFILE
    if (parent_name, below) in seen:
        raise ProfileError(
            f"{where}: `extends` loops ({' -> '.join(n for n, _ in seen)})"
        )
    # Extending its own name continues the search below this file's scope.
    start = below + 1 if parent_name == data.get("name") else 0
    index, path = _find(parent_name, search[start:])
    index += start
    parent = _resolve(
        _load(path), str(path), search, index, seen + ((parent_name, below),)
    )
    return deep_merge(parent, {k: v for k, v in data.items() if k != "extends"})


def resolve_profile(
    profile: str | Path | dict | None = None,
    *,
    bundle: dict | None = None,
    project_root: str | Path | None = None,
    start: str | Path | None = None,
    builtin_only: bool = False,
) -> dict:
    """The complete layout profile to typeset with (see the module docstring).

    Args:
        profile: A profile name, a path to a YAML file, or a dict (inline).
            ``None`` -> the bundle's ``profile``, then configuration.
        bundle: The article bundle (its optional ``"profile"`` field).
        project_root: The project whose ``.scitex/writer`` is searched first.
        start: Where to look for a project when ``project_root`` is None
            (e.g. the bundle's directory).
        builtin_only: Search only the package's profiles and skip the
            configuration (the web API: a remote caller has no scope here).
    """
    search = scopes(project_root, start, builtin_only)
    if isinstance(profile, dict):
        resolved = _resolve(dict(profile), "inline profile", search, -1, ())
        return {**resolved, "_source": "inline"}
    if (
        not builtin_only
        and profile is not None
        and (str(profile).endswith((".yaml", ".yml")) or os.sep in str(profile))
    ):
        path = Path(profile)
        if not path.is_file():
            raise ProfileError(f"layout profile file {path} not found")
        resolved = _resolve(_load(path), str(path), search, -1, ())
        return {**resolved, "_source": str(path)}
    direct = profile if profile is not None else (bundle or {}).get("profile")
    if builtin_only:
        name = direct or DEFAULT_PROFILE
    else:
        name = selected_profile_name(direct, project_root=project_root, start=start)
    index, path = _find(name, search)
    resolved = _resolve(_load(path), str(path), search, index, ())
    return {**resolved, "_source": str(path)}


def _config(project_root=None, start=None) -> dict:
    """``config.yaml`` of the user scope, overlaid by the project scope."""
    merged: dict[str, Any] = {}
    project = project_scope(project_root, start)
    for scope in (user_scope(), project):
        if scope is not None and (scope / "config.yaml").is_file():
            data = (
                yaml.safe_load((scope / "config.yaml").read_text(encoding="utf-8"))
                or {}
            )
            if isinstance(data, dict):
                merged.update(data)
    return merged


def selected_profile_name(
    direct: str | None = None, *, project_root=None, start=None
) -> str:
    """The profile name: direct > config (project > user) > env > ``paper``."""
    from scitex_config import PriorityConfig

    config = PriorityConfig(
        config_dict=_config(project_root, start), env_prefix=ENV_PREFIX
    )
    return config.resolve(CONFIG_KEY, direct, default=DEFAULT_PROFILE)


def list_profiles(project_root=None, start=None) -> list[dict]:
    """Every profile visible from here: ``[{name, scope, path, description}]``.

    A name defined in several scopes is listed once, from the scope that wins.
    """
    found: dict[str, dict] = {}
    for scope, directory in scopes(project_root, start):
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.yaml")):
            if path.stem not in found:
                data = _read_yaml(path)
                found[path.stem] = {
                    "name": path.stem,
                    "scope": scope,
                    "path": str(path),
                    "description": data.get("description", ""),
                }
    return list(found.values())


__all__ = [
    "DEFAULT_PROFILE",
    "ProfileError",
    "list_profiles",
    "resolve_profile",
    "selected_profile_name",
]

# EOF

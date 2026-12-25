#!/usr/bin/env python3
# File: src/scitex_writer/_mcp/handlers/_update/_packages_tex.py

r"""``packages.tex`` at an update: the author's own changes stay.

From 1.0.0 to 2.61 the template rounded every number to three figures, by one
line in ``00_shared/latex_styles/packages.tex``. A project can hold a second
copy for the revision. A copy that is still a template's is replaced as a
whole, like the other style files. In a copy the author changed only that line
is replaced, and only when it stands exactly as shipped.
"""

import re
import shutil
from pathlib import Path

from ....rounding import OLD_LINE, printed_numbers
from ._constants import ACTIVE_STYLE_DOC_DIRS, TEMPLATE_STYLE_DIR
from ._diff import file_hash

NAME = "packages.tex"
NEW_LINE = r"\sisetup{round-mode=none}"

#: SHA-256 of every ``packages.tex`` a release shipped (from the git history).
#: Add the previous one whenever the template's file changes.
SHIPPED = frozenset(
    {
        "32e27976372e116f3d0d2c995901abd2ce7a9539352bfde4642655e1d2d8ee64",
        "50b08e75d6662383ba749935b75c789f596b396f15b5bb97893644aea06801ac",
        "e07ad525b631dbf8afa19cc243b8e7edac20153a2a25415ee287b4cbe55d16c9",
        "3d21fe26a0641349b01be6912f95789d993d2c49d50cb05322091113f1bce75e",
        "6965cb1a598dc3e25b7b530f055bb0401d44cb0669edc82947b44411964f5ca6",
        "a56cff143b6a649153e814f8acdd15c69021c2555b354daa211d481dbc528468",
        "7b0ded35ed0f6c70e41eadd42c4a82e4325fbf2fab1714ae2ad1f7cbf6daf572",
        "e730f21b7ae6a749d4c830f29089d2d4b24910722fcd3a40a8619bf4704eb276",
        "63f07af5754a22b9f778c591fb499bd55a561a99cb89c3456b63a8227b515d11",
        "e8110d409d685b1ae709628597fa6e3f5b576d5b36b4d3e3a76c97ebeb93c2a9",
        "31ccbc3310d6fa3ecf71840d71a55c6f87cedf64b435f5e931ae86acc6ea04bb",
        "b9c6ab1e2510288ee60e2030438864b4bfda3224d3e8c7ca3899a4ddde39d1ea",
        "8bd528a3474e1b4180d7dd2b62bdd74a070abd61f893f0ed8d60322e8d523e72",
        "a7ff13ea9f1b5a3a03c6c39fcf996c877d6a0bcd99bd7430f714862dde725ab6",
        "fbc62488add8949c49425c8fab43f3d7c0ea7ae42ae79c2302117870a41f66b6",
        "7fd365049ef3700311d29824ee2f29e06cbeccbbcd39cb1486523b5330916693",
        "b12f5a534c1ab04799b349d94e148fc068a08f21d55eead7ce7652fb961becd1",
        "9793750395c644bffb46d09d30a09b7821b0e49dbe341f634ff3fd8963de0965",
        "a9c57d13fa9aff87390012ad02b7ce094d9d2a5108056cc4c9f0cec46266b877",
        "0ad53a27dcb829dfdafc0ee1a039d2d853d3509270189117771d76a30451705a",
        "7ebb7874575c34933b4a5132144d8ff412e3765f3aeb9252c6eaad72423090c0",
        "233ee4a832da8099d530a1259cff244e803490a5dceca042e199fb1373e6320c",
        "51a9db193316dbda534698fe18bf3e97a27b8ce6771b8b207a42b7cd3ad066f8",
        "695ddbd5a1a95b14427dc2875c365f66d0fb710bf573e13a157e0bf4692f083d",
        "d3cd21c12222b29fa1487a133a6c412208d388b70ffeb74729fcf677188d7c09",
        "72a4c1f02365608b8befae8537b78f428d54e33fd11fcb12ec45c9b22bc15f06",
    }
)

_LOADS = re.compile(r"^[^%\n]*?\\usepackage(?:\[[^\]]*\])?\{([^}]*)\}", re.M)


def _read(path: Path) -> str:
    """The text with its line ends as they are."""
    return path.read_bytes().decode("utf-8", errors="surrogateescape")


def _loaded(text: str) -> set[str]:
    return {name.strip() for found in _LOADS.findall(text) for name in found.split(",")}


def _copies(project: Path) -> dict[Path, str]:
    """Each real ``packages.tex`` of the project once, and its name."""
    top = project.resolve()
    folders = [TEMPLATE_STYLE_DIR]
    folders += [Path(doc) / "contents" / "latex_styles" for doc in ACTIVE_STYLE_DOC_DIRS]
    copies: dict[Path, str] = {}
    for folder in folders:
        real = (project / folder / NAME).resolve()
        if real.is_file() and real.is_relative_to(top):
            copies.setdefault(real, real.relative_to(top).as_posix())
    return copies


class PackagesTex:
    """What an update does with the ``packages.tex`` files of one project."""

    def __init__(self, project: Path, source: Path):
        self.new = source / TEMPLATE_STYLE_DIR / NAME
        relying = printed_numbers(project)["relying"]
        #: Settings for the whole paper that need the template's line.
        needed = [entry for entry in relying if entry["written"].startswith("\\sisetup")]
        #: Single places that lose their rounding with it.
        self.loses = [] if needed else relying
        self.kept: dict[str, str] = {}
        self.line_in: dict[str, Path] = {}
        self._whole: set[Path] = set()
        text = _read(self.new) if self.new.is_file() else ""
        if not text:
            return
        still_rounds = OLD_LINE in text.splitlines()
        for real, name in _copies(project).items():
            held = _read(real)
            rounds = OLD_LINE in held.splitlines()
            if rounds and needed and not still_rounds:
                at = needed[0]
                self.kept[name] = (
                    f"not changed: {at['file']}:{at['line']} ({at['written']}) needs its "
                    f"line {OLD_LINE}. Write both round-mode and round-precision there, "
                    "then update again"
                )
            elif file_hash(real) in SHIPPED or held == text:
                self._whole.add(real)
                if rounds and not still_rounds:
                    self.line_in[name] = real
            else:
                if rounds and not still_rounds:
                    self.line_in[name] = real
                self.kept[name] = "you changed this file, so your version stays"
                missing = sorted(_loaded(text) - _loaded(held))
                if missing:
                    self.kept[name] += f"; it does not load {', '.join(missing)}"

    def whole(self, project: Path, name: str) -> bool:
        """May the update replace this file as a whole?"""
        path = project / name
        return path.name != NAME or not path.exists() or path.resolve() in self._whole

    def replace_line(self, backup: Path) -> bool:
        """Replace the old line where it still stands; was there one?"""
        found = False
        for name, real in self.line_in.items():
            lines = _read(real).splitlines(keepends=True)
            changed = [
                NEW_LINE + line[len(OLD_LINE) :]
                if line.rstrip("\r\n") == OLD_LINE
                else line
                for line in lines
            ]
            if changed == lines:
                continue
            found = True
            (backup / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(real, backup / name)
            mode = real.stat().st_mode
            real.chmod(mode | 0o200)
            real.write_bytes("".join(changed).encode("utf-8", errors="surrogateescape"))
            real.chmod(mode)
        return found

    def messages(self, dry_run: bool) -> list[str]:
        """What was done, in one line for each file."""
        verb = "would become" if dry_run else "is now"
        lines = [
            f"{name}: {OLD_LINE} {verb} {NEW_LINE}: numbers are printed as you wrote them"
            for name in self.line_in
        ]
        lines += [f"{name}: {why}" for name, why in self.kept.items()]
        lines += [
            f"{at['file']}:{at['line']}: {at['written']} is not rounded any more: "
            "write both round-mode and round-precision there"
            for at in self.loses
            if self.line_in
        ]
        return lines


# EOF

"""Build Writer assets from installed SDK/Rich PDF public frontend packages.

Install .[dev], then run python scripts/build_frontend.py.
Node/npm are external build tools. No sibling source checkouts are required.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

#: A file name that carries Vite's content hash: ``pdf-BnPRJEQ6.js(.map)``.
HASHED = re.compile(r"-[A-Za-z0-9_-]{8}\.[a-z0-9]+(\.map)?$")


#: The builds whose pages may still be open somewhere, a tag or a commit each.
#: Empty means: the last release before this source.
STILL_OPEN: tuple[str, ...] = ()

STATIC = "src/scitex_writer/_django/static/writer"


def _git(root: Path, *words: str) -> bytes | None:
    """What git answers; None where it cannot (no git, no such tag here)."""
    try:
        return subprocess.run(
            ["git", "-C", str(root), *words], capture_output=True, check=True
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def open_builds(root: Path) -> list[str]:
    """``STILL_OPEN``, or the last release before this source."""
    if STILL_OPEN:
        return list(STILL_OPEN)
    tag = _git(root, "describe", "--tags", "--abbrev=0", "--match", "v*")
    return (tag or b"").decode().split()


def build_files(root: Path, ref: str) -> set[str]:
    """Hashed files of the build at ``ref`` that an open page may still ask for."""
    manifest = _git(root, "show", f"{ref}:{STATIC}/.vite/manifest.json")
    listed = _git(root, "ls-tree", "-r", "--name-only", ref, "--", STATIC)
    if manifest is None or listed is None:
        raise SystemExit(
            f"The build of {ref} cannot be read: fetch it, or change STILL_OPEN"
        )
    there = {line.removeprefix(f"{STATIC}/") for line in listed.decode().splitlines()}
    named = _named(json.loads(manifest)) & there
    # A page never asks for a source map, and none of them is in git any more.
    return {n for n in named if HASHED.search(n) and not n.endswith(".map")}


def keep_open_builds(root: Path, destination: Path) -> set[str]:
    """Put back what is missing of them; two builds in a row lose nothing."""
    kept: set[str] = set()
    for ref in open_builds(root):
        names = build_files(root, ref)
        missing = sorted(n for n in names if not (destination / n).is_file())
        for name in missing:
            (destination / name).parent.mkdir(parents=True, exist_ok=True)
            (destination / name).write_bytes(
                _git(root, "show", f"{ref}:{STATIC}/{name}") or b""
            )
        print(
            f"{ref}: {len(names)} files kept for open editors, {len(missing)} put back"
        )
        kept |= names
    return kept


def _named(manifest: dict) -> set[str]:
    named = set()
    for item in manifest.values():
        named |= {item["file"], *item.get("css", []), *item.get("assets", [])}
    return named | {f"{name}.map" for name in named}


def manifest_files(manifest: Path) -> set[str]:
    """Files a Vite manifest names, with their source maps; empty without one."""
    if not manifest.is_file():
        return set()
    return _named(json.loads(manifest.read_text()))


def remove_leftovers(destination: Path, keep: set[str]) -> list[str]:
    """Delete hashed files below ``assets/`` that are not in ``keep``.

    Files without a hash in their name are hand-written or replaced in place
    and are never touched.
    """
    removed = []
    for path in sorted((destination / "assets").glob("*")):
        relative = path.relative_to(destination).as_posix()
        if path.is_file() and HASHED.search(path.name) and relative not in keep:
            path.unlink()
            removed.append(relative)
    return removed


def finish_assets(
    root: Path, destination: Path, keep: set[str], *, prune_stale: bool = False
) -> list[str]:
    """Restore required old assets and retain existing assets by default."""
    kept = keep | keep_open_builds(root, destination)
    return remove_leftovers(destination, kept) if prune_stale else []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Use the existing npm cache only"
    )
    parser.add_argument(
        "--prune-stale",
        action="store_true",
        help="Remove unused hashed assets after older editor pages have been retired",
    )
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Node/npm are required to build the browser assets")
    try:
        from scitex_rich_pdf import get_frontend_package_dir as rich_pdf_frontend
        from scitex_sdk import get_frontend_package_dir as sdk_frontend
    except ImportError as error:
        raise SystemExit(
            "Install the provider-capable wheels and scitex-writer[dev]"
        ) from error

    root = Path(__file__).resolve().parents[1]
    source = root / "src/scitex_writer/_django/frontend"
    destination = source.parent / "static/writer"
    providers = {
        "scitex-sdk": sdk_frontend(),
        "scitex-rich-pdf": rich_pdf_frontend(),
    }
    versions = {
        name: json.loads((path / "package.json").read_text())["version"]
        for name, path in providers.items()
    }
    ignored = shutil.ignore_patterns("node_modules", "__pycache__", ".git")
    with tempfile.TemporaryDirectory(prefix="writer-frontend-build-") as directory:
        packages = Path(directory) / "packages"
        for name, package in providers.items():
            module = (
                "scitex_sdk" if name == "scitex-sdk" else "scitex_rich_pdf/frontend"
            )
            shutil.copytree(package, packages / name / "src" / module, ignore=ignored)
        frontend = packages / "scitex-writer/src/scitex_writer/_django/frontend"
        shutil.copytree(source, frontend, ignore=ignored)
        command = [npm, "ci"]
        if args.offline:
            command.append("--offline")
        subprocess.run(command, cwd=frontend, check=True)
        subprocess.run([npm, "test"], cwd=frontend, check=True)
        subprocess.run([npm, "run", "build"], cwd=frontend, check=True)
        output = frontend.parent / "static/writer"
        manifest = json.loads((output / ".vite/manifest.json").read_text())
        for item in manifest.values():
            for relative in [
                item["file"],
                *item.get("css", []),
                *item.get("assets", []),
            ]:
                member = (output / relative).resolve()
                if not member.is_relative_to(output.resolve()) or not member.is_file():
                    raise ValueError(f"Vite manifest asset unavailable: {relative}")
        # An editor opened before an update still loads parts of the last build.
        previous = manifest_files(destination / ".vite/manifest.json")
        hashes = {}
        for member in sorted(output.rglob("*")):
            if not member.is_file():
                continue
            if not member.resolve().is_relative_to(output.resolve()):
                raise ValueError("Build asset escaped the generated output directory")
            relative = member.relative_to(output)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(member, target)
            hashes[relative.as_posix()] = hashlib.sha256(
                member.read_bytes()
            ).hexdigest()
    removed = finish_assets(
        root, destination, previous | set(hashes), prune_stale=args.prune_stale
    )
    receipt = {
        "frontend_packages": versions,
        "method": "public helpers, temporary portable layout, npm ci, tsc/Vite",
        "assets": hashes,
        "asset_count": len(hashes),
        "deleted_files": len(removed),
    }
    rendered = json.dumps(receipt, indent=2) + "\n"
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(rendered)
    print(
        json.dumps(
            {
                "frontend_packages": versions,
                "asset_count": len(hashes),
                "deleted_files": len(removed),
                "receipt": str(args.receipt) if args.receipt else None,
            }
        )
    )


if __name__ == "__main__":
    main()

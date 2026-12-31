"""Inspect archives and require exact membership and bytes from Git."""

import base64
import csv
import hashlib
import io
import json
import os
import re
import signal
import stat
import subprocess
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

from .metadata import metadata_source_identity

SHA = re.compile(r"[0-9a-f]{40}")
FRONTEND_ASSETS = PurePosixPath("src/scitex_writer/_django/static/writer/assets")
FRONTEND_SOURCE_MAPS = f"/{FRONTEND_ASSETS}/*.js.map"


def regular_bytes(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("artifact must be a regular file")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > 268435456:
            raise ValueError("artifact type or size is invalid")
        raw = stream.read()
        after = os.fstat(stream.fileno())
    if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ) or path.lstat().st_ino != before.st_ino:
        raise ValueError("artifact changed while reading")
    return raw


def safe_member(name):
    path = PurePosixPath(name)
    if (
        "\\" in name
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in name.rstrip("/").split("/"))
    ):
        raise ValueError("unsafe archive member")


def metadata_identity(raw, version):
    message = BytesParser().parsebytes(raw)
    if message.get_all("Name") != ["scitex-writer"] and message.get_all("Name") != [
        "scitex_writer"
    ]:
        raise ValueError("artifact distribution differs")
    if message.get_all("Version") != [version]:
        raise ValueError("artifact version differs")


def wheel_identity(raw, version):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or len(names) > 20000:
            raise ValueError("duplicate or excessive wheel members")
        for item in archive.infolist():
            safe_member(item.filename)
            mode = stat.S_IFMT(item.external_attr >> 16)
            if mode not in {0, stat.S_IFREG, stat.S_IFDIR} or item.file_size > 67108864:
                raise ValueError("unsupported wheel member")
        if sum(item.file_size for item in archive.infolist()) > 1073741824:
            raise ValueError("wheel expanded size exceeded")
        metadata = [name for name in names if name.endswith(".dist-info/METADATA")]
        records = [name for name in names if name.endswith(".dist-info/RECORD")]
        if len(metadata) != 1 or len(records) != 1:
            raise ValueError("wheel metadata identity is ambiguous")
        metadata_identity(archive.read(metadata[0]), version)
        record = records[0]
        owner = "scitex_writer-" + version + ".dist-info"
        if metadata[0] != owner + "/METADATA" or record != owner + "/RECORD":
            raise ValueError("wheel metadata and RECORD owners differ")
        seen = set()
        for name, digest, size in csv.reader(
            io.StringIO(archive.read(record).decode())
        ):
            if name in seen or name not in names:
                raise ValueError("wheel RECORD membership differs")
            seen.add(name)
            if name == record:
                if digest or size:
                    raise ValueError("wheel RECORD self entry differs")
                continue
            body = archive.read(name)
            expected = "sha256=" + base64.urlsafe_b64encode(
                hashlib.sha256(body).digest()
            ).decode().rstrip("=")
            if digest != expected or size != str(len(body)):
                raise ValueError("wheel RECORD hash or size differs")
        if seen != set(names):
            raise ValueError("wheel has unrecorded members")
        key = "scitex_writer/scripts/shell/modules/check_dependancy_commands.sh"
        if (
            key not in names
            or "scitex_writer/_dataclasses/config/__init__.py" not in names
            or any("scitex_writer/" + name not in names for name in ENGINE_FILES)
            or TEMPLATE_PREFIX + "01_manuscript/base.tex" not in names
        ):
            raise ValueError("wheel lost required public payload")
        return {"members": len(names), "record_members": len(seen)}


#: The compile engine ships in the wheel (2.49): projects carry no copy, so a
#: release missing any of these cannot compile anything.
ENGINE_FILES = ("compile.sh", "config/load_config.sh")
#: The workspace template ships in the wheel, too (2.60): a new project is a copy
#: of it, made without a network.
TEMPLATE_PATHS = (
    "00_shared",
    "01_manuscript",
    "02_supplementary",
    "03_revision",
    "config",
    "README.md",
)
TEMPLATE_PREFIX = "scitex_writer/_template/"
#: Its links are in neither archive; this tracked list names them, and
#: tests/scitex_writer/_project/test__template.py holds the list to Git's.
TEMPLATE_LINKS = (
    "01_manuscript/contents/bibliography.bib",
    "01_manuscript/contents/latex_styles",
    "02_supplementary/contents/bibliography.bib",
    "02_supplementary/contents/latex_styles",
    "03_revision/contents/bibliography.bib",
    "03_revision/contents/latex_styles/bibliography.tex",
    "03_revision/contents/latex_styles/columns.tex",
    "03_revision/contents/latex_styles/formatting.tex",
    "03_revision/contents/latex_styles/linker.tex",
    "03_revision/contents/latex_styles/packages.tex",
)
REVIEWED_FORCE_INCLUDE = {
    "scripts": "scitex_writer/scripts",
    **{name: "scitex_writer/" + name for name in ENGINE_FILES},
    **{name: TEMPLATE_PREFIX + name for name in TEMPLATE_PATHS},
}


def in_template(path):
    return path.split("/", 1)[0] in TEMPLATE_PATHS


def sdist_identity(raw, version):
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        entries = archive.getmembers()
        names = [item.name for item in entries]
        if len(names) != len(set(names)) or len(names) > 20000:
            raise ValueError("duplicate or excessive sdist members")
        for item in entries:
            safe_member(item.name)
            if not (item.isfile() or item.isdir()) or item.size > 67108864:
                raise ValueError("unsupported sdist member")
        if sum(item.size for item in entries) > 1073741824:
            raise ValueError("sdist expanded size exceeded")
        roots = {PurePosixPath(name).parts[0] for name in names}
        if len(roots) != 1:
            raise ValueError("sdist has multiple roots")
        root = next(iter(roots))
        required = {
            root + "/src/scitex_writer/_dataclasses/config/__init__.py",
            root + "/scripts/shell/modules/check_dependancy_commands.sh",
            *(root + "/" + name for name in ENGINE_FILES),
            root + "/01_manuscript/base.tex",
            root + "/PKG-INFO",
            root + "/pyproject.toml",
        }
        if not required.issubset(names) or any(
            not archive.getmember(name).isfile() for name in required
        ):
            raise ValueError("sdist lost required public payload")
        metadata_identity(archive.extractfile(root + "/PKG-INFO").read(), version)
        project = tomllib.loads(
            archive.extractfile(root + "/pyproject.toml").read().decode()
        )["project"]
        if (
            project["version"] != version
            or project["name"].replace("_", "-").lower() != "scitex-writer"
        ):
            raise ValueError("sdist project identity differs")
        return {"members": len(entries)}


def git_read(argv, source_root, stdin=None):
    process = subprocess.Popen(
        ["git", "-C", str(source_root), *argv],
        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, _ = process.communicate(stdin, timeout=15)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.communicate()
        raise ValueError("public source read timed out") from None
    if process.returncode:
        raise ValueError("public source Git read failed")
    return stdout


def is_frontend_source_map(path):
    asset = PurePosixPath(path)
    return asset.parent == FRONTEND_ASSETS and asset.name.endswith(".js.map")


def declared_public_omissions(project):
    """Allow only three explicitly declared generated logs outside public payload."""
    build = project["tool"]["hatch"]["build"]
    config = build["targets"]["sdist"]
    generated_logs = (
        "/scripts/shell/.compile_manuscript.sh.log",
        "/scripts/shell/.compile_revision.sh.log",
        "/scripts/shell/.compile_supplementary.sh.log",
    )
    if (
        config.get("include")
        != [
            "src/scitex_writer",
            "/scripts",
            "/compile.sh",
            "/config/load_config.sh",
            "/config",
            "/00_shared",
            "/01_manuscript",
            "/02_supplementary",
            "/03_revision",
            "README.md",
            "CHANGELOG.md",
            "LICENSE",
            "pyproject.toml",
        ]
        or config.get("exclude")
        != [
            "/src/scitex_writer/_django/frontend/node_modules",
            FRONTEND_SOURCE_MAPS,
            *("/" + name for name in TEMPLATE_LINKS),
            "/.scitex",
            *generated_logs,
        ]
        or config.get("artifacts")
        != [
            "/01_manuscript/contents/figures/compiled/FINAL.tex",
            "/01_manuscript/contents/tables/compiled/FINAL.tex",
        ]
        or build.get("ignore-vcs", False)
        or config.get("ignore-vcs", False)
    ):
        raise ValueError("reviewed Writer sdist selection changed")
    return {
        name.removeprefix("/") for name in config["exclude"] if name in generated_logs
    }


def source_payload_identity(wheel_raw, sdist_raw, commit, source_root=Path(".")):
    """Compare public payload membership and bytes with this exact Git commit."""
    if not SHA.fullmatch(commit):
        raise ValueError("public source commit is malformed")
    rows = git_read(["ls-tree", "-r", "-z", "--full-tree", commit], source_root).split(
        b"\0"
    )
    entries = {}
    for row in filter(None, rows):
        metadata, path_raw = row.split(b"\t", 1)
        mode, kind, oid = metadata.decode().split()
        path = path_raw.decode()
        safe_member(path)
        if path in entries or kind != "blob" or not SHA.fullmatch(oid):
            raise ValueError("public source tree is ambiguous")
        entries[path] = (mode, oid)
    if len(entries) > 20000:
        raise ValueError("public source tree exceeds bounds")
    ids = sorted({oid for _, oid in entries.values()})
    frames = (
        git_read(
            ["cat-file", "--batch-check"], source_root, ("\n".join(ids) + "\n").encode()
        )
        .decode()
        .splitlines()
    )
    if len(frames) != len(ids):
        raise ValueError("public source size inventory differs")
    sizes = []
    for oid, frame in zip(ids, frames, strict=True):
        values = frame.split()
        if (
            len(values) != 3
            or values[:2] != [oid, "blob"]
            or not values[2].isdigit()
            or int(values[2]) > 67108864
        ):
            raise ValueError("public source object size differs")
        sizes.append(int(values[2]))
    if sum(sizes) > 268435456:
        raise ValueError("public source byte inventory exceeds bounds")
    stream = io.BytesIO(
        git_read(["cat-file", "--batch"], source_root, ("\n".join(ids) + "\n").encode())
    )
    bodies = {}
    for expected in ids:
        header = stream.readline().decode().strip().split()
        if (
            len(header) != 3
            or header[:2] != [expected, "blob"]
            or not header[2].isdigit()
            or int(header[2]) > 67108864
        ):
            raise ValueError("public source object frame differs")
        body = stream.read(int(header[2]))
        if (
            stream.read(1) != b"\n"
            or hashlib.sha1(b"blob " + header[2].encode() + b"\0" + body).hexdigest()
            != expected
        ):
            raise ValueError("public source object bytes differ")
        bodies[expected] = body
    if stream.read(1):
        raise ValueError("public source object stream has extra data")
    if entries.get("pyproject.toml", ("", ""))[0] not in {"100644", "100755"}:
        raise ValueError("public source metadata is missing")
    project = tomllib.loads(bodies[entries["pyproject.toml"][1]].decode())
    omitted_paths = declared_public_omissions(project)
    config = project["tool"]["hatch"]["build"]["targets"]["wheel"]
    if (
        config.get("packages") != ["src/scitex_writer"]
        or config.get("force-include") != REVIEWED_FORCE_INCLUDE
        or config.get("exclude")
        != ["/src/scitex_writer/_django/frontend/node_modules", FRONTEND_SOURCE_MAPS]
    ):
        raise ValueError("reviewed Writer package mapping changed")
    expected = {}
    source_paths = set()
    for path, (mode, oid) in entries.items():
        if path in omitted_paths or is_frontend_source_map(path):
            continue
        if path.startswith("src/scitex_writer/_django/frontend/node_modules/"):
            continue
        if path in TEMPLATE_LINKS and mode == "120000":
            continue
        destinations = []
        if path.startswith("src/scitex_writer/"):
            destinations.append(path.removeprefix("src/"))
        if path.startswith("scripts/") or path in ENGINE_FILES:
            destinations.append("scitex_writer/" + path)
        if in_template(path):
            destinations.append(TEMPLATE_PREFIX + path)
        for destination in destinations:
            if mode not in {"100644", "100755"} or destination in expected:
                raise ValueError("unsupported or colliding public package member")
            expected[destination] = bodies[oid]
            source_paths.add(path)
    if not expected:
        raise ValueError("public source package membership is empty")
    with zipfile.ZipFile(io.BytesIO(wheel_raw)) as wheel:
        actual = {
            name
            for name in wheel.namelist()
            if name.startswith("scitex_writer/") and not name.endswith("/")
        }
        if actual != set(expected):
            raise ValueError("whole wheel public source membership differs")
        for name, body in expected.items():
            if wheel.read(name) != body:
                raise ValueError("wheel public source bytes differ")
        owners = {
            name.split("/", 1)[0] for name in wheel.namelist() if ".dist-info/" in name
        }
        if len(owners) != 1 or any(
            not name.startswith("scitex_writer/")
            and name.split("/", 1)[0] not in owners
            for name in wheel.namelist()
        ):
            raise ValueError("wheel contains undeclared payload")
        owner = "scitex_writer-" + project["project"]["version"] + ".dist-info"
        if owners != {owner}:
            raise ValueError("wheel generated metadata owner differs")
        allowed = {
            owner + "/" + name
            for name in (
                "METADATA",
                "WHEEL",
                "RECORD",
                "entry_points.txt",
                "licenses/LICENSE",
            )
        }
        if any(
            name.startswith(owner + "/") and name not in allowed
            for name in wheel.namelist()
        ):
            raise ValueError("wheel contains unqualified generated metadata")
        wheel_metadata = wheel.read(owner + "/METADATA")
        wheel_headers = BytesParser().parsebytes(wheel.read(owner + "/WHEEL"))
        if (
            wheel_headers.get_all("Wheel-Version") != ["1.0"]
            or wheel_headers.get_all("Root-Is-Purelib") != ["true"]
            or wheel_headers.get_all("Tag") != ["py3-none-any"]
        ):
            raise ValueError("wheel format differs from reviewed pure package")
        wheel_entry_points = (
            wheel.read(owner + "/entry_points.txt")
            if owner + "/entry_points.txt" in wheel.namelist()
            else None
        )
        license_headers = (
            BytesParser().parsebytes(wheel_metadata).get_all("License-File", [])
        )
        if (
            license_headers != ["LICENSE"]
            or owner + "/licenses/LICENSE" not in wheel.namelist()
        ):
            raise ValueError("source license payload differs")
        if wheel.read(owner + "/licenses/LICENSE") != bodies[entries["LICENSE"][1]]:
            raise ValueError("wheel license source bytes differ")
    with tarfile.open(fileobj=io.BytesIO(sdist_raw), mode="r:gz") as sdist:
        members = sdist.getmembers()
        root = PurePosixPath(members[0].name).parts[0]
        actual = set()
        sdist_metadata = sdist.extractfile(root + "/PKG-INFO").read()
        generated_metadata_identity = metadata_source_identity(
            wheel_metadata, sdist_metadata, wheel_entry_points, project["project"]
        )
        for item in members:
            if item.isdir():
                continue
            relative = item.name.removeprefix(root + "/")
            if relative == "PKG-INFO":
                continue
            if relative in omitted_paths:
                raise ValueError("sdist contains declared excluded generated log")
            if is_frontend_source_map(relative):
                raise ValueError("sdist contains excluded frontend source map")
            if (
                relative not in entries
                or entries[relative][0] not in {"100644", "100755"}
                or not item.isfile()
            ):
                raise ValueError("sdist contains undeclared public payload")
            if sdist.extractfile(item).read() != bodies[entries[relative][1]]:
                raise ValueError("sdist public source bytes differ")
            actual.add(relative)
        if not (
            source_paths | {"README.md", "CHANGELOG.md", "LICENSE", "pyproject.toml"}
        ).issubset(actual):
            raise ValueError("sdist public source membership is incomplete")
    manifest = [
        {"path": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        for name, body in sorted(expected.items())
    ]
    return {
        "git_commit": commit,
        "generated_metadata": generated_metadata_identity,
        "wheel_public_members": len(manifest),
        "source_membership_sha256": hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest(),
        "sdist_public_members": len(actual),
    }

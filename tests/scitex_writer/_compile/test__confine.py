#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__confine.py

r"""A compile reads its own project and nothing else.

``_confine`` is the one statement of how TeX is run here: paranoid file access,
no shell escape, no rc file, an allow-listed environment, and a refusal of
sources that name or link to a path outside the project. These tests use real
directories, real links and (where TeX is installed) a real latexmk: a marker
file is placed OUTSIDE the project and each way of naming it is tried.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._compile import _confine
from scitex_writer._compile._confine import (
    LATEXMK_CONFINED_FLAGS,
    TEX_CONFINEMENT,
    InputPathRefused,
    allowed_roots,
    confinement_root,
    engine_base_env,
    escaping_paths,
    links_refused,
    outside_target,
    refuse_escaping_paths,
    tex_env,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
MARKER = "OUTSIDEMARKER7f3a"

needs_tex = pytest.mark.skipif(
    shutil.which("latexmk") is None or shutil.which("pdftotext") is None,
    reason="latexmk / pdftotext not available",
)


@pytest.fixture
def layout(tmp_path):
    """``project/`` (with a workspace) beside ``outside/secret.tex``."""
    # Arrange
    project = tmp_path / "project"
    workspace = project / ".scitex" / "writer"
    (workspace / "01_manuscript" / "contents").mkdir(parents=True)
    (project / "figures").mkdir()
    (project / "figures" / "fig.txt").write_text("inside")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.tex").write_text(MARKER + "\n")
    # Act
    # Assert
    return {"project": project, "workspace": workspace, "outside": outside}


def _write(workspace: Path, body: str) -> Path:
    path = workspace / "01_manuscript" / "contents" / "intro.tex"
    path.write_text(body, encoding="utf-8")
    return path


# --------------------------------------------------------------- environment


class TestTexEnv:
    def test_carries_every_confinement_setting(self, tmp_path):
        # Arrange
        expected = dict(TEX_CONFINEMENT)
        # Act
        env = tex_env(tmp_path)
        # Assert
        assert {k: env[k] for k in expected} == expected

    def test_settings_are_paranoid_and_shell_escape_is_off(self):
        # Arrange
        expected = {"openin_any": "p", "openout_any": "p", "shell_escape": "f"}
        # Act
        actual = dict(TEX_CONFINEMENT)
        # Assert
        assert actual == expected

    def test_inherits_nothing_but_path(self, tmp_path):
        # Arrange
        caller = {"PATH": "/usr/bin", "DATABASE_PASSWORD": "x", "SECRET_KEY": "y"}
        # Act
        env = tex_env(tmp_path, base=caller)
        # Assert
        assert "DATABASE_PASSWORD" not in env and "SECRET_KEY" not in env

    def test_private_directories_point_into_the_build_dir(self, tmp_path):
        # Arrange
        build = tmp_path / "build"
        # Act
        env = tex_env(build)
        # Assert
        assert (env["HOME"], env["TEXMFOUTPUT"], env["TMPDIR"]) == (str(build),) * 3


class TestEngineBaseEnv:
    CALLER = {
        "PATH": "/usr/bin",
        "HOME": "/home/u",
        "SCITEX_WRITER_ENGINE": "latexmk",
        "SCITEX_STORE_DSN": "dsn",
        "DATABASE_PASSWORD": "x",
        "SCITEX_HUB_DJANGO_SECRET_KEY": "y",
        "AWS_SECRET_ACCESS_KEY": "z",
        "SITE_PROXY": "p",
    }

    def test_unlisted_variables_are_dropped(self):
        # Arrange
        dropped = {
            "DATABASE_PASSWORD",
            "SCITEX_HUB_DJANGO_SECRET_KEY",
            "AWS_SECRET_ACCESS_KEY",
            "SITE_PROXY",
        }
        # Act
        env = engine_base_env(self.CALLER)
        # Assert
        assert dropped.isdisjoint(env)

    def test_engine_variables_are_kept(self):
        # Arrange
        kept = {"PATH", "HOME", "SCITEX_WRITER_ENGINE", "SCITEX_STORE_DSN"}
        # Act
        env = engine_base_env(self.CALLER)
        # Assert
        assert kept <= set(env)

    def test_confinement_settings_are_added(self):
        # Arrange
        expected = dict(TEX_CONFINEMENT)
        # Act
        env = engine_base_env(self.CALLER)
        # Assert
        assert {k: env[k] for k in expected} == expected

    def test_a_named_passthrough_variable_is_kept(self):
        # Arrange
        caller = {
            **self.CALLER,
            "SCITEX_WRITER_ENGINE_ENV_PASSTHROUGH": "SITE_PROXY, OTHER",
        }
        # Act
        env = engine_base_env(caller)
        # Assert
        assert env.get("SITE_PROXY") == "p"

    def test_engine_env_is_built_from_the_allow_list(self, layout):
        # Arrange
        from scitex_writer.workspace_layout import engine_env

        # Act
        env = engine_env(layout["workspace"], base=self.CALLER)
        # Assert
        assert "DATABASE_PASSWORD" not in env and env["openin_any"] == "p"


class TestShellEngineAgreesWithTheModule:
    """The engine scripts state the same settings; nothing re-enables escape."""

    def test_confine_src_exports_the_module_settings(self):
        # Arrange
        script = _REPO_ROOT / "scripts/shell/modules/confine.src"
        names = " ".join(f"${name}" for name in TEX_CONFINEMENT)
        # Act
        out = subprocess.run(
            ["bash", "-c", f'source "{script}" && echo {names}'],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"]},
            check=True,
        ).stdout.split()
        # Assert
        assert out == list(TEX_CONFINEMENT.values())

    def test_confine_src_flags_equal_the_module_flags(self):
        # Arrange
        script = _REPO_ROOT / "scripts/shell/modules/confine.src"
        # Act
        out = subprocess.run(
            ["bash", "-c", f'source "{script}" && echo $STXW_LATEXMK_CONFINED'],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"]},
            check=True,
        ).stdout.split()
        # Assert
        assert out == list(LATEXMK_CONFINED_FLAGS)

    def test_no_engine_script_turns_shell_escape_on(self):
        # Arrange
        scripts = [
            *(_REPO_ROOT / "scripts/shell").rglob("*.sh"),
            *(_REPO_ROOT / "scripts/shell").rglob("*.src"),
            _REPO_ROOT / "src/scitex_writer/_utils/_latexmk.py",
            _REPO_ROOT / "src/scitex_writer/_rest/_pool.py",
        ]
        # Act
        offenders = [
            str(path.relative_to(_REPO_ROOT))
            for path in scripts
            if "-shell-escape"
            in path.read_text(errors="replace").replace("-no-shell-escape", "")
        ]
        # Assert
        assert offenders == []

    def test_config_loader_sources_the_settings(self):
        # Arrange
        loader = (_REPO_ROOT / "config/load_config.sh").read_text()
        # Act
        sourced = "modules/confine.src" in loader
        # Assert
        assert sourced


# ------------------------------------------------------------------- the root


class TestConfinementRoot:
    def test_workspace_layout_gives_the_project_root(self, layout):
        # Arrange
        workspace = layout["workspace"]
        # Act
        root = confinement_root(workspace, base={})
        # Assert
        assert root == layout["project"].resolve()

    def test_enclosing_repository_directory_widens_the_root(self, layout):
        # Arrange
        (layout["project"].parent / ".git").mkdir()
        # Act
        root = confinement_root(layout["workspace"], base={})
        # Assert
        assert root == layout["project"].parent.resolve()

    def test_a_serving_process_never_widens_to_an_enclosing_repository(
        self, layout
    ):
        """Its own checkout may enclose every project it serves."""
        # Arrange
        (layout["project"].parent / ".git").mkdir()
        serving = {"DJANGO_SETTINGS_MODULE": "config.settings"}
        # Act
        root = confinement_root(layout["workspace"], base=serving)
        # Assert
        assert root == layout["project"].resolve()

    def test_a_git_file_does_not_widen_the_root(self, layout):
        """Only a real ``.git`` directory counts; a pointer file is content."""
        # Arrange
        (layout["project"].parent / ".git").write_text("gitdir: /\n")
        # Act
        root = confinement_root(layout["workspace"], base={})
        # Assert
        assert root == layout["project"].resolve()

    def test_declared_root_wins(self, layout):
        # Arrange
        declared = {"SCITEX_WRITER_CONFINE_ROOT": str(layout["workspace"])}
        # Act
        root = confinement_root(layout["workspace"], base=declared)
        # Assert
        assert root == layout["workspace"].resolve()


# ------------------------------------------------------------ source refusal


class TestEscapingPaths:
    @pytest.mark.parametrize(
        "command",
        [
            r"\input{%s}",
            r"\include{%s}",
            r"\includegraphics[width=1cm]{%s}",
            r"\verbatiminput{%s}",
            r"\lstinputlisting[language=Python]{%s}",
            r"\bibliography{refs,%s}",
            r"\openin5=%s ",
            r"\input %s ",
        ],
    )
    def test_absolute_path_outside_is_refused(self, layout, command):
        # Arrange
        _write(layout["workspace"], command % (layout["outside"] / "secret.tex"))
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=False)
        # Assert
        assert len(refused) == 1 and "outside the project" in refused[0]

    def test_dot_dot_path_leaving_the_project_is_refused(self, layout):
        # Arrange: five levels up from 01_manuscript/contents/ is beside project/
        _write(layout["workspace"], r"\input{../../../../../outside/secret.tex}")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=False)
        # Assert
        assert len(refused) == 1 and "leads outside the project" in refused[0]

    def test_name_completed_with_tex_suffix_is_refused(self, layout):
        r"""``\input{name}`` opens ``name.tex``."""
        # Arrange
        _write(layout["workspace"], r"\input{%s}" % (layout["outside"] / "secret"))
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=False)
        # Assert
        assert len(refused) == 1

    def test_link_to_a_file_outside_is_refused(self, layout):
        # Arrange
        link = layout["workspace"] / "01_manuscript" / "contents" / "leak.tex"
        link.symlink_to(layout["outside"] / "secret.tex")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == [
            "01_manuscript/contents/leak.tex: link leads outside the project"
        ]

    def test_link_to_a_directory_outside_is_refused(self, layout):
        # Arrange
        (layout["workspace"] / "shared").symlink_to(layout["outside"])
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == ["shared: link leads outside the project"]

    def test_input_through_an_escaping_link_is_named(self, layout):
        # Arrange
        (layout["workspace"] / "shared").symlink_to(layout["outside"])
        _write(layout["workspace"], r"\input{shared/secret.tex}")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert any("'shared/secret.tex'" in item for item in refused)

    def test_refuse_raises_naming_the_path(self, layout):
        # Arrange
        _write(layout["workspace"], r"\input{%s}" % (layout["outside"] / "secret.tex"))
        # Act
        # Assert
        with pytest.raises(InputPathRefused, match="secret.tex"):
            refuse_escaping_paths(layout["workspace"], refuse_links=False)

    def test_text_not_on_disk_is_checked(self, layout):
        # Arrange
        texts = {"buffer": r"\input{/proc/self/environ}"}
        # Act
        refused = escaping_paths(layout["workspace"], texts=texts, scan_tree=False)
        # Assert
        assert len(refused) == 1 and refused[0].startswith("buffer:")


class TestLinkPolicy:
    def test_explicit_refuse_setting_refuses_links(self):
        # Arrange
        env = {"SCITEX_WRITER_CONFINE_LINKS": "refuse"}
        # Act
        decided = links_refused(env)
        # Assert
        assert decided is True

    def test_explicit_allow_wins_over_a_serving_process(self):
        # Arrange
        env = {"SCITEX_WRITER_CONFINE_LINKS": "allow", "DJANGO_SETTINGS_MODULE": "x"}
        # Act
        decided = links_refused(env)
        # Assert
        assert decided is False

    def test_a_serving_process_refuses_by_default(self):
        # Arrange
        env = {"DJANGO_SETTINGS_MODULE": "config.settings"}
        # Act
        decided = links_refused(env)
        # Assert
        assert decided is True

    def test_a_personal_shell_allows_by_default(self):
        # Arrange
        env = {"PATH": "/usr/bin"}
        # Act
        decided = links_refused(env)
        # Assert
        assert decided is False

    def test_the_decision_is_handed_to_the_engine(self):
        # Arrange
        caller = {"PATH": "/usr/bin", "DJANGO_SETTINGS_MODULE": "config.settings"}
        # Act
        env = engine_base_env(caller)
        # Assert
        assert env["SCITEX_WRITER_CONFINE_LINKS"] == "refuse"

    def test_an_allowed_link_is_not_reported(self, layout):
        # Arrange
        (layout["workspace"] / "library").symlink_to(layout["outside"])
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=False)
        # Assert
        assert refused == []

    def test_a_dangling_link_is_not_reported(self, layout):
        # Arrange
        (layout["workspace"] / "library").symlink_to(layout["outside"] / "absent")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []


class TestServingProcessBesideOtherProjects:
    """A server whose own checkout encloses every project it serves."""

    @pytest.fixture
    def serving(self, layout):
        # Arrange: one repository above both the project and its neighbour
        (layout["project"].parent / ".git").mkdir()
        before = os.environ.get("DJANGO_SETTINGS_MODULE")
        os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
        # Act
        yield layout
        # Assert
        if before is None:
            os.environ.pop("DJANGO_SETTINGS_MODULE", None)
        else:
            os.environ["DJANGO_SETTINGS_MODULE"] = before

    def test_absolute_path_to_a_neighbour_is_refused(self, serving):
        # Arrange
        _write(serving["workspace"], r"\input{%s}" % (serving["outside"] / "secret.tex"))
        # Act
        refused = escaping_paths(serving["workspace"])
        # Assert
        assert len(refused) == 1

    def test_dot_dot_path_to_a_neighbour_is_refused(self, serving):
        # Arrange
        _write(serving["workspace"], r"\input{../../../../../outside/secret.tex}")
        # Act
        refused = escaping_paths(serving["workspace"])
        # Assert
        assert len(refused) == 1

    def test_link_to_a_neighbour_is_refused(self, serving):
        # Arrange
        (serving["workspace"] / "linked").symlink_to(serving["outside"])
        # Act
        refused = escaping_paths(serving["workspace"])
        # Assert
        assert refused == ["linked: link leads outside the project"]

    def test_flattener_does_not_inline_a_neighbours_file(self, serving):
        # Arrange
        import sys

        scripts = str(_REPO_ROOT / "scripts" / "python")
        sys.path.insert(0, scripts)
        from _expand_inputs import expand_inputs

        base = serving["workspace"] / "01_manuscript" / "base.tex"
        base.write_text("\\input{%s}\n" % (serving["outside"] / "secret.tex"))
        # Act
        flat = expand_inputs(base, errors=[])
        sys.path.remove(scripts)
        # Assert
        assert MARKER not in flat


_STANDALONE = """
import json, os, sys
from django.conf import settings
settings.configure(SCITEX_APP_MODE={mode!r}) if {mode!r} else settings.configure()
from scitex_writer._compile._confine import engine_base_env, escaping_paths
print(json.dumps({{"here": escaping_paths(sys.argv[1]), "engine": engine_base_env().get("SCITEX_WRITER_LIBRARY_LINK")}}))
"""


class TestTheLibraryLinkOfTheStandaloneEditor:
    """The editor makes ``00_shared/scholar/library``, a link to the user's own library."""

    @pytest.fixture
    def opened(self, layout):
        # Arrange: a fresh project, opened once by the editor of the user at `home`
        home = layout["project"].parent / "home"
        library = home / ".scitex" / "scholar" / "library"
        library.mkdir(parents=True)
        link = layout["workspace"] / "00_shared" / "scholar" / "library"
        link.parent.mkdir(parents=True)
        link.symlink_to(library)
        return {**layout, "home": home, "library": library, "link": link}

    def _seen(self, opened, mode="standalone", **extra):
        """What a process serving the editor in ``mode`` says, and what it tells the engine."""
        env = {
            **{name: os.environ[name] for name in ("PATH", "PYTHONPATH") if name in os.environ},
            "HOME": str(opened["home"]),
            "DJANGO_SETTINGS_MODULE": "config.settings",
            **extra,
        }
        done = subprocess.run(
            [sys.executable, "-c", _STANDALONE.format(mode=mode), str(opened["workspace"])],
            env=env, capture_output=True, text=True, timeout=60, check=True,
        )
        return json.loads(done.stdout.splitlines()[-1])

    def _engine(self, opened, told):
        """The exit code of the engine's own check, in the environment it is started with."""
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(opened["home"]),
            "SCITEX_WRITER_CONFINE_LINKS": "refuse",
            "SCITEX_WRITER_LIBRARY_LINK": told,
        }
        rule = _REPO_ROOT / "scripts" / "python" / "_confine_rule.py"
        return subprocess.run(
            [sys.executable, str(rule), str(opened["workspace"])], env=env, capture_output=True, timeout=60
        ).returncode

    def test_the_editor_accepts_the_link_it_made(self, opened):
        # Arrange
        mode = "standalone"
        # Act
        seen = self._seen(opened, mode)
        # Assert
        assert seen == {"here": [], "engine": "own"}

    def test_the_engine_accepts_the_link_the_editor_made(self, opened):
        # Arrange
        told = "own"
        # Act
        code = self._engine(opened, told)
        # Assert
        assert code == 0

    @pytest.mark.parametrize("mode", ["hub", ""])
    def test_a_host_refuses_it_as_before(self, opened, mode):
        # Arrange: a deployment cannot switch it on by a variable either
        told = {"SCITEX_WRITER_LIBRARY_LINK": "own"}
        # Act
        seen = self._seen(opened, mode, **told)
        # Assert
        assert seen == {
            "here": ["00_shared/scholar/library: link leads outside the project"],
            "engine": "refuse",
        }

    def test_the_engine_of_a_host_refuses_it(self, opened):
        # Arrange
        told = "refuse"
        # Act
        code = self._engine(opened, told)
        # Assert
        assert code == 77

    def test_a_declared_refusal_holds_in_the_editor_too(self, opened):
        # Arrange
        declared = {"SCITEX_WRITER_CONFINE_LINKS": "refuse"}
        # Act
        seen = self._seen(opened, **declared)
        # Assert
        assert seen["engine"] == "refuse"

    def test_a_changed_target_is_refused(self, opened):
        # Arrange
        opened["link"].unlink()
        opened["link"].symlink_to(opened["outside"])
        # Act
        codes = len(self._seen(opened)["here"]), self._engine(opened, "own")
        # Assert
        assert codes == (1, 77)

    def test_a_folder_below_the_library_is_refused(self, opened):
        # Arrange
        below = opened["library"] / "MASTER"
        below.mkdir()
        opened["link"].unlink()
        opened["link"].symlink_to(below)
        # Act
        codes = len(self._seen(opened)["here"]), self._engine(opened, "own")
        # Assert
        assert codes == (1, 77)

    def test_the_library_of_another_user_is_refused(self, opened):
        # Arrange
        other = opened["home"].parent / "other" / ".scitex" / "scholar" / "library"
        other.mkdir(parents=True)
        opened["link"].unlink()
        opened["link"].symlink_to(other)
        # Act
        codes = len(self._seen(opened)["here"]), self._engine(opened, "own")
        # Assert
        assert codes == (1, 77)

    @pytest.mark.parametrize("place", ["library", "00_shared/library", "01_manuscript/00_shared/scholar/library"])
    def test_the_same_target_at_another_place_is_refused(self, opened, place):
        # Arrange
        link = opened["workspace"] / place
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(opened["library"])
        # Act
        codes = len(self._seen(opened)["here"]), self._engine(opened, "own")
        # Assert
        assert codes == (1, 77)

    def test_another_link_beside_it_is_refused(self, opened):
        # Arrange
        (opened["workspace"] / "linked").symlink_to(opened["outside"])
        # Act
        codes = self._seen(opened)["here"], self._engine(opened, "own")
        # Assert
        assert codes == (["linked: link leads outside the project"], 77)

    def test_a_source_that_names_a_file_through_the_link_is_refused(self, opened):
        # Arrange
        (opened["library"] / "notes.tex").write_text(MARKER)
        _write(opened["workspace"], r"\input{00_shared/scholar/library/notes.tex}")
        # Act
        codes = len(self._seen(opened)["here"]), self._engine(opened, "own")
        # Assert
        assert codes == (1, 77)


class TestOrdinaryProjectsAreNotRefused:
    def test_relative_inputs_inside_the_project(self, layout):
        # Arrange
        _write(
            layout["workspace"],
            "\\input{01_manuscript/contents/methods}\n"
            "\\includegraphics{figures/a.png}\n"
            "\\bibliography{bib/refs}\n"
            "\\usepackage{amsmath,graphicx}\n",
        )
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_dot_dot_that_stays_inside_the_project(self, layout):
        """A workspace may reach project-level figures above it."""
        # Arrange
        _write(layout["workspace"], r"\includegraphics{../../../../figures/fig.txt}")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_dot_dot_that_finds_nothing_outside(self, layout):
        """Nothing exists there, so nothing would be read."""
        # Arrange
        _write(layout["workspace"], r"\input{../../../../../outside/absent.tex}")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_link_into_the_same_project(self, layout):
        # Arrange
        (layout["workspace"] / "figs").symlink_to(layout["project"] / "figures")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_commented_out_input_is_ignored(self, layout):
        # Arrange
        _write(layout["workspace"], "% \\input{/etc/hostname}\ntext\n")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_macro_built_name_is_left_to_tex(self, layout):
        """Unresolvable here; the TeX settings refuse it at run time."""
        # Arrange
        _write(layout["workspace"], r"\input{\somewhere/secret}")
        # Act
        refused = escaping_paths(layout["workspace"], refuse_links=True)
        # Assert
        assert refused == []

    def test_this_repository_template_passes(self):
        # Arrange
        workspace = _REPO_ROOT
        # Act
        refused = escaping_paths(workspace, root=workspace, refuse_links=False)
        # Assert
        assert refused == []


class TestFlattenerReadsOnlyTheProject:
    """The flattener inlines ``\\input`` files itself, so it applies the rule."""

    @pytest.fixture
    def expand(self):
        # Arrange
        import sys

        scripts = str(_REPO_ROOT / "scripts" / "python")
        sys.path.insert(0, scripts)
        from _expand_inputs import expand_inputs

        # Act
        yield expand_inputs
        # Assert
        sys.path.remove(scripts)

    def _base(self, layout, body):
        base = layout["workspace"] / "01_manuscript" / "base.tex"
        base.write_text(body, encoding="utf-8")
        return base

    def test_control_an_input_inside_is_inlined(self, layout, expand):
        # Arrange
        (layout["workspace"] / "01_manuscript" / "contents" / "ok.tex").write_text(
            "INLINEDOK\n"
        )
        base = self._base(layout, "\\input{contents/ok}\n")
        # Act
        flat = expand(base, errors=[])
        # Assert
        assert "INLINEDOK" in flat

    def test_absolute_input_outside_is_not_inlined(self, layout, expand):
        # Arrange
        base = self._base(layout, "\\input{%s}\n" % (layout["outside"] / "secret.tex"))
        # Act
        flat = expand(base, errors=[])
        # Assert
        assert MARKER not in flat

    def test_dot_dot_input_outside_is_not_inlined(self, layout, expand):
        # Arrange: four levels up from 01_manuscript/ is beside project/
        base = self._base(layout, "\\input{../../../../outside/secret.tex}\n")
        # Act
        flat = expand(base, errors=[])
        # Assert
        assert MARKER not in flat

    def test_refused_input_is_reported_as_an_error(self, layout, expand):
        # Arrange
        base = self._base(layout, "\\input{%s}\n" % (layout["outside"] / "secret.tex"))
        errors = []
        # Act
        expand(base, errors=errors)
        # Assert
        assert len(errors) == 1 and "outside the project" in errors[0]


class TestAllowedRoots:
    """What a compile may read besides the project: the package and TeX."""

    def test_relative_path_inside_the_project_is_not_outside(self, layout):
        """The engine names its files relative to its working directory."""
        # Arrange
        (layout["workspace"] / "01_manuscript" / "base.tex").write_text("x\n")
        before = Path.cwd()
        os.chdir(layout["workspace"])
        # Act
        found = outside_target(
            "01_manuscript/base.tex", layout["project"], follow=False
        )
        os.chdir(before)
        # Assert
        assert found is None

    def test_dot_relative_path_inside_the_project_is_not_outside(self, layout):
        # Arrange
        (layout["workspace"] / "01_manuscript" / "base.tex").write_text("x\n")
        before = Path.cwd()
        os.chdir(layout["workspace"])
        # Act
        found = outside_target(
            "./01_manuscript/base.tex", layout["project"], follow=True
        )
        os.chdir(before)
        # Assert
        assert found is None

    def test_project_reached_through_a_link_is_its_own_root(self, layout, tmp_path):
        # Arrange
        alias = tmp_path / "alias"
        alias.symlink_to(layout["project"])
        target = alias / ".scitex" / "writer" / "01_manuscript" / "base.tex"
        target.write_text("x\n")
        # Act
        found = outside_target(target, layout["project"], follow=False)
        # Assert
        assert found is None

    def test_installed_package_is_readable(self, layout):
        # Arrange
        package_file = Path(_confine.__file__)
        # Act
        found = outside_target(package_file, layout["project"])
        # Assert
        assert found is None

    def test_named_engine_root_is_readable(self, layout):
        # Arrange
        engine_file = _REPO_ROOT / "scripts" / "python" / "_expand_inputs.py"
        env = {"SCITEX_WRITER_ENGINE_ROOT": str(_REPO_ROOT)}
        # Act
        roots = allowed_roots(layout["project"], base=env)
        # Assert
        assert any(engine_file.is_relative_to(root) for root in roots)

    def test_tex_distribution_tree_is_readable(self, layout):
        # Arrange
        tree = "/usr/share/texlive"
        # Act
        roots = allowed_roots(layout["project"], base={})
        # Assert
        assert Path(tree) in roots

    def test_neighbour_is_still_outside_by_relative_path(self, layout):
        # Arrange
        before = Path.cwd()
        os.chdir(layout["project"])
        # Act
        found = outside_target("../outside/secret.tex", layout["project"], follow=False)
        os.chdir(before)
        # Assert
        assert found is not None

    def test_flattener_accepts_a_base_file_named_relatively(self, layout):
        """A fresh project: the engine passes ``./01_manuscript/base.tex``."""
        # Arrange
        import sys

        scripts = str(_REPO_ROOT / "scripts" / "python")
        sys.path.insert(0, scripts)
        from _expand_inputs import expand_inputs

        (layout["workspace"] / "01_manuscript" / "base.tex").write_text("BASEOK\n")
        before = Path.cwd()
        os.chdir(layout["workspace"])
        errors = []
        # Act
        flat = expand_inputs(Path("./01_manuscript/base.tex"), errors=errors)
        os.chdir(before)
        sys.path.remove(scripts)
        # Assert
        assert "BASEOK" in flat and errors == []


@needs_tex
class TestFreshTemplateProjectCompiles:
    """A brand-new project from the template compiles end to end.

    The template's sample claims are removed so the compile needs no claim
    store; everything else is the project exactly as it is created.
    """

    @pytest.fixture
    def compiled(self, tmp_path):
        # Arrange
        import scitex_writer
        from scitex_writer import compile as sw_compile

        project = tmp_path / "fresh-project"
        project.mkdir()
        workspace = Path(scitex_writer.ensure_workspace(project))
        for generated in ("claims.json", "claims_rendered.tex"):
            (workspace / "00_shared" / generated).unlink(missing_ok=True)
        before = os.environ.pop("DJANGO_SETTINGS_MODULE", None)
        # Act
        result = sw_compile.manuscript(str(workspace), timeout=600)
        yield workspace, result
        # Assert
        if before is not None:
            os.environ["DJANGO_SETTINGS_MODULE"] = before

    def test_fresh_project_compile_succeeds(self, compiled):
        # Arrange
        _, result = compiled
        # Act
        ok = result.get("success") if isinstance(result, dict) else result.success
        # Assert
        assert ok, result

    def test_fresh_project_produces_a_pdf(self, compiled):
        # Arrange
        workspace, _ = compiled
        # Act
        pdf = workspace / "01_manuscript" / "manuscript.pdf"
        # Assert
        assert pdf.is_file()

    def test_nothing_is_reported_as_outside_the_project(self, compiled):
        # Arrange
        workspace, _ = compiled
        # Act
        flat = (workspace / "01_manuscript" / "manuscript.tex").read_text(
            errors="replace"
        )
        # Assert
        assert "outside the project" not in flat


class TestPreflightCommand:
    """The engine runs the rule from its file, with a bare interpreter."""

    def _run(self, workspace):
        return subprocess.run(
            [
                shutil.which("python3") or "python3",
                "-I",
                str(_REPO_ROOT / "scripts" / "python" / "_confine_rule.py"),
                str(workspace),
            ],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"]},
        )

    def test_exits_77_and_names_the_path(self, layout):
        # Arrange
        _write(
            layout["workspace"], r"\input{%s}" % (layout["outside"] / "secret.tex")
        )
        # Act
        proc = self._run(layout["workspace"])
        # Assert
        assert proc.returncode == 77 and "secret.tex" in proc.stderr

    def test_exits_0_for_a_clean_project(self, layout):
        # Arrange
        _write(layout["workspace"], "plain text\n")
        # Act
        proc = self._run(layout["workspace"])
        # Assert
        assert proc.returncode == 0

    def test_shell_engine_refuses_through_the_same_rule(self, layout):
        # Arrange
        _write(
            layout["workspace"], r"\input{%s}" % (layout["outside"] / "secret.tex")
        )
        script = _REPO_ROOT / "scripts/shell/modules/confine.src"
        command = f'source "{script}" && stxw_confine_preflight "{layout["workspace"]}"'
        # Act
        proc = subprocess.run(
            ["bash", "-c", command],
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"]},
        )
        # Assert
        assert proc.returncode == 77


# ------------------------------------------------------------------ real TeX


def _pdf_text(pdf: Path) -> str:
    return subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, text=True
    ).stdout


def _document(body: str) -> str:
    return (
        "\\documentclass{article}\n\\begin{document}\nSTART "
        + body
        + " END\n\\end{document}\n"
    )


def _confined_latexmk(project: Path, main: str = "main.tex"):
    """latexmk run exactly as the package runs it: shared env, shared flags."""
    out = project / "out"
    out.mkdir(exist_ok=True)
    proc = subprocess.run(
        [
            "latexmk",
            *LATEXMK_CONFINED_FLAGS,
            "-pdf",
            "-interaction=nonstopmode",
            "-halt-on-error",
            f"-output-directory={out}",
            main,
        ],
        cwd=project,
        env=tex_env(out),
        capture_output=True,
        text=True,
        timeout=180,
    )
    pdf = out / (Path(main).stem + ".pdf")
    log = out / (Path(main).stem + ".log")
    text = _pdf_text(pdf) if pdf.is_file() else ""
    return proc, text, (log.read_text(errors="replace") if log.is_file() else "")


@needs_tex
class TestRealTexCannotReadOutside:
    @pytest.fixture
    def project(self, tmp_path):
        # Arrange
        project = tmp_path / "area" / "project"
        project.mkdir(parents=True)
        outside = tmp_path / "area" / "outside"
        outside.mkdir()
        (outside / "secret.tex").write_text(MARKER + "\n")
        (project / "inside.tex").write_text("INSIDEOK\n")
        # Act
        # Assert
        return project

    def _compile(self, project, body):
        (project / "main.tex").write_text(_document(body))
        return _confined_latexmk(project)

    def test_control_a_file_inside_the_project_is_read(self, project):
        # Arrange
        body = r"\input{inside.tex}"
        # Act
        proc, text, _ = self._compile(project, body)
        # Assert
        assert proc.returncode == 0 and "INSIDEOK" in text

    def test_absolute_path_built_by_a_macro(self, project):
        # Arrange
        secret = project.parent / "outside" / "secret.tex"
        body = r"\def\p{%s}\input{\p}" % secret
        # Act
        _, text, log = self._compile(project, body)
        # Assert
        assert MARKER not in text and MARKER not in log

    def test_dot_dot_path_built_by_a_macro(self, project):
        # Arrange
        body = r"\def\p{../outside/secret.tex}\input{\p}"
        # Act
        _, text, log = self._compile(project, body)
        # Assert
        assert MARKER not in text and MARKER not in log

    def test_openin_of_an_absolute_path(self, project):
        # Arrange
        secret = project.parent / "outside" / "secret.tex"
        body = (
            r"\newread\r \openin\r=%s \ifeof\r CLOSED\else\read\r to\x \x\fi" % secret
        )
        # Act
        _, text, log = self._compile(project, body)
        # Assert
        assert MARKER not in text and MARKER not in log

    def test_shell_escape_runs_nothing(self, project):
        # Arrange
        secret = project.parent / "outside" / "secret.tex"
        body = (
            r"\immediate\write18{cat %s > leaked.tex}\IfFileExists{leaked.tex}"
            r"{\input{leaked.tex}}{NOSHELL}" % secret
        )
        # Act
        _, text, _ = self._compile(project, body)
        # Assert
        assert MARKER not in text and not (project / "leaked.tex").exists()

    def test_piped_input_runs_nothing(self, project):
        # Arrange
        secret = project.parent / "outside" / "secret.tex"
        body = r'\input{|"cat %s"}' % secret
        # Act
        _, text, log = self._compile(project, body)
        # Assert
        assert MARKER not in text and MARKER not in log

    @pytest.fixture
    def secret_in_environment(self):
        # Arrange
        os.environ["STXW_TEST_SECRET"] = MARKER
        # Act
        yield
        # Assert
        os.environ.pop("STXW_TEST_SECRET", None)

    def test_process_environment_is_not_readable(
        self, project, secret_in_environment
    ):
        # Arrange
        body = (
            r"\newread\r \openin\r=/proc/self/environ \ifeof\r CLOSED\else"
            r"\catcode0=12 \read\r to\x \detokenize\expandafter{\x}\fi"
        )
        # Act
        _, text, log = self._compile(project, body)
        # Assert
        assert MARKER not in text and MARKER not in log

    def test_project_rc_file_is_not_executed(self, project):
        # Arrange
        (project / "latexmkrc").write_text(
            'system("touch rc-was-run"); 1;\n', encoding="utf-8"
        )
        (project / ".latexmkrc").write_text(
            'system("touch rc-was-run"); 1;\n', encoding="utf-8"
        )
        # Act
        self._compile(project, "plain")
        # Assert
        assert not (project / "rc-was-run").exists()


@needs_tex
class TestRealPreviewCompile:
    """``compile.content`` (the section preview) run from a directory whose
    subtree holds another tenant's file."""

    @pytest.fixture
    def area(self, tmp_path):
        # Arrange
        area = tmp_path / "area"
        (area / "other").mkdir(parents=True)
        (area / "other" / "secret.tex").write_text(MARKER + "\n")
        before = Path.cwd()
        os.chdir(area)
        # Act
        yield area
        # Assert
        os.chdir(before)

    def _preview(self, body, tmp_path):
        from scitex_writer._compile.content import compile_content

        project = tmp_path / "mine"
        project.mkdir(exist_ok=True)
        result = compile_content(
            _document(body), project_dir=str(project), name="t", timeout=120
        )
        pdf = project / ".preview" / "t.pdf"
        return result, (_pdf_text(pdf) if pdf.is_file() else "")

    def test_control_plain_content_compiles(self, area, tmp_path):
        # Arrange
        body = "PLAINOK"
        # Act
        result, text = self._preview(body, tmp_path)
        # Assert
        assert result.success and "PLAINOK" in text

    def test_absolute_path_is_refused_before_tex_runs(self, area, tmp_path):
        # Arrange
        body = r"\input{%s}" % (area / "other" / "secret.tex")
        # Act
        result, text = self._preview(body, tmp_path)
        # Assert
        assert not result.success and result.exit_code == 77 and MARKER not in text

    def test_path_relative_to_the_callers_directory(self, area, tmp_path):
        # Arrange
        body = r"\input{other/secret.tex}"
        # Act
        result, text = self._preview(body, tmp_path)
        # Assert
        assert not result.success and MARKER not in text

    def test_dot_dot_path_is_refused(self, area, tmp_path):
        # Arrange
        body = r"\input{../area/other/secret.tex}"
        # Act
        result, text = self._preview(body, tmp_path)
        # Assert
        assert not result.success and MARKER not in text

    def test_macro_built_absolute_path_is_refused_by_tex(self, area, tmp_path):
        # Arrange
        body = r"\def\p{%s}\input{\p}" % (area / "other" / "secret.tex")
        # Act
        result, text = self._preview(body, tmp_path)
        # Assert
        assert MARKER not in text and MARKER not in (result.stdout + result.stderr)


# EOF

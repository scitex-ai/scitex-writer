#!/usr/bin/env python3
# File: tests/scitex_writer/rounding/test__reader.py

"""Which numbers of a paper the PDF shows differently, without LaTeX."""

import shutil
from pathlib import Path

import pytest

from scitex_writer import rounding

_REPO = Path(__file__).resolve().parents[3]
_NEW = "\n\\sisetup{round-mode=none}\n"
_RESULTS = "01_manuscript/contents/results.tex"


def _project(folder: Path, results: str, old: bool = True, preamble: str = "") -> Path:
    """The template with these results; ``old``: with the line of 1.0.0 to 2.61."""
    for part in ("00_shared", "01_manuscript", "03_revision"):
        shutil.copytree(_REPO / part, folder / part, symlinks=True)
    style = folder / "00_shared/latex_styles/packages.tex"
    text = style.read_text(encoding="utf-8")
    assert text.count(_NEW) == 1
    if old:
        text = text.replace(_NEW, f"\n{rounding.OLD_LINE}\n")
        style.write_text(text, encoding="utf-8")
    if preamble:
        (folder / "00_shared/preamble.tex").write_text(preamble, encoding="utf-8")
    (folder / _RESULTS).write_text(results, encoding="utf-8")
    return folder


def _write_list(tables: Path, listed: str) -> None:
    """``compiled/FINAL.tex`` with this table; no file without one."""
    if listed:
        (tables / "compiled").mkdir()
        (tables / "compiled/FINAL.tex").write_text(
            f"\\input{{./01_manuscript/contents/tables/{listed}}}\n"
        )


def _changed(project: Path) -> list:
    return [
        (e["line"], e["written"], e["printed"])
        for e in rounding.printed_numbers(project)["changed"]
    ]


def test_a_changed_number_has_its_file_line_and_both_forms(tmp_path):
    # Arrange
    project = _project(tmp_path, "One\n\nWe saw \\num{12345} mice.\n")
    # Act
    changed = rounding.printed_numbers(project)["changed"]
    # Assert
    assert changed == [
        {"file": _RESULTS, "line": 3, "written": "12345", "command": "\\num",
         "printed": "12 300"}
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("results", "changed"),
    [
        ("\\SI{1234.5}{mg} \\qty{1234.5}{mg}", ["1230", "1230"]),
        ("\\numrange{1234}{5678}", ["1230", "5680"]),
        ("\\numlist{1234;5;5678}", ["1230", "5680"]),
        ("\\begin{tabular}{lS}\na & 1234 \\\\\nb & {1235} \\\\\n\\end{tabular}", ["1230"]),
        ("\\begin{tabular}{l*{2}{S[table-format=4.0]}} a & 1 & 1236 \\\\ \\end{tabular}",
         ["1240"]),
        ("\\newcommand{\\n}[1]{\\num{#1}}\\n{12345}", ["12 300"]),
        ("\\newcommand{\\mice}{12345}\\num{\\mice}", ["12 300"]),
        ("{\\sisetup{round-mode=none}\\num{12345}} \\num{67891}", ["67 900"]),
        ("% \\num{12345}\n\\verb|\\num{12345}|", []),
        ("\\num[round-mode=none]{12345} \\num[round-precision=4]{12345}", []),
        ("12345 patients, \\num{100}, \\num{1000}, \\num{12.3(4)}", []),
        ("\\begin{tabular}{lr} a & 12345 \\\\ \\end{tabular}", []),
    ],
)  # fmt: skip
def test_the_numbers_with_another_value(tmp_path, results, changed):
    # Arrange
    project = _project(tmp_path, results)
    # Act
    printed = [entry[2] for entry in _changed(project)]
    # Assert
    assert printed == changed


def test_added_zeros_are_no_changed_value(tmp_path):
    # Arrange
    project = _project(tmp_path, "\\num{5} mice and \\num{0.50}")
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    shown = [(e["written"], e["printed"]) for e in report["zeros"]]
    assert (report["value_changed"], report["zeros_added"], shown) == (
        False, True, [("5", "5.00"), ("0.50", "0.500")],
    )  # fmt: skip


def test_the_two_plain_answers(tmp_path):
    # Arrange
    project = _project(tmp_path, "\\num{12345}")
    # Act
    answers = rounding.value_changed(project), rounding.zeros_added(project)
    # Assert
    assert answers == (True, False)


@pytest.mark.parametrize("preamble", ["", rounding.OLD_LINE], ids=["new", "own choice"])
def test_a_paper_without_the_old_line_is_left_alone(tmp_path, preamble):
    # Arrange
    project = _project(tmp_path, "\\num{12345} \\num{5}", old=False, preamble=preamble)
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert report["changed"] + report["zeros"] == []


def test_a_rounding_the_author_switches_on_is_named_by_its_place(tmp_path):
    # Arrange
    project = _project(
        tmp_path, "\\num{12345}", old=False, preamble=f"\n{rounding.OLD_LINE}\n"
    )
    # Act
    said = "\n".join(rounding.as_lines(rounding.printed_numbers(project)))
    # Assert
    assert said == (
        "Rounding is switched on by your own setting; not checked:\n"
        f"  00_shared/preamble.tex:2  {rounding.OLD_LINE}"
    )


def test_the_text_of_the_template_is_not_listed(tmp_path):
    # Arrange
    project = _project(tmp_path, "Nothing.")
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    lists = [report[key] for key in (
        "changed", "zeros", "commas", "unread", "relying", "own_rounding")]  # fmt: skip
    assert (lists, len(report["old_line_in"])) == ([[]] * 6, 1)


@pytest.mark.parametrize("list_of_tables", ["", "compiled/02_dose.tex"])
def test_a_table_that_is_not_compiled_is_read_from_its_csv(tmp_path, list_of_tables):
    # Arrange
    project = _project(tmp_path, "")
    tables = project / "01_manuscript/contents/tables"
    shutil.rmtree(tables / "compiled")
    _write_list(tables, list_of_tables)
    (tables / "caption_and_media/02_dose.csv").write_text("a,b\nx,\\num{12345}\n")
    # Act
    (entry,) = rounding.printed_numbers(project)["changed"]
    # Assert
    assert (Path(entry["file"]).name, entry["line"]) == ("02_dose.csv", 2)


def test_a_compiled_table_is_named_by_its_csv(tmp_path):
    # Arrange
    project = _project(tmp_path, "")
    tables = project / "01_manuscript/contents/tables"
    (tables / "caption_and_media/02_dose.csv").write_text("a,b\nx,1234\ny,1235.7\n")
    table = "\\begin{tabular}{lS}\n{a} & {b} \\\\\nx & 1234 \\\\\ny & 1235.7 \\\\\n\\end{tabular}"
    (tables / "compiled/02_dose.tex").write_text(table)
    (tables / "compiled/FINAL.tex").write_text(
        "\\input{./01_manuscript/contents/tables/compiled/02_dose.tex}\n"
    )
    # Act
    changed = rounding.printed_numbers(project)["changed"]
    # Assert
    assert [(Path(e["file"]).name, e["line"]) for e in changed] == [
        ("02_dose.csv", 2), ("02_dose.csv", 3),
    ]  # fmt: skip


def test_a_link_out_of_the_project_is_not_followed(tmp_path):
    # Arrange
    project = _project(tmp_path / "paper", "")
    (tmp_path / "other.tex").write_text("\\num{12345}")
    (project / _RESULTS).unlink()
    (project / _RESULTS).symlink_to(tmp_path / "other.tex")
    # Act
    changed = _changed(project)
    # Assert
    assert changed == []


def test_a_folder_without_a_paper_gets_no_good_news(tmp_path):
    # Arrange
    report = rounding.printed_numbers(tmp_path)
    # Act
    said = rounding.as_lines(report)
    # Assert
    assert (report["documents"], said[0][:19]) == ([], "Nothing was checked")


def test_commands_that_call_one_another_twice_come_to_an_end(tmp_path):
    # Arrange: \l prints 40^11 numbers
    names = "abcdefghijkl"
    text = "\\newcommand{\\a}{\\num{12345}}\n" + "".join(
        f"\\newcommand{{\\{late}}}{{{(chr(92) + early + ' ') * 40}}}\n"
        for early, late in zip(names, names[1:])
    )
    project = _project(tmp_path, text + "\\l")
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert [e["written"] for e in report["changed"]] in ([], ["12345"])


def test_nothing_is_written(tmp_path):
    # Arrange
    project = _project(tmp_path, "\\num{12345} \\input{results}")

    def state():
        return {p: p.lstat().st_mtime_ns for p in sorted(project.rglob("*"))}

    before = state()
    # Act
    rounding.printed_numbers(project)
    # Assert
    assert state() == before


def test_a_setting_that_needs_the_old_line_is_named(tmp_path):
    # Arrange
    project = _project(tmp_path, "\\num[round-precision=2]{12345}")
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    assert [e["written"] for e in report["relying"]] == ["\\num[round-precision=2]"]


# -- 1,234 ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("results", "commas"),
    [
        ("\\num{1,234}", [("1,234", "1.234")]),
        ("\\SI{12,345}{mg}", [("12,345", "12.345")]),
        ("\\num{1,234,567}", [("1,234,567", None)]),
        ("\\begin{tabular}{S} 1,234 \\\\ \\end{tabular}", [("1,234", "1.234")]),
        ("\\num{1,234} and \\num{0,123}", []),
        ("\\num{1,234} and \\num{1,23}", []),
        ("\\sisetup{output-decimal-marker={,}}\\num{1,234}", []),
        ("\\sisetup{input-ignore={,}}\\num{1,234}", []),
        ("1,234 mice", []),
    ],
)
def test_a_comma_for_thousands_is_named_in_a_new_project(tmp_path, results, commas):
    # Arrange
    project = _project(tmp_path, results, old=False)
    # Act
    report = rounding.printed_numbers(project)
    # Assert
    named = [(e["written"], e["printed"]) for e in report["commas"]]
    assert (named, report["comma_misread"]) == (commas, bool(commas))


def test_with_the_old_line_the_comma_is_a_changed_value_with_a_remark(tmp_path):
    # Arrange
    project = _project(tmp_path, "\\num{1,234}")
    # Act
    (entry,) = rounding.printed_numbers(project)["changed"]
    # Assert
    remark = "siunitx reads the comma as a decimal point. Write \\num{1234}."
    assert (entry["printed"], entry["remark"]) == ("1.23", remark)


# EOF

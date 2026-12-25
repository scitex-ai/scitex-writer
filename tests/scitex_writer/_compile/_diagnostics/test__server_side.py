"""Whose fault a failed compile is: decided by what the logs say."""

import pytest

from scitex_writer._compile._diagnostics import (
    analyse_latex_output,
    diagnose_compile,
    explain_failure,
)

LATEX_ERROR = "./01_manuscript/manuscript.tex:12: Undefined control sequence.\nl.12 \\foo\n"
WARNING = "Missing character: There is no 焼 (U+713C) in font [lmroman10-regular]!"


def outcome(tmp_path, console, exit_code=1, reason="engine-nonzero"):
    diagnostics = diagnose_compile(
        tmp_path, "manuscript", exit_code=exit_code, compile_failed=True, stdout=console
    )
    return explain_failure(
        {"success": False, "reason": reason, "diagnostics": diagnostics}
    )


@pytest.mark.parametrize(
    "console",
    [
        "/opt/x/compile.sh: line 319: /opt/x/compile_manuscript.sh: Permission denied",
        "bash: /opt/x/scripts/shell/a.sh: No such file or directory",
        "./compile.sh: line 12: yq: command not found",
        "FATAL:   While performing build: container creation failed",
        "/opt/x/run.sh: line 9:  4242 Killed                  latexmk",
        "Traceback\nModuleNotFoundError: No module named 'yaml'",
        "",
    ],
)
def test_an_engine_that_failed_is_our_fault(tmp_path, console):
    # Arrange
    said = console
    # Act
    failure = outcome(tmp_path, said)
    # Assert
    assert (failure["reason"], failure["server_side"]) == ("engine-failed", True)


@pytest.mark.parametrize(
    ("why", "cause"),
    [
        ("x is not installed. Run: pip install x", "engine-failed"),
        ("File is not a zip file", "check-failed"),
    ],
    ids=["no-reader", "damaged-file"],
)
def test_an_excel_table_that_cannot_be_read_is_the_message(tmp_path, why, cause):
    # Arrange
    line = f"Error: Excel table a/03_former.xls cannot be read: {why}"
    console = f"INFO: tables\n{line}\nERRO: Python tables pipeline failed (exit 1)\n"
    # Act
    found = diagnose_compile(
        tmp_path, "supplementary", exit_code=1, compile_failed=True, stdout=console
    )
    # Assert
    assert [(item["cause"], item["message"]) for item in found["items"]] == [(cause, line)]


def test_our_fault_is_said_plainly(tmp_path):
    # Arrange
    console = "compile.sh: line 3: x.sh: Permission denied"
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert "our fault, not yours" in failure["title"]


def test_our_fault_says_the_text_is_saved(tmp_path):
    # Arrange
    console = "compile.sh: line 3: x.sh: Permission denied"
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert "it is saved" in failure["next_step"]


def test_a_latex_error_stays_the_authors(tmp_path):
    # Arrange
    console = LATEX_ERROR
    # Act
    failure = outcome(tmp_path, console, exit_code=12)
    # Assert
    assert (failure["reason"], failure["server_side"]) == ("latex-error", False)


def test_a_latex_error_no_rule_knows_stays_the_authors(tmp_path):
    # Arrange
    console = "! Misplaced alignment tab character &.\nl.7 A &\n"
    # Act
    failure = outcome(tmp_path, console, exit_code=12)
    # Assert
    assert failure["reason"] == "latex-error"


def test_a_full_disk_wins_over_the_errors_it_causes(tmp_path):
    # Arrange
    console = f"{LATEX_ERROR}tee: global.log: No space left on device"
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert (failure["reason"], failure["server_side"]) == ("disk-full", True)


def test_a_file_outside_the_project_is_the_texts(tmp_path):
    # Arrange
    console = "The compile was refused: it would read outside the project.\n  a.tex:3"
    # Act
    failure = outcome(tmp_path, console, exit_code=77)
    # Assert
    assert (failure["reason"], failure["server_side"]) == ("input-refused", False)


def test_a_check_that_stopped_the_compile_is_not_our_fault(tmp_path):
    # Arrange
    console = "ERRO: Overflow check failed: content overflows the page. Aborting."
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert (failure["reason"], failure["server_side"]) == ("check-failed", False)


@pytest.mark.parametrize("exit_code", [-1, -9, -15, 256])
def test_a_process_ended_by_a_signal_still_gets_an_answer(tmp_path, exit_code):
    # Arrange
    code = exit_code
    # Act
    failure = outcome(tmp_path, "", exit_code=code)
    # Assert
    assert failure["reason"] == "engine-failed"


def test_missing_packages_for_japanese_are_our_fault(tmp_path):
    # Arrange
    console = (
        "! Package scitex-writer Error: Japanese packages are missing on this server.\n"
    )
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert (failure["reason"], failure["server_side"]) == (
        "letters-not-installed",
        True,
    )


def test_a_template_without_japanese_is_named(tmp_path):
    # Arrange
    console = "CJK-NOT-POSSIBLE: The template 'x' accepts only pdfLaTeX, which ..."
    # Act
    failure = outcome(tmp_path, console)
    # Assert
    assert (failure["reason"], failure["server_side"]) == (
        "letters-not-in-template",
        False,
    )


def test_a_lost_letter_is_a_warning_at_its_place(tmp_path):
    # Arrange
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "intro.tex").write_text("One\nTwo 焼 three\n")
    (tmp_path / "01_manuscript" / "manuscript.tex").write_text(
        "% File: ./01_manuscript/contents/intro.tex\n% ====\nOne\nTwo 焼 three\n"
    )
    log = f"(./01_manuscript/manuscript.tex\n{WARNING}\n"
    # Act
    found = analyse_latex_output(
        compile_failed=False, log_text=log, project_dir=tmp_path
    )
    # Assert
    assert [(d.cause, d.location) for d in found] == [
        ("missing-character", "01_manuscript/contents/intro.tex:2")
    ]


def lost_line(char, font="lmroman10-regular"):
    return f"Missing character: There is no {char} (U+{ord(char):04X}) in font [{font}]!\n"


def test_a_lost_letter_is_named_once_whatever_the_font_and_the_place():
    # Arrange
    log = lost_line("脳") + lost_line("①") + lost_line("脳", "lmsans10-regular") * 3
    # Act
    found = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert [d.message.split()[5] for d in found] == ["脳", "①"]


def test_every_lost_letter_is_named_however_many_there_are():
    # Arrange
    letters = [chr(0x4E00 + n) for n in range(60)]
    log = "".join(lost_line(letter) for letter in letters)
    # Act
    found = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert [d.message.split()[5] for d in found] == letters


def test_a_line_as_long_as_the_print_width_hides_no_lost_letter():
    # Arrange
    log = "x" * 79 + "\n" + lost_line("脳")
    # Act
    found = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert [d.cause for d in found] == ["missing-character"]


@pytest.mark.parametrize("letter", ["脳", "あ", "ｱ", "々", "한", "𠮷", "ж", "ก"])
def test_a_lost_letter_of_a_script_is_no_mistake_of_the_author(letter):
    # Arrange
    log = lost_line(letter)
    # Act
    (found,) = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert "no font here can show it. Your text is not wrong" in found.hint


@pytest.mark.parametrize("sign", ["ρ", "☆", "①", "≤", "ﬁ", "𝛼"])
def test_a_lost_sign_comes_with_what_to_write_instead(sign):
    # Arrange
    log = lost_line(sign)
    # Act
    (found,) = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert "write its LaTeX command" in found.hint


def test_a_variation_selector_is_no_lost_letter():
    # Arrange
    log = lost_line("\U000e0100")
    # Act
    found = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert found == []


def test_what_tikz_measures_with_no_font_is_no_lost_letter():
    # Arrange
    log = "Missing character: There is no a in font nullfont!"
    # Act
    found = analyse_latex_output(compile_failed=False, log_text=log)
    # Assert
    assert found == []


# EOF

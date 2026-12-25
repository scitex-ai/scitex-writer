#!/usr/bin/env python3
# File: tests/scitex_writer/rounding/_against_siunitx.py

r"""A text full of numbers, and what siunitx prints for each of its lines.

Run with a folder to see the comparison: ``python _against_siunitx.py <dir>``.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

OLD = r"\sisetup{round-mode=figures,round-precision=3}"

_PLAIN = """5 0 12 100 1000 1234 12345 99999 999 1005 2024 2000 0.5 0.50 0.500 0.5000
1.0 1.00 1.000 0.05 0.0500 0.05000 0.04996 0.001 0.0001234 1.2 1.25 12.5 12.50
12.500 123.4 123.5 122.5 1.235 1.245 1.225 1.0e5 1.234e5 1.2345e5 1e5 1234e-3
12.3(4) 12.345(67) 1234(5) 12345(67) -12345 +12345 -0.5 .5 .12345 5. 1,234 12,345
234.5 1234.5678 <1234.5 <0.00012 >1234 \\pm1234 0.0000 0.00 0.0 00123 1.005 10.05
1.015 9.995 9.985 99.95 99.94 999.5 1e10 0.00e5 1d5 1234E5 0.0123(1) 12345.6
-0.0005678 1.0005 100.0 100.4 100.5 1000000 1234567890 0.1235 0.1245 0.12350001
0,123 1,23 19.95 199.5 1995 19950 0.9995 0.99949 3.14159 2.71828 6.02214076e23
0.000999 0.0009995 37.0 37.05 98.6 7 42 365 8760 0.049 0.0495 0.04950 1e-5"""

_WRITTEN = r"""\SI{1234.5}{\milli\gram}
\SI{12345}[\$]{}
\qty{1234.5}{\milli\gram}
\numrange{1234}{5678}
\numlist{1234;5678;9}
\SIrange{1234}{5678}{\milli\gram}
\SIlist{1234;5678}{\milli\gram}
\qtyrange{1234}{5678}{\milli\gram}
\qtylist{1234;5678}{\milli\gram}
\numproduct{1234 x 5678}
\qtyproduct{1234 x 5678}{\milli\gram}
\ang{1234.567}
\complexnum{1234+5678i}
\num{ 12 345 }
\num[round-mode=none]{12345}
\num[round-mode=places]{1.23456}
\num[round-pad=false]{0.5}
\num[parse-numbers=false]{12345}
\num[round-half=even]{1245}
\num[group-digits=true]{12345}
{\sisetup{round-mode=none}\num{12345}} and \num{67891}
\begingroup\sisetup{round-mode=none}\num{12345}\endgroup{} and \num{67891}
\nMice
\counted{12345}
\num{\howmany}
\textbf{\num{12345}} and $\num{67891}$
12345 without a command
\begin{tabular}{lS} a & 12345 \\ b & 0.50 \\ \end{tabular}
\begin{tabular}{l S[table-format=5.1] r} a & 12345.6 & 98765 \\ \end{tabular}
\begin{tabular}{*{2}{S}} {Head 12345} & 1234.5(6) \\ 67891 & {54321} \\ \end{tabular}
\begin{tabular}{@{}l >{\bfseries}S@{}} a & 12345 \\ \end{tabular}
\begin{tabular}{lS} \toprule {a} & {b} \\ \midrule c & -12345 \\ \bottomrule \end{tabular}
\begin{tabular}{lS} a & 12345\textsuperscript{b} \\ c & \textbf{67891} \\ \end{tabular}
\begin{tabular}{lSS} \multicolumn{2}{l}{12345} & 67891 \\ a & 1235 & 1236 \\ \end{tabular}
\begin{tabular}{ld} a & 12345 \\ \end{tabular}
\begin{tabular}{l S[round-mode=none]} a & 12345 \\ \end{tabular}
\begin{tabular}{lS} a & \num{12345} \\ b & <67891 \\ \end{tabular}
\begin{tabularx}{5cm}{XS} 12345 & 67891 \\ \end{tabularx}"""

_OWN = r"""\newcommand{\nMice}{\num{12345}}
\newcommand{\howmany}{12345}
\newcommand{\counted}[1]{\num{#1}}
\newcolumntype{d}{S[table-format=5.0]}
"""


def lines() -> list[str]:
    return [rf"\num{{{n}}}" for n in _PLAIN.split()] + _WRITTEN.split("\n")


def project(folder: Path) -> Path:
    """A project with the old line whose results hold one case per line."""
    style = folder / "00_shared/latex_styles/packages.tex"
    results = folder / "01_manuscript/contents/results.tex"
    style.parent.mkdir(parents=True)
    results.parent.mkdir(parents=True)
    style.write_text(
        "\\usepackage[margin=1cm]{geometry}\n\\usepackage{siunitx,booktabs,tabularx}\n"
        f"{OLD}\n{_OWN}\\pagestyle{{empty}}\\parindent0pt\n"
    )
    (folder / "01_manuscript/base.tex").write_text(
        "\\documentclass{article}\n"
        "\\input{./00_shared/latex_styles/packages}\n"
        "\\begin{document}\n\\input{./01_manuscript/contents/results}\n\\end{document}\n"
    )
    results.write_text(
        "".join(f"K{i}: {line} ;\\par\n" for i, line in enumerate(lines(), 1))
    )
    return folder


def runner(folder: Path):
    """How to start pdflatex for ``folder``; None without a TeX."""
    if shutil.which("pdflatex"):
        return []
    sif = Path(
        os.environ.get("STXW_TEXLIVE_APPTAINER_SIF")
        or Path.home() / ".scitex/writer/containers/texlive.sif"
    )
    if sif.is_file() and shutil.which("apptainer"):
        return ["apptainer", "exec", "--bind", f"{folder}:{folder}", "--pwd",
                str(folder), str(sif)]  # fmt: skip
    return None


def in_the_pdf(folder: Path) -> list[str]:
    """What the PDF shows for each line, without spaces."""
    done = subprocess.run(
        [*runner(folder), "pdflatex", "-interaction=nonstopmode",
         "-halt-on-error", "01_manuscript/base.tex"],
        cwd=folder, capture_output=True, text=True, timeout=600,
    )  # fmt: skip
    assert done.returncode == 0, done.stdout[-3000:]
    text = subprocess.run(
        ["pdftotext", "-raw", "base.pdf", "-"], cwd=folder, capture_output=True, text=True
    ).stdout
    text = re.sub(r"\s", "", text).replace("−", "-").replace("±", r"\pm")
    text = text.replace("×10", "e")
    shown = re.findall(r"K\d+:(.*?);(?=K\d|$)", text)
    assert len(shown) == len(lines()), (len(shown), len(lines()))
    return shown


def disagreements(shown: list[str], report: dict) -> list[str]:
    """The lines where the PDF does not show what the report says."""
    told: dict[int, list[dict]] = {}
    for entry in report["changed"] + report["zeros"]:
        told.setdefault(entry["line"], []).append(entry)
    wrong = []
    for number, (line, real) in enumerate(zip(lines(), shown), 1):
        if "round-mode=places" in line:
            continue  # rounded by the author's own setting: not reported
        rest, entries = real, told.get(number, [])
        good = True
        for entry in entries:
            printed = entry["printed"].replace(" ", "")
            good = good and printed in rest
            rest = rest.replace(printed, "", 1)
        # What the report does not mention is printed as it was written.
        named = {entry["written"].replace(" ", "") for entry in entries}
        bare = re.sub(r"\[[^\]]*\]|\\howmany|\\nMice", "", line).replace(" ", "")
        for written in set(re.findall(r"\d[\d.,]*(?:\(\d+\))?", bare)):
            if any(written in name for name in named) or len(written) < 3:
                continue
            plain = written.replace(",", ".").lstrip("0")
            good = good and plain in rest
        if not good:
            wrong.append(f"{line} -> {real}; told {entries}")
    return wrong


if __name__ == "__main__":
    import sys

    from scitex_writer import rounding

    made = project(Path(sys.argv[1]).resolve())
    result = rounding.printed_numbers(made)
    bad = disagreements(in_the_pdf(made), result)
    print("\n".join(bad))
    print(f"{len(lines()) - len(bad)} of {len(lines())} lines agree;",
          len(result["changed"]), "changed", len(result["zeros"]), "zeros",
          len(result["unread"]), "unread")  # fmt: skip

# EOF

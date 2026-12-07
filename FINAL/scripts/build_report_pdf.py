"""Build docs/FINAL_REPORT.pdf (python3 scripts/build_report_pdf.py;
needs pandoc, xelatex and FreeSerif: sudo apt install pandoc texlive-xetex texlive-latex-extra fonts-freefont-otf) from docs/FINAL_REPORT.md (pandoc + xelatex).

The Markdown stays GitHub-friendly; for the PDF this script
  * replaces the cover block with a LaTeX title page,
  * starts the appendices on a new page,
  * sets pipe-table column widths from the cell contents,
  * highlights the [TO FILL] placeholders.
"""
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "docs" / "FINAL_REPORT.md"
BUILD = Path("/tmp/p6_report_build")
UP = REPO

PLOTS = [
    "results/p3/load/plots/load.png",
    "results/p3/load/plots/sensor_latency_cdf_s50_v10.png",
    "results/p3/sweeps/plots/sweeps_s50_v10.png",
    "results/p4/handover/plots/handover.png",
    "results/ext/c-mu2/plots/mu2.png",
    "results/ext/a-handover/plots/handover_params_veh.png",
    "results/ext/a-handover/plots/handover_params_ped.png",
    "results/p2/combined/plots/ladder_s20_v5.png",
]

TITLE = r"""
```{=latex}
\begin{titlepage}
\centering
\vspace*{1.2cm}
{\large Data Communications 2026--2027\par}
\vspace{0.4cm}
{\large Final Project Report\par}
\vspace{2.2cm}
{\LARGE\bfseries LTE vs 5G NR for Mixed IoT Traffic:\\[0.25cm] a Controlled ns-3 Comparison\par}
\vspace{0.8cm}
{\large Project 6 --- LTE vs 5G NR for mixed IoT traffic\\(ns-3 LENA and 5G-LENA)\par}
\vspace{2.5cm}
{\large Group 441Gb\par}
\vspace{0.6cm}
{\large Nancă Cristian\\[0.15cm] Petriia Iulian-Nicolae\\[0.15cm] Stan Alexandru-Gabriel\par}
\vfill
\begin{tabular}{rl}
Submission date: & \tofill{[TO FILL: submission date]}\\[0.15cm]
GitHub repository: & \tofill{[TO FILL: https://github.com/\dots]}\\
\end{tabular}
\vspace{1.5cm}
\end{titlepage}
\pagenumbering{arabic}
\setcounter{page}{1}
```
"""

HEADER = r"""
\usepackage{float}
\floatplacement{figure}{htbp}
\usepackage[section]{placeins}
\usepackage{needspace}
\renewcommand{\topfraction}{0.85}
\renewcommand{\textfraction}{0.1}
\renewcommand{\floatpagefraction}{0.75}
\usepackage{caption}
\captionsetup{font=small,labelfont=bf,skip=4pt}
\captionsetup[table]{position=above}
\usepackage{etoolbox}
\setlength{\tabcolsep}{4pt}
\renewcommand{\arraystretch}{1.08}
\usepackage{xcolor}
\newcommand{\tofill}[1]{\colorbox{yellow!60}{\textbf{#1}}}
\usepackage{fvextra}
\DefineVerbatimEnvironment{Highlighting}{Verbatim}{breaklines,commandchars=\\\{\},fontsize=\footnotesize}
\makeatletter
\patchcmd{\@verbatim}{\verbatim@font}{\verbatim@font\footnotesize}{}{}
\makeatother
\usepackage{fancyhdr}
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small Project 6: LTE vs 5G NR for mixed IoT traffic}
\fancyhead[R]{\small Group 441Gb}
\fancyfoot[C]{\small \thepage}
\renewcommand{\headrulewidth}{0.3pt}
\usepackage{titlesec}
\titlespacing*{\section}{0pt}{10pt}{4pt}
\titlespacing*{\subsection}{0pt}{8pt}{3pt}
\setlength{\parskip}{3pt}
"""


def set_table_widths(md: str) -> str:
    """Pipe tables: numeric tables keep their natural width (no wrapping); text-heavy tables
    span the text width with column widths from the content (separator > --columns forces it).
    Each table is wrapped in a font-size group; its caption line ("Table: ...") above it."""
    lines = md.split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if (line.startswith("|") and i + 1 < len(lines)
                and re.fullmatch(r"\|(\s*:?-+:?\s*\|)+", lines[i + 1].strip())):
            j = i + 2
            rows = [line]
            while j < len(lines) and lines[j].startswith("|"):
                rows.append(lines[j])
                j += 1
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            n = len(cells[0])
            def vis(c):
                c = re.sub(r"[*`]", "", c)
                c = re.sub(r"\[TO FILL[^\]]*\]", "TO FILL", c)
                return len(c)
            lens = [max(vis(r[k]) if k < len(r) else 0 for r in cells) for k in range(n)]
            size = "\\footnotesize" if n >= 6 else "\\small"
            limit = 125 if n >= 6 else 105
            natural = sum(lens) + 2 * n <= limit
            if natural:
                sep = "|" + "|".join("-" * 3 for _ in lens) + "|"
            else:
                capped = [max(6, min(l, 60)) for l in lens]
                scale = 1100 / sum(capped)
                sep = "|" + "|".join("-" * max(3, int(l * scale)) for l in capped) + "|"
            # caption is the preceding non-empty line starting with "Table:"
            k = len(out) - 1
            while k >= 0 and out[k].strip() == "":
                k -= 1
            need = min(len(rows) + 5, 24)
            start = "```{=latex}\n\\needspace{" + str(need) + "\\baselineskip}\\begingroup" + size + "\n```\n"
            if k >= 0 and out[k].startswith("Table:"):
                out.insert(k, start)
            else:
                out.append(start)
            out.append(rows[0])
            out.append(sep)
            out.extend(rows[1:])
            out.append("")
            out.append("```{=latex}\n\\endgroup\n```")
            i = j
            continue
        out.append(line)
        i += 1
    return "\n".join(out)


def main():
    if BUILD.exists():
        shutil.rmtree(BUILD)
    (BUILD / "docs" / "figures").mkdir(parents=True)
    for f in ("topology.png", "architecture.png"):
        shutil.copy(REPO / "docs" / "figures" / f, BUILD / "docs" / "figures" / f)
    for p in PLOTS:
        dst = BUILD / p
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(UP / p, dst)

    md = SRC.read_text()
    md = re.sub(r"<!-- COVER -->.*?<!-- /COVER -->", "@@COVER@@", md, flags=re.S)
    md = md.replace("<!-- APPENDIX -->", "```{=latex}\n\\newpage\n```\n")
    md = md.replace("## References", "```{=latex}\n\\newpage\n```\n\n## References")
    md = set_table_widths(md)
    md = re.sub(r"\[TO FILL(?::\s*([^\]]*))?\]",
                lambda m: "`\\tofill{[TO FILL" + (": " + m.group(1) if m.group(1) else "") + "]}`{=latex}", md)
    md = md.replace("@@COVER@@", TITLE)
    (BUILD / "docs" / "report.md").write_text(md)
    (BUILD / "header.tex").write_text(HEADER)

    cmd = [
        "pandoc", "report.md", "-o", str(REPO / "docs" / "FINAL_REPORT.pdf"),
        "--pdf-engine=xelatex", "-H", "../header.tex",
        "-V", "geometry:a4paper,margin=2.2cm,top=2.3cm,bottom=2.3cm",
        "-V", "fontsize=11pt", "-V", "mainfont=FreeSerif", "-V", "monofont=DejaVu Sans Mono",
        "-V", "monofontoptions=Scale=0.85", "-V", "colorlinks=true", "-V", "linkcolor=black",
        "-V", "urlcolor=blue!50!black", "--highlight-style=tango",
        "-M", "title=", "--resource-path=.", "--columns=1000",
    ]
    subprocess.run(cmd, cwd=BUILD / "docs", check=True)


if __name__ == "__main__":
    main()

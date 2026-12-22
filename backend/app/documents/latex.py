"""Single-column PDF. No generated markup or user-controlled paths."""
import asyncio
from pathlib import Path
import tempfile
import unicodedata


ESCAPE = {c: "\\" + c for c in "#$%&_{}"}
ESCAPE.update({"\\": r"\textbackslash{}", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"})


def escape(text):
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if any(unicodedata.category(ch).startswith("C") for ch in text):
        raise ValueError("Unsupported character")
    return "".join(ESCAPE.get(ch, ch) for ch in text)


def source(payload):
    cv = payload["cv"]
    lines = [r"""\documentclass[10pt,a4paper]{article}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage[margin=17mm]{geometry}
\input{glyphtounicode}
\pdfgentounicode=1
\pdfinfoomitdate=1
\pdftrailerid{}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\setlength{\parskip}{3pt}
\begin{document}
\raggedright"""]

    def add(text, style=""):
        if text:
            lines.append("{" + style + " " + escape(text) + r"}\par")

    add(cv["name"], r"\LARGE\bfseries")
    add(payload.get("positioning"), r"\large")
    add(cv["headline"])
    for heading, items in cv["sections"].items():
        add(heading, r"\medskip\large\bfseries")
        for item in items:
            if isinstance(item, str):
                add(item)
            elif "inline" in item:
                add(item["title"] + ": " + item["inline"])
            else:
                add(item["title"], r"\bfseries")
                add(item["subtitle"])
                for point in item["bullets"]:
                    add(point, r"\hangindent=1em\textbullet\enspace")
    return "\n".join(lines + [r"\end{document}"])


async def render_latex(payload, root):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        work = Path(tmp)
        (work / "cv.tex").write_text(source(payload), encoding="utf-8")
        proc = await asyncio.create_subprocess_exec(
            "prlimit", "--cpu=8", "--as=536870912", "--fsize=5242880", "--",
            "pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=batchmode", "cv.tex",
            cwd=work, env={"PATH": "/usr/bin:/bin", "HOME": tmp, "openin_any": "p",
                           "openout_any": "p", "TEXMFOUTPUT": tmp, "SOURCE_DATE_EPOCH": "946684800"},
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            if await asyncio.wait_for(proc.wait(), 12):
                raise ValueError("LaTeX failed")
            log = (work / "cv.log").read_bytes()
            if b"Missing character:" in log or b"Overfull " in log:
                raise ValueError("Review layout or glyph coverage")
            return (work / "cv.pdf").read_bytes()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()

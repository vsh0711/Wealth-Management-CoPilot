"""Print the memo and its appendix to PDF with an installed Chrome. No extra packages.

    uv run python docs/build/pdf.py

Set CHROME to the browser's path if it is not found.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

DOCS = Path(__file__).resolve().parents[1]
NAMES = {"memo": "portrait", "appendix": "landscape"}
STYLE = """
@page { size: A4 %s; margin: 11mm 11mm 12mm 11mm; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 8.9pt; line-height: 1.28;
       color: #1a1a1a; margin: 0; }
h1 { font-size: 15pt; margin: 0 0 4px; }
h2 { font-size: 11.5pt; margin: 10px 0 4px; border-bottom: 1px solid #b58900; }
h3 { font-size: 9.8pt; margin: 7px 0 2px; }
p { margin: 3px 0 5px; }
ul, ol { margin: 2px 0 5px; padding-left: 16px; }
li { margin: 1px 0; }
table { border-collapse: collapse; width: 100%%; margin: 3px 0 6px; font-size: 7.9pt; }
th, td { border: 1px solid #bbb; padding: 1.5px 4px; text-align: left; vertical-align: top; }
th { background: #fdf3c8; }
tr { break-inside: avoid; }
h2, h3 { break-after: avoid; }
code { font-family: Menlo, monospace; font-size: 8pt; }
"""


def chrome() -> str:
    found = (os.environ.get("CHROME")
             or shutil.which("google-chrome") or shutil.which("chromium")
             or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if not Path(found).exists():
        sys.exit("Chrome was not found; set CHROME to its path")
    return found


def pages(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page(?!s)", pdf.read_bytes()))


def main() -> int:
    markdown = MarkdownIt("commonmark").enable("table")
    for name, way in NAMES.items():
        source = DOCS / f"{name}.md"
        body = markdown.render(source.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / f"{name}.html"
            page.write_text(f'<!doctype html><meta charset="utf-8"><title>{name}</title>'
                            f"<style>{STYLE % way}</style>{body}", encoding="utf-8")
            out = DOCS / f"{name}.pdf"
            subprocess.run([chrome(), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={out}", page.as_uri()], check=True,
                           capture_output=True, timeout=120)
        print(f"{out.name}: {pages(out)} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())

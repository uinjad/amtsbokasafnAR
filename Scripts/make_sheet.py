"""Make the printable sheet of a house: picture, name, QR code. PDF in A4 and A3.

Usage:
    python Scripts/make_sheet.py laxdalshus [--photo]

Reads the name, address and years from Web/src/data/buildings.json, the picture from
Print/Demo/<id>.jpg (Blender/Scripts/render_poster.py) and the code from
Print/QR/entry.svg. With --photo the picture is Print/Demo/<id>-photo.jpg and its author
and licence from Print/Demo/credits.json are printed under it. Prints with the installed Google Chrome, in a temporary profile.
"""

import argparse
import html
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "Print" / "Demo"
QR = ROOT / "Print" / "QR" / "entry.svg"
SIZES = {"A4": 210, "A3": 297}  # page width, mm; everything else scales with it
INSTRUCTION = "Skannaðu kóðann og beindu símanum að myndinni."

PAGE = """<!doctype html><html lang="is"><meta charset="utf-8"><title>{title}</title><style>
@page {{ size: {width}mm {height}mm; margin: 0 }}
html {{ font-size: {unit}mm }}
* {{ box-sizing: border-box; margin: 0 }}
body {{ width: 210rem; height: 296.5rem; padding: 14rem 12rem; overflow: hidden;
  background: #fff; color: #1d1c1a; font-family: Georgia, serif;
  display: flex; flex-direction: column; justify-content: space-between }}
img {{ display: block }}
.picture {{ width: 186rem; height: 139.5rem; object-fit: cover }}
.credit {{ font-size: 2.7rem; margin-top: 1.6rem; color: #77726a; text-align: right }}
h1 {{ font-size: 17rem; font-weight: 400; line-height: 1.1 }}
.facts {{ font-size: 7rem; margin-top: 3rem; color: #4a4742 }}
.visit {{ display: flex; align-items: center; gap: 9rem; border-top: .35rem solid #a8864c;
  padding-top: 7rem }}
.code {{ width: 58rem; height: 58rem; margin: -4rem 0 -4rem -5rem }}
.visit p {{ font-size: 8.4rem; line-height: 1.35 }}
</style><body>
<figure><img class="picture" src="{picture}" alt="">{credit}</figure>
<header><h1>{title}</h1><p class="facts">{facts}</p></header>
<div class="visit"><img class="code" src="{code}" alt=""><p>{instruction}</p></div>
</body></html>"""


def chrome():
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        path = Path(os.environ.get(base, "")) / "Google/Chrome/Application/chrome.exe"
        if path.is_file():
            return path
    raise SystemExit("Google Chrome not found")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("id")
    parser.add_argument("--photo", action="store_true")
    args = parser.parse_args()
    data = json.loads((ROOT / "Web/src/data/buildings.json").read_text(encoding="utf-8"))
    house = next((h for h in data if h["id"] == args.id), None)
    if house is None:
        raise SystemExit(f"No house {args.id} in buildings.json")
    name = f"{args.id}-photo" if args.photo else args.id
    picture = DEMO / f"{name}.jpg"
    credit = ""
    if args.photo:
        source = json.loads((DEMO / "credits.json").read_text(encoding="utf-8"))[name]
        credit = f'<figcaption class="credit">{html.escape(source["line"])}</figcaption>'
    for needed in (picture, QR):
        if not needed.is_file():
            raise SystemExit(f"Missing {needed}")

    # An address used as the title is not repeated.
    address = "" if house["address"] == house["title"] else house["address"]
    facts = " \u00a0·\u00a0 ".join(filter(None, (address, house["years"])))
    browser = chrome()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for size, width in SIZES.items():
            page = Path(folder) / f"{size}.html"
            page.write_text(PAGE.format(
                width=width, height=420 if size == "A3" else 297, unit=width / 210,
                picture=picture.as_uri(), credit=credit, code=QR.as_uri(), instruction=INSTRUCTION,
                title=html.escape(house["title"]), facts=html.escape(facts)),
                encoding="utf-8")
            out = DEMO / f"{name}-{size}.pdf"
            out.unlink(missing_ok=True)
            subprocess.run([str(browser), "--headless", "--disable-gpu", "--no-first-run",
                            f"--user-data-dir={Path(folder) / 'profile'}",
                            "--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri()],
                           check=True, capture_output=True, timeout=120)
            if not out.is_file():
                raise SystemExit(f"Chrome did not write {out}")
            print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")


main()

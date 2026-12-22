#!/usr/bin/env python3
"""zdatobot.py - turn an article (URL, .html or .txt) into a printable A5 zine booklet on A4 or US Letter sheets.

    python zdatobot.py                   # choose from the files in ./input
    python zdatobot.py saved-page.html   # a file in ./input
    python zdatobot.py https://example.org/article
    python zdatobot.py notes.txt -y      # no questions: use the default sizes and filename
    python zdatobot.py notes.txt --letter  # US Letter paper instead of A4

Put the .html and .txt files you want to read in ./input.
It shows the title, author, default font sizes and filename, and asks if you want to change them.
The PDF is saved in ./pdfs as YYYYMMDD_Title_With_Underscores.pdf.
"""
import argparse
import base64
import io
import re
import sys
import warnings
from datetime import date
from html import escape
from pathlib import Path

# trafilatura loads urllib3's optional SOCKS proxy support, which warns if PySocks isn't installed.
# We don't use it, so hide that one warning. This has to come before the import.
warnings.filterwarnings("ignore", message="SOCKS support in urllib3")

import trafilatura
from fontTools.ttLib import TTFont
from pypdf import PageObject, PdfReader, PdfWriter, Transformation
from weasyprint import HTML, URLFetcher

HERE = Path(__file__).parent
FONTS = HERE / "fonts"
LOGO = HERE / "logo.png"
IN_DIR = Path("input")
OUT_DIR = Path("pdfs")
FACES = [("Jost-Regular", 400, "normal"), ("Jost-Italic", 400, "italic"),
         ("Jost-SemiBold", 600, "normal"), ("Jost-SemiBoldItalic", 600, "italic")]

# Page geometry (mm). Two booklet pages per landscape sheet, so each page is half a sheet.
A4_PAGE = (148.5, 210)         # A5
LETTER_PAGE = (139.7, 215.9)   # 5.5 x 8.5 inches
TOP, BOTTOM, INNER, OUTER = 14, 17, 17, 12
MM = 72 / 25.4  # points per mm

# Default font sizes (pt)
DEFAULT_TEXT = 9.5     # the article text
DEFAULT_AUTHOR = 20    # the author line on the cover (bold)
TITLE_SCALE = 1.0      # the cover title is this fraction of the biggest size that fits the cover

BREAK = "<p class=brk>* * *</p>"  # scene break
BACK_LINE = "Typeset by zdatobot editions"
BACK_URL = "https://github.com/tjarnikova/zdatobot"


def set_paper(letter=False):
    """Set the paper name and page size used by the typesetting below."""
    global PAPER, PAGE_W, PAGE_H, TEXT_W, TEXT_H
    PAPER = "US Letter" if letter else "A4"
    PAGE_W, PAGE_H = LETTER_PAGE if letter else A4_PAGE
    TEXT_W, TEXT_H = PAGE_W - INNER - OUTER, PAGE_H - TOP - BOTTOM


set_paper()


# ---------------------------------------------------------------- reading the article

def load(source):
    """Return (title, author, body_html) for a URL, .html file or .txt file."""
    if re.match(r"https?://", source):
        raw = trafilatura.fetch_url(source)
        if not raw:
            sys.exit("Could not download that page. Save it as .html and pass the file instead.")
        url = source
    else:
        raw, url = Path(source).read_bytes(), None

    if source.lower().endswith(".txt"):
        return from_txt(raw.decode("utf-8", errors="replace"), Path(source).stem)

    out = trafilatura.extract(raw, output_format="html", include_formatting=True,
                              include_comments=False, favor_recall=True)
    if not out:
        sys.exit("Could not find an article in that page.")
    meta = trafilatura.extract_metadata(raw, default_url=url)
    body = re.search(r"<body>(.*)</body>", out, re.S).group(1)
    body = re.sub(r"</?(?:div|section)\b[^>]*>", "", body).strip()  # wrappers carry no meaning here
    h1 = re.match(r"\s*<h1>(.*?)</h1>", body, re.S)
    if h1:  # the title goes on the cover, not in the text
        body = body[h1.end():].strip()
    body = re.sub(r"<p>\s*(?:[-–—_*]\s*){3,}</p>", BREAK, body)  # "------" scene breaks
    body = re.sub(r"<p>\s*<strong>([^<]{1,60}?)</strong>\s*</p>",  # a short bold-only line is a heading
                  lambda m: f"<h2>{m.group(1).strip()}{'.' * m.group(1).strip().isdigit()}</h2>", body)
    title = (meta and meta.title) or (h1 and re.sub(r"<[^>]+>", "", h1.group(1))) or "Untitled"
    author = ((meta and meta.author) or "").replace("; ", ", ")
    return title, author, body


def from_txt(text, name):
    blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    title = name.replace("-", " ").replace("_", " ")
    if len(blocks) > 1 and "\n" not in blocks[0].strip() and len(blocks[0]) < 120:
        title = blocks.pop(0).strip()
    author = ""
    if blocks and re.match(r"by\s", blocks[0], re.I) and len(blocks[0]) < 80:
        author = blocks.pop(0).strip()[3:]

    def render(b):
        lines = b.strip().splitlines()
        if re.fullmatch(r"(?:[-–—_*]\s*){3,}", b.strip()):  # a line of dashes is a scene break
            return BREAK
        if all(re.match(r"\s*[-*•]\s", l) for l in lines):  # a bullet list
            items = [re.sub(r"^\s*[-*•]\s+", "", l) for l in lines]
            return "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"
        return f"<p>{escape(' '.join(b.split()))}</p>"  # re-join hard-wrapped lines

    return title, author, "".join(render(b) for b in blocks)


# ---------------------------------------------------------------- typesetting

def font_faces():
    return "".join(
        f"@font-face{{font-family:Jost;font-weight:{w};font-style:{s};"
        f"src:url(data:font/ttf;base64,{base64.b64encode((FONTS / (n + '.ttf')).read_bytes()).decode()})}}"
        for n, w, s in FACES)


def fit_title(title, width_pt, height_pt, lo=16, hi=110):
    """Largest title size (pt) that keeps whole words on a line and fits the box on one page."""
    font = TTFont(FONTS / "Jost-SemiBold.ttf")
    cmap, hmtx, upem = font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm
    em = lambda s: sum(hmtx[cmap.get(ord(c), cmap[ord("n")])][0] for c in s) / upem
    words = title.upper().split() or ["UNTITLED"]
    space = em(" ")
    width_pt *= 0.97  # safety margin (kerning etc.)
    size = min(hi, width_pt / max(em(w) for w in words))
    while size > lo:
        lines, cur = 1, 0.0
        for w in words:
            if cur and cur + space + em(w) > width_pt / size:
                lines, cur = lines + 1, em(w)
            else:
                cur += (space if cur else 0) + em(w)
        if lines * size <= height_pt:  # line-height is 1
            break
        size -= 0.5
    return round(max(size, lo), 1)


def title_max(title, author_pt):
    """Biggest title size (pt) that fits the cover, leaving room for the author line."""
    title_h = TEXT_H - 1 - 14 - author_pt / MM
    return fit_title(title, TEXT_W * MM, title_h * MM)


def render(html, css):
    # data: only - the page can't pull in anything from the network or disk
    return HTML(string=f"<style>{font_faces()}{css}</style>{html}",
                url_fetcher=URLFetcher(allowed_protocols=["data"])).write_pdf()


def typeset(title, author, body, title_pt, author_pt, text_pt):
    """Cover + article -> PDF of single booklet pages (bytes)."""
    cover_h = TEXT_H - 1  # a hair under the page so the cover never spills onto a second page
    css = f"""
    @page {{ size: {PAGE_W}mm {PAGE_H}mm; margin: {TOP}mm {OUTER}mm {BOTTOM}mm {INNER}mm;
             @bottom-center {{ content: counter(page); font: 8pt Jost }} }}
    @page :left {{ margin-left: {OUTER}mm; margin-right: {INNER}mm }}
    @page :first {{ @bottom-center {{ content: none }} }}
    html {{ font: {text_pt:g}pt/1.5 Jost, sans-serif; hyphens: manual }}
    body {{ margin: 0 }}
    p {{ margin: 0 0 .75em; orphans: 3; widows: 3 }}
    .cover {{ height: {cover_h}mm; break-after: page; position: relative }}
    .cover h1 {{ font: 600 {title_pt:g}pt/1 Jost; text-transform: uppercase; margin: 0; overflow-wrap: break-word }}
    .cover .by {{ position: absolute; left: 0; right: 0; bottom: 0; font-size: {author_pt:g}pt; font-weight: 600; line-height: 1.2;
                  text-align: right; text-transform: uppercase; letter-spacing: .12em; margin: 0 }}
    article h1, article h2 {{ font-size: 1.2em; font-weight: 600; margin: 1.6em 0 .6em; break-after: avoid }}
    article > :first-child {{ margin-top: 0 }}
    .brk {{ text-align: center; letter-spacing: .3em; margin: 1.2em 0; break-after: avoid }}
    article h3, article h4 {{ font-size: 1em; font-weight: 600; margin: 1.2em 0 .4em; break-after: avoid }}
    blockquote {{ margin: 0 0 .75em 1em; font-style: italic }}
    ul, ol {{ margin: 0 0 .75em; padding-left: 1.4em }}
    pre, code {{ font-family: monospace; font-size: .8em; line-height: 1.4 }}
    pre {{ white-space: pre-wrap; margin: 0 0 .75em }} pre code {{ font-size: 1em }}
    table {{ border-collapse: collapse; font-size: .85em; margin-bottom: .75em }}
    td, th {{ border-bottom: .5pt solid #000; padding: .2em .5em .2em 0; text-align: left }}
    """
    cover = f"<div class=cover><h1>{escape(title)}</h1>{f'<p class=by>{escape(author)}</p>' if author else ''}</div>"
    return render(cover + f"<article>{body}</article>", css)


def back_cover():
    """Back cover -> one-page PDF (bytes). The logo is skipped if logo.png is missing."""
    logo = ""
    if LOGO.exists():
        logo = f"<img src='data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}'>"
    css = f"""
    @page {{ size: {PAGE_W}mm {PAGE_H}mm; margin: {TOP}mm {INNER}mm {BOTTOM}mm {OUTER}mm }}  /* a left-hand page */
    html {{ font: 9pt/1.4 Jost, sans-serif }}
    body {{ margin: 0 }}
    .back {{ height: {TEXT_H - 1}mm; position: relative }}
    .back div {{ position: absolute; left: 0; bottom: 0 }}
    .back img {{ display: block; height: 20mm; margin-bottom: 5mm }}
    .back p {{ margin: 0 }}
    .back .url {{ font: 8pt monospace; margin-top: 1mm }}
    """
    return render(f"<div class=back><div>{logo}<p>{escape(BACK_LINE)}</p>"
                  f"<p class=url>{escape(BACK_URL)}</p></div></div>", css)


def impose(pdf_bytes, back_bytes):
    """Reorder the pages onto landscape sheets for a folded, saddle-stitched booklet.
    The back cover is always the very last page, after any blank padding pages."""
    src = PdfReader(io.BytesIO(pdf_bytes))
    w, h = float(src.pages[0].mediabox.width), float(src.pages[0].mediabox.height)
    pages = list(src.pages)
    pad = -(len(pages) + 1) % 4  # blanks so the total is a multiple of 4
    order = pages + [None] * pad + [PdfReader(io.BytesIO(back_bytes)).pages[0]]
    n, out = len(order), PdfWriter()
    for i in range(n // 4):
        front = (order[n - 1 - 2 * i], order[2 * i])
        back = (order[2 * i + 1], order[n - 2 - 2 * i])
        for left, right in (front, back):
            sheet = PageObject.create_blank_page(width=2 * w, height=h)
            for page, x in ((left, 0), (right, w)):
                if page is not None:
                    sheet.merge_transformed_page(page, Transformation().translate(x, 0))
            out.add_page(sheet)
    return out, n, n // 4


# ---------------------------------------------------------------- the command line

def default_filename(title):
    slug = re.sub(r"\W+", "_", title).strip("_")[:80].strip("_") or "zine"
    suffix = "_letter" if PAPER == "US Letter" else ""  # so it doesn't replace the A4 one
    return f"{date.today():%Y%m%d}_{slug}{suffix}.pdf"


def clean_filename(s):
    s = re.sub(r"\s+", "_", Path(s.strip()).name)  # a name only: the file always stays in ./pdfs
    return s if not s or s.lower().endswith(".pdf") else s + ".pdf"


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def find_source(arg):
    """A URL as it is; a file name is looked for as given, then in ./input; no name: choose from ./input."""
    if arg and re.match(r"https?://", arg):
        return arg
    if arg:
        for p in (Path(arg), IN_DIR / arg):
            if p.is_file():
                return str(p)
        sys.exit(f"Could not find {arg} (looked here and in ./{IN_DIR}).")
    files = sorted(p for p in IN_DIR.glob("*") if p.suffix.lower() in (".html", ".htm", ".txt"))
    if not files:
        sys.exit(f"Nothing to read. Put .html or .txt files in ./{IN_DIR}, or give a URL.")
    print(f"Files in ./{IN_DIR}:")
    for i, p in enumerate(files, 1):
        print(f"  {i}. {p.name}")
    while True:
        try:
            s = input("Which one? Type its number: ").strip()
        except EOFError:
            sys.exit("No file chosen.")
        if s.isdigit() and 1 <= int(s) <= len(files):
            return str(files[int(s) - 1])
        print("  Please type one of the numbers.")


def ask_size(label, current, lo, hi, extra=""):
    """Ask for a size in pt; return a float, or None to keep the current one."""
    while True:
        s = ask(f"New {label} size in pt{extra} (Enter keeps {current:g}): ")
        if not s:
            return None
        try:
            if lo <= float(s) <= hi:
                return float(s)
        except ValueError:
            pass
        print(f"  Please enter a number from {lo:g} to {hi:g}.")


def show(title, author, title_pt, tmax, auto, author_pt, text_pt, name):
    print("\nArticle:")
    print(f"  title         {title}")
    print(f"  author        {author or '(none)'}")
    print(f"Paper: {PAPER}")
    print("Font sizes:")
    how = "  (auto: the biggest that fits the cover)" if auto else f"  (biggest that fits: {tmax:g})"
    print(f"  title         {title_pt:g} pt{how}")
    print(f"  author        {author_pt:g} pt")
    print(f"  raw text      {text_pt:g} pt")
    print(f"The PDF will be saved as:\n  {OUT_DIR / name}" + ("   (replaces the existing file)" if (OUT_DIR / name).exists() else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="a file name (looked for in ./input) or a URL; leave out to choose from ./input")
    ap.add_argument("-y", "--yes", action="store_true", help="no questions: use the defaults")
    ap.add_argument("--letter", action="store_true", help="make it for US Letter paper instead of A4")
    args = ap.parse_args()
    set_paper(args.letter)

    title, author, body = load(find_source(args.source))
    text_pt, author_pt, title_pt = DEFAULT_TEXT, DEFAULT_AUTHOR, None  # title None = automatic
    name = default_filename(title)
    renamed = False  # once you choose a filename, editing the title leaves it alone

    while True:
        tmax = title_max(title, author_pt)
        auto = title_pt is None
        shown_title_pt = round(TITLE_SCALE * tmax, 1) if auto else min(title_pt, tmax)
        show(title, author, shown_title_pt, tmax, auto, author_pt, text_pt, name)
        if args.yes:
            break
        choice = ask("\nChange something? title (et), author (ea), title size (t), author size (a), "
                     "raw text size (r), filename (f), or press Enter to make the PDF: ").lower()
        if not choice:
            break
        if choice == "et":
            title = ask(f"Current title: {title}\nNew title (Enter keeps it): ") or title
            if not renamed:
                name = default_filename(title)
        elif choice == "ea":
            new = ask(f"Current author: {author or '(none)'}\nNew author (Enter keeps it, - removes it): ")
            author = "" if new == "-" else new or author
        elif choice == "t":
            v = ask_size("title", shown_title_pt, 8, 200, f"; at most {tmax:g} fits")
            if v is not None:
                title_pt = min(v, tmax)
                if v > tmax:
                    print(f"  That is too big for the cover, so it is {tmax:g} pt.")
        elif choice == "a":
            author_pt = ask_size("author", author_pt, 6, 30) or author_pt
        elif choice == "r":
            text_pt = ask_size("raw text", text_pt, 6, 16) or text_pt
        elif choice == "f":
            new = clean_filename(ask("New filename (it is saved in ./pdfs): "))
            if new:
                name, renamed = new, True
        else:
            print("  Please type et, ea, t, a, r or f.")

    writer, pages, sheets = impose(typeset(title, author, body, shown_title_pt, author_pt, text_pt), back_cover())
    OUT_DIR.mkdir(exist_ok=True)
    with open(OUT_DIR / name, "wb") as f:
        writer.write(f)
    print(f"\nSaved {OUT_DIR / name}: {pages} pages on {sheets} sheet{'s' * (sheets != 1)} of {PAPER}.")
    print("Print double-sided (flip on short edge), then fold in half.")


if __name__ == "__main__":
    main()

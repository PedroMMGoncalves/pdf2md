#!/usr/bin/env python3
"""
PDF/DOCX to Markdown Converter -- Self-contained, single file
PanAfGeo+ Training Tool | LNEG / 41 Norte

USAGE:  python pdf2md.py   (or double-click START.bat on Windows)

First run installs its own dependencies. Requires Python 3.9+, nothing else.
To share: copy this single .py file. Nothing else needed.

For offline/air-gapped use, drop matching wheels into _dev/wheels/ alongside
this file; see README for details.

License: MIT -- see https://github.com/PedroMMGoncalves/pdf2md
"""

# ── Bootstrap ──────────────────────────────────────────────────────────────────
import sys, subprocess, importlib.util, os

DEPS = {
    "streamlit":   "streamlit>=1.32",
    "pymupdf4llm": "pymupdf4llm>=0.0.17",
    "pymupdf":     "pymupdf>=1.24",
    "mammoth":     "mammoth>=1.6",
    "markdownify": "markdownify>=0.11",
}

def _ensure_deps():
    missing = [pkg for mod, pkg in DEPS.items()
               if not importlib.util.find_spec(mod)]
    if not missing:
        return

    print("\n[pdf2md] First run -- installing dependencies...")
    for p in missing:
        print(f"  -> {p}")

    here   = os.path.dirname(os.path.abspath(__file__))
    dev    = os.path.join(here, "_dev")
    wheels = os.path.join(dev, "wheels")
    common = ["--quiet", "--no-warn-script-location", "--disable-pip-version-check"]

    my_tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    dev_ok = False
    if os.path.isdir(wheels):
        try:
            with open(os.path.join(dev, "MANIFEST.txt"), encoding="utf-8") as f:
                kv = dict(ln.strip().split("=", 1) for ln in f if "=" in ln)
            dev_ok = kv.get("python_tag") == my_tag and kv.get("platform") == "win_amd64"
            if not dev_ok:
                print(f"[pdf2md] _dev built for {kv.get('python_tag')}/{kv.get('platform')}, "
                      f"running {my_tag}. Skipping offline install.")
        except FileNotFoundError:
            pass

    if dev_ok:
        print("[pdf2md] Installing from _dev/wheels (offline) ...")
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", *missing,
             "--no-index", "--find-links", wheels, *common],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if proc.returncode == 0:
            print("[pdf2md] Ready (offline).\n")
            return
        tail = "\n".join(proc.stderr.strip().splitlines()[-5:])
        print("[pdf2md] Offline install failed, falling back to PyPI.")
        if tail:
            print(f"[pdf2md] pip said:\n{tail}")

    args = [sys.executable, "-m", "pip", "install", *missing, *common]
    if os.path.isdir(wheels):
        args += ["--find-links", wheels]
    subprocess.check_call(args)
    print("[pdf2md] Ready.\n")

def _in_streamlit():
    import logging, warnings
    _prev = logging.root.manager.disable
    logging.disable(logging.WARNING)
    warnings.filterwarnings("ignore")
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        result = get_script_run_ctx() is not None
    except Exception:
        result = False
    logging.disable(_prev)
    return result

if __name__ == "__main__" and not _in_streamlit():
    _ensure_deps()
    subprocess.run([
        sys.executable, "-m", "streamlit", "run", os.path.abspath(__file__),
        "--server.headless",          "false",
        "--browser.gatherUsageStats", "false",
        "--server.port",              "8501",
        "--theme.base",               "dark",
    ])
    sys.exit()


# ── Imports (only reached inside Streamlit context) ────────────────────────────
import streamlit as st
import pymupdf4llm
import fitz
import mammoth
from markdownify import markdownify as html2md
import tempfile, pathlib, zipfile, io, re, time, shutil, html as _html

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="pdf2md | PanAfGeo+",
    page_icon="🪨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── CSS: mirrors PanAfGeo+ UAV Checklist visual identity ──────────────────────
st.markdown("""
<style>
:root {
    --bg:       #0d1117;
    --bg2:      #131920;
    --bg3:      #1a2332;
    --border:   #1e2d3d;
    --yellow:   #f0a500;
    --cyan:     #00e5cc;
    --red:      #ff4455;
    --green:    #00cc88;
    --text:     #c8d0d9;
    --dim:      #5a7080;
    --font:     'Courier New', Courier, monospace;
}

html, body, [class*="css"] { font-family: var(--font); background: var(--bg); color: var(--text); }
.stApp                      { background: var(--bg); }
.block-container            { padding: 0 !important; max-width: 1400px !important; margin: 0 auto !important; }
#MainMenu, footer, header   { visibility: hidden; }

/* Responsive scaling */
@media (min-width: 1800px) {
    :root { font-size: 15px; }
}
@media (min-width: 2400px) {
    :root { font-size: 16px; }
    .block-container { max-width: 1600px !important; }
}
@media (max-width: 900px) {
    :root { font-size: 13px; }
    .block-container { max-width: 100% !important; }
    .topbar { padding: 0.4rem 1rem; }
    .sec { padding: 0.35rem 1rem; }
    .metrics { flex-wrap: wrap; }
    .mc { min-width: 45%; }
    .frow { flex-wrap: wrap; gap: 0.75rem; padding: 0.5rem 1rem; }
}

/* Top bar */
.topbar {
    display: flex; align-items: center; justify-content: space-between;
    background: var(--bg2); border-bottom: 2px solid var(--yellow);
    padding: 0.6rem 2rem; position: sticky; top: 0; z-index: 100;
    max-width: 1400px; margin: 0 auto;
}
@media (min-width: 2400px) { .topbar { max-width: 1600px; } }
.topbar-left  { display: flex; align-items: center; gap: 0.75rem; }
.topbar-bar   { width: 4px; height: 32px; background: var(--yellow); border-radius: 2px; }
.topbar-sub   { font-size: 0.65rem; color: var(--yellow); letter-spacing: 3px; text-transform: uppercase; }
.topbar-title { font-size: 1.05rem; font-weight: 700; color: #fff; letter-spacing: 4px; text-transform: uppercase; }
.topbar-meta  { font-size: 0.6rem; color: var(--dim); text-align: right; letter-spacing: 1px; line-height: 1.9; text-transform: uppercase; }

/* Section headers */
.sec {
    display: flex; align-items: center; gap: 0.6rem;
    padding: 0.45rem 2rem; background: var(--bg3);
    border-top: 1px solid var(--border); border-bottom: 1px solid var(--border);
    margin-top: 0.75rem;
}
.sec-dot   { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.sec-sub   { font-size: 0.6rem; letter-spacing: 3px; text-transform: uppercase; color: var(--dim); }
.sec-title { font-size: 0.85rem; font-weight: 700; letter-spacing: 3px; text-transform: uppercase; }

/* Metrics */
.metrics { display: flex; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
.mc {
    flex: 1; padding: 1rem 2rem; border-right: 1px solid var(--border);
    display: flex; flex-direction: column; gap: 0.2rem;
    min-width: 120px;
}
.mc:last-child { border-right: none; }
.mc-label { font-size: 0.58rem; letter-spacing: 3px; text-transform: uppercase; color: var(--dim); }
.mc-value { font-size: 1.55rem; font-weight: 700; line-height: 1; color: #fff; }
.mc-value.y { color: var(--yellow); }
.mc-value.g { color: var(--green); }
.mc-value.r { color: var(--red); }
.mc-value.c { color: var(--cyan); }

/* File row header */
.frow {
    display: flex; align-items: center; gap: 1.5rem;
    padding: 0.7rem 2rem; background: var(--bg2);
    border-bottom: 1px solid var(--border); margin-top: 2px;
}
.frow-name { font-size: 0.82rem; font-weight: 700; color: #fff; flex: 1; letter-spacing: 1px; word-break: break-all; }
.frow-stats { display: flex; gap: 2rem; flex-shrink: 0; }
.fstat { text-align: center; }
.fstat-l { font-size: 0.55rem; letter-spacing: 2px; text-transform: uppercase; color: var(--dim); }
.fstat-v { font-size: 0.8rem; font-weight: 700; color: var(--text); }

/* Badges */
.badge { font-size: 0.58rem; font-weight: 700; letter-spacing: 2px; padding: 0.2rem 0.55rem; border-radius: 2px; text-transform: uppercase; flex-shrink: 0; }
.ok   { background: rgba(0,204,136,.15); color: var(--green); border: 1px solid var(--green); }
.warn { background: rgba(240,165,0,.15);  color: var(--yellow); border: 1px solid var(--yellow); }
.fail { background: var(--red); color: #fff; border: 1px solid var(--red); }

/* Issue rows */
.issue {
    display: flex; gap: 0.75rem; align-items: flex-start;
    padding: 0.45rem 2rem; font-size: 0.76rem; line-height: 1.6;
    margin: 1px 0;
}
.issue.w { background: rgba(240,165,0,.06); border-left: 3px solid var(--yellow); color: #c8a04a; }
.issue.f { background: rgba(255,68,85,.06); border-left: 3px solid var(--red);    color: #c86070; }

/* Download button */
.stDownloadButton > button {
    background: var(--bg3) !important; color: var(--yellow) !important;
    border: 1px solid var(--yellow) !important; border-radius: 2px !important;
    font-family: var(--font) !important; font-size: 0.72rem !important;
    letter-spacing: 2px !important; text-transform: uppercase !important;
    padding: 0.4rem 1.2rem !important;
}
.stDownloadButton > button:hover { background: rgba(240,165,0,.1) !important; }

/* Expander */
div[data-testid="stExpander"] {
    background: var(--bg2) !important; border: 1px solid var(--border) !important;
    border-radius: 2px !important; margin: 0.25rem 2rem !important;
}

/* File uploader */
div[data-testid="stFileUploader"] {
    background: var(--bg2); border: 1px dashed var(--border); border-radius: 4px; padding: 0.5rem;
}
div[data-testid="stFileUploader"] small,
div[data-testid="stFileUploader"] p,
div[data-testid="stFileUploader"] span:not([data-testid="stIconMaterial"]) {
    font-family: var(--font) !important;
}
/* Protect the upload button icon from monospace override */
div[data-testid="stFileUploader"] button span[data-testid="stIconMaterial"] {
    font-family: 'Material Symbols Rounded' !important;
}

/* Select box styling */
div[data-testid="stSelectbox"] {
    max-width: 400px;
}

/* Footer */
.foot {
    border-top: 1px solid var(--border); padding: 0.6rem 2rem;
    font-size: 0.6rem; color: var(--dim); letter-spacing: 1px;
    display: flex; justify-content: space-between; margin-top: 2rem;
}

/* Spacing util */
.gap { height: 0.6rem; }

/* ── Chunk cards ── */
.chunk-grid {
    display: flex; flex-direction: column; gap: 0.4rem;
    padding: 0.75rem 2rem 1rem 2rem;
}
.chunk-card {
    background: var(--bg3); border: 1px solid var(--border);
    border-radius: 3px; overflow: hidden;
}
.chunk-card.split { border-color: var(--red); }
.chunk-card.coord { border-color: var(--yellow); }
.chunk-head {
    display: flex; align-items: center; gap: 1rem;
    padding: 0.4rem 0.85rem; background: var(--bg2);
    border-bottom: 1px solid var(--border);
}
.chunk-num   { font-size: 0.65rem; font-weight: 700; color: var(--dim); letter-spacing: 2px; min-width: 4rem; }
.chunk-tok   { font-size: 0.65rem; color: var(--dim); letter-spacing: 1px; flex: 1; }
.chunk-warn  { display: flex; gap: 0.4rem; }
.chunk-body  {
    padding: 0.65rem 0.85rem; font-size: 0.75rem; color: #8a9ab0;
    line-height: 1.7; white-space: pre-wrap; word-break: break-word;
    max-height: 120px; overflow: hidden; position: relative;
}
.chunk-body::after {
    content: ''; position: absolute; bottom: 0; left: 0; right: 0;
    height: 30px; background: linear-gradient(transparent, var(--bg3));
}
.chunk-summary {
    padding: 0.5rem 2rem; font-size: 0.7rem; color: var(--dim);
    letter-spacing: 1px; border-bottom: 1px solid var(--border);
    display: flex; gap: 2rem; align-items: center;
}
.chunk-summary b { color: var(--text); }
</style>
""", unsafe_allow_html=True)


# ── Tesseract OCR detection ───────────────────────────────────────────────────

def _find_tesseract() -> dict | None:
    """Locate Tesseract OCR binary. Returns {"path":..., "tessdata":...} or None."""
    candidates = []
    found = shutil.which("tesseract")
    if found:
        candidates.append(found)
    if sys.platform == "win32":
        for prog in [os.environ.get("PROGRAMFILES", ""),
                     os.environ.get("PROGRAMFILES(X86)", "")]:
            if prog:
                candidates.append(os.path.join(prog, "Tesseract-OCR", "tesseract.exe"))
    else:
        candidates.extend(["/usr/bin/tesseract", "/usr/local/bin/tesseract"])
    for path in candidates:
        if os.path.isfile(path):
            tessdata = os.path.join(os.path.dirname(path), "tessdata")
            # Don't set TESSDATA_PREFIX here -- pymupdf4llm would auto-enable
            # OCR for all pages. We set it only when the user enables OCR.
            return {"path": path, "tessdata": tessdata}
    return None

TESSERACT = _find_tesseract()


def _is_scanned_page(page) -> bool:
    """Heuristic: page has <30 words of text but images covering >80% of area."""
    text = page.get_text().strip()
    if len(text.split()) > 30:
        return False
    images = page.get_images(full=True)
    if not images:
        return False
    page_area = page.rect.width * page.rect.height
    if page_area == 0:
        return False
    img_area = 0
    for img in images:
        try:
            bbox = page.get_image_bbox(img)
            img_area += bbox.width * bbox.height
        except Exception:
            pass
    return img_area > 0.8 * page_area


# ── Helpers ────────────────────────────────────────────────────────────────────

def repair_hyphenation(md: str) -> tuple[str, int]:
    """Rejoin words broken by end-of-line hyphenation (e.g. geo-\\nlogia -> geologia).
    Only matches lowercase letters to avoid breaking URLs, filenames, or chemical formulas."""
    fixed, count = re.subn(r'(?<![/:.])([a-z]{2,})-\n([a-z]{2,})', r'\1\2\n', md)
    return fixed, count


def normalize_unicode(md: str) -> tuple[str, int]:
    """Normalize typographic Unicode characters to ASCII equivalents.

    Small LLMs tokenize smart quotes, en dashes, and curly apostrophes
    as multi-byte rare tokens. Replacing them with plain ASCII saves tokens
    and improves tokenization consistency.

    Returns (normalized_md, replacements_count).
    """
    replacements = {
        "\u201c": '"',   # " left double quote
        "\u201d": '"',   # " right double quote
        "\u2018": "'",   # ' left single quote
        "\u2019": "'",   # ' right single quote (also used as minute symbol)
        "\u2013": "-",   # – en dash
        "\u2014": "-",   # — em dash
        "\u2026": "...", # … ellipsis
        "\u00a0": " ",   # non-breaking space
        "\u200b": "",    # zero-width space
        "\u00ad": "",    # soft hyphen
    }
    count = 0
    for old, new in replacements.items():
        n = md.count(old)
        if n:
            md = md.replace(old, new)
            count += n
    return md, count


def extract_metadata(pdf_bytes: bytes) -> dict:
    """Extract PDF metadata + heuristic title from first page font sizes."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        meta = doc.metadata or {}
        result = {
            "title": meta.get("title", ""),
            "author": meta.get("author", ""),
            "subject": meta.get("subject", ""),
            "creator": meta.get("creator", ""),
            "creation_date": meta.get("creationDate", ""),
            "page_count": len(doc),
        }
        # Heuristic title from largest font on first page
        if not result["title"] and len(doc) > 0:
            blocks = doc[0].get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
            best_size = 0
            best_text = ""
            for b in blocks:
                if b.get("type") != 0:
                    continue
                for line in b.get("lines", []):
                    for span in line.get("spans", []):
                        if span["size"] > best_size and len(span["text"].strip()) > 5:
                            best_size = span["size"]
                            best_text = span["text"].strip()
            if best_text:
                result["title_heuristic"] = best_text
    finally:
        doc.close()
    return result


def detect_bibliography(md: str) -> tuple[str, bool]:
    """
    Detect references/bibliography section and tag it with an HTML comment
    so RAG chunkers can deprioritize it.
    """
    bib_re = re.compile(
        r'^(#{1,4}\s*(?:references|bibliography|bibliografia|referências|literaturverzeichnis|works\s+cited)\s*$)',
        re.IGNORECASE | re.MULTILINE,
    )
    m = bib_re.search(md)
    if not m:
        return md, False
    pos = m.start()
    md = md[:pos] + "<!-- bibliography-start -->\n" + md[pos:]
    return md, True


def extract_key_data(md: str) -> tuple[str, dict]:
    """
    Extract key data points from prose paragraphs for RAG retrieval.

    Scans the document for paragraphs containing both a recurring identifier
    (auto-detected) and a numeric measurement with units. Extracts relevant
    sentences and appends them as a dense [Key Data] section.

    Fully agnostic — works for any scientific document by auto-discovering
    entity naming patterns (e.g., "Core 2", "C-1", "Station GR-12").

    Returns (modified_md, stats_dict).
    """
    from collections import Counter

    # ── Step 1: Auto-detect document identifiers ──

    # Tier A: short alphanumeric IDs (C-1, BH-15, GR-12, S-130)
    SHORT_ID_RE = re.compile(r'\b([A-Z]{1,5}[-_]?\d{1,5}[a-z]?)\b')
    all_short = SHORT_ID_RE.findall(md)
    # Group by letter prefix, keep prefixes with 3+ distinct suffixes
    prefix_groups = {}
    for sid in all_short:
        prefix = re.match(r'^([A-Z]+)', sid)
        if prefix:
            prefix_groups.setdefault(prefix.group(1), set()).add(sid)
    short_ids = set()
    for prefix, ids in prefix_groups.items():
        if len(ids) >= 3:
            short_ids |= ids

    # Tier B: expanded forms — "Core 2", "Station GR-12", etc.
    # Auto-detect: find capitalized words that precede numbers 3+ times
    EXPANDED_RE = re.compile(r'\b([A-Z][a-z]{2,})\s+(\d+[a-z]?)\b')
    expanded_matches = EXPANDED_RE.findall(md)
    prefix_word_counts = Counter(word for word, _ in expanded_matches)
    entity_prefixes = {word for word, cnt in prefix_word_counts.items() if cnt >= 3}
    # Also detect "Core C-1" style (word + short ID)
    EXPANDED_ID_RE = re.compile(
        r'\b([A-Z][a-z]{2,})\s+([A-Z]{1,5}[-_]?\d{1,5}[a-z]?)\b'
    )
    for word, sid in EXPANDED_ID_RE.findall(md):
        if sid in short_ids:
            entity_prefixes.add(word)

    # Build combined ID pattern for paragraph scanning
    all_ids = short_ids.copy()
    # Add expanded forms as matchable IDs
    expanded_id_set = set()
    for word in entity_prefixes:
        for match in re.finditer(
            rf'\b{re.escape(word)}\s+(\d+[a-z]?)\b', md, re.IGNORECASE
        ):
            expanded_id_set.add(f"{word} {match.group(1)}")
        for match in re.finditer(
            rf'\b{re.escape(word)}\s+([A-Z]{{1,5}}[-_]?\d{{1,5}}[a-z]?)\b', md
        ):
            expanded_id_set.add(f"{word} {match.group(1)}")

    if not all_ids and not expanded_id_set:
        return md, {"key_data_points": 0, "identifiers_detected": 0}

    # ── Step 2: Measurement pattern ──
    MEAS_RE = re.compile(
        r'\b\d+\.?\d*\s*'
        r'(?:m\b|km\b|cm\b|mm\b|°C|°F|‰|%|kg\b|g\b|mg\b|'
        r'ml\b|mL\b|L\b|yr\b|years?\b|Ma\b|ka\b|BP\b|'
        r'mS/cm|ppm\b|ppb\b|tons?\b|metres?\b|meters?\b|'
        r'm/yr|mm/yr|cm/yr)',
        re.IGNORECASE
    )

    # ── Step 3: Paragraph-level detection, sentence-level extraction ──
    SENT_SPLIT = re.compile(r'(?<=[.!?])\s+(?=[A-Z])')
    SKIP_STARTS = ('|', '#', '[Table', '[Section', '[Key', '[Document', '---', '**Figure', '**Table')
    LINEARIZED_RE = re.compile(r'^(?:The\s+)?\w[\w\s\[\]°/%-]*(?:\s+is\s+|\s+of\s+).+\.\s*$')

    # Track current section heading
    heading_re = re.compile(r'^#{1,4}\s+(.+)')
    current_section = ""
    paragraphs = []  # (text, section)

    # Split into paragraphs and tag with section
    for block in re.split(r'\n\n+', md):
        block = block.strip()
        if not block:
            continue
        # Update section tracking
        hm = heading_re.match(block)
        if hm:
            current_section = hm.group(1).replace("**", "").replace("_", "").strip()
            continue
        paragraphs.append((block, current_section))

    key_entries = []
    seen = set()

    for para, section in paragraphs:
        # Skip non-prose
        if any(para.startswith(s) for s in SKIP_STARTS):
            continue
        # Skip linearized table output
        if len(para) < 200 and LINEARIZED_RE.match(para):
            continue
        # Skip very short or very long paragraphs
        if len(para) < 40 or len(para) > 3000:
            continue

        # Check for identifiers
        has_short_id = any(sid in para for sid in all_ids)
        has_expanded_id = any(eid.lower() in para.lower() for eid in expanded_id_set)
        has_id = has_short_id or has_expanded_id

        # Check for measurements
        has_meas = bool(MEAS_RE.search(para))

        if not (has_id and has_meas):
            continue

        # Split into sentences, extract only relevant ones
        sentences = SENT_SPLIT.split(para)
        relevant = []
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            sent_has_id = (
                any(sid in sent for sid in all_ids)
                or any(eid.lower() in sent.lower() for eid in expanded_id_set)
            )
            sent_has_meas = bool(MEAS_RE.search(sent))
            if sent_has_id or sent_has_meas:
                relevant.append(sent)

        if not relevant:
            continue

        # Join and truncate
        entry = " ".join(relevant)
        if len(entry) > 300:
            entry = entry[:297] + "..."

        # Deduplicate by first 80 chars
        key = entry[:80]
        if key in seen:
            continue
        seen.add(key)

        section_tag = f"({section})" if section else ""
        key_entries.append(f"- {entry} {section_tag}".strip())

        if len(key_entries) >= 25:
            break

    if not key_entries:
        return md, {
            "key_data_points": 0,
            "identifiers_detected": len(all_ids) + len(expanded_id_set),
        }

    # ── Step 4: Build and insert Key Data section ──
    key_data_block = "\n\n[Key Data]\n" + "\n".join(key_entries) + "\n"

    bib_marker = "<!-- bibliography-start -->"
    if bib_marker in md:
        md = md.replace(bib_marker, key_data_block + "\n" + bib_marker)
    else:
        md += key_data_block

    return md, {
        "key_data_points": len(key_entries),
        "identifiers_detected": len(all_ids) + len(expanded_id_set),
    }


def clean_markdown(md: str) -> tuple[str, dict]:
    """
    Remove noise from PDF-to-Markdown conversion that has no semantic value
    for the LLM but consumes context tokens.

    Returns (cleaned_md, stats) where stats has keys:
        lines_removed, images_removed, headers_removed, page_numbers_removed,
        original_lines, cleaned_lines
    """
    lines = md.splitlines()
    original_count = len(lines)

    # -- Pass 0: clean <br> tags inside table cells --
    br_re = re.compile(r'<br\s*/?>', re.IGNORECASE)
    br_cleaned = 0
    for idx, line in enumerate(lines):
        if line.strip().startswith("|") and br_re.search(line):
            lines[idx] = re.sub(r'\s*<br\s*/?>\s*', ' ', line, flags=re.IGNORECASE)
            lines[idx] = re.sub(r'  +', ' ', lines[idx])
            br_cleaned += 1

    # -- Pass 1: remove image placeholders --
    img_re = re.compile(r'==>.*?intentionally omitted.*?<==', re.IGNORECASE)
    images_removed = 0
    kept = []
    for line in lines:
        if img_re.search(line):
            images_removed += 1
        else:
            kept.append(line)
    lines = kept

    # -- Pass 1b: remove picture text blocks (OCR noise from figures) --
    picture_removed = 0
    in_picture = False
    kept = []
    for line in lines:
        if re.search(r'-{3,}\s*Start of picture text\s*-{3,}', line, re.IGNORECASE):
            in_picture = True
            picture_removed += 1
            continue
        if re.search(r'-{3,}\s*End of picture text\s*-{3,}', line, re.IGNORECASE):
            in_picture = False
            continue
        if not in_picture:
            kept.append(line)
    lines = kept

    # -- Pass 2: detect repeated short lines (running headers from PDF pages) --
    from collections import Counter
    short_lines = [l.strip() for l in lines
                   if l.strip()
                   and len(l.split()) <= 8
                   and not l.strip().startswith("|")
                   and not l.strip().startswith("#")
                   and not re.match(r'\*\*Table\s+\d+', l.strip())
                   and not re.search(r'\b-?\d{1,3}\.\d{3,}\b|\b\d{1,3}[°]\s*\d{1,2}[\'′]', l)]
    counts = Counter(short_lines)
    repeated = {text for text, cnt in counts.items() if cnt > 2}

    headers_removed = 0
    kept = []
    for line in lines:
        if line.strip() in repeated:
            headers_removed += 1
        else:
            kept.append(line)
    lines = kept

    # -- Pass 3: remove standalone page numbers --
    page_re = re.compile(r'^\s*\d{1,3}\s*$')
    page_numbers_removed = 0
    kept = []
    for line in lines:
        if page_re.match(line):
            page_numbers_removed += 1
        else:
            kept.append(line)
    lines = kept

    # -- Collapse runs of >2 blank lines into 2 --
    cleaned = "\n".join(lines)
    cleaned = re.sub(r'\n{4,}', '\n\n\n', cleaned)

    stats = {
        "lines_removed": images_removed + headers_removed + page_numbers_removed + picture_removed,
        "images_removed": images_removed,
        "picture_blocks_removed": picture_removed,
        "headers_removed": headers_removed,
        "page_numbers_removed": page_numbers_removed,
        "br_cleaned": br_cleaned,
        "original_lines": original_count,
        "cleaned_lines": len(cleaned.splitlines()),
    }
    return cleaned, stats


def strip_formatting(md: str) -> str:
    """Strip bold/italic markers from non-heading lines to save tokens.
    Small LLMs don't render markdown -- **bold** is 4 wasted chars."""
    lines = md.splitlines()
    result = []
    for line in lines:
        if not line.strip().startswith("#"):
            line = re.sub(r'\*\*(.+?)\*\*', r'\1', line)
            line = re.sub(r'(?<!\w)_(.+?)_(?!\w)', r'\1', line)
        result.append(line)
    return "\n".join(result)


def expand_abbreviations(md: str) -> tuple[str, int]:
    """Detect abbreviation definitions and expand subsequent uses.

    Finds patterns like "Rock Quality Designation (RQD)" and expands later
    solo occurrences of "RQD" to "Rock Quality Designation (RQD)".
    Improves retrieval by small embedding models that match on full words
    but fail on abbreviations.

    Returns (modified_md, abbreviations_expanded).
    """
    # Step 1: Find definitions -- "Full Name (ABBR)" pattern
    DEF_RE = re.compile(
        r'((?:[A-Z][a-z]+\s+){1,5})'   # 1-5 capitalized words
        r'\(([A-Z]{2,6})\)'             # (ABBR) -- 2-6 uppercase letters
    )
    glossary = {}
    for m in DEF_RE.finditer(md):
        full_name = m.group(1).strip()
        abbr = m.group(2)
        if abbr not in glossary:
            glossary[abbr] = full_name

    if not glossary:
        return md, 0

    # Step 2: Count occurrences -- only expand if abbreviation appears 2+ times
    expanded_count = 0
    for abbr, full_name in list(glossary.items()):
        # Count solo occurrences (not already preceded by full name)
        solo_re = re.compile(
            r'(?<!' + re.escape(full_name[-1]) + r'\s\()'
            r'\b' + re.escape(abbr) + r'\b'
            r'(?!\))'
        )
        occurrences = solo_re.findall(md)
        if len(occurrences) < 2:
            del glossary[abbr]

    # Step 3: Expand solo abbreviations in prose (not in headings or tables)
    lines = md.splitlines()
    result = []
    for line in lines:
        stripped = line.strip()
        # Skip headings, tables, and context markers
        if (stripped.startswith("#") or stripped.startswith("|")
                or stripped.startswith("[Section:") or stripped.startswith("[Table")
                or stripped.startswith("[Document:") or stripped.startswith("[Key Data")):
            result.append(line)
            continue
        for abbr, full_name in glossary.items():
            # Replace solo abbreviation (not already part of "Full Name (ABBR)")
            pattern = re.compile(
                r'(?<!\()\b' + re.escape(abbr) + r'\b(?!\))'
            )
            # Only replace if this line doesn't already contain the definition
            if f"{full_name} ({abbr})" not in line:
                new_line = pattern.sub(f"{full_name} ({abbr})", line)
                if new_line != line:
                    expanded_count += new_line.count(f"{full_name} ({abbr})") - line.count(f"{full_name} ({abbr})")
                    line = new_line
        result.append(line)

    return "\n".join(result), expanded_count


def inject_table_context(md: str) -> tuple[str, int]:
    """
    Detects table titles (**Table N:** or **Table N.**) and injects the title
    as an HTML comment immediately before the first | row of the following table.

    Returns (modified_md, tables_annotated).
    """
    lines = md.splitlines()
    title_re = re.compile(r'\*\*Table\s+(\d+)[.:]\*\*\s*(.*)')

    pending_title = None
    result = []
    tables_annotated = 0

    for line in lines:
        m = title_re.search(line)
        if m:
            num = m.group(1)
            desc = m.group(2).rstrip('.').strip()
            pending_title = f"[Table {num}: {desc}]"

        if pending_title and line.strip().startswith("|"):
            result.append(pending_title)
            pending_title = None
            tables_annotated += 1

        result.append(line)

    return "\n".join(result), tables_annotated


def merge_continuation_tables(md: str) -> tuple[str, int]:
    """Merge multi-page table continuations into a single table block.

    PDFs split long tables across pages, producing patterns like:
        Table 13. Sediment sample list...
        |Header|...|
        |---|---|
        |data|...|

        Table 13. Continuation
        |Header|...|      <-- redundant header
        |---|---|
        |data|...|         <-- these rows belong to the original Table 13

    This function detects "Continuation" tables, strips their redundant
    headers, and appends their data rows to the parent table.

    Returns (modified_md, tables_merged).
    """
    CONT_RE = re.compile(
        r'^(?:\*\*)?Table\s+(\d+)[.:]\*?\*?\s*Continuation\s*$',
        re.IGNORECASE,
    )
    PARENT_RE = re.compile(
        r'^(?:\*\*)?Table\s+(\d+)[.:]\*?\*?\s+\S',
        re.IGNORECASE,
    )
    PIPE_RE = re.compile(r'^\s*\|')
    SEP_RE = re.compile(r'^[\s|:-]+$')

    lines = md.splitlines()
    # Pass 1: find parent table locations (last | row index for each table number)
    parent_end = {}  # table_num -> index of last pipe row
    i = 0
    while i < len(lines):
        m = PARENT_RE.match(lines[i])
        if m and not CONT_RE.match(lines[i]):
            table_num = m.group(1)
            # Scan forward to find the end of this table block
            j = i + 1
            last_pipe = -1
            while j < len(lines):
                if PIPE_RE.match(lines[j]):
                    last_pipe = j
                elif lines[j].strip() and not PIPE_RE.match(lines[j]):
                    break
                j += 1
            if last_pipe > 0:
                parent_end[table_num] = last_pipe
        i += 1

    # Pass 2: collect continuation data rows and mark lines for removal
    remove = set()
    insert_at = {}  # parent_last_pipe -> list of data rows to append
    i = 0
    while i < len(lines):
        m = CONT_RE.match(lines[i])
        if m:
            table_num = m.group(1)
            cont_start = i
            remove.add(i)  # remove "Table N. Continuation" line

            # Skip blanks between title and table
            j = i + 1
            while j < len(lines) and lines[j].strip() == "":
                remove.add(j)
                j += 1

            # Collect pipe rows, skip header+separator (first 2 pipe rows)
            pipe_rows = []
            while j < len(lines) and PIPE_RE.match(lines[j]):
                pipe_rows.append((j, lines[j]))
                j += 1

            if len(pipe_rows) >= 3 and SEP_RE.match(pipe_rows[1][1]):
                # Has header + separator + data: skip first 2 rows
                for idx, _ in pipe_rows[:2]:
                    remove.add(idx)
                data_rows = [row for idx, row in pipe_rows[2:]]
            elif len(pipe_rows) >= 2 and SEP_RE.match(pipe_rows[0][1]):
                # Starts with separator (no header): skip separator
                remove.add(pipe_rows[0][0])
                data_rows = [row for idx, row in pipe_rows[1:]]
            else:
                # No clear header/separator: keep all rows as data
                data_rows = [row for idx, row in pipe_rows]

            # Mark continuation data rows for removal from original position
            for idx, row in pipe_rows[2:] if len(pipe_rows) >= 3 and SEP_RE.match(pipe_rows[1][1]) else pipe_rows:
                remove.add(idx)

            # Track where to insert (at the parent table's last pipe row)
            if table_num in parent_end:
                target = parent_end[table_num]
                if target not in insert_at:
                    insert_at[target] = []
                insert_at[target].extend(data_rows)
                # Update parent_end to the new logical end
                parent_end[table_num] = target  # stays same; rows appended after

            i = j
            continue
        i += 1

    if not insert_at:
        return md, 0

    # Pass 3: rebuild the document
    result = []
    for i, line in enumerate(lines):
        if i in remove:
            continue
        result.append(line)
        if i in insert_at:
            for row in insert_at[i]:
                result.append(row)

    tables_merged = len(insert_at)
    return "\n".join(result), tables_merged


def linearize_tables(md: str) -> tuple[str, int]:
    """
    Convert Markdown tables into natural-language text for RAG retrieval.

    Four-tier strategy based on table classification:
    - SUMMARY tables (<10 data rows): compact NL text only (no raw table)
      using colon format for token efficiency with small LLMs
    - DESCRIPTIVE tables (10-30 rows): short NL summary of column headers
      and row count only, plus the original table
    - LARGE tables (>30 rows): descriptive summary, raw table dropped
    - TOC tables: dropped entirely

    Returns (modified_md, tables_linearized).
    """
    PIPE_RE = re.compile(r'^\s*\|')
    SEP_RE = re.compile(r'^[\s|:-]+$')
    BOLD_RE = re.compile(r'\*\*(.+?)\*\*')
    SKIP_VALUES = {'', '-', '—', '–'}
    SUMMARY_MAX = 10
    DESCRIPTIVE_MAX = 30

    lines = md.splitlines()
    result = []
    tables_linearized = 0
    i = 0

    while i < len(lines):
        line = lines[i]

        # Detect start of a table block
        if PIPE_RE.match(line):
            table_lines = []
            while i < len(lines) and PIPE_RE.match(lines[i]):
                table_lines.append(lines[i])
                i += 1

            skip_original = False

            # Parse table: need at least header + separator + 1 data row
            if len(table_lines) >= 3 and SEP_RE.match(table_lines[1]):
                raw_headers = [c.strip() for c in table_lines[0].split('|')]
                if raw_headers and raw_headers[0] == '':
                    raw_headers = raw_headers[1:]
                if raw_headers and raw_headers[-1] == '':
                    raw_headers = raw_headers[:-1]
                headers = [BOLD_RE.sub(r'\1', h) for h in raw_headers]

                data_rows = []
                for tl in table_lines[2:]:
                    cells = [c.strip() for c in tl.split('|')]
                    if cells and cells[0] == '':
                        cells = cells[1:]
                    if cells and cells[-1] == '':
                        cells = cells[:-1]
                    data_rows.append(cells)

                n_rows = len(data_rows)
                first_header_empty = headers[0].strip() == '' if headers else False

                # Skip TOC tables (>30% ellipsis) — drop entirely
                all_cells = [c for row in data_rows for c in row]
                ellipsis_count = sum(1 for c in all_cells if '\u2026' in c or '...' in c)
                is_toc = all_cells and ellipsis_count > len(all_cells) * 0.3
                if is_toc:
                    skip_original = True

                # Skip tables with spanning/merged headers (>50% empty header cells)
                non_empty_headers = sum(1 for h in headers if h.strip())
                is_spanning = len(headers) >= 2 and non_empty_headers < len(headers) * 0.5

                # Skip tables where headers look like data (mostly numeric values)
                # This catches page-split table fragments where a data row became the header
                NUM_RE = re.compile(r'^[\d.,\-+°\'"\s]+$')
                numeric_headers = sum(1 for h in headers if h.strip() and NUM_RE.match(h.strip()))
                is_data_as_header = (non_empty_headers >= 2
                                     and numeric_headers > non_empty_headers * 0.5)

                if (not is_toc and not is_spanning and not is_data_as_header
                        and n_rows >= 1 and len(headers) >= 2):

                    if n_rows <= SUMMARY_MAX:
                        # === SUMMARY TABLE: compact NL linearization ===
                        skip_original = True
                        if first_header_empty and len(headers) > 2:
                            # Transposed: entity-centric (one line per entity)
                            entity_names = headers[1:]
                            row_labels = []
                            for row in data_rows:
                                if row:
                                    row_labels.append(BOLD_RE.sub(r'\1', row[0]).strip())
                                else:
                                    row_labels.append("")
                            for ei, entity in enumerate(entity_names):
                                pairs = []
                                for ri, row in enumerate(data_rows):
                                    if not row or not row_labels[ri]:
                                        continue
                                    vi = ei + 1
                                    if vi < len(row):
                                        val = BOLD_RE.sub(r'\1', row[vi]).strip()
                                        if val not in SKIP_VALUES:
                                            pairs.append(
                                                f"{row_labels[ri].rstrip('.')}: {val}"
                                            )
                                if pairs:
                                    result.append(
                                        f"{entity} -- {'. '.join(pairs)}."
                                    )
                        else:
                            # Standard: row-centric (one line per row)
                            for row in data_rows:
                                if not row:
                                    continue
                                pairs = []
                                for ci, header in enumerate(headers):
                                    if ci < len(row):
                                        val = BOLD_RE.sub(r'\1', row[ci]).strip()
                                        if val not in SKIP_VALUES:
                                            pairs.append(f"{header}: {val}")
                                if pairs:
                                    result.append(". ".join(pairs) + ".")
                        tables_linearized += 1

                    elif n_rows <= DESCRIPTIVE_MAX:
                        # === DESCRIPTIVE TABLE: smart summary ===
                        clean_headers = [h for h in headers if h.strip()]
                        # Detect categorical columns (unique_vals/rows < 0.5)
                        col_summaries = []
                        DATE_RE = re.compile(r'\d{1,2}[\./]\d{1,2}[\./]\d{2,4}')
                        for ci, header in enumerate(clean_headers):
                            col_vals = []
                            for row in data_rows:
                                if ci < len(row):
                                    v = BOLD_RE.sub(r'\1', row[ci]).strip()
                                    if v and v not in SKIP_VALUES:
                                        col_vals.append(v)
                            if not col_vals:
                                continue
                            unique = list(dict.fromkeys(col_vals))
                            ratio = len(unique) / max(len(col_vals), 1)
                            # Check if date column
                            dates = [v for v in col_vals if DATE_RE.search(v)]
                            if len(dates) > len(col_vals) * 0.5:
                                col_summaries.append(
                                    f"{header} ranges from {dates[0]} to {dates[-1]}"
                                )
                            elif ratio < 0.5 and len(unique) <= 10:
                                col_summaries.append(
                                    f"{header}: {', '.join(unique)}"
                                )
                        summary = f"This table contains {n_rows} rows"
                        if col_summaries:
                            summary += ". " + ". ".join(col_summaries)
                        summary += "."
                        result.append("")
                        result.append(summary)
                        result.append("")
                        tables_linearized += 1

                    else:
                        # === LARGE TABLE (>30 rows): summary + drop raw ===
                        skip_original = True
                        clean_headers = [h for h in headers if h.strip()]
                        # Numeric range detection for key columns
                        col_ranges = []
                        for ci, header in enumerate(clean_headers[:6]):
                            nums = []
                            for row in data_rows:
                                if ci < len(row):
                                    v = BOLD_RE.sub(r'\1', row[ci]).strip()
                                    try:
                                        nums.append(float(v.replace(',', '')))
                                    except ValueError:
                                        pass
                            if len(nums) >= 3:
                                col_ranges.append(
                                    f"{header}: {min(nums):.4g}--{max(nums):.4g}"
                                )
                        summary = (
                            f"Large table with {n_rows} rows. "
                            f"Columns: {', '.join(clean_headers)}."
                        )
                        if col_ranges:
                            summary += " Ranges: " + ". ".join(col_ranges) + "."
                        result.append(summary)
                        tables_linearized += 1

            # Append original table lines (skip in RAG mode for linearized summary tables)
            if not skip_original:
                for tl in table_lines:
                    result.append(tl)
            continue

        result.append(line)
        i += 1

    return "\n".join(result), tables_linearized


def propagate_headings(md: str) -> tuple[str, int]:
    """
    Injects section-context markers at regular intervals in long sections
    so that every chunk produced by ANY chunker carries its heading identity.

    A 3B model receiving a chunk like:
        "The drilling reached 12.5m depth..."
    has no idea which borehole this refers to. After propagation:
        "[Section: 3. Field methods > 3.2 Borehole C-1 | C-2, 65 m, salinity]
         The drilling reached 12.5m depth..."

    Breadcrumbs are enriched with keywords from upcoming text to improve
    lexical matching by small embedding models.

    Returns (modified_md, injections_count).
    """
    lines = md.splitlines()
    heading_re = re.compile(r'^(#{1,4})\s+(.+)')
    KW_ID_RE = re.compile(r'\b([A-Z]{1,5}[-_]?\d{1,5}[a-z]?)\b')
    KW_MEAS_RE = re.compile(
        r'\b(\d+\.?\d*\s*(?:m|km|cm|mm|°C|‰|%)\b)', re.IGNORECASE
    )

    result = []
    headings = {}          # level -> heading text
    chars_since = 0
    injections = 0
    INTERVAL = 1200        # ~300 tokens -- matches small LLM chunk target

    def _clean_heading(text: str) -> str:
        """Strip bold/italic markdown from heading text for cleaner breadcrumbs."""
        return text.replace("**", "").replace("__", "").replace("_", "").strip()

    def _extract_keywords(start_idx: int) -> list[str]:
        """Extract keywords from upcoming ~500 chars of non-table text."""
        keywords = []
        chars = 0
        text_ahead = []
        for j in range(start_idx, min(start_idx + 30, len(lines))):
            ln = lines[j].strip()
            if ln.startswith("|") or ln.startswith("#"):
                continue
            text_ahead.append(ln)
            chars += len(ln)
            if chars > 500:
                break
        ahead = " ".join(text_ahead)
        if not ahead:
            return []

        # Identifiers only (C-1, BH-15, etc.)
        ids = list(dict.fromkeys(KW_ID_RE.findall(ahead)))
        if not ids:
            return []  # No identifiers = no keywords (measurements alone are noise)
        keywords.extend(ids[:4])

        # Measurements with units (max 2, only if identifiers present)
        meas = list(dict.fromkeys(KW_MEAS_RE.findall(ahead)))
        keywords.extend(meas[:2])

        return list(dict.fromkeys(keywords))[:6]

    active_entity = ""     # most recently mentioned identifier
    prev_had_entity = False

    for i, line in enumerate(lines):
        m = heading_re.match(line)
        if m:
            level = len(m.group(1))
            heading_text = _clean_heading(m.group(2).strip())
            headings[level] = heading_text
            # Clear deeper levels when a higher heading appears
            for k in list(headings):
                if k > level:
                    del headings[k]
            # Check if heading itself contains an entity
            h_ids = KW_ID_RE.findall(heading_text)
            if h_ids:
                active_entity = h_ids[0]
            chars_since = 0
            result.append(line)
            continue

        # Track active entity from prose lines
        stripped = line.strip()
        if stripped and not stripped.startswith("|") and not stripped.startswith("["):
            line_ids = KW_ID_RE.findall(line)
            if line_ids:
                active_entity = line_ids[-1]  # last mentioned = most specific
                prev_had_entity = True
            elif prev_had_entity and stripped == "":
                # Paragraph boundary: previous paragraph had entity, inject reference
                if active_entity and headings:
                    result.append(line)
                    result.append(f"[Re: {active_entity}]")
                    prev_had_entity = False
                    chars_since += len(line) + 1
                    injections += 1
                    continue

        chars_since += len(line) + 1

        # At blank-line boundaries in long sections, inject heading context
        if (chars_since > INTERVAL and headings
                and stripped == ""
                and not line.startswith("|")):
            breadcrumb = " > ".join(
                headings[k] for k in sorted(headings)
            )
            # Enrich with keywords from upcoming text
            keywords = _extract_keywords(i + 1)
            if len(keywords) >= 2:
                breadcrumb += " | " + ", ".join(keywords)
            # Include active entity if not already in breadcrumb
            if active_entity and active_entity not in breadcrumb:
                breadcrumb += f" | {active_entity}"
            result.append(line)
            result.append(f"[Section: {breadcrumb}]")
            chars_since = 0
            injections += 1
        else:
            result.append(line)

    return "\n".join(result), injections


def protect_tables(md: str) -> str:
    """
    Ensures table blocks are contiguous and clearly delimited so that
    chunkers treat them as atomic units:
    - Removes stray blank lines between a table caption and the table itself
    - Adds a clear blank line after each table block
    """
    lines = md.splitlines()
    result = []
    i = 0

    while i < len(lines):
        line = lines[i]

        # Detect table caption: **Table N:** or **Table N.**
        if re.match(r'\s*\*\*Table\s+\d+[.:]\*\*', line):
            result.append(line)
            i += 1
            # Collect non-table lines between caption and table, skip only blanks
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            # If next non-blank line is a table row, add single blank line
            if i < len(lines) and lines[i].strip().startswith("|"):
                result.append("")
                continue
            # Otherwise, non-table content follows — don't skip it
            continue

        # Detect end of a table block: line is |..., next line is not |...
        if (line.strip().startswith("|")
                and (i + 1 >= len(lines)
                     or not lines[i + 1].strip().startswith("|"))):
            result.append(line)
            # Ensure blank line after table for clean chunk boundary
            if i + 1 < len(lines) and lines[i + 1].strip() != "":
                result.append("")
            i += 1
            continue

        result.append(line)
        i += 1

    return "\n".join(result)


def insert_chunk_markers(md: str, target_tokens: int = 300) -> tuple[str, int]:
    """
    Inserts Markdown horizontal rules (---) at optimal split points so that
    AnythingLLM (or any chunker configured to split on ---) produces clean,
    semantically coherent chunks.

    Split points are chosen in priority order:
    1. Before ## and ### headings (natural section boundaries)
    2. After table blocks (tables stay whole)
    3. At paragraph boundaries when a section exceeds target_tokens

    Never inserts --- inside a table block or within target_tokens/2 of the
    previous marker (avoids micro-chunks).

    Returns (modified_md, markers_inserted).
    """
    HEADING_RE = re.compile(r'^#{1,4}\s+')
    target_chars = target_tokens * 4
    min_gap      = target_chars // 2  # minimum chars between markers

    lines = md.splitlines()
    result = []
    chars_since_marker = 0
    markers = 0
    in_table = False
    prev_was_table = False

    for i, line in enumerate(lines):
        stripped = line.strip()
        is_heading = bool(HEADING_RE.match(line))
        is_table   = stripped.startswith("|")
        is_blank   = stripped == ""
        is_context = stripped.startswith("[Table ")
        is_section = stripped.startswith("[Section:")

        # Track table state
        if is_table or is_context:
            in_table = True
        elif in_table and not is_table and not is_blank:
            in_table = False
            prev_was_table = True

        # Rule 1: Insert --- before headings (if enough content since last marker)
        if is_heading and chars_since_marker > min_gap:
            result.append("")
            result.append("---")
            result.append("")
            chars_since_marker = 0
            markers += 1

        # Rule 2: Insert --- after table blocks end
        elif prev_was_table and not is_table and chars_since_marker > min_gap:
            result.append("")
            result.append("---")
            result.append("")
            chars_since_marker = 0
            markers += 1

        # Rule 3: At paragraph boundaries in long sections
        elif (is_blank and not in_table
              and chars_since_marker > target_chars):
            result.append(line)
            result.append("---")
            chars_since_marker = 0
            markers += 1
            prev_was_table = False
            continue

        if not is_table:
            prev_was_table = False

        result.append(line)
        chars_since_marker += len(line) + 1

    return "\n".join(result), markers


def convert_pdf(pdf_bytes: bytes, table_strategy: str = "lines_strict",
                rag: bool = True, ocr: bool = True) -> tuple[str, dict, dict]:
    """Returns (md, cleaning_stats, metadata) with full pipeline.
    rag=True  -> small-LLM optimizations (linearize, strip, chunk, etc.)
    ocr=True  -> Tesseract OCR for scanned pages (requires TESSERACT)."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        tmp_path = tmp.name
    try:
        md = pymupdf4llm.to_markdown(tmp_path, table_strategy=table_strategy)

        # --- OCR pass for scanned pages ---
        ocr_pages = 0
        total_pages = 0
        if ocr and TESSERACT:
            # Enable Tesseract only for this pass
            if TESSERACT.get("tessdata") and os.path.isdir(TESSERACT["tessdata"]):
                os.environ["TESSDATA_PREFIX"] = TESSERACT["tessdata"]
            doc = fitz.open(tmp_path)
            total_pages = len(doc)
            ocr_sections = []
            for page_num in range(total_pages):
                page = doc[page_num]
                if _is_scanned_page(page):
                    try:
                        tp = page.get_textpage_ocr(language="eng+por", dpi=300)
                        ocr_text = page.get_text("text", textpage=tp).strip()
                        if ocr_text:
                            ocr_sections.append(
                                f"\n\n<!-- OCR: page {page_num + 1} -->\n"
                                f"## [OCR] Pagina {page_num + 1}\n\n"
                                f"{ocr_text}\n"
                            )
                            ocr_pages += 1
                    except Exception:
                        pass
            doc.close()
            if ocr_sections:
                md += "\n".join(ocr_sections)
        else:
            doc = fitz.open(tmp_path)
            total_pages = len(doc)
            doc.close()
    finally:
        pathlib.Path(tmp_path).unlink(missing_ok=True)

    # --- Extract metadata ---
    metadata = extract_metadata(pdf_bytes)

    # --- Hyphenation repair ---
    md, hyphens_fixed = repair_hyphenation(md)

    # --- Unicode normalization (always runs) ---
    md, unicode_replaced = normalize_unicode(md)

    # --- Standard cleaning pipeline (always runs) ---
    md, clean_stats = clean_markdown(md)

    # --- Table merging (always runs -- fixes multi-page splits) ---
    md, tables_merged = merge_continuation_tables(md)

    # --- RAG-specific passes ---
    abbrevs_expanded = 0
    tables_annotated = 0
    tables_linearized = 0
    headings_injected = 0
    has_bibliography = False
    key_data_stats = {}
    chunk_markers = 0

    if rag:
        md = strip_formatting(md)
        md, abbrevs_expanded = expand_abbreviations(md)
        md = protect_tables(md)
        md, tables_annotated = inject_table_context(md)
        md, tables_linearized = linearize_tables(md)
        md, headings_injected = propagate_headings(md)
        md, has_bibliography = detect_bibliography(md)
        md, key_data_stats = extract_key_data(md)
        md, chunk_markers = insert_chunk_markers(md)
    else:
        md = protect_tables(md)

    clean_stats["unicode_replaced"] = unicode_replaced
    clean_stats["tables_merged"] = tables_merged
    clean_stats["tables_annotated"] = tables_annotated
    clean_stats["tables_linearized"] = tables_linearized
    clean_stats["headings_injected"] = headings_injected
    clean_stats["chunk_markers"] = chunk_markers
    clean_stats["ocr_pages"] = ocr_pages
    clean_stats["total_pages"] = total_pages
    clean_stats["hyphens_fixed"] = hyphens_fixed
    clean_stats["has_bibliography"] = has_bibliography
    clean_stats["key_data_points"] = key_data_stats.get("key_data_points", 0)
    clean_stats["identifiers_detected"] = key_data_stats.get("identifiers_detected", 0)
    clean_stats["abbrevs_expanded"] = abbrevs_expanded
    clean_stats["dois"] = list(set(re.findall(r'10\.\d{4,}/[^\s,;>\]]+', md)))

    # --- Document metadata header ---
    title = metadata.get("title") or metadata.get("title_heuristic", "")
    author = metadata.get("author", "")
    parts = [p for p in [title, author] if p]
    if parts:
        md = f"[Document: {' | '.join(parts)}]\n\n" + md

    return md, clean_stats, metadata


def convert_docx(docx_bytes: bytes, rag: bool = True) -> tuple[str, dict, dict]:
    """Convert DOCX to Markdown via mammoth (DOCX->HTML) + markdownify (HTML->MD),
    then run through the same cleaning pipeline as PDFs.
    rag=True  -> small-LLM optimizations."""
    result = mammoth.convert_to_html(io.BytesIO(docx_bytes))
    html = result.value
    md = html2md(html, heading_style="ATX", strip=["img"])

    # --- Hyphenation repair ---
    md, hyphens_fixed = repair_hyphenation(md)

    # --- Unicode normalization (always runs) ---
    md, unicode_replaced = normalize_unicode(md)

    # --- Standard cleaning pipeline (always runs) ---
    md, clean_stats = clean_markdown(md)

    # --- Table merging (always runs -- fixes multi-page splits) ---
    md, tables_merged = merge_continuation_tables(md)

    # --- RAG-specific passes ---
    abbrevs_expanded = 0
    tables_annotated = 0
    tables_linearized = 0
    headings_injected = 0
    has_bibliography = False
    key_data_stats = {}
    chunk_markers = 0

    if rag:
        md = strip_formatting(md)
        md, abbrevs_expanded = expand_abbreviations(md)
        md = protect_tables(md)
        md, tables_annotated = inject_table_context(md)
        md, tables_linearized = linearize_tables(md)
        md, headings_injected = propagate_headings(md)
        md, has_bibliography = detect_bibliography(md)
        md, key_data_stats = extract_key_data(md)
        md, chunk_markers = insert_chunk_markers(md)
    else:
        md = protect_tables(md)

    clean_stats["unicode_replaced"] = unicode_replaced
    clean_stats["tables_merged"] = tables_merged
    clean_stats["tables_annotated"] = tables_annotated
    clean_stats["tables_linearized"] = tables_linearized
    clean_stats["headings_injected"] = headings_injected
    clean_stats["chunk_markers"] = chunk_markers
    clean_stats["ocr_pages"] = 0
    clean_stats["total_pages"] = 0
    clean_stats["hyphens_fixed"] = hyphens_fixed
    clean_stats["key_data_points"] = key_data_stats.get("key_data_points", 0)
    clean_stats["identifiers_detected"] = key_data_stats.get("identifiers_detected", 0)
    clean_stats["has_bibliography"] = has_bibliography
    clean_stats["abbrevs_expanded"] = abbrevs_expanded

    # --- Basic metadata from mammoth messages ---
    dois = list(set(re.findall(r'10\.\d{4,}/[^\s,;>\]]+', md)))
    clean_stats["dois"] = dois
    metadata = {
        "title": "", "author": "", "subject": "", "creator": "",
        "creation_date": "", "page_count": 0, "dois": dois,
    }
    # Heuristic title: first heading in the markdown
    title_m = re.search(r'^#\s+(.+)', md, re.MULTILINE)
    if title_m:
        metadata["title_heuristic"] = title_m.group(1).strip()

    # --- Document metadata header ---
    title = metadata.get("title") or metadata.get("title_heuristic", "")
    author = metadata.get("author", "")
    parts = [p for p in [title, author] if p]
    if parts:
        md = f"[Document: {' | '.join(parts)}]\n\n" + md

    return md, clean_stats, metadata


def quality_check(md: str) -> dict:
    """
    Heuristic quality assessment with OCR-aware diagnostics.
    """
    issues, score = [], "GOOD"
    words = len(md.split())

    # Detect OCR'd pages from markers
    ocr_markers = re.findall(r'<!-- OCR: page (\d+) -->', md)
    ocr_count = len(ocr_markers)

    if words < 80:
        if ocr_count > 0:
            issues.append(
                f"Contagem de palavras baixa mesmo apos OCR de {ocr_count} pagina(s). "
                "Verificar qualidade do scan original.")
        elif TESSERACT:
            issues.append(
                "Contagem de palavras muito baixa -- documento provavelmente "
                "digitalizado. OCR nao conseguiu extrair texto suficiente.")
        else:
            issues.append(
                "Contagem de palavras muito baixa -- documento provavelmente "
                "digitalizado (imagem). Instalar Tesseract OCR para extrair texto.")
        score = "FAIL"
    elif ocr_count > 0:
        issues.append(
            f"{ocr_count} pagina(s) digitalizada(s) processada(s) por OCR. "
            "Verificar qualidade do texto extraido.")
        score = "WARN"

    if re.search(r'\d{12,}', md):
        issues.append("String de digitos longa detectada -- colunas de tabela podem ter fundido. Verificar coordenadas.")
        score = score if score == "FAIL" else "WARN"
    if md.count("\n\n\n\n") > 5:
        issues.append("Linhas em branco excessivas -- possivel artefacto de layout multi-coluna.")
        score = score if score == "FAIL" else "WARN"

    table_rows = max(0, sum(1 for l in md.splitlines() if l.strip().startswith("|")) - 1)
    coords     = len(re.findall(r'\b-?\d{1,3}\.\d{3,}\b|\b\d{1,3}[°]\s*\d{1,2}[\'′]', md))

    return {"score": score, "issues": issues,
            "words": words, "table_rows": table_rows, "coords": coords}


def chunk_document(md: str, chunk_tokens: int = 1000, overlap_tokens: int = 200) -> list[dict]:
    """
    Section-aware chunker optimised for small LLM retrieval (3B models).

    Key behaviours:
    - Tracks heading hierarchy; prepends heading breadcrumb to chunks that
      don't start with a heading so every chunk is self-contained
    - Prefers splitting BEFORE headings (natural section boundaries)
    - Avoids splitting inside table blocks (caption + header + data rows)
    - Falls back to paragraph boundaries, then hard character split

    Token estimation: 1 token ~ 4 characters.

    Returns list of dicts: text, tok_est, char_start, warnings.
    """
    HEADING_RE = re.compile(r'^#{1,4}\s+')
    COORD_RE   = re.compile(r'\b-?\d{1,3}\.\d{3,}\b|\b\d{1,3}[°]\s*\d{1,2}[\'′]')

    chunk_chars   = chunk_tokens   * 4
    overlap_chars = overlap_tokens * 4

    # ── Build blocks: headings, paragraphs, table groups ──
    # A "block" is an atomic unit that we try not to split.
    blocks = []
    lines  = md.splitlines(keepends=True)
    i = 0
    while i < len(lines):
        line = lines[i]

        # Heading block (single line)
        if HEADING_RE.match(line):
            blocks.append(line)
            i += 1
            continue

        # Table block: collect all contiguous | lines (+ preceding context comment)
        if line.strip().startswith("|") or line.strip().startswith("[Table "):
            table_block = ""
            while i < len(lines) and (
                lines[i].strip().startswith("|")
                or lines[i].strip().startswith("[Table ")
                or lines[i].strip().startswith("|---")
                or lines[i].strip() == ""
            ):
                table_block += lines[i]
                i += 1
                # Stop on double blank after table content
                if (lines[i - 1].strip() == ""
                        and i < len(lines)
                        and not lines[i].strip().startswith("|")
                        and not lines[i].strip().startswith("[Table ")):
                    break
            blocks.append(table_block)
            continue

        # Regular paragraph: collect until double newline or heading
        para = ""
        while i < len(lines):
            if HEADING_RE.match(lines[i]):
                break
            if lines[i].strip().startswith("|"):
                break
            para += lines[i]
            i += 1
            # Paragraph ends at double newline
            if para.endswith("\n\n"):
                break
        if para:
            blocks.append(para)

    # ── Track headings and build chunks ──
    headings    = {}      # level -> text
    chunks      = []
    buf         = ""
    buf_start   = 0
    char_cursor = 0
    buf_has_heading = False

    def _heading_breadcrumb() -> str:
        if not headings:
            return ""
        return "[Section: " + " > ".join(
            headings[k] for k in sorted(headings)
        ) + "]\n"

    def _emit():
        nonlocal buf, buf_start, buf_has_heading
        if not buf.strip():
            return
        # Prepend heading breadcrumb if chunk doesn't start with a heading
        text = buf
        if not buf_has_heading and headings:
            text = _heading_breadcrumb() + text
        chunks.append({
            "text":      text,
            "tok_est":   max(1, len(text) // 4),
            "char_start": buf_start,
            "warnings":  [],
        })
        buf = ""
        buf_has_heading = False

    for block in blocks:
        is_heading = HEADING_RE.match(block)

        # Update heading state
        if is_heading:
            m = re.match(r'^(#{1,4})\s+(.+)', block)
            if m:
                level = len(m.group(1))
                headings[level] = m.group(2).strip()
                for k in list(headings):
                    if k > level:
                        del headings[k]

        # Prefer splitting BEFORE headings (natural section boundary)
        if is_heading and buf.strip() and len(buf) > overlap_chars:
            overlap_text = buf[-overlap_chars:]
            _emit()
            buf = overlap_text
            buf_start = char_cursor - len(overlap_text)

        # Would this block overflow the chunk?
        if len(buf) + len(block) > chunk_chars and buf.strip():
            overlap_text = buf[-overlap_chars:]
            _emit()
            buf = overlap_text
            buf_start = char_cursor - len(overlap_text)

        if is_heading:
            buf_has_heading = True
        buf += block
        char_cursor += len(block)

    _emit()

    # ── Annotate warnings ──
    BORDER = overlap_chars

    for i, chunk in enumerate(chunks[:-1]):
        tail = chunk["text"][-BORDER:]
        head = chunks[i + 1]["text"][:BORDER]

        tail_lines = tail.splitlines()
        in_table_at_end = (
            any(l.strip().startswith("|") for l in tail_lines[-4:])
            and not tail.rstrip().endswith("\n\n")
        )
        if in_table_at_end:
            chunk["warnings"].append(
                "CORTE DE TABELA -- esta tabela continua no proximo chunk. "
                "O LLM pode nao ver todas as linhas numa unica query."
            )

        if COORD_RE.search(tail) or COORD_RE.search(head):
            chunk["warnings"].append(
                "COORDENADA PROXIMA DO LIMITE DO CHUNK -- valor pode estar "
                "separado do seu identificador de furo no chunk seguinte."
            )

    return chunks


def build_zip(results: list) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in results:
            zf.writestr(r["stem"] + ".md", r["md"])
    return buf.getvalue()


# ── Session state ──────────────────────────────────────────────────────────────
if "cache" not in st.session_state:
    st.session_state.cache = {}


# ── Top bar ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="topbar">
    <div class="topbar-left">
        <div class="topbar-bar"></div>
        <div>
            <div class="topbar-sub">PanAfGeo+</div>
            <div class="topbar-title">PDF/DOCX &rarr; Markdown Converter</div>
        </div>
    </div>
    <div class="topbar-meta">
        WP6 &ndash; Gestao de Informacao Geocientifica<br>
        Maputo &middot; Abril 2026<br>
        <span style="color:#5a7080; font-size:0.5rem;">MIT License</span>
    </div>
</div>
""", unsafe_allow_html=True)


# ── Upload section ─────────────────────────────────────────────────────────────
st.markdown("""
<div class="sec">
    <div class="sec-dot" style="background:#00e5cc;"></div>
    <span class="sec-sub">Entrada</span>
    <span class="sec-title" style="color:#00e5cc;">Carregar Documentos</span>
</div>
""", unsafe_allow_html=True)

col_up, col_info = st.columns([3, 1])
with col_up:
    uploaded = st.file_uploader(
        "Seleccionar PDFs / DOCX",
        type=["pdf", "docx"],
        accept_multiple_files=True,
    )
with col_info:
    rag_mode = True  # RAG optimizations always active
    ocr_mode = st.checkbox(
        "OCR (scans)",
        value=bool(TESSERACT),
        disabled=not TESSERACT,
        help="Extrair texto de paginas digitalizadas via Tesseract OCR. "
             "Requer Tesseract instalado no sistema."
             + ("" if TESSERACT else " (Tesseract nao encontrado)"),
    )
    _ocr_label = (
        "<span style='color:#00cc88;'>&#9679;</span> OCR ACTIVO"
        if ocr_mode and TESSERACT else
        "<span style='color:#5a7080;'>&#9675;</span> SEM OCR"
    )
    st.markdown(f"""
<div style="padding:0.75rem 0.5rem; font-size:0.62rem; color:#5a7080; line-height:1.8;">
    <b style="color:#00e5cc;">OPTIMIZADO PARA RAG</b><br>
    Tabelas linearizadas em texto natural.<br>
    Seccoes propagadas para contexto.<br>
    {_ocr_label}
</div>
""", unsafe_allow_html=True)

_strategy_labels = {
    "lines_strict": "Rigoroso (tabelas com bordas visiveis)",
    "lines":        "Flexivel (tabelas com ou sem bordas)",
    "text":         "Texto (tabelas sem bordas, baseado em alinhamento)",
}
with st.expander("Opcoes avancadas", expanded=False):
    table_strategy = st.selectbox(
        "Estrategia de tabelas",
        options=list(_strategy_labels.keys()),
        format_func=lambda k: _strategy_labels[k],
        index=0,
        help="Controla como o conversor detecta tabelas no PDF. "
             "Usar 'Flexivel' se tabelas aparecem mal formatadas. "
             "Esta opcao nao afecta ficheiros DOCX.",
    )

if not uploaded:
    st.markdown("""
<div style="padding:2rem; text-align:center; font-size:0.72rem; color:#5a7080; letter-spacing:3px; text-transform:uppercase;">
    Nenhum ficheiro seleccionado
</div>
""", unsafe_allow_html=True)
    st.stop()


# ── Convert new files ──────────────────────────────────────────────────────────
def _cache_key(name: str, size: int, strategy: str,
               rag: bool = True, ocr: bool = True) -> str:
    return f"{name}|{size}|{strategy}|{'r' if rag else 'n'}|{'o' if ocr else 'x'}"

new = [f for f in uploaded
       if _cache_key(f.name, f.size, table_strategy, rag_mode, ocr_mode)
       not in st.session_state.cache]
if new:
    bar = st.progress(0, text="A converter...")
    for i, f in enumerate(new):
        bar.progress(i / len(new), text=f"A converter: {f.name}")
        ckey = _cache_key(f.name, f.size, table_strategy, rag_mode, ocr_mode)
        try:
            raw = f.read()
            if f.name.lower().endswith(".docx"):
                md, clean_stats, metadata = convert_docx(raw, rag=rag_mode)
            else:
                md, clean_stats, metadata = convert_pdf(
                    raw, table_strategy=table_strategy,
                    rag=rag_mode, ocr=ocr_mode,
                )
            st.session_state.cache[ckey] = {
                "stem": pathlib.Path(f.name).stem, "md": md,
                "qc": quality_check(md), "clean": clean_stats,
                "meta": metadata, "error": None,
            }
        except Exception as e:
            st.session_state.cache[ckey] = {
                "stem": pathlib.Path(f.name).stem, "md": "",
                "qc": None, "clean": None, "meta": None, "error": str(e),
            }
    bar.progress(1.0, text="Concluido")
    time.sleep(0.35)
    bar.empty()

_active_keys = {_cache_key(f.name, f.size, table_strategy, rag_mode, ocr_mode)
                for f in uploaded}
active = {k: v for k, v in st.session_state.cache.items() if k in _active_keys}

# Prune stale cache entries
for stale_key in list(st.session_state.cache.keys()):
    if stale_key not in _active_keys:
        del st.session_state.cache[stale_key]


# ── Metrics ────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="sec">
    <div class="sec-dot" style="background:#f0a500;"></div>
    <span class="sec-sub">Resumo</span>
    <span class="sec-title" style="color:#f0a500;">Estado da Conversao</span>
</div>
""", unsafe_allow_html=True)

n_ok   = sum(1 for r in active.values() if r["qc"] and r["qc"]["score"] == "GOOD")
n_warn = sum(1 for r in active.values() if r["qc"] and r["qc"]["score"] == "WARN")
n_fail = sum(1 for r in active.values() if r["error"] or (r["qc"] and r["qc"]["score"] == "FAIL"))
tw     = sum(r["qc"]["words"]      for r in active.values() if r["qc"])
tt     = sum(r["qc"]["table_rows"] for r in active.values() if r["qc"])
tc     = sum(r["qc"]["coords"]     for r in active.values() if r["qc"])

st.markdown(f"""
<div class="metrics">
    <div class="mc"><div class="mc-label">Ficheiros</div><div class="mc-value y">{len(active)}</div></div>
    <div class="mc"><div class="mc-label">Limpos</div><div class="mc-value g">{n_ok}</div></div>
    <div class="mc"><div class="mc-label">Avisos</div><div class="mc-value y">{n_warn}</div></div>
    <div class="mc"><div class="mc-label">Falhas</div><div class="mc-value r">{n_fail}</div></div>
    <div class="mc"><div class="mc-label">Palavras</div><div class="mc-value">{tw:,}</div></div>
    <div class="mc"><div class="mc-label">Linhas Tabela</div><div class="mc-value c">{tt}</div></div>
    <div class="mc"><div class="mc-label">Coord. Detectadas</div><div class="mc-value c">{tc}</div></div>
</div>
""", unsafe_allow_html=True)


# ── Batch download ─────────────────────────────────────────────────────────────
good = [r for r in active.values() if r["md"]]
if len(good) > 1:
    st.markdown("""
<div class="sec">
    <div class="sec-dot" style="background:#00e5cc;"></div>
    <span class="sec-sub">Exportar</span>
    <span class="sec-title" style="color:#00e5cc;">Download Todos</span>
</div>
""", unsafe_allow_html=True)
    col_z, _ = st.columns([1, 3])
    with col_z:
        st.markdown("<div style='padding:0 2rem;'>", unsafe_allow_html=True)
        st.download_button(
            label=f"DESCARREGAR ZIP  ({len(good)} ficheiros)",
            data=build_zip(good),
            file_name="panafgeo_markdown.zip",
            mime="application/zip",
            use_container_width=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)


# ── Per-file results ───────────────────────────────────────────────────────────
st.markdown("""
<div class="sec">
    <div class="sec-dot" style="background:#f0a500;"></div>
    <span class="sec-sub">Resultados</span>
    <span class="sec-title" style="color:#f0a500;">Ficheiros Convertidos</span>
</div>
""", unsafe_allow_html=True)

BADGE_HTML = {
    "GOOD": "<span class='badge ok'>LIMPO</span>",
    "WARN": "<span class='badge warn'>AVISO</span>",
    "FAIL": "<span class='badge fail'>FALHA</span>",
}

for fname, r in active.items():
    qc    = r["qc"]
    cs    = r.get("clean")
    badge = BADGE_HTML.get(qc["score"], "") if qc else "<span class='badge fail'>ERRO</span>"
    wdisp = f"{qc['words']:,}"   if qc else "—"
    tdisp = str(qc["table_rows"]) if qc else "—"
    cdisp = str(qc["coords"])     if qc else "—"

    # Cleaning stats line
    clean_info = ""
    if cs:
        orig = cs["original_lines"]
        now  = cs["cleaned_lines"]
        removed = cs["lines_removed"]
        if removed > 0:
            pct = round(100 * removed / max(orig, 1))
            clean_info += f"{orig} &rarr; {now} linhas (-{pct}%)"
        if cs.get("br_cleaned", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['br_cleaned']} celulas de tabela limpas"
        if cs.get("tables_annotated", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['tables_annotated']} tabelas contextualizadas"
        if cs.get("tables_linearized", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['tables_linearized']} tabelas linearizadas"
        if cs.get("headings_injected", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['headings_injected']} marcadores de seccao injectados"
        if cs.get("chunk_markers", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['chunk_markers']} pontos de corte (---) inseridos"
        if cs.get("ocr_pages", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['ocr_pages']} paginas OCR processadas"
        if cs.get("picture_blocks_removed", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['picture_blocks_removed']} blocos de figura removidos"
        if cs.get("hyphens_fixed", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['hyphens_fixed']} hifenizacoes reparadas"
        if cs.get("unicode_replaced", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['unicode_replaced']} caracteres Unicode normalizados"
        if cs.get("tables_merged", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['tables_merged']} tabelas continuadas fundidas"
        if cs.get("abbrevs_expanded", 0) > 0:
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{cs['abbrevs_expanded']} abreviaturas expandidas"
        if cs.get("has_bibliography"):
            if clean_info:
                clean_info += " &middot; "
            clean_info += "bibliografia detectada"
        if cs.get("dois"):
            if clean_info:
                clean_info += " &middot; "
            clean_info += f"{len(cs['dois'])} DOI(s) encontrado(s)"

    # Metadata line
    meta = r.get("meta") or {}
    meta_info = ""
    if meta:
        title = meta.get("title") or meta.get("title_heuristic", "")
        if title:
            meta_info += f"<b>{_html.escape(title[:80])}</b>"
        if meta.get("author"):
            if meta_info:
                meta_info += " &middot; "
            meta_info += _html.escape(meta["author"][:60])
        if meta.get("page_count"):
            if meta_info:
                meta_info += " &middot; "
            meta_info += f"{meta['page_count']} pags"

    _safe_fname = _html.escape(fname)
    st.markdown(f"""
<div class="frow">
    <span class="frow-name">{_safe_fname}</span>
    <div class="frow-stats">
        <div class="fstat"><div class="fstat-l">Palavras</div><div class="fstat-v">{wdisp}</div></div>
        <div class="fstat"><div class="fstat-l">Tabelas</div><div class="fstat-v">{tdisp}</div></div>
        <div class="fstat"><div class="fstat-l">Coords</div><div class="fstat-v">{cdisp}</div></div>
    </div>
    {badge}
</div>
""", unsafe_allow_html=True)

    if meta_info:
        st.markdown(f"""
<div style="padding:0.2rem 2rem; font-size:0.68rem; color:#c8d0d9; letter-spacing:1px;">
    {meta_info}
</div>""", unsafe_allow_html=True)

    if clean_info:
        st.markdown(f"""
<div style="padding:0.2rem 2rem; font-size:0.68rem; color:#5a7080; letter-spacing:1px;">
    LIMPEZA: {clean_info}
</div>""", unsafe_allow_html=True)

    if r["error"]:
        st.markdown(f"<div class='issue f'>&#10005; Erro: {_html.escape(str(r['error']))}</div>", unsafe_allow_html=True)
        continue

    if qc and qc["issues"]:
        for issue in qc["issues"]:
            cls  = "f" if qc["score"] == "FAIL" else "w"
            icon = "&#10005;" if qc["score"] == "FAIL" else "&#9650;"
            st.markdown(f"<div class='issue {cls}'>{icon}&nbsp; {issue}</div>", unsafe_allow_html=True)

    col_btn, col_hint = st.columns([1, 3])
    with col_btn:
        st.markdown("<div style='padding:0.4rem 2rem 0 2rem;'>", unsafe_allow_html=True)
        st.download_button(
            label=f"DESCARREGAR  {r['stem']}.md",
            data=r["md"].encode("utf-8"),
            file_name=r["stem"] + ".md",
            mime="text/markdown",
            key=f"dl_{fname}",
            use_container_width=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)
    with col_hint:
        st.markdown(f"""
<div style="padding:0.5rem 0; font-size:0.68rem; color:#5a7080; letter-spacing:1px;">
    {len(r['md']):,} caracteres &middot; Pronto para AnythingLLM workspace
</div>""", unsafe_allow_html=True)

    with st.expander("PRE-VISUALIZAR MARKDOWN", expanded=False):
        st.code(r["md"][:3000], language="markdown")
        if len(r["md"]) > 3000:
            st.caption(f"... mais {len(r['md'])-3000:,} caracteres (incluidos no ficheiro descarregado)")

    # ── Chunk preview ──────────────────────────────────────────────────────────
    chunks = chunk_document(r["md"])
    n_warn_chunks = sum(1 for c in chunks if c["warnings"])
    n_with_ctx = sum(1 for c in chunks if "[Section:" in c["text"])
    warn_label = (
        f"<span class='badge fail'>{n_warn_chunks} AVISOS DE CORTE</span>"
        if n_warn_chunks else
        "<span class='badge ok'>SEM CORTES CRITICOS</span>"
    )

    with st.expander(f"BLOCOS RAG  --  AnythingLLM  (1000 tokens / 200 sobreposicao)", expanded=False):
        st.markdown(f"""
<div class="chunk-summary">
    <span><b>{len(chunks)}</b> blocos</span>
    <span>tok. medio: <b>{sum(c['tok_est'] for c in chunks)//max(len(chunks),1)}</b></span>
    <span>tok. total est.: <b>{sum(c['tok_est'] for c in chunks):,}</b></span>
    <span><b>{n_with_ctx}</b>/{len(chunks)} com contexto de seccao</span>
    <span>{warn_label}</span>
</div>
""", unsafe_allow_html=True)

        st.markdown("""
<div style="padding:0.4rem 2rem; font-size:0.68rem; color:#5a7080; letter-spacing:1px; border-bottom:1px solid #1e2d3d;">
    DICA: No AnythingLLM, usar <b style="color:#f0a500;">300 tokens por bloco</b> e
    <b style="color:#f0a500;">75 de sobreposicao</b>.
    Blocos menores = respostas mais focadas e rapidas.<br>
    SEPARADOR: Este ficheiro contem marcadores <b style="color:#00e5cc;">---</b> nos pontos de corte optimos.
    No AnythingLLM, configurar o separador de blocos para <b style="color:#00e5cc;">---</b> para resultados ideais.
</div>
""", unsafe_allow_html=True)

        if n_warn_chunks:
            st.markdown("""
<div class="issue w" style="margin:0 0 0.5rem 0;">
    &#9650;&nbsp; Blocos marcados abaixo podem causar respostas incompletas do LLM.
    Uma pergunta sobre uma coordenada ou tabela cortada pode devolver apenas metade da informacao.
    Considere ajustar os separadores no documento fonte ou reformatar as tabelas afectadas.
</div>
""", unsafe_allow_html=True)

        cards_html = '<div class="chunk-grid">'
        for i, chunk in enumerate(chunks):
            has_split = any("CORTE DE TABELA"  in w for w in chunk["warnings"])
            has_coord = any("COORDENADA"       in w for w in chunk["warnings"])
            card_cls  = "split" if has_split else ("coord" if has_coord else "")

            warn_badges = ""
            for w in chunk["warnings"]:
                if "CORTE DE TABELA" in w:
                    warn_badges += "<span class='badge fail'>TABELA</span>"
                if "COORDENADA" in w:
                    warn_badges += "<span class='badge warn'>COORD</span>"

            # Escape HTML entities in preview text
            preview = chunk["text"][:400].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

            cards_html += f"""
<div class="chunk-card {card_cls}">
    <div class="chunk-head">
        <span class="chunk-num">BLOCO {i+1:02d}</span>
        <span class="chunk-tok">~{chunk['tok_est']} tokens</span>
        <div class="chunk-warn">{warn_badges}</div>
    </div>
    <div class="chunk-body">{preview}</div>
</div>"""

        cards_html += "</div>"
        st.markdown(cards_html, unsafe_allow_html=True)

        if n_warn_chunks:
            st.markdown("**Detalhes dos avisos:**")
            for i, chunk in enumerate(chunks):
                for w in chunk["warnings"]:
                    st.markdown(
                        f"<div class='issue {'f' if 'TABELA' in w else 'w'}'>"
                        f"Bloco {i+1:02d} &mdash; {_html.escape(w)}</div>",
                        unsafe_allow_html=True,
                    )

    st.markdown("<div class='gap'></div>", unsafe_allow_html=True)


# ── Footer ─────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="foot">
    <span>PanAfGeo+ &middot; WP6 &ndash; Gestao de Informacao Geocientifica &middot; Maputo, Abril 2026</span>
    <span>Pedro Goncalves &amp; Alain Francke &middot; LNEG, Portugal &middot; Maputo, Mocambique</span>
</div>
""", unsafe_allow_html=True)

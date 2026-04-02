# pdf2md

PDF to Markdown converter optimised for scientific and geological documents. Designed for offline LLM workflows with RAG (Retrieval Augmented Generation).

Single Python file. Self-contained. Auto-installs its own dependencies on first run.

## Features

- Converts PDF to clean Markdown via Streamlit web interface
- Table detection and preservation with multiple extraction strategies
- Coordinate detection (decimal degrees and DMS)
- Section-aware chunking for RAG with heading context propagation
- Quality assessment with automatic warnings
- Optional OCR for scanned PDFs (requires Tesseract)
- Metadata extraction (title, author, DOIs)
- Bibliography section detection
- Hyphenation repair
- Batch processing with ZIP export
- Dark theme UI

## Requirements

- Python 3.9+
- Optional: [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) for scanned PDF support

## Usage

```bash
python pdf2md.py
```

Or on Windows, double-click `START.bat`.

A browser window opens at `localhost:8501`. Drag and drop PDF files to convert.

## How it works

1. PDF text and tables are extracted using PyMuPDF
2. Markdown is cleaned: image placeholders, page numbers, and repeated headers removed
3. Tables are protected as atomic blocks with context injection
4. Section headings are propagated into long text sections for better RAG retrieval
5. Optimal chunk boundaries are inserted for AnythingLLM or similar RAG tools
6. Scanned pages are automatically detected and OCR'd if Tesseract is available

## Dependencies (auto-installed)

- streamlit
- pymupdf4llm
- pymupdf

## Context

Developed for the PanAfGeo+ programme (WP6 -- Geoscientific Information Management), Maputo, April 2026.

## License

MIT

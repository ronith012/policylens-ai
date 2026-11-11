"""Native text extraction with an OCR fallback (docs/TRD.md §3 step 2).

Policy PDFs are usually native-text; scanned/photographed ones need OCR.
We decide per-page, not per-document, since a single PDF can mix both
(e.g. a native-text policy with one scanned endorsement page).
"""

import io
from dataclasses import dataclass

import pytesseract
from pdf2image import convert_from_bytes
from pypdf import PdfReader
from PIL import Image

# Below this many characters of native text, a page is treated as
# image-only and sent through OCR instead. Tuned loosely; revisit once
# Milestone 0's accuracy audit (docs/BUILD_ORDER.md) runs against real
# policy PDFs.
MIN_NATIVE_TEXT_CHARS_PER_PAGE = 40


@dataclass
class PageText:
    page_number: int  # 1-indexed, matches source_page elsewhere in the schema
    text: str
    source: str  # 'native' | 'ocr'


def extract_pdf_pages(file_bytes: bytes) -> list[PageText]:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages: list[PageText] = []
    ocr_needed_page_numbers: list[int] = []

    for i, page in enumerate(reader.pages, start=1):
        native_text = (page.extract_text() or "").strip()
        if len(native_text) >= MIN_NATIVE_TEXT_CHARS_PER_PAGE:
            pages.append(PageText(page_number=i, text=native_text, source="native"))
        else:
            pages.append(PageText(page_number=i, text="", source="ocr"))
            ocr_needed_page_numbers.append(i)

    if ocr_needed_page_numbers:
        images = convert_from_bytes(file_bytes)
        for page_number in ocr_needed_page_numbers:
            image = images[page_number - 1]
            ocr_text = pytesseract.image_to_string(image).strip()
            pages[page_number - 1] = PageText(page_number=page_number, text=ocr_text, source="ocr")

    return pages


def extract_image_page(file_bytes: bytes) -> list[PageText]:
    """For a photographed policy page uploaded as a single image file."""
    image = Image.open(io.BytesIO(file_bytes))
    ocr_text = pytesseract.image_to_string(image).strip()
    return [PageText(page_number=1, text=ocr_text, source="ocr")]

from dataclasses import dataclass
import re

import fitz


@dataclass
class PageText:
    page_number: int
    text: str


def extract_pages_from_bytes(file_bytes: bytes) -> tuple[int, list[PageText]]:
    pages: list[PageText] = []
    with fitz.open(stream=file_bytes, filetype="pdf") as document:
        total_pages = len(document)
        for page_number, page in enumerate(document, start=1):
            raw = page.get_text("text") or ""
            cleaned = raw.replace("\x00", "")
            cleaned = re.sub(r"[ \t]+", " ", cleaned)
            cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
            if cleaned:
                pages.append(PageText(page_number=page_number, text=cleaned))
    return total_pages, pages

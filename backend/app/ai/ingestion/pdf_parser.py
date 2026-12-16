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
            # Ordered text blocks retain paragraph boundaries better than a single
            # flattened page string, and sort=True improves multi-column reading order.
            try:
                blocks = page.get_text("blocks", sort=True)
                raw = "\n\n".join(
                    str(block[4])
                    for block in blocks
                    if len(block) > 6 and int(block[6]) == 0 and str(block[4]).strip()
                )
                if not raw.strip():
                    raw = page.get_text("text", sort=True) or ""
            except (AttributeError, IndexError, TypeError, ValueError):
                raw = page.get_text("text", sort=True) or ""

            cleaned = raw.replace("\x00", "")
            # Join words split by end-of-line hyphenation without joining true hyphens.
            cleaned = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", cleaned)
            lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
            cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
            if cleaned:
                pages.append(PageText(page_number=page_number, text=cleaned))
    return total_pages, pages

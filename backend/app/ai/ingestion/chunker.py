from dataclasses import dataclass

from app.ai.ingestion.pdf_parser import PageText


@dataclass
class ChunkPayload:
    page_number: int
    chunk_index: int
    content: str


def chunk_pages(
    pages: list[PageText],
    chunk_words: int = 450,
    overlap_words: int = 50,
) -> list[ChunkPayload]:
    if chunk_words < 1:
        raise ValueError("chunk_words must be greater than zero")
    if overlap_words < 0 or overlap_words >= chunk_words:
        raise ValueError("overlap_words must be non-negative and smaller than chunk_words")

    chunks: list[ChunkPayload] = []
    global_idx = 0

    def emit(page_number: int, content_words: list[str]) -> None:
        nonlocal global_idx
        if content_words:
            chunks.append(
                ChunkPayload(
                    page_number=page_number,
                    chunk_index=global_idx,
                    content=" ".join(content_words),
                )
            )
            global_idx += 1

    for page in pages:
        # PDF parser preserves block and paragraph breaks. Pack whole paragraphs
        # together; split only oversized paragraphs and retain a word overlap there.
        paragraphs = [
            paragraph.split()
            for paragraph in page.text.split("\n\n")
            if paragraph.split()
        ]
        pending: list[str] = []
        for paragraph in paragraphs:
            if len(paragraph) > chunk_words:
                emit(page.page_number, pending)
                pending = []
                start = 0
                while start < len(paragraph):
                    segment = paragraph[start : start + chunk_words]
                    emit(page.page_number, segment)
                    if start + chunk_words >= len(paragraph):
                        break
                    start += chunk_words - overlap_words
                continue

            if pending and len(pending) + len(paragraph) > chunk_words:
                emit(page.page_number, pending)
                pending = []
            pending.extend(paragraph)
        emit(page.page_number, pending)

    return chunks

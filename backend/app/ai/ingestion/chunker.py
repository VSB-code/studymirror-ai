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
    step = chunk_words - overlap_words
    small_chunk_threshold = min(30, chunk_words)

    for page in pages:
        words = page.text.split()
        if not words:
            continue

        if len(words) <= chunk_words:
            chunks.append(
                ChunkPayload(
                    page_number=page.page_number,
                    chunk_index=global_idx,
                    content=" ".join(words),
                )
            )
            global_idx += 1
            continue

        start = 0
        previous_start: int | None = None
        while start < len(words):
            segment = words[start : start + chunk_words]
            if previous_start is not None:
                previous_end = previous_start + chunk_words
                segment_end = start + len(segment)
                if segment_end <= previous_end:
                    break  # The remaining words are already covered by the previous overlap.

                new_words = words[previous_end:segment_end]
                if len(new_words) < small_chunk_threshold:
                    if chunks and chunks[-1].page_number == page.page_number and new_words:
                        chunks[-1].content = f"{chunks[-1].content} {' '.join(new_words)}"
                    break

            chunks.append(
                ChunkPayload(
                    page_number=page.page_number,
                    chunk_index=global_idx,
                    content=" ".join(segment),
                )
            )
            global_idx += 1
            if start + chunk_words >= len(words):
                break
            previous_start = start
            start += step

    return chunks

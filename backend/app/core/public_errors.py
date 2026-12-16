"""Safe messages exposed to students instead of raw backend exceptions."""


GENERIC_DOCUMENT_ERROR = (
    "PDF indexing failed because of a server or database issue. "
    "Check backend logs and retry after it is fixed."
)
SCHEMA_DOCUMENT_ERROR = (
    "Database schema is out of date. Run `alembic upgrade head`, "
    "then delete and re-upload this PDF."
)


def safe_document_error_message(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return GENERIC_DOCUMENT_ERROR

    message = value.strip()
    normalized = message.lower()
    if "embedding_profile" in normalized and "does not exist" in normalized:
        return SCHEMA_DOCUMENT_ERROR
    if "no selectable text found" in normalized:
        return "No selectable text found in this PDF. Upload a text-based PDF."
    if "zero indexable text chunks" in normalized:
        return "This PDF did not produce any indexable text. Upload a PDF with selectable text."
    if any(
        marker in normalized
        for marker in ("sqlalchemy", "asyncpg", "programmingerror", "undefinedcolumnerror", "[sql:")
    ):
        return GENERIC_DOCUMENT_ERROR

    # Preserve known, intentionally user-facing messages; never expose unknown
    # exception text from background indexing jobs.
    return GENERIC_DOCUMENT_ERROR

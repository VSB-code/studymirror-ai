from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.api.v1.documents import MAX_PDF_SIZE_BYTES, get_document, upload_document


class FakeUpload:
    def __init__(self, filename: str, content_size: int = 1):
        self.filename = filename
        self.content_size = content_size
        self.closed = False

    async def read(self, size: int) -> bytes:
        return b"x" * min(self.content_size, size)

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_upload_rejects_non_pdf_extension_before_database_access():
    file = FakeUpload("notes.txt")
    with pytest.raises(HTTPException) as error:
        await upload_document(BackgroundTasks(), file=file, current_user=SimpleNamespace(id=1), db=object())
    assert error.value.status_code == 400
    assert file.closed is False


@pytest.mark.asyncio
async def test_upload_rejects_pdf_over_25_mb_and_closes_file():
    file = FakeUpload("notes.pdf", MAX_PDF_SIZE_BYTES + 1)
    with pytest.raises(HTTPException) as error:
        await upload_document(BackgroundTasks(), file=file, current_user=SimpleNamespace(id=1), db=object())
    assert error.value.status_code == 413
    assert file.closed is True


class MissingDocumentResult:
    def scalar_one_or_none(self):
        return None


class FakeDB:
    statement = None

    async def execute(self, _statement):
        self.statement = _statement
        return MissingDocumentResult()


@pytest.mark.asyncio
async def test_document_lookup_hides_other_users_documents_with_404():
    db = FakeDB()
    with pytest.raises(HTTPException) as error:
        await get_document(doc_id=987654, current_user=SimpleNamespace(id=1), db=db)
    assert error.value.status_code == 404
    statement = str(db.statement).lower()
    assert "documents.id" in statement
    assert "documents.user_id" in statement

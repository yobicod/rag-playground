"""Private library upload boundaries and compensation after registration failure."""

from contextlib import asynccontextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4
from zipfile import ZipFile

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from apps.api import documents
from apps.api.upload_limit import UploadLimit


def upload(name="policy.pdf", data=b"%PDF-test", mime="application/octet-stream"):
    return UploadFile(BytesIO(data), filename=name, headers=Headers({"content-type": mime}))


def word(*names):
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name in names:
            archive.writestr(name, "sample")
    return stream.getvalue()


@pytest.mark.parametrize("name,data,mime", [
    ("policy.PDF", b"%PDF-x", "application/pdf"),
    ("a.png", b"\x89PNG\r\n\x1a\n", "image/png"),
    ("a.jpg", b"\xff\xd8\xff", "image/jpeg"),
    ("a.jpeg", b"\xff\xd8\xff", "image/jpeg"),
    ("a.docx", word("[Content_Types].xml", "word/document.xml"),
     "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
])
def test_inspection_returns_basename_and_rewinds(name, data, mime):
    file = upload("folder/child\\\u202e" + name, data, mime)
    assert documents.inspect_file(file) == (name, mime, len(data))
    assert file.file.read() == data


@pytest.mark.parametrize("file,status", [
    (upload("a.pdf.exe"), 415),
    (upload("ก" * 79 + ".pdf"), 415),
    (upload(mime="image/png"), 415),
    (upload(data=b""), 415),
    (upload("a.jpg", b"%PDF-"), 415),
    (upload("a.docx", b"PK\x03\x04broken"), 422),
    (upload("a.docx", word("[Content_Types].xml")), 422),
    (upload("a.docx", word("word/document.xml")), 422),
])
def test_invalid_upload(file, status):
    with pytest.raises(HTTPException) as error:
        documents.inspect_file(file)
    assert error.value.status_code == status


def test_file_and_expanded_limits_are_inclusive(monkeypatch):
    data = word("[Content_Types].xml", "word/document.xml")
    for field, limit, code in [("MAX_EXPANDED", 12, 422), ("MAX_UPLOAD", len(data), 413)]:
        with monkeypatch.context() as patch:
            patch.setattr(documents, field, limit)
            assert documents.inspect_file(upload("a.docx", data))[2] == len(data)
            patch.setattr(documents, field, limit - 1)
            with pytest.raises(HTTPException) as error:
                documents.inspect_file(upload("a.docx", data))
            assert error.value.status_code == code


@pytest.mark.asyncio
@pytest.mark.parametrize("length,chunks,status", [
    (b"bad", [], 413), (b"6", [], 413), (None, [b"123", b"45"], 204),
    (None, [b"123", b"456"], 413), (b"2", [b"12", b"3456"], 413),
])
async def test_multipart_limit_returns_one_response(length, chunks, status):
    scope = {"type": "http", "method": "POST", "path": "/api/documents/",
             "headers": [] if length is None else [(b"content-length", length)]}
    receive = AsyncMock(side_effect=[{"type": "http.request", "body": part} for part in chunks])
    send = AsyncMock()

    async def parser(scope, receive, send):
        try:
            for _ in chunks:
                await receive()
        except Exception:
            await send({"type": "http.response.start", "status": 400})
        else:
            await send({"type": "http.response.start", "status": 204})

    await UploadLimit(parser, limit=5)(scope, receive, send)
    assert receive.await_count == len(chunks)
    assert [m["status"] for (m,), _ in send.await_args_list if m["type"] == "http.response.start"] == [status]


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["consent", "storage", "outbox", "committed", "unknown"])
async def test_registration_failure_removes_only_confirmed_orphan(monkeypatch, failure):
    user = SimpleNamespace(id=uuid4(), tenant_id=uuid4())
    objects = Mock()
    state = SimpleNamespace(objects=objects, settings=SimpleNamespace(minio_bucket="test"))
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    monkeypatch.setattr(documents, "ensure_bucket", Mock())
    if failure == "storage":
        objects.put_object.side_effect = RuntimeError("private details")
    db = AsyncMock()
    db.execute.side_effect = [None, RuntimeError("private details")] if failure == "outbox" else None
    db.scalar.return_value = uuid4() if failure == "committed" else None
    if failure == "unknown":
        db.scalar.side_effect = RuntimeError("private details")

    @asynccontextmanager
    async def session():
        yield db

    @asynccontextmanager
    async def transaction():
        yield db
        raise RuntimeError("commit acknowledgement lost")

    state.sessions = Mock(side_effect=session)
    state.sessions.begin.side_effect = transaction
    with pytest.raises(HTTPException) as error:
        await documents.upload_document(request, upload(), failure != "consent", user)
    assert error.value.status_code == (422 if failure == "consent" else 503)
    assert "private details" not in error.value.detail
    if failure == "consent":
        objects.put_object.assert_not_called()
    if failure in ("consent", "storage"):
        state.sessions.begin.assert_not_called()
    else:
        assert db.execute.await_count == 2
        db.scalar.assert_awaited_once()
    if failure == "outbox":
        key = objects.put_object.call_args.args[1]
        assert key.startswith(f"{user.tenant_id}/") and key.endswith("/original")
        objects.remove_object.assert_called_once_with("test", key)
    else:
        objects.remove_object.assert_not_called()

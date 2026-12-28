import unicodedata
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from .access import READ, TENANT_DOCUMENT, document, scope
from .auth import Identity, csrf, identity
from .storage import ensure_bucket

router = APIRouter(prefix="/api/documents")
MAX_UPLOAD = 25 * 1024 * 1024
MAX_EXPANDED = 100 * 1024 * 1024
FORMATS = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK\x03\x04"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


def inspect_file(upload: UploadFile) -> tuple[str, str, int]:
    raw_name = (upload.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = "".join(c for c in raw_name if not unicodedata.category(c).startswith("C"))
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in FORMATS or not filename.strip() or len(filename.encode()) > 240:
        raise HTTPException(415, "Unsupported file name or type")
    mime, signature = FORMATS[suffix]
    stream = upload.file
    size = stream.seek(0, 2)
    stream.seek(0)
    if size > MAX_UPLOAD:
        raise HTTPException(413, "File exceeds upload limit")
    if upload.content_type not in (mime, "application/octet-stream") or stream.read(len(signature)) != signature:
        raise HTTPException(415, "Content does not match file type")
    if suffix == ".docx":
        try:
            with ZipFile(stream) as archive:
                entries = archive.infolist()
                if (len(entries) > 2048 or sum(entry.file_size for entry in entries) > MAX_EXPANDED
                    or any(entry.flag_bits & 1 for entry in entries)
                    or len({entry.filename for entry in entries}) != len(entries)
                    or not {"[Content_Types].xml", "word/document.xml"}.issubset(archive.namelist())):
                    raise HTTPException(422, "Unsupported Word archive")
        except BadZipFile:
            raise HTTPException(422, "Invalid Word archive") from None
    stream.seek(0)
    return filename, mime, size


def metadata(row, user):
    fields = ("id", "filename", "mime", "status", "version", "created_at", "error_code")
    return {**{field: row[field] for field in fields}, "is_owner": row["owner_id"] == user.id}


@router.post("", status_code=202, dependencies=[Depends(csrf)])
async def upload_document(
    request: Request,
    file: UploadFile = File(),
    external_processing_acknowledged: bool = Form(),
    user: Identity = Depends(identity),
):
    if not external_processing_acknowledged:
        raise HTTPException(422, "External processing acknowledgement required")
    filename, mime, size = await run_in_threadpool(inspect_file, file)
    doc_id = uuid4()
    key = f"{user.tenant_id}/{doc_id}/original"
    state = request.app.state
    bucket = state.settings.minio_bucket
    try:
        await run_in_threadpool(ensure_bucket, state.objects, bucket)
        await run_in_threadpool(state.objects.put_object, bucket, key, file.file, size, mime)
    except Exception:
        raise HTTPException(503, "Document storage unavailable") from None
    try:
        async with state.sessions.begin() as db:
            await db.execute(text("""
                INSERT INTO documents (id, tenant_id, owner_id, filename, mime, storage_key,
                                       external_processing_allowed)
                VALUES (:id, :tenant, :actor, :name, :mime, :key, true)
            """), {**scope(user), "id": doc_id, "name": filename, "mime": mime, "key": key})
            await db.execute(text("""
                INSERT INTO outbox_events (event_type, document_id, version)
                VALUES ('ingest', :id, 1)
            """), {"id": doc_id})
    except Exception:
        try:
            async with state.sessions() as db:
                exists = await db.scalar(text("SELECT id FROM documents WHERE id = :id"), {"id": doc_id})
            if exists is None:
                await run_in_threadpool(state.objects.remove_object, bucket, key)
        except Exception:
            # A later reconciliation sweep handles ambiguous writes.
            pass
        raise HTTPException(503, "Upload registration unavailable") from None
    return JSONResponse({"document_id": str(doc_id), "status": "PENDING"}, status_code=202)


@router.get("")
async def list_documents(
    request: Request, user: Identity = Depends(identity),
    offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
):
    async with request.app.state.sessions() as db:
        rows = (await db.execute(text(f"""
            SELECT d.*, u.email AS owner
            FROM documents d JOIN users u ON u.id = d.owner_id AND u.tenant_id = d.tenant_id
            WHERE {TENANT_DOCUMENT} AND {READ}
            ORDER BY d.created_at DESC, d.id DESC LIMIT :limit OFFSET :offset
        """), {**scope(user), "limit": limit + 1, "offset": offset})).mappings().all()
    return {"items": [dict(metadata(row, user), owner=row["owner"]) for row in rows[:limit]],
            "has_more": len(rows) > limit}


@router.get("/{doc_id}")
async def details(doc_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions() as db:
        row = await document(db, user, doc_id)
        preview = await db.scalar(text(f"""
            SELECT c.id FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE {TENANT_DOCUMENT} AND {READ} AND d.status='READY' AND d.id=:doc
            AND c.version=d.version AND c.artifact_key IS NOT NULL
            ORDER BY c.page NULLS LAST, c.ordinal LIMIT 1
        """), {**scope(user), "doc": doc_id}) if row["status"] == "READY" else None
    return {**metadata(row, user), "preview_url": f"/api/documents/{doc_id}/artifacts/{preview}" if preview else None}


async def stream_object(request, key, mime, name, *, inline=False):
    state = request.app.state
    try:
        obj = await run_in_threadpool(state.objects.get_object, state.settings.minio_bucket, key)
    except Exception:
        raise HTTPException(503, "Document storage unavailable") from None

    async def content():
        try:
            while block := await run_in_threadpool(obj.read, 64 * 1024):
                yield block
        finally:
            obj.close()
            obj.release_conn()

    mode = "inline" if inline else "attachment"
    return StreamingResponse(content(), media_type=mime, headers={
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": f"{mode}; filename*=UTF-8''{quote(name, safe='')}",
    })


@router.get("/{doc_id}/download")
async def download(doc_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions() as db:
        row = await document(db, user, doc_id)
    if row["error_code"] == "QUARANTINED":
        raise HTTPException(404, "Document not found")
    return await stream_object(request, row["storage_key"], row["mime"], row["filename"])


@router.get("/{doc_id}/artifacts/{artifact_id}")
async def artifact(doc_id: UUID, artifact_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions() as db:
        row = (await db.execute(text(f"""
            SELECT c.artifact_key FROM document_chunks c JOIN documents d ON d.id = c.document_id
            WHERE {TENANT_DOCUMENT} AND {READ} AND d.status = 'READY'
            AND d.id = :doc AND c.id = :artifact AND c.version = d.version
        """), {**scope(user), "doc": doc_id, "artifact": artifact_id})).mappings().one_or_none()
    if row is None or not row["artifact_key"]:
        raise HTTPException(404, "Artifact not found")
    return await stream_object(request, row["artifact_key"], "image/png", "source.png", inline=True)


@router.delete("/{doc_id}", status_code=202, dependencies=[Depends(csrf)])
async def delete_document(doc_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions.begin() as db:
        await document(db, user, doc_id, owner=True, lock=True)
        params = {**scope(user), "doc": doc_id}
        version = await db.scalar(text("""
            UPDATE documents SET status='DELETED', version=version+1, deleted_at=now(),
                cleanup_status='PENDING', external_processing_allowed=false
            WHERE id=:doc RETURNING version
        """), params)
        await db.execute(text("DELETE FROM document_user_grants WHERE document_id=:doc"), params)
        await db.execute(text("DELETE FROM document_group_grants WHERE document_id=:doc"), params)
        await db.execute(text("""
            INSERT INTO outbox_events (event_type, document_id, version)
            VALUES ('cleanup', :doc, :version)
        """), {**params, "version": version})
        await db.execute(text("""
            INSERT INTO audit_events (actor_id, tenant_id, document_id, action, outcome)
            VALUES (:actor, :tenant, :doc, 'delete', 'accepted')
        """), params)
    return {"status": "DELETED", "cleanup_status": "PENDING"}


@router.post("/{doc_id}/retry", status_code=202, dependencies=[Depends(csrf)])
async def retry_document(doc_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions.begin() as db:
        row = await document(db, user, doc_id, owner=True, lock=True)
        if row["status"] != "FAILED" or row["error_code"] == "QUARANTINED":
            raise HTTPException(409, "Document cannot be retried")
        version = await db.scalar(text("""
            UPDATE documents SET version=version+1, status='PENDING', error_code=NULL
            WHERE id=:doc RETURNING version
        """), {"doc": doc_id})
        await db.execute(text("""
            INSERT INTO outbox_events (event_type, document_id, version)
            VALUES ('ingest', :doc, :version)
        """), {"doc": doc_id, "version": version})
    return {"status": "PENDING", "version": version}

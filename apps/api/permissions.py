from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from .access import document, scope
from .auth import Identity, csrf, identity

router = APIRouter()
TARGETS = {
    "user": ("users", "user_id", "email"),
    "group": ("groups", "group_id", "name"),
}


class Grant(BaseModel):
    principal_type: Literal["user", "group"]
    principal_id: UUID
    permission: Literal["read"] = "read"


@router.get("/api/principals")
async def principals(request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions() as db:
        rows = (await db.execute(text("""
            SELECT id, email AS label, 'user' AS type FROM users WHERE tenant_id = :tenant AND active
            UNION ALL
            SELECT id, name AS label, 'group' AS type FROM groups WHERE tenant_id = :tenant
            ORDER BY type, label
        """), scope(user))).mappings().all()
    return [dict(row) for row in rows]


@router.get("/api/documents/{doc_id}/permissions")
async def grants(doc_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions() as db:
        await document(db, user, doc_id, owner=True)
        entries = []
        for kind, (table, key, label) in TARGETS.items():
            rows = (await db.execute(text(f"""
                SELECT g.id, p.id AS principal_id, p.{label} AS label
                FROM document_{kind}_grants g JOIN {table} p
                ON g.tenant_id = p.tenant_id AND g.{key} = p.id
                WHERE g.tenant_id = :tenant AND g.document_id = :doc
            """), {**scope(user), "doc": doc_id})).mappings().all()
            entries.extend(dict(row, principal_type=kind, permission="read") for row in rows)
    return entries


@router.post("/api/documents/{doc_id}/permissions", dependencies=[Depends(csrf)])
async def share(doc_id: UUID, grant: Grant, request: Request, user: Identity = Depends(identity)):
    kind = grant.principal_type
    table, key, _ = TARGETS[kind]
    params = {**scope(user), "doc": doc_id, "principal": grant.principal_id}
    async with request.app.state.sessions.begin() as db:
        await document(db, user, doc_id, owner=True, lock=True)
        grant_id = await db.scalar(text(f"""
            INSERT INTO document_{kind}_grants (tenant_id, document_id, {key})
            SELECT tenant_id, :doc, id FROM {table}
            WHERE tenant_id = :tenant AND id = :principal {"AND active" if kind == "user" else ""}
            ON CONFLICT (tenant_id, document_id, {key}) DO UPDATE
                SET {key} = excluded.{key} RETURNING id
        """), params)
        if grant_id is None:
            raise HTTPException(404, "Principal not found")
    return {"id": grant_id, **grant.model_dump()}


@router.delete("/api/documents/{doc_id}/permissions/{grant_id}", dependencies=[Depends(csrf)])
async def revoke(doc_id: UUID, grant_id: UUID, request: Request, user: Identity = Depends(identity)):
    async with request.app.state.sessions.begin() as db:
        await document(db, user, doc_id, owner=True, lock=True)
        for kind in TARGETS:
            found = await db.scalar(text(f"""
                DELETE FROM document_{kind}_grants
                WHERE tenant_id = :tenant AND document_id = :doc AND id = :id RETURNING id
            """), {**scope(user), "doc": doc_id, "id": grant_id})
            if found:
                return Response(status_code=204)
        raise HTTPException(404, "Grant not found")

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from .auth import Identity

TENANT_DOCUMENT = "d.tenant_id = :tenant AND d.status <> 'DELETED'"
OWNER = "d.owner_id = :actor"
READ = f"""(
    {OWNER}
    OR EXISTS (
        SELECT 1 FROM document_user_grants g WHERE g.tenant_id = d.tenant_id
        AND g.document_id = d.id AND g.user_id = :actor
    )
    OR EXISTS (
        SELECT 1 FROM document_group_grants g JOIN group_members m
        ON m.tenant_id = g.tenant_id AND m.group_id = g.group_id
        WHERE g.tenant_id = d.tenant_id AND g.document_id = d.id AND m.user_id = :actor
    )
)"""


def scope(user: Identity):
    return {"tenant": user.tenant_id, "actor": user.id}


async def document(db, user: Identity, doc_id: UUID, *, owner=False, lock=False):
    if lock and not owner:
        raise ValueError("Document mutations require ownership")
    match = OWNER if owner else READ
    row = (await db.execute(text(f"""
        SELECT d.* FROM documents d
        WHERE {TENANT_DOCUMENT} AND {match} AND d.id = :id
        {"FOR UPDATE OF d" if lock else ""}
    """), {**scope(user), "id": doc_id})).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Document not found")
    return row

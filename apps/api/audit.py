"""Tenant-local operational metadata for administrators."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text

from .auth import Identity, identity

router = APIRouter()
VISIBLE_EVENTS = """(
    (action='delete' AND outcome='accepted')
    OR (action IN ('ingest', 'cleanup') AND outcome IN ('complete', 'retrying', 'failed'))
)"""


@router.get("/api/audit")
async def audit(request: Request, response: Response, user: Identity = Depends(identity)):
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    if request.query_params:
        raise HTTPException(400, "Audit is restricted to the current tenant")
    params = {"tenant": user.tenant_id}
    async with request.app.state.sessions() as db:
        counts = (await db.execute(text("""
            SELECT count(*) FILTER (WHERE status='FAILED') AS ingestion_failures,
                count(*) FILTER (WHERE cleanup_status='FAILED') AS cleanup_failures,
                count(*) FILTER (WHERE status='DELETED' AND cleanup_status <> 'COMPLETE') AS cleanup_pending,
                coalesce(max(EXTRACT(EPOCH FROM now()-deleted_at)) FILTER (
                    WHERE status='DELETED' AND cleanup_status <> 'COMPLETE'), 0)::bigint AS oldest_pending_seconds,
                coalesce(max(EXTRACT(EPOCH FROM cleanup_completed_at-deleted_at)) FILTER (
                    WHERE cleanup_completed_at >= now()-interval '24 hours'), 0)::bigint AS longest_recent_cleanup_seconds
            FROM documents WHERE tenant_id=:tenant
        """), params)).mappings().one()
        events = (await db.execute(text(f"""
            SELECT timestamp, action, outcome, duration_ms
            FROM audit_events WHERE tenant_id=:tenant AND {VISIBLE_EVENTS}
            ORDER BY timestamp DESC, id DESC LIMIT 50
        """), params)).mappings().all()
        timings = (await db.execute(text(f"""
            SELECT action AS stage, count(*) AS attempts,
                count(*) FILTER (WHERE outcome <> 'complete') AS unsuccessful_attempts,
                round(percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms))::integer AS p95_ms
            FROM audit_events WHERE tenant_id=:tenant AND timestamp >= now()-interval '24 hours'
                AND duration_ms IS NOT NULL AND action IN ('ingest', 'cleanup') AND {VISIBLE_EVENTS}
            GROUP BY action ORDER BY action
        """), params)).mappings().all()
    response.headers["Cache-Control"] = "private, no-store"
    return {"summary": dict(counts), "events": [dict(row) for row in events],
            "stage_timings_24h": [dict(row) for row in timings]}

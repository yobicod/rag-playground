"use client";

import { useEffect, useState } from "react";

type Timing = {
  stage: "ingest" | "cleanup";
  attempts: number;
  unsuccessful_attempts: number;
  p95_ms: number;
};

type Audit = {
  summary: {
    ingestion_failures: number;
    cleanup_failures: number;
    cleanup_pending: number;
    oldest_pending_seconds: number;
    longest_recent_cleanup_seconds: number;
  };
  stage_timings_24h: Timing[];
  events: {
    timestamp: string;
    action: "delete" | Timing["stage"];
    outcome: "accepted" | "complete" | "retrying" | "failed";
    duration_ms: number | null;
  }[];
};

const actions = { delete: "Deletion requested", ingest: "Ingestion", cleanup: "Cleanup" };
const outcomes = { accepted: "Accepted", complete: "Complete", retrying: "Retrying", failed: "Failed" };

function lag(seconds: number) {
  if (seconds < 60) return `${seconds} s`;
  return `${Math.floor(seconds / 60).toLocaleString()} min`;
}

export default function AuditView({ allowed }: { allowed: boolean }) {
  const [data, setData] = useState<Audit>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!allowed) return;
    const controller = new AbortController();
    fetch("/api/audit", { cache: "no-store", signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error("Audit unavailable");
        return response.json();
      })
      .then(setData)
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [allowed]);

  return (
    <section className="audit-view">
      <div className="title"><h1>Operational audit</h1></div>
      {!allowed ? (
        <p role="status">Administrator access required.</p>
      ) : failed ? (
        <p role="status">Audit data is unavailable.</p>
      ) : !data ? (
        <p role="status">Loading audit data…</p>
      ) : (
        <>
          <dl className="audit-summary">
            <div><dt>Ingestion failures</dt><dd>{data.summary.ingestion_failures}</dd></div>
            <div><dt>Cleanup failures</dt><dd>{data.summary.cleanup_failures}</dd></div>
            <div><dt>Awaiting cleanup</dt><dd>{data.summary.cleanup_pending}</dd></div>
            <div><dt>Oldest pending cleanup</dt><dd>{data.summary.cleanup_pending ? lag(data.summary.oldest_pending_seconds) : "—"}</dd></div>
            <div><dt>Longest completed cleanup in 24 hours</dt><dd>{data.summary.longest_recent_cleanup_seconds ? lag(data.summary.longest_recent_cleanup_seconds) : "—"}</dd></div>
          </dl>
          <h2>Stage timings over 24 hours</h2>
          {data.stage_timings_24h.length ? (
            <div className="audit-table">
              <table aria-label="Stage timings over 24 hours">
                <thead><tr><th scope="col">Stage</th><th scope="col">Attempts</th><th scope="col">Unsuccessful</th><th scope="col">95th percentile</th></tr></thead>
                <tbody>{data.stage_timings_24h.map((row) => (
                  <tr key={row.stage}><th scope="row">{actions[row.stage]}</th><td>{row.attempts}</td><td>{row.unsuccessful_attempts}</td><td>{row.p95_ms} ms</td></tr>
                ))}</tbody>
              </table>
            </div>
          ) : <p>No timed jobs in the past 24 hours.</p>}
          <h2>Recent activity</h2>
          {data.events.length ? (
            <div className="audit-table">
              <table aria-label="Recent activity">
                <thead><tr><th scope="col">Time</th><th scope="col">Action</th><th scope="col">Outcome</th><th scope="col">Duration</th></tr></thead>
                <tbody>{data.events.map((item, index) => (
                  <tr key={`${item.timestamp}-${index}`}>
                    <td><time dateTime={item.timestamp}>{new Date(item.timestamp).toLocaleString()}</time></td>
                    <td>{actions[item.action]}</td><td>{outcomes[item.outcome]}</td>
                    <td>{item.duration_ms === null ? "—" : `${item.duration_ms} ms`}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <p>No audit activity yet.</p>}
        </>
      )}
    </section>
  );
}

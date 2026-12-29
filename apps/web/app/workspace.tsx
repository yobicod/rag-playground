"use client";

import AuditView from "./audit";
import Chat from "./chat";
import { Icon, Mark } from "./icons";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";

type User = { email: string; role: string };
type Document = {
  id: string;
  filename: string;
  owner?: string;
  created_at?: string;
  status: string;
  is_owner: boolean;
  mime: string;
  error_code: string | null;
  preview_url?: string | null;
};
type Principal = { id: string; label: string; type: "user" | "group" };
type Grant = { id: string; label: string; principal_type: "user" | "group" };

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail =
      typeof body?.detail === "string"
        ? body.detail
        : "The request could not be completed.";
    throw new Error(detail);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const message = (error: unknown) =>
  error instanceof Error
    ? error.message
    : "The request could not be completed.";

export default function Workspace({
  screen,
  documentId,
  scopedDocumentId,
}: {
  screen: string;
  documentId?: string;
  scopedDocumentId?: string;
}) {
  const router = useRouter();
  const [loadingList, setLoadingList] = useState(true);
  const [viewerLoading, setViewerLoading] = useState(true);
  const [previewError, setPreviewError] = useState(false);
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState("All files");
  const [statusFilter, setStatusFilter] = useState("");
  const [sort, setSort] = useState("added");
  const [actionDoc, setActionDoc] = useState<Document | null>(null);
  const [deleteDoc, setDeleteDoc] = useState<Document | null>(null);
  const actionsDialog = useRef<HTMLDialogElement>(null);
  const deleteDialog = useRef<HTMLDialogElement>(null);
  const navDialog = useRef<HTMLDialogElement>(null);
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [docs, setDocs] = useState<Document[]>([]);
  const [offset, setOffset] = useState(0);
  const [more, setMore] = useState(false);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState<Document | null>(null);
  const [sharing, setSharing] = useState<Document | null>(null);
  const [targets, setTargets] = useState<Principal[]>([]);
  const [grants, setGrants] = useState<Grant[]>([]);
  const dialog = useRef<HTMLDialogElement>(null);
  const upload = useRef<HTMLDialogElement>(null);

  const refresh = useCallback(async () => {
    const list = await api<{ items: Document[]; has_more: boolean }>(
      `/documents?offset=${offset}`,
    );
    setDocs(list.items);
    setMore(list.has_more);
    setLoadingList(false);
  }, [offset]);

  useEffect(() => {
    api<User>("/me")
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  useEffect(() => {
    if (!user || screen !== "documents" || documentId) return;
    refresh().catch((error) => {
      setNotice(message(error));
      setLoadingList(false);
    });
    const timer = window.setInterval(() => refresh().catch(() => {}), 5000);
    return () => window.clearInterval(timer);
  }, [user, refresh, screen, documentId]);

  useEffect(() => {
    if (!user || !documentId) return;
    let active = true;
    async function loadDocument() {
      try {
        const detail = await api<Document>(`/documents/${documentId}`);
        if (active) setSelected(detail);
      } catch {
        if (active) setSelected(null);
      } finally {
        if (active) setViewerLoading(false);
      }
    }
    void loadDocument();
    const timer = window.setInterval(loadDocument, 5000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [user, documentId]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice("");
    const data = new FormData(event.currentTarget);
    try {
      setUser(
        await api<User>(
          "/auth/login",
          json({ email: data.get("email"), password: data.get("password") }),
        ),
      );
      if (screen === "sign-in") router.replace("/documents");
    } catch (error) {
      setNotice(message(error));
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST" });
      setUser(null);
      setDocs([]);
      setOffset(0);
      setSelected(null);
      setSharing(null);
      navDialog.current?.close();
      setNotice("");
      router.replace("/sign-in");
    } catch (error) {
      setNotice(message(error));
    }
  }

  async function sendFile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setNotice("");
    try {
      await api("/documents", { method: "POST", body: new FormData(form) });
      form.reset();
      upload.current?.close();
      if (offset) setOffset(0);
      else await refresh();
    } catch (error) {
      setNotice(message(error));
    } finally {
      setBusy(false);
    }
  }

  async function openShare(doc: Document) {
    try {
      const [principals, entries] = await Promise.all([
        api<Principal[]>("/principals"),
        api<Grant[]>(`/documents/${doc.id}/permissions`),
      ]);
      setTargets(principals);
      setGrants(entries);
      setSharing(doc);
      dialog.current?.showModal();
    } catch (error) {
      setNotice(message(error));
    }
  }

  async function share(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!sharing) return;
    const target = targets.find(
      (entry) =>
        entry.id === new FormData(event.currentTarget).get("principal"),
    );
    if (!target) return;
    try {
      const path = `/documents/${sharing.id}/permissions`;
      await api(
        path,
        json({ principal_id: target.id, principal_type: target.type }),
      );
      setGrants(await api(path));
    } catch (error) {
      setNotice(message(error));
    }
  }

  async function revoke(grant: Grant) {
    if (!sharing) return;
    try {
      await api(`/documents/${sharing.id}/permissions/${grant.id}`, {
        method: "DELETE",
      });
      setGrants((current) => current.filter((entry) => entry.id !== grant.id));
    } catch (error) {
      setNotice(message(error));
    }
  }

  async function changeDocument(doc: Document, action: "retry" | "delete") {
    setBusy(true);
    setNotice("");
    try {
      await api(`/documents/${doc.id}${action === "retry" ? "/retry" : ""}`, {
        method: action === "retry" ? "POST" : "DELETE",
      });
      if (action === "delete") deleteDialog.current?.close();
      if (action === "delete" && documentId === doc.id)
        router.push("/documents");
      setNotice(
        action === "delete"
          ? "Document removed. Local cleanup runs in the background."
          : "Retry queued.",
      );
      await refresh();
    } catch (error) {
      setNotice(message(error));
    } finally {
      setBusy(false);
    }
  }

  if (user === undefined)
    return (
      <main className="login" aria-busy="true">
        Loading workspace…
      </main>
    );
  if (!user)
    return (
      <main className="login">
        <Mark />
        <h1>Sign in</h1>
        <p>Access your Policy Library workspace.</p>
        <form className="stack" onSubmit={login}>
          <label>
            Email
            <input name="email" type="email" autoComplete="username" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          {notice && (
            <p role="alert" className="notice">
              {notice}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </main>
    );

  const currentScreen = screen;
  const filtered = docs.filter(
    (doc) =>
      (tab === "All files" || doc.is_owner === (tab === "Owned by me")) &&
      (!statusFilter ||
        (doc.error_code === "QUARANTINED" ? "QUARANTINED" : doc.status) ===
          statusFilter) &&
      doc.filename
        .toLocaleLowerCase()
        .includes(query.trim().toLocaleLowerCase()),
  );
  const sorted =
    sort === "added"
      ? filtered
      : [...filtered].sort((a, b) =>
          sort === "name"
            ? a.filename.localeCompare(b.filename)
            : sort === "owner"
              ? (a.owner ?? "").localeCompare(b.owner ?? "")
              : a.status.localeCompare(b.status),
        );
  const navigation = (
    <nav aria-label="Workspace">
      <Link
        href="/documents"
        aria-current={currentScreen === "documents" ? "page" : undefined}
      >
        <Icon name="folder" />
        Documents
      </Link>
      <Link
        href="/ask"
        aria-current={currentScreen === "ask" ? "page" : undefined}
      >
        <Icon name="chat" />
        Ask documents
      </Link>
      {user?.role === "admin" && (
        <Link href="/audit" aria-current={currentScreen === "audit" ? "page" : undefined}>
          <Icon name="clock" />
          Operational audit
        </Link>
      )}
    </nav>
  );
  const brand = (
    <Link className="brand" href="/documents">
      <Mark />
      Policy Library
    </Link>
  );
  const showDelete = (doc: Document) => {
    actionsDialog.current?.close();
    setNotice("");
    setDeleteDoc(doc);
    deleteDialog.current?.showModal();
  };
  const documentActions = (doc: Document) => (
    <div className="stack">
      {doc.status === "READY" && (
        <Link className="btn primary" href={`/ask?document=${doc.id}`}>
          Ask this document
        </Link>
      )}
      {doc.error_code !== "QUARANTINED" && (
        <a className="btn" href={`/api/documents/${doc.id}/download`}>
          Download original
        </a>
      )}
      {doc.is_owner && (
        <button
          onClick={() => {
            actionsDialog.current?.close();
            setNotice("");
            void openShare(doc);
          }}
        >
          Manage access
        </button>
      )}
      {doc.is_owner &&
        doc.status === "FAILED" &&
        doc.error_code !== "QUARANTINED" && (
          <button
            disabled={busy}
            onClick={() => {
              actionsDialog.current?.close();
              void changeDocument(doc, "retry");
            }}
          >
            Retry
          </button>
        )}
      {doc.is_owner && (
        <button className="quiet danger" onClick={() => showDelete(doc)}>
          Delete document
        </button>
      )}
    </div>
  );

  return (
    <>
      <aside className="rail">
        {brand}
        <div className="nav-label">Workspace</div>
        {navigation}
        <div className="account">
          <span className="avatar" aria-hidden="true">
            {user.email[0]?.toUpperCase()}
          </span>
          <span>
            <Email address={user.email} />
          </span>
          <button onClick={logout}>Sign out</button>
        </div>
      </aside>
      <header className="mobile">
        <button
          className="quiet"
          aria-label="Open navigation"
          onClick={() => navDialog.current?.showModal()}
        >
          <Icon name="menu" />
        </button>
        {brand}
      </header>
      <dialog ref={navDialog} aria-labelledby="navigation-title">
        <div className="title">
          <h2 id="navigation-title">Workspace</h2>
          <button onClick={() => navDialog.current?.close()}>Close</button>
        </div>
        {navigation}
        <p className="account-email">{user.email}</p>
        <button onClick={logout}>Sign out</button>
      </dialog>
      <main className="workspace">
        {notice && (
          <p role="status" className="notice">
            {notice}
          </p>
        )}
        {currentScreen === "ask" ? (
          <Chat key={scopedDocumentId} documentId={scopedDocumentId} />
        ) : currentScreen === "audit" ? (
          <AuditView allowed={user.role === "admin"} />
        ) : documentId ? (
          <>
            <Link className="text-link" href="/documents">
              ‹ Documents
            </Link>
            {viewerLoading ? (
              <p className="notice" role="status">
                Loading document…
              </p>
            ) : !selected ? (
              <section className="empty">
                <Icon name="folder" />
                <h1>Document unavailable</h1>
                <p>This item cannot be opened.</p>
              </section>
            ) : (
              <>
                <div className="title reader-title">
                  <FileIcon doc={selected} />
                  <h1>{selected.filename}</h1>
                </div>
                <div className="reader">
                  <section className="desk" aria-label="Source preview">
                    {selected.preview_url &&
                    !previewError &&
                    selected.status === "READY" ? (
                      <img
                        className="preview"
                        src={selected.preview_url}
                        alt={`Preview of ${selected.filename}`}
                        onError={() => setPreviewError(true)}
                      />
                    ) : (
                      <div className="empty">
                        <Icon name="book" />
                        <h2>Preview unavailable</h2>
                        <p>
                          {selected.status === "READY"
                            ? "Download the original to read the full document."
                            : "Check the file status for more information."}
                        </p>
                      </div>
                    )}
                  </section>
                  <section>
                    <h2>File details</h2>
                    <dl>
                      <dt>Status</dt>
                      <dd>
                        <Status doc={selected} />
                      </dd>
                      <dt>Access</dt>
                      <dd>{selected.is_owner ? "Owner" : "Can read"}</dd>
                      <dt>Format</dt>
                      <dd>{selected.mime}</dd>
                    </dl>
                    {documentActions(selected)}
                  </section>
                </div>
              </>
            )}
          </>
        ) : (
          <>
            <div className="title">
              <h1>Documents</h1>
              <button
                className="primary"
                onClick={() => {
                  setNotice("");
                  upload.current?.showModal();
                }}
              >
                <Icon name="upload" />
                Upload document
              </button>
            </div>
            <div className="toolbar">
              <div className="segments" aria-label="Document access">
                {["All files", "Owned by me", "Shared with me"].map((label) => (
                  <button
                    key={label}
                    aria-pressed={tab === label}
                    onClick={() => setTab(label)}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <label className="search">
                <Icon name="search" />
                <input
                  type="search"
                  aria-label="Search documents on this page"
                  placeholder="Search documents"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value)}
              >
                <option value="">All statuses</option>
                {[
                  "READY",
                  "PENDING",
                  "PROCESSING",
                  "FAILED",
                  "QUARANTINED",
                ].map((status) => (
                  <option value={status} key={status}>
                    {statusLabel(status)}
                  </option>
                ))}
              </select>
            </div>
            <div className="list-tools">
              <small>
                {!loadingList &&
                  (more || offset > 0
                    ? "Filters apply to this page"
                    : filtered.length === 1
                      ? "1 document"
                      : `${filtered.length} documents`)}
              </small>
              <label>
                Sort by{" "}
                <select
                  value={sort}
                  onChange={(event) => setSort(event.target.value)}
                >
                  <option value="added">Newest</option>
                  <option value="name">Name</option>
                  <option value="owner">Owner</option>
                  <option value="status">Status</option>
                </select>
              </label>
            </div>
            {loadingList ? (
              <p className="empty" role="status">
                Loading documents…
              </p>
            ) : sorted.length ? (
              <>
                <div className="record column-labels" aria-hidden="true">
                  <span>Name</span>
                  <span>Owner</span>
                  <span>Status</span>
                  <span>Added</span>
                </div>
                <ul className="documents">
                  {sorted.map((doc) => (
                    <li className="record" key={doc.id}>
                      <Link href={`/documents/${doc.id}`} className="file-link">
                        <FileIcon doc={doc} />
                        <span>{doc.filename}</span>
                      </Link>
                      <span className="owner">
                        {doc.is_owner ? "You" : <Email address={doc.owner} />}
                      </span>
                      <Status doc={doc} />
                      <span className="date">
                        {doc.created_at
                          ? new Date(doc.created_at).toLocaleDateString(
                              undefined,
                              { month: "short", day: "numeric" },
                            )
                          : ""}
                      </span>
                      <button
                        className="quiet"
                        aria-label={`Actions for ${doc.filename}`}
                        onClick={() => {
                          setActionDoc(doc);
                          actionsDialog.current?.showModal();
                        }}
                      >
                        <Icon name="more" />
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <section className="empty">
                <Icon name="folder" />
                <h2>
                  {docs.length
                    ? "No matching documents"
                    : notice
                      ? "Documents unavailable"
                      : "No documents"}
                </h2>
                <p>
                  {docs.length
                    ? "Try another search or filter."
                    : notice
                      ? "Check your connection and try again."
                      : "Upload a synthetic policy to get started."}
                </p>
                {!docs.length && notice && (
                  <button
                    onClick={() => {
                      setNotice("");
                      void refresh().catch((error) =>
                        setNotice(message(error)),
                      );
                    }}
                  >
                    Try again
                  </button>
                )}
              </section>
            )}
            {(offset > 0 || more) && (
              <div className="pager">
                <small>Page {offset / 30 + 1}</small>
                <div className="actions">
                  <button
                    disabled={!offset}
                    onClick={() => setOffset(offset - 30)}
                  >
                    Previous
                  </button>
                  <button
                    disabled={!more}
                    onClick={() => setOffset(offset + 30)}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </main>
      <dialog ref={actionsDialog} aria-labelledby="actions-title">
        <div className="title">
          <h2 id="actions-title">{actionDoc?.filename}</h2>
          <button onClick={() => actionsDialog.current?.close()}>Close</button>
        </div>
        {actionDoc && documentActions(actionDoc)}
      </dialog>
      <dialog ref={deleteDialog} aria-labelledby="delete-title">
        <h2 id="delete-title">Delete document?</h2>
        <p>
          <strong>{deleteDoc?.filename}</strong>
        </p>
        <p>
          Everyone loses access immediately. Local cleanup runs in the
          background. Prior downloads and answers may still exist.
        </p>
        {notice && <p role="alert">{notice}</p>}
        <div className="actions">
          <button onClick={() => deleteDialog.current?.close()}>Cancel</button>
          <button
            className="danger"
            disabled={busy}
            onClick={() => deleteDoc && changeDocument(deleteDoc, "delete")}
          >
            Delete permanently
          </button>
        </div>
      </dialog>
      <dialog ref={upload} aria-labelledby="upload-title">
        <h2 id="upload-title">Upload document</h2>
        <form className="stack" onSubmit={sendFile}>
          <label className="notice">
            File
            <input
              name="file"
              type="file"
              accept=".pdf,.docx,.png,.jpg,.jpeg"
              required
            />
          </label>
          <small>PDF, DOCX, PNG or JPEG</small>
          <label className="check">
            <input
              type="checkbox"
              name="external_processing_acknowledged"
              value="true"
              required
            />
            I am uploading synthetic insurance material and understand that its
            contents may be sent to OpenRouter for extraction and embedding.
          </label>
          {notice && <p role="alert">{notice}</p>}
          <div className="actions">
            <button type="button" onClick={() => upload.current?.close()}>
              Cancel
            </button>
            <button className="primary" disabled={busy}>
              {busy ? "Uploading…" : "Upload"}
            </button>
          </div>
        </form>
      </dialog>
      <dialog ref={dialog} aria-labelledby="share-title">
        <h2 id="share-title">Manage access</h2>
        <p>{sharing?.filename}</p>
        <form className="stack" onSubmit={share}>
          <label>
            Share with
            <select name="principal" required>
              <option value="">Select a user or group</option>
              {targets.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.label} ({target.type})
                </option>
              ))}
            </select>
          </label>
          <button className="primary">Grant read access</button>
        </form>
        <hr />
        <h3>Who has access</h3>
        {grants.length ? (
          <ul className="grants">
            {grants.map((grant) => (
              <li key={grant.id}>
                <span>
                  {grant.label}
                  <small>{grant.principal_type} · Can read</small>
                </span>
                <button
                  className="danger"
                  onClick={() => revoke(grant)}
                  aria-label={`Revoke ${grant.label}`}
                >
                  Revoke
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p>This document is private.</p>
        )}
        {notice && <p role="alert">{notice}</p>}
        <div className="actions">
          <button onClick={() => dialog.current?.close()}>Close</button>
        </div>
      </dialog>
    </>
  );
}

function statusLabel(status: string) {
  return status.slice(0, 1).toUpperCase() + status.slice(1).toLowerCase();
}
function Status({ doc }: { doc: Document }) {
  return (
    <span className="state">
      <span className={`status ${doc.status}`}>
        {doc.error_code === "QUARANTINED"
          ? "Quarantined"
          : statusLabel(doc.status)}
      </span>
      {doc.error_code && doc.error_code !== "QUARANTINED" && (
        <small>{doc.error_code}</small>
      )}
    </span>
  );
}
function FileIcon({ doc }: { doc: Document }) {
  const extension = doc.filename.split(".").pop()?.toLowerCase() ?? "";
  return (
    <span className={`file ${extension}`} aria-hidden="true">
      {extension.slice(0, 4).toUpperCase()}
    </span>
  );
}

function Email({ address }: { address?: string }) {
  if (!address) return null;
  const at = address.lastIndexOf("@");
  if (at < 0) return address;
  return (
    <>
      {address.slice(0, at + 1)}
      <wbr />
      {address.slice(at + 1)}
    </>
  );
}

"use client";

import { Icon, Mark } from "./icons";
import { FormEvent, Fragment, useEffect, useRef, useState } from "react";

type Source = {
  id: string;
  label: string;
  location: string | null;
  url: string;
};

export default function Chat({ documentId = "" }: { documentId?: string }) {
  const [scope, setScope] = useState(documentId);
  const [options, setOptions] = useState<{ id: string; filename: string }[]>(
    [],
  );
  const [scopeNote, setScopeNote] = useState("");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [sources, setSources] = useState<Source[]>([]);
  const [note, setNote] = useState("");
  const [active, setActive] = useState(false);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);

  useEffect(() => {
    const request = new AbortController();
    const selected = documentId;
    async function loadScope() {
      try {
        const response = await fetch("/api/documents?limit=100", {
          cache: "no-store",
          signal: request.signal,
        });
        if (!response.ok) throw new Error();
        const list: {
          items: { id: string; filename: string; status: string }[];
          has_more: boolean;
        } = await response.json();
        const ready = list.items.filter((doc) => doc.status === "READY");
        if (selected && !ready.some((doc) => doc.id === selected)) {
          const detail = await fetch(
            `/api/documents/${encodeURIComponent(selected)}`,
            { cache: "no-store", signal: request.signal },
          );
          if (detail.ok) {
            const doc = await detail.json();
            if (doc.status === "READY") ready.unshift(doc);
          }
        }
        setOptions(ready);
        if (list.has_more)
          setScopeNote(
            "Recent documents are listed. Open an older document to ask about it directly.",
          );
      } catch {
        if (!request.signal.aborted)
          setScopeNote("Could not load document choices.");
      }
    }
    void loadScope();
    return () => request.abort();
  }, [documentId]);

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!question.trim() || active) return;
    const signal = new AbortController();
    controller.current?.abort();
    controller.current = signal;
    setAnswer("");
    setSources([]);
    setNote("");
    setActive(true);
    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: question.trim(),
          ...(scope ? { document_ids: [scope] } : {}),
        }),
        signal: signal.signal,
      });
      if (!response.ok || !response.body) throw new Error("Chat unavailable");
      const reader = response.body
        .pipeThrough(new TextDecoderStream())
        .getReader();
      let buffer = "";
      try {
        while (true) {
          const chunk = await reader.read();
          if (chunk.done) break;
          buffer += chunk.value;
          const frames = buffer.split("\n\n");
          buffer = frames.pop() ?? "";
          for (const frame of frames) {
            const [type, body] = frame.split("\n");
            const payload = JSON.parse(body.slice(6));
            if (type === "event: delta")
              setAnswer((previous) => previous + payload.text);
            if (type === "event: sources") setSources(payload);
            if (type === "event: error") {
              setAnswer("");
              setSources([]);
              setNote(payload.message);
            }
            if (type === "event: done") {
              if (payload.status === "abstained")
                setNote("No supporting evidence was found in your documents.");
              else if (payload.degraded)
                setNote("Reranking was unavailable for this answer.");
            }
          }
        }
      } finally {
        await reader.cancel().catch(() => {});
      }
    } catch {
      if (signal.signal.aborted) setNote("Answer stopped.");
      else {
        setAnswer("");
        setSources([]);
        setNote("The answer could not be completed.");
      }
    } finally {
      if (controller.current === signal) setActive(false);
    }
  }

  return (
    <section className="ask" aria-labelledby="chat-title">
      <Mark chat />
      <h1 id="chat-title">Ask your documents</h1>
      <p>Get a cited answer from policies you can read.</p>
      <form className="composer" onSubmit={ask}>
        <textarea
          aria-label="Question"
          name="question"
          placeholder="What would you like to know?"
          rows={3}
          maxLength={2000}
          required
          value={question}
          readOnly={active}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <div className="composer-controls">
          <select
            aria-label="Document scope"
            value={scope}
            disabled={active}
            onChange={(event) => setScope(event.target.value)}
          >
            <option value="">All ready documents</option>
            {scope && !options.some((doc) => doc.id === scope) && (
              <option value={scope}>Selected document unavailable</option>
            )}
            {options.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.filename}
              </option>
            ))}
          </select>
          {active ? (
            <button type="button" onClick={() => controller.current?.abort()}>
              Stop
            </button>
          ) : (
            <button className="primary">
              Ask <Icon name="arrow" />
            </button>
          )}
        </div>
        {scopeNote && <small>{scopeNote}</small>}
      </form>
      {active && !answer && <p role="status">Searching authorized sources…</p>}
      {answer && <h2>Answer</h2>}
      <div className="answer" aria-live="polite">
        {answer.split(/(\[\[S[1-5]\]\])/).map((part, index) => {
          const source = sources.find((item) => `[[${item.id}]]` === part);
          return source ? (
            <Fragment key={index}>
              <a href={source.url} title={source.location ?? undefined}>
                {source.label}
                {source.location && ` · ${source.location}`}
              </a>
            </Fragment>
          ) : (
            <Fragment key={index}>{part}</Fragment>
          );
        })}
      </div>
      {note && (
        <p role="status" className="notice">
          {note}
        </p>
      )}
      {!active && !answer && !note && (
        <div className="suggestions">
          <h2>Try a question</h2>
          {[
            "What is the annual outpatient limit?",
            "How do I submit a claim?",
            "Is there a waiting period?",
          ].map((example) => (
            <button
              key={example}
              className="quiet"
              onClick={() => setQuestion(example)}
            >
              {example}
              <Icon name="arrow" />
            </button>
          ))}
        </div>
      )}
      <hr />
      <small>
        Single question · No saved history. Questions and selected evidence may
        be sent to OpenRouter.
      </small>
    </section>
  );
}

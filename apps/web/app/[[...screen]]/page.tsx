import { notFound } from "next/navigation";
import Workspace from "../workspace";

const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ screen?: string[] }>;
  searchParams: Promise<{ document?: string | string[] }>;
}) {
  const path = (await params).screen ?? [];
  const [screen = "documents", documentId, extra] = path;
  if (
    !["documents", "ask", "audit", "sign-in"].includes(screen) ||
    extra ||
    (documentId && (screen !== "documents" || !uuid.test(documentId)))
  ) {
    notFound();
  }

  const { document } = await searchParams;
  const scopedDocumentId =
    screen === "ask" && typeof document === "string" && uuid.test(document)
      ? document
      : undefined;
  return (
    <Workspace
      key={documentId ?? screen}
      screen={screen}
      documentId={documentId}
      scopedDocumentId={scopedDocumentId}
    />
  );
}

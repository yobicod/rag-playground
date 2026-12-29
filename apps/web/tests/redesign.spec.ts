import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const id = "31d1c499-e21e-46fc-94de-a40488b4f96b";
const filename = "Horizon Health Plus.pdf";
const preview = `/api/documents/${id}/artifacts/fixture`;
const fixture = {
  id,
  filename,
  is_owner: true,
  owner: "alice@example.test",
  status: "READY",
  mime: "application/pdf",
  error_code: null,
  created_at: "2026-12-28T00:00:00Z",
};
const pathToPreview = path.resolve("../../fixtures/EN-SYN-01.png");
const account = { email: "alice@example.test" };

async function stubAPI(page: Page) {
  let signedIn = false;
  let deleted = false;
  let uploaded = false;
  let granted = false;
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    if (path === "/api/auth/login") {
      expect(request.postDataJSON()).toEqual({
        ...account,
        password: "synthetic-fixture",
      });
      signedIn = true;
      return route.fulfill({ json: account });
    }
    if (path === "/api/auth/logout") {
      signedIn = false;
      return route.fulfill({ json: { status: "signed_out" } });
    }
    if (!signedIn)
      return route.fulfill({ status: 401, json: { detail: "Unauthorized" } });
    if (path === "/api/me") return route.fulfill({ json: account });
    if (path === "/api/documents" && method === "POST") {
      expect(request.postData()).toContain(
        'name="external_processing_acknowledged"',
      );
      expect(request.postData()).toContain('filename="Summit.pdf"');
      uploaded = true;
      return route.fulfill({
        status: 202,
        json: { document_id: "fixture-upload", status: "PENDING" },
      });
    }
    if (path === "/api/documents") {
      const shared = {
        ...fixture,
        is_owner: false,
        owner: "claims.review@example.test",
      };
      const items = [
        ...(deleted ? [] : [fixture]),
        {
          ...shared,
          id: "2",
          filename: "Claims process.png",
          mime: "image/png",
        },
        {
          ...fixture,
          id: "3",
          filename: "Outpatient benefits.docx",
          mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        },
        {
          ...fixture,
          id: "4",
          filename: "Accident rider.pdf",
          status: "FAILED",
          error_code: "OCR_TIMEOUT",
        },
        {
          ...shared,
          id: "5",
          filename:
            "Travel protection and emergency medical assistance – 2026.pdf",
          status: "PROCESSING",
        },
        {
          ...fixture,
          id: "6",
          filename: "แบบฟอร์มเคลม.jpg",
          mime: "image/jpeg",
        },
      ];
      if (uploaded)
        items.push({
          ...fixture,
          id: "fixture-upload",
          filename: "Summit.pdf",
          status: "PENDING",
        });
      return route.fulfill({ json: { items, has_more: false } });
    }
    if (path === `/api/documents/${id}` && method === "DELETE") {
      deleted = true;
      return route.fulfill({ status: 202, json: { status: "DELETED" } });
    }
    if (path === `/api/documents/${id}` && !deleted) {
      return route.fulfill({ json: { ...fixture, preview_url: preview } });
    }
    if (path === preview && !deleted) {
      return route.fulfill({
        contentType: "image/png",
        path: pathToPreview,
      });
    }
    if (path === "/api/principals") {
      return route.fulfill({
        json: [{ id: "bob", label: "bob@example.test", type: "user" }],
      });
    }
    if (path.endsWith("/permissions")) {
      if (method === "POST") {
        expect(request.postDataJSON()).toEqual({
          principal_id: "bob",
          principal_type: "user",
        });
        granted = true;
      }
      return route.fulfill({
        json: granted
          ? [{ id: "grant", label: "bob@example.test", principal_type: "user" }]
          : [],
      });
    }
    if (path.endsWith("/permissions/grant") && method === "DELETE") {
      granted = false;
      return route.fulfill({ status: 204 });
    }
    if (path === "/api/chat") {
      expect(request.postDataJSON()).toEqual({
        question: "What is covered?",
        document_ids: [id],
      });
      const events = [
        [
          "sources",
          [{ id: "S1", label: filename, location: "page 2", url: preview }],
        ],
        ["delta", { text: "The annual limit is THB 5,000. [[S1]]" }],
        ["done", { status: "answered" }],
      ];
      return route.fulfill({
        contentType: "text/event-stream",
        body: events
          .map(
            ([type, body]) =>
              `event: ${type}\ndata: ${JSON.stringify(body)}\n\n`,
          )
          .join(""),
      });
    }
    return route.fulfill({
      status: 404,
      json: { detail: "Document not found" },
    });
  });
}

async function capture(page: Page, width: number, name: string, path: string) {
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(width);
  await page.screenshot({ path, fullPage: true, animations: "disabled" });
}

for (const width of [1440, 1280, 768, 390]) {
  test(`redesign at ${width}px`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: 880 });
    await stubAPI(page);
    const shot = (name: string, file: string) =>
      capture(page, width, name, info.outputPath(file + ".png"));
    await page.goto("/sign-in");
    await shot("Sign in", "sign-in");
    await page.getByLabel("Email").fill(account.email);
    await page.getByLabel("Password").fill("synthetic-fixture");
    await page.getByRole("button", { name: "Sign in" }).click();
    const rowLink = page.getByRole("link", { name: filename, exact: true });
    await expect(rowLink).toBeVisible();
    await shot("Documents", "documents");
    await page.getByRole("searchbox").fill("missing fixture");
    await expect(page.getByText("No matching documents")).toBeVisible();
    await page.getByRole("searchbox").clear();

    await page.getByRole("button", { name: "Upload document" }).click();
    const upload = page.getByRole("dialog", { name: "Upload document" });
    await shot("Upload document", "upload");
    await upload.getByLabel("File").setInputFiles({
      name: "Summit.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("synthetic fixture"),
    });
    await upload.getByRole("checkbox").check();
    await upload.getByRole("button", { name: "Upload", exact: true }).click();
    await expect(page.getByRole("link", { name: "Summit.pdf" })).toBeVisible();

    await page.getByRole("button", { name: `Actions for ${filename}` }).click();
    await page.getByRole("button", { name: "Manage access" }).click();
    await shot("Manage access", "sharing");
    const share = page.getByRole("dialog", { name: "Manage access" });
    await share.getByLabel("Share with").selectOption("bob");
    await share.getByRole("button", { name: "Grant read access" }).click();
    const revoke = share.getByRole("button", {
      name: "Revoke bob@example.test",
    });
    await expect(revoke).toBeVisible();
    await revoke.click();
    await expect(revoke).toHaveCount(0);
    await share.getByRole("button", { name: "Close" }).click();

    await rowLink.click();
    await expect(
      page.getByRole("img", { name: `Preview of ${filename}` }),
    ).toBeVisible();
    await expect
      .poll(() =>
        page
          .getByRole("img", { name: `Preview of ${filename}` })
          .evaluate((image: HTMLImageElement) => image.naturalWidth),
      )
      .toBeGreaterThan(1);
    await shot(filename, "reader");
    await page.getByRole("link", { name: "Ask this document" }).click();
    await expect(page.getByLabel("Document scope")).toHaveValue(id);
    await shot("Ask your documents", "ask");
    await page
      .getByRole("textbox", { name: "Question" })
      .fill("What is covered?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(
      page.getByRole("link", { name: `${filename} · page 2` }),
    ).toHaveAttribute("href", preview);
    await shot("Ask your documents", "answer");

    await page.goto(`/documents/${id}`);
    await page.getByRole("button", { name: "Delete document" }).click();
    await shot("Delete document?", "delete");
    await page.getByRole("button", { name: "Delete permanently" }).click();
    await expect(
      page.getByRole("heading", { name: "Documents", exact: true }),
    ).toBeVisible();
    await expect(rowLink).toHaveCount(0);
    await page.goto(`/documents/${id}`);
    await expect(
      page.getByRole("heading", { name: "Document unavailable" }),
    ).toBeVisible();
    if (width <= 950)
      await page.getByRole("button", { name: "Open navigation" }).click();
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  });
}

test("operational audit is restricted and readable on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  let role = "user";
  let auditRequests = 0;
  await page.route("**/api/me", (route) =>
    route.fulfill({ json: { ...account, role } }),
  );
  await page.route("**/api/audit", (route) => {
    auditRequests++;
    return route.fulfill({
      json: {
        summary: {
          ingestion_failures: 2,
          cleanup_failures: 1,
          cleanup_pending: 1,
          oldest_pending_seconds: 120,
          longest_recent_cleanup_seconds: 42,
        },
        stage_timings_24h: [
          { stage: "cleanup", attempts: 4, unsuccessful_attempts: 1, p95_ms: 250 },
        ],
        events: [{
          timestamp: "2026-12-29T12:00:00Z",
          action: "cleanup",
          outcome: "failed",
          duration_ms: 250,
        }],
      },
    });
  });

  await page.goto("/audit");
  await expect(page.getByText("Administrator access required.")).toBeVisible();
  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(page.getByRole("link", { name: "Operational audit" })).toHaveCount(0);
  expect(auditRequests).toBe(0);

  role = "admin";
  await page.reload();
  await expect(page.getByRole("heading", { name: "Operational audit" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Recent activity" })).toContainText("Failed");
  await expect(page.getByRole("table", { name: "Stage timings over 24 hours" })).toContainText("250 ms");
  await expect(page.getByText("2 min", { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await expect(page.getByRole("link", { name: "Operational audit" })).toHaveAttribute("aria-current", "page");
});

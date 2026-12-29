import { expect, test } from "@playwright/test";

const source = {
  id: "S1",
  label: "Policy.pdf",
  location: "page 2",
  url: "/api/documents/fixture/download#page=2",
};

function frame(type: string, data: unknown) {
  return `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`;
}

const partial =
  frame("sources", [source]) +
  frame("delta", { text: "Covered benefit. [[S1]]" });

test.beforeEach(async ({ page }) => {
  await page.route("**/api/me", (route) =>
    route.fulfill({ json: { email: "reader@example.test", role: "user" } }),
  );
  await page.route("**/api/documents**", (route) =>
    route.fulfill({ json: { items: [], has_more: false } }),
  );
});

for (const [scenario, body, notice] of [
  [
    "revoked access",
    partial + frame("error", { code: "evidence_unavailable", message: "Document access changed." }),
    "Document access changed.",
  ],
  [
    "malformed event",
    partial + "event: delta\ndata: invalid\n\n",
    "The answer could not be completed.",
  ],
  [
    "abstention",
    frame("done", { status: "abstained" }),
    "No supporting evidence was found in your documents.",
  ],
]) {
  test(`chat clears prior answers and citations on ${scenario}`, async ({ page }) => {
    let calls = 0;
    await page.route("**/api/chat", (route) => {
      expect(route.request().postDataJSON()).toEqual({ question: "วงเงินเท่าไร" });
      return route.fulfill({
        contentType: "text/event-stream",
        body: ++calls === 1
          ? partial + frame("done", { status: "answered", degraded: true })
          : body,
      });
    });
    await page.goto("/ask");
    await page.getByLabel("Question").fill("  วงเงินเท่าไร  ");
    const ask = page.getByRole("button", { name: "Ask", exact: true });
    await ask.click();
    await expect(page.getByText("Reranking was unavailable for this answer.")).toBeVisible();
    const citation = page.locator(`a[href="${source.url}"]`);
    await expect(citation.first()).toBeVisible();
    await expect(page.getByText(/Covered benefit/)).toBeVisible();
    await ask.click();
    await expect(page.getByText(notice)).toBeVisible();
    await expect(citation).toHaveCount(0);
    await expect(page.getByText(/Covered benefit/)).toHaveCount(0);
    await expect(ask).toBeEnabled();
    expect(calls).toBe(2);
  });
}

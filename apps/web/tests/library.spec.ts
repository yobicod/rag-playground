import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const password = process.env.POLICY_BROWSER_PASSWORD;

async function signIn(page: Page, email: string) {
  await page.goto("/");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password!);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Documents", exact: true }),
  ).toBeVisible();
}

test("owner shares and revokes a document for a mobile reader", async ({
  page,
  browser,
}) => {
  test.skip(!password, "Set synthetic browser test account password");
  await signIn(page, "alice@example.test");
  const filename = `policy-${Date.now()}.pdf`;
  const file = path.resolve("../../fixtures/EN-SYN-01.pdf");
  await page.getByRole("button", { name: "Upload document" }).click();
  const upload = page.getByRole("dialog", { name: "Upload document" });
  // Use a unique name while keeping the real PDF fixture bytes.
  const { readFile } = await import("node:fs/promises");
  await upload.getByLabel("File").setInputFiles({
    name: filename,
    mimeType: "application/pdf",
    buffer: await readFile(file),
  });
  await upload.getByRole("checkbox").check();
  await upload.getByRole("button", { name: "Upload", exact: true }).click();
  const row = page.getByRole("listitem").filter({ hasText: filename });
  await expect(row).toBeVisible();
  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  try {
    const reader = await mobile.newPage();
    await signIn(reader, "bob@example.test");
    await expect(reader.getByText(filename)).toHaveCount(0);
    await row.getByRole("button", { name: `Actions for ${filename}` }).click();
    await page.getByRole("button", { name: "Manage access" }).click();
    const share = page.getByRole("dialog", { name: "Manage access" });
    await share
      .getByLabel("Share with")
      .selectOption({ label: "bob@example.test (user)" });
    await share.getByRole("button", { name: "Grant read access" }).click();
    const revoke = share.getByRole("button", {
      name: "Revoke bob@example.test",
    });
    await expect(revoke).toBeVisible();
    await expect(
      reader.getByRole("link", { name: filename, exact: true }),
    ).toBeVisible({ timeout: 12_000 });
    if (process.env.POLICY_BROWSER_WITH_INFERENCE === "1") {
      await expect(row.getByText(/ready/i)).toBeVisible({ timeout: 20_000 });
      await reader.getByRole("link", { name: filename, exact: true }).click();
      await expect(
        reader.getByRole("img", { name: `Preview of ${filename}` }),
      ).toBeVisible();
      await reader.getByRole("link", { name: "Ask this document" }).click();
      await reader
        .getByLabel("Question")
        .fill("What is the roadside assistance limit?");
      await reader.getByRole("button", { name: "Ask", exact: true }).click();
      await expect(reader.getByText("The limit is THB 2500.")).toBeVisible();
      await expect(
        reader.getByRole("link", { name: new RegExp(filename) }),
      ).toBeVisible();
    }
    await expect(
      reader.getByRole("button", { name: "Manage access" }),
    ).toHaveCount(0);
    await revoke.click();
    await expect(revoke).toHaveCount(0);
    await expect(
      reader.getByRole("link", { name: filename, exact: true }),
    ).toHaveCount(0, { timeout: 12_000 });
    expect(
      await reader.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(390);
    await share.getByRole("button", { name: "Close", exact: true }).click();
    await row.getByRole("button", { name: `Actions for ${filename}` }).click();
    await page.getByRole("button", { name: "Delete document" }).click();
    await page.getByRole("button", { name: "Delete permanently" }).click();
    await expect(row).toHaveCount(0);
  } finally {
    await mobile.close();
  }
});

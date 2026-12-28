import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  use: {
    baseURL: process.env.POLICY_BROWSER_URL ?? "http://localhost:3000",
    launchOptions: { executablePath: process.env.POLICY_CHROME_BINARY },
  },
});

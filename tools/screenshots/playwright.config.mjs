// The browser tests that run on every pull request (.github/workflows/checks.yml).
//   tests/pages.spec.mjs  every page works
//   tests/looks.spec.mjs  the steady pages still look the same as tests/__screenshots__
import { defineConfig, devices } from "@playwright/test";

const software3d = { args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] }; // no graphics card there

const safari = { toHaveScreenshot: { maxDiffPixels: 250, animations: "disabled" } }; // it smooths text a little differently each time

export default defineConfig({
  testDir: "tests",
  globalSetup: "./tests/setup.mjs",
  fullyParallel: true,
  workers: process.env.CI ? 4 : undefined,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: !!process.env.CI,
  timeout: 60_000,
  reporter: process.env.CI ? [["list"], ["github"], ["html", { open: "never" }]] : "list",
  snapshotPathTemplate: "{testDir}/__screenshots__/{projectName}/{arg}{ext}",
  expect: { toHaveScreenshot: { maxDiffPixels: 60, animations: "disabled" } },
  use: {
    baseURL: process.env.BASE_URL || "https://localhost:8000",
    ignoreHTTPSErrors: true, // the test server signs its own certificate
    trace: "on-first-retry", // recording every test slows them all down
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chrome-desktop", use: { ...devices["Desktop Chrome"], launchOptions: software3d } },
    { name: "chrome-phone", use: { ...devices["Pixel 7"], launchOptions: software3d } },
    { name: "safari-desktop", expect: safari, use: { ...devices["Desktop Safari"], deviceScaleFactor: 1 } },
    { name: "safari-phone", expect: safari, use: { ...devices["iPhone 15"] } },
  ],
});

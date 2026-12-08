import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const EVIDENCE_DIR = path.resolve(process.cwd(), "..", "docs", "evidence", "phase3");

test.beforeAll(() => {
  fs.mkdirSync(EVIDENCE_DIR, { recursive: true });
});

test("Phase 3 live flow: Reset -> 3.10 -> 3.12 REPLACE -> Postgres COEXIST -> all edges -> inspector -> Decision Log -> zero console errors", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const consoleLogs: string[] = [];
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];

  page.on("console", (msg) => {
    const entry = `[${msg.type()}] ${msg.text()}`;
    consoleLogs.push(entry);
    if (msg.type() === "error") {
      consoleErrors.push(entry);
    }
  });
  page.on("pageerror", (err) => {
    pageErrors.push(err.message);
  });

  await page.goto("/workspace");

  // 1. Wait for real backend health, SSE live status, /meta legend, and /demo/events presets.
  await expect(page.getByTestId("backend-status")).toHaveText("OK");
  await expect(page.getByText("SSE: LIVE")).toBeVisible();
  await expect(page.getByText("7 events")).toBeVisible();

  // 2. Click Reset and confirm empty state with Seed Demo World CTA.
  await page.getByRole("button", { name: /^Reset$/i }).click();
  await expect(page.getByText("Memory Graph Empty")).toBeVisible();
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "01-empty-after-reset.png"),
    fullPage: false,
  });

  // 3. Preset #1 (Server A uses Python 3.10.) -> INSERT, Current node (allow cold-start embedding model load).
  await page.getByRole("button", { name: /#1 deploy-bot/i }).click();
  const node310 = page.locator('[role="button"][aria-label*="python_version 3.10"]');
  await expect(node310).toBeVisible({ timeout: 90_000 });
  await expect(node310).toContainText(/Current/i);
  await expect(page.getByTestId("latest-decision-action")).toContainText(/Insert/i);
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "02-before-replace-3.10.png"),
    fullPage: false,
  });

  // 3b. Preset #3 (legacy-sdk depends on Python 3.10) -> adds DEPENDS_ON edge.
  await page.getByRole("button", { name: /#3 ops-engineer/i }).click();
  await expect(
    page.locator('[role="button"][aria-label*="uses_package legacy-sdk"]')
  ).toBeVisible();

  // 4. Preset #6 (Server A migrated to Python 3.12.) -> REPLACE, 3.10 becomes Historical (dimmed), 3.12 is Current.
  await page.getByRole("button", { name: /#6 deploy-bot/i }).click();
  const node312 = page.locator('[role="button"][aria-label*="python_version 3.12"]');
  await expect(node312).toBeVisible();
  await expect(node312).toContainText(/Current/i);
  await expect(node310).toContainText(/Historical/i);
  await expect(page.getByTestId("latest-decision-action")).toContainText(/Replace/i);
  await expect(page.getByTestId("latest-decision-card")).toContainText(/margin/i);
  await expect(page.getByTestId("latest-decision-card")).toContainText(/score_new/i);
  // Wait briefly for Motion fade/glow transition to settle before capturing screenshot.
  await page.waitForTimeout(550);
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "03-after-replace-3.12.png"),
    fullPage: false,
  });

  // 5. Presets #4 & #5 (Staging Postgres 14 & Prod Postgres 16) -> COEXIST with scope tags on both nodes.
  await page.getByRole("button", { name: /#4 infra-ci/i }).click();
  const nodePg14 = page.locator('[role="button"][aria-label*="postgres_version 14"]');
  await expect(nodePg14).toBeVisible();

  await page.getByRole("button", { name: /#5 infra-ci/i }).click();
  const nodePg16 = page.locator('[role="button"][aria-label*="postgres_version 16"]');
  await expect(nodePg16).toBeVisible();
  await expect(nodePg14).toContainText(/Scoped/i);
  await expect(nodePg14).toContainText("env=staging");
  await expect(nodePg16).toContainText(/Scoped/i);
  await expect(nodePg16).toContainText("env=prod");
  await expect(page.getByTestId("latest-decision-action")).toContainText(/Coexist/i);
  await page.waitForTimeout(550);
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "04-coexist-postgres-scoped.png"),
    fullPage: false,
  });

  // 6. Add Preset #7 (Python 2.7 -> Contradicts edge) + click node 3.12 to inspect provenance and history chain.
  // Also verify edge legend lists all 4 edge styles.
  await page.getByRole("button", { name: /#7 unknown-scraper/i }).click();
  const node27 = page.locator('[role="button"][aria-label*="python_version 2.7"]');
  await expect(node27).toBeVisible();

  // Verify all 4 edge styles are rendered both in the legend and as live React Flow edges.
  const legend = page.getByLabel("Graph edge legend");
  const canvas = page.locator(".react-flow__edges");
  for (const edgeLabel of ["Supersedes", "Depends On", "Contradicts", "Scoped To"]) {
    await expect(legend).toContainText(edgeLabel);
    await expect(canvas).toContainText(edgeLabel);
  }

  await node312.click();
  const inspector = page.getByLabel("Claim details");
  await expect(inspector).toContainText("Provenance");
  await expect(inspector).toContainText("deploy-bot");
  await expect(inspector).toContainText("History Chain");
  await expect(inspector).toContainText("3.10");
  await expect(inspector).toContainText("3.12");
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "05-edges-and-inspector.png"),
    fullPage: false,
  });

  // 7. Switch to Decision Log, filter by action & source, click row to focus graph.
  await page.getByRole("button", { name: /Decision Log/i }).click();
  await expect(page.getByText("Decision Audit Log")).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(6);

  await page.getByLabel("Action").selectOption("REPLACE");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await expect(page.locator("tbody tr").first()).toContainText(/Replace/i);

  await page.getByLabel("Source").selectOption("deploy-bot");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.screenshot({
    path: path.join(EVIDENCE_DIR, "06-decision-log-filtered.png"),
    fullPage: false,
  });

  // Click filtered row -> returns to Live Graph with that claim selected.
  await page.locator("tbody tr").first().click();
  await expect(page.getByLabel("Claim details")).toContainText("3.12");

  // Save console log evidence and assert zero console or page errors.
  fs.writeFileSync(
    path.join(EVIDENCE_DIR, "console.log"),
    consoleLogs.length > 0 ? consoleLogs.join("\n") + "\n" : "(no console messages)\n",
    "utf-8"
  );
  expect(consoleErrors, `Unexpected console errors: ${consoleErrors.join("; ")}`).toEqual([]);
  expect(pageErrors, `Unexpected page errors: ${pageErrors.join("; ")}`).toEqual([]);
});

test("Malformed API response is rejected by Zod and displays an error toast without crashing", async ({
  page,
}) => {
  await page.route("**/decisions*", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ malformed: "not-a-decision-array" }),
    });
  });

  await page.goto("/workspace");
  await expect(page.getByTestId("backend-status")).toHaveText("OK");

  await page.getByRole("button", { name: /Decision Log/i }).click();
  const alertToast = page.getByRole("alert").first();
  await expect(alertToast).toBeVisible();
  await expect(alertToast).toContainText(/API request failed/i);
  await expect(page.getByText("Failed to load decisions from GET /decisions.")).toBeVisible();
});

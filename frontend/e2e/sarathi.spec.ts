import { expect, test } from "@playwright/test";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve(
  process.cwd(),
  "..",
  "docs",
  "test-reports",
  "screenshots"
);

test.describe("Sarathi E2E — Live Backend & Gemini Free Tier", () => {
  test("full demo journey, visual screenshots, and mobile responsiveness", async ({
    page,
  }) => {
    await page.goto("/");

    // 1. Demo authentication
    await expect(page.getByText("Release Operations Lead")).toBeVisible();
    await page.getByRole("button", { name: /Release Operations Lead/i }).click();

    // 2. Control Tower Dashboard
    await expect(
      page.getByRole("heading", { name: "Control Tower" })
    ).toBeVisible();
    await expect(page.getByText("Repository Specs")).toBeVisible();
    await expect(page.getByText(/BAAI\/bge-small-en-v1\.5/)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "01-overview.png"),
      fullPage: true,
    });

    // 3. Ingest Pipelines & Three-source ingestion
    await page.getByRole("button", { name: "Ingest Pipelines" }).click();
    await expect(
      page.getByRole("heading", { name: "Ingest Pipelines" })
    ).toBeVisible();
    await expect(page.getByText("GitHub Adapter")).toBeVisible();
    await expect(page.getByText("Teams Adapter")).toBeVisible();
    await expect(page.getByText("Jira Adapter")).toBeVisible();
    await page.getByRole("button", { name: "Ingest All Feeds" }).click();
    await expect(
      page.getByText("Recent Ingestion Batch Summary")
    ).toBeVisible({ timeout: 30_000 });

    // 4. Vector Segments
    await page.getByRole("button", { name: "Vector Segments" }).click();
    await expect(
      page.getByRole("heading", { name: "Vector Segments" })
    ).toBeVisible();
    await expect(page.getByText("Raw Artifact Payload").first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(
      page.getByText("Augmented Vector Input").first()
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "03-chunk-explorer.png"),
      fullPage: false,
    });

    // 5. Risk Dossiers
    await page.getByRole("button", { name: "Risk Dossiers" }).click();
    await expect(
      page.getByRole("heading", { name: "Risk Dossiers" })
    ).toBeVisible();
    await expect(page.getByText("PAY-104").first()).toBeVisible({
      timeout: 15_000,
    });
    await expect(
      page.getByText("Projected Bottlenecks & Operator Steps").first()
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "05-delivery-episodes.png"),
      fullPage: false,
    });

    // 6. Signal Copilot — Exact Jira lookup bypassing Gemini
    await page.getByRole("button", { name: "Signal Copilot" }).click();
    await expect(
      page.getByRole("heading", { name: "Signal Copilot" })
    ).toBeVisible();
    await page
      .getByRole("button", { name: /Direct Ticket Lookup/i })
      .click();
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(
      page.getByText("Direct SQL Route (No LLM)")
    ).toBeVisible({ timeout: 20_000 });

    // 7. Signal Copilot — Real Cross-source PAY-104 query with live Gemini
    await page
      .getByRole("button", { name: /Launch Risk Audit/i })
      .click();
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(page.getByText("Verified Artifacts").first()).toBeVisible({
      timeout: 45_000,
    });
    await expect(page.getByText(/gemini:gemini-3\.5-flash-lite/)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "02-ask-sarathi-cross-source.png"),
      fullPage: true,
    });

    // 8. Evidence Drawer via citation click + keyboard Escape close
    await page.getByRole("button", { name: /^E1\b/ }).first().click();
    await expect(
      page.getByRole("dialog", { name: "Evidence details" })
    ).toBeVisible({ timeout: 10_000 });
    await expect(
      page.getByText("Artifact Body")
    ).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "06-evidence-drawer.png"),
      fullPage: false,
    });
    await page.keyboard.press("Escape");
    await expect(
      page.getByRole("dialog", { name: "Evidence details" })
    ).toBeHidden();

    // 9. Ranking Trace
    await page
      .getByRole("button", { name: /Ranking Trace/i })
      .first()
      .click();
    await expect(
      page.getByRole("heading", { name: "Ranking Trace" })
    ).toBeVisible();
    await expect(
      page.getByText("Candidate Funnel & Score Progression")
    ).toBeVisible();
    await expect(page.getByText("Lexical (PG FTS)")).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "04-retrieval-inspector.png"),
      fullPage: true,
    });

    // 10. Mobile layout & keyboard navigation
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Open navigation menu" }).click();
    await expect(
      page.getByRole("dialog", { name: "Mobile navigation" })
    ).toBeVisible();
    await page.getByRole("button", { name: "Close navigation menu" }).click();
    await page.getByRole("button", { name: "Open navigation menu" }).focus();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "07-mobile-layout.png"),
      fullPage: false,
    });
  });
});

test.describe("Sarathi Browser Security & Error-State Matrix", () => {
  test("single-source filters, insufficient evidence, quota, backend down, 403, XSS, and workspace switch", async ({
    page,
  }) => {
    await page.route("**/health/ready", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          status: "ready",
          mode: "fixture",
          hardware_profile: "C_ULTRA_LITE",
          database: { connected: true, pgvector_installed: true, detail: null },
          llm: {
            provider: "gemini",
            model: "gemini-3.5-flash-lite",
            status: "configured",
          },
        }),
      });
    });

    await page.route("**/api/v1/demo/session", async (route) => {
      const body = route.request().postDataJSON() as { username: string };
      const isRestricted = body.username === "demo-restricted";
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          token: `tok-${body.username}`,
          username: body.username,
          workspaces: [
            {
              id: isRestricted ? "demo-restricted" : "demo-payment",
              name: isRestricted
                ? "Security & Compliance"
                : "Payment Gateway v2",
              is_synthetic: true,
            },
          ],
        }),
      });
    });

    await page.route("**/api/v1/overview*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          workspace_id: "demo-payment",
          is_synthetic: true,
          source_counts: {
            github: 2,
            teams_conversations: 2,
            teams_messages: 10,
            jira: 3,
          },
          chunk_counts: { total: 15, ready: 15, pending: 0, failed: 0 },
          episode_count: 1,
          runtime_config: {
            app_mode: "fixture",
            hardware_profile: "C_ULTRA_LITE",
            dense_model: "BAAI/bge-small-en-v1.5",
            dense_dimension: 384,
            reranker_model: "cross-encoder/ms-marco-MiniLM-L-6-v2",
            reranker_enabled: true,
            reranker_max_length: 512,
            dense_top_k: 20,
            lexical_top_k: 20,
            rerank_top_n: 10,
            evidence_top_k: 5,
            llm_provider: "gemini",
            llm_model: "gemini-3.5-flash-lite",
          },
          recent_jobs: [],
        }),
      });
    });

    await page.route("**/api/v1/episodes*", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify([]),
      });
    });

    let queryScenario:
      | "github"
      | "teams"
      | "jira"
      | "insufficient"
      | "quota"
      | "down"
      | "forbidden" = "github";

    await page.route("**/api/v1/query", async (route) => {
      if (queryScenario === "down") {
        await route.abort("failed");
        return;
      }
      if (queryScenario === "forbidden") {
        await route.fulfill({
          status: 403,
          contentType: "application/json",
          body: JSON.stringify({ detail: "Cross-workspace access denied" }),
        });
        return;
      }
      if (queryScenario === "quota") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            query_id: "q-quota",
            status: "quota_exhausted",
            stage: "completed",
            route: "hybrid",
            claims: [],
            citations: [],
            limitations: ["Gemini free-tier quota exceeded (no paid fallback)."],
            proposed_actions: [],
            freshness: { mode: "fixture" },
            generation: { provider: "gemini", model: "gemini-3.5-flash-lite" },
            timings_ms: { total_ms: 42 },
          }),
        });
        return;
      }
      if (queryScenario === "insufficient") {
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            query_id: "q-insuff",
            status: "insufficient_evidence",
            stage: "completed",
            route: "hybrid",
            claims: [],
            citations: [],
            limitations: ["No authorized evidence confirms production approval."],
            proposed_actions: [],
            freshness: { mode: "fixture" },
            generation: { provider: "gemini", model: "gemini-3.5-flash-lite" },
            timings_ms: { total_ms: 95 },
          }),
        });
        return;
      }

      const src = queryScenario;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          query_id: `q-${src}`,
          status: "answered",
          stage: "completed",
          route: "hybrid",
          claims: [
            {
              kind: "fact",
              text: `<img src=x onerror="window.__xss=1">Verified ${src} claim`,
              evidence_ids: ["E1"],
            },
          ],
          citations: [
            {
              id: "E1",
              source_type: src,
              record_id: "00000000-0000-0000-0000-000000000001",
              revision_id: "00000000-0000-0000-0000-000000000002",
              title: `${src} fixture doc`,
              excerpt: "Safe excerpt",
              timestamp: null,
              origin_url: "javascript:alert(1)",
              source_locator: {},
              verification_state: "verified",
            },
          ],
          limitations: [],
          proposed_actions: [],
          freshness: { mode: "fixture" },
          generation: { provider: "gemini", model: "gemini-3.5-flash-lite" },
          timings_ms: { total_ms: 110 },
        }),
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: /Release Operations Lead/i }).click();
    await page.getByRole("button", { name: "Signal Copilot" }).click();

    // GitHub, Teams, Jira single-source queries + XSS verification
    for (const src of ["github", "teams", "jira"] as const) {
      queryScenario = src;
      await page.getByRole("button", { name: "Submit question" }).click();
      await expect(page.getByText(`Verified ${src} claim`)).toBeVisible();
      const xssVal = await page.evaluate(
        () => (window as unknown as { __xss?: number }).__xss
      );
      expect(xssVal).toBeUndefined();
    }

    // Insufficient evidence
    queryScenario = "insufficient";
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(
      page.getByText("No authorized evidence confirms production approval.")
    ).toBeVisible();

    // Quota exhaustion
    queryScenario = "quota";
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(page.getByText(/quota exceeded/i)).toBeVisible();

    // Cross-workspace 403
    queryScenario = "forbidden";
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(
      page.getByText("Cross-workspace access denied")
    ).toBeVisible();

    // Backend unavailable
    queryScenario = "down";
    await page.getByRole("button", { name: "Submit question" }).click();
    await expect(page.getByText(/Backend service is unreachable/i)).toBeVisible();

    // Sign out & switch to restricted principal (cached state cleared)
    await page.getByRole("button", { name: "Log out" }).click();
    await page.getByRole("button", { name: /Compliance & Audit Viewer/i }).click();
    await expect(page.getByLabel("Authorized workspace")).toHaveValue(
      "demo-restricted"
    );
  });
});

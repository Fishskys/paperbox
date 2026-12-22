import { expect, test } from "./fixtures";
import { contrastFailures } from "./contrast";

const paper = { paper_id: "appearance-paper", title: "A precision timing converter", authors: ["Alice Chen", "Bob Li"], year: 2020, venue: "IEEE Journal of Solid-State Circuits", doi: "10.1234/timing", abstract: "A converter with calibrated resolution.", status: "AWAITING_FILE", files: [] };

for (const appearance of ["light", "dark"]) {
  test(`${appearance} workspace controls and panels are borderless`, async ({ page }) => {
    await page.addInitScript(value => localStorage.setItem("paperbox:theme", value), appearance);
    await page.route("**/api/papers?*", route => route.fulfill({ json: { total: 40, papers: [paper], facets: {} } }));
    await page.goto("/manage/library");
    await expect(page.getByText(paper.title)).toBeVisible();
    const gray = appearance === "dark" ? "rgb(60, 60, 60)" : "rgb(238, 238, 238)";
    await expect(page.locator(".list-toolbar .ant-input-affix-wrapper").first()).toHaveCSS("background-color", gray);
    await page.getByRole("button", { name: "连接与外观设置" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.locator('.ant-segmented[aria-label="外观"]')).toBeVisible();
    const controls = page.locator(".topbar, .ant-btn, .ant-input-affix-wrapper, .ant-select, .ant-drawer-header, .ant-segmented, .settings-section, .ant-pagination-item");
    const bordered = await controls.evaluateAll(elements => elements.filter(el => getComputedStyle(el).borderWidth !== "0px").map(el => el.className));
    expect(bordered).toEqual([]);
    await page.goto("/imports/new");
    const upload = page.locator(".ant-upload-drag").first();
    await expect(upload).toHaveCSS("border-width", "0px");
    await upload.hover();
    await expect(upload).toHaveCSS("border-width", "0px");
  });
  test(`${appearance} search tables share neutral headers and borderless pagination`, async ({ page }) => {
    await page.addInitScript(value => localStorage.setItem("paperbox:theme", value), appearance);
    const papers = [paper, { ...paper, paper_id: "second", title: "Second paper" }];
    await page.route("**/api/papers?*", route => route.fulfill({ json: { total: 40, papers, facets: {} } }));
    await page.route("**/api/search", route => route.fulfill({ json: { total: 40, recalled_papers: 40, took_ms: 1, results: papers.map(item => ({ ...item, evidence: [] })) } }));
    const gray = appearance === "dark" ? "rgb(60, 60, 60)" : "rgb(238, 238, 238)";
    for (const path of ["/search/standard", "/search?q=timing&recall_k=40"]) {
      await page.goto(path);
      await expect(page.getByRole("columnheader", { name: "论文", exact: true })).toHaveCSS("background-color", gray);
      const header = page.getByRole("columnheader", { name: "论文", exact: true });
      expect(await header.evaluate(el => getComputedStyle(el, "::before").backgroundColor)).not.toBe("rgba(0, 0, 0, 0)");
      await expect(page.locator(".ant-table-row + .ant-table-row td").first()).toHaveCSS("border-top-width", "1px");
      const searchButton = page.locator(".ant-input-affix-wrapper").getByRole("button", { name: "搜索论文" });
      await expect(searchButton.locator("svg")).toBeVisible();
      await expect(searchButton).toHaveCSS("background-color", gray);
      await searchButton.hover();
      await expect(searchButton).toHaveCSS("background-color", appearance === "dark" ? "rgb(81, 81, 81)" : "rgb(222, 222, 222)");
      await expect(searchButton).toHaveCSS("border-width", "0px");
      await expect(searchButton).toHaveCSS("transition-property", "background-color");
      await expect(searchButton).toHaveCSS("box-shadow", "none");
      await expect(searchButton).not.toHaveCSS("border-radius", "0px");
      const pages = page.locator(".ant-pagination");
      await expect(pages).toHaveCount(2);
      for (const pager of await pages.all()) {
        await expect(pager.locator(".ant-pagination-item-active")).toHaveCSS("border-width", "0px");
        const next = pager.locator(".ant-pagination-item-2");
        await next.hover();
        await expect(next).toHaveCSS("background-color", appearance === "dark" ? "rgb(54, 54, 54)" : "rgb(222, 222, 222)");
        await expect(pager.locator(".ant-pagination-item-active")).toHaveCSS("background-color", appearance === "dark" ? "rgb(73, 73, 73)" : "rgb(206, 206, 206)");
        const jump = pager.locator(".ant-pagination-options-quick-jumper input");
        await expect(jump).toHaveCSS("background-color", gray);
        await expect(jump).toHaveCSS("border-width", "0px");
        await jump.focus();
        await expect(jump).not.toHaveCSS("box-shadow", "none");
        await jump.blur();
        await expect(jump).toHaveCSS("box-shadow", "none");
      }
      await page.setViewportSize({width:390,height:844});
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      await page.setViewportSize({width:1280,height:900});
    }
  });
  test(`${appearance} search fields are neutral and shadowed only on focus`, async ({ page }) => {
    await page.addInitScript(value => localStorage.setItem("paperbox:theme", value), appearance);
    await page.route("**/api/papers?*", route => route.fulfill({ json: { total: 0, papers: [], facets: {} } }));
    const gray = appearance === "dark" ? "rgb(60, 60, 60)" : "rgb(238, 238, 238)";
    for (const path of ["/search", "/search/standard"]) {
      await page.goto(path);
      if (path === "/search") await page.getByText("筛选条件", { exact: true }).click();
      const fields = page.locator(":is(.search-form, .catalog-toolbar, .catalog-filters) :is(.ant-input-affix-wrapper, .ant-input-number, .ant-select, label > input.ant-input)");
      await expect(fields).toHaveCount(path === "/search" ? 9 : 8);
      for (const field of await fields.all()) {
        await expect(field).toHaveCSS("background-color", gray);
        await expect(field).toHaveCSS("border-width", "0px");
        await expect(field).toHaveCSS("box-shadow", "none");
      }
      const controls = page.locator(":is(.search-form, .catalog-toolbar, .catalog-filters) :is(.ant-input-number-action, .ant-input-search .ant-btn)");
      for (const control of await controls.all()) await expect(control).toHaveCSS("border-width", "0px");
      const search = page.locator(".search-row .ant-input-affix-wrapper, .catalog-toolbar .ant-input-affix-wrapper");
      await search.hover();
      await expect(search).toHaveCSS("box-shadow", "none");
      await search.locator("input").focus();
      await expect(search).not.toHaveCSS("box-shadow", "none");
      await search.locator("input").blur();
      await expect(search).toHaveCSS("box-shadow", "none");
    }
  });
  for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [390, 844]]) {
    test(`${appearance} pages have readable information at ${width}px`, async ({ page }, testInfo) => {
      test.setTimeout(90000);
      await page.setViewportSize({ width, height });
      await page.addInitScript(value => localStorage.setItem("paperbox:theme", value), appearance);
      await page.route("**/api/**", route => {
        const path = new URL(route.request().url()).pathname;
        if (path === "/api/auth/context" || path === "/api/jobs/queue") return route.fallback();
        if (path === "/api/papers") return route.fulfill({ json: { total: 1, papers: [paper], facets: {} } });
        if (path === `/api/papers/${paper.paper_id}`) return route.fulfill({ json: paper });
        if (path === "/api/jobs") return route.fulfill({ json: { total: 0, jobs: [] } });
        if (path === "/api/admin/cleanup/policy") return route.fulfill({ json: { automatic: false, interval_s: 3600, preview_hours: 24, batch_size: 100, days: { app_logs: 30 },
          log_rotation: { enabled: false, max_bytes: 52428800, backups: 5 }, upload_gc: { interval_s: 300, archive_hours: 24, retry_hours: 72 }, manual_only: ["multipart_uploads"],
          figure_cleanup_pending: 0, scheduler_status: { started: true, passes: 0, last: null } } });
        if (path === "/api/metadata/review") return route.fulfill({ json: { total: 0, sources: [], conflicts: [], conflicts_total: 0 } });
        if (path === "/api/admin/observability/memory") return route.fulfill({ json: { measured_at: "2026-11-06T02:00:00Z", backend: { rss_bytes: 104857600, pss_bytes: 80000000, processes: 1, partial: false, source: "backend", container: null, reason: null }, dependencies: {} } });
        if (path === "/api/admin/observability/logs") return route.fulfill({ json: { entries: [{ id: "1", timestamp: "2026-11-06T02:00:00Z", level: "ERROR", logger: "app.worker", message: "解析失败", request_id: "request-1", key_prefix: "admin" }], total: 1, offset: 0, limit: 50, available: true, reason: null, truncated: false, scanned_bytes: 1000, scan_limit_bytes: 8388608, measured_at: "2026-11-06T02:00:00Z" } });
        return route.fulfill({ status: 503, json: { detail: "测试服务暂不可用" } });
      });
      await page.route("**/health", route => route.fulfill({ json: { version: "0.9.0", degraded: true, services: { postgres: "ok", opensearch: "error", minio: "disabled", embedding: "unknown" } } }));
      const routes = ["/search", "/search/standard", "/search/history", "/reading/recent", `/reading/papers/${paper.paper_id}`, "/imports/new", "/imports/metadata", "/manage/library", "/manage/jobs", "/system/observability", "/system/observability?tab=logs", "/system/data", "/system/index", "/system/metadata", "/system/cleanup"];
      const results: Record<string, string[]> = {};
      for (const path of routes) {
        await page.goto(path);
        await expect(page.locator("main h1")).toBeVisible();
        await expect(page.locator(".ant-skeleton")).toHaveCount(0);
        await expect(page.getByText("PAPERBOX WORKSPACE", { exact: true })).toHaveCount(0);
        // Finish component entrance transitions before sampling computed colors.
        await page.addStyleTag({ content: "*, *::before, *::after { animation: none !important; transition: none !important; }" });
        results[path] = await contrastFailures(page);
        if (path === "/manage/library" || path === "/manage/jobs") {
          const fields = page.locator(".list-toolbar > *");
          await expect(fields).toHaveCount(2);
          const bounds = await fields.evaluateAll(items => items.map(item => item.getBoundingClientRect()));
          expect(bounds[0].top).toEqual(bounds[1].top);
          expect(bounds[0].height).toEqual(bounds[1].height);
          expect(bounds[1].left - bounds[0].right).toBeCloseTo(12);
        }
        if (path.endsWith("?tab=logs") && width >= 1366) {
          const rows = await page.locator(".system-log-filters > *").evaluateAll(items => items.map(item => item.getBoundingClientRect().bottom));
          expect(new Set(rows).size).toBe(2);
        }
        if (path === "/system/observability") {
          const card = page.locator(".system-metric-card").first();
          await expect(card).toHaveCSS("background-color", appearance === "dark" ? "rgb(60, 60, 60)" : "rgb(238, 238, 238)");
          await expect(card).toHaveCSS("border-radius", "8px");
        }
        const borders = await page.locator(".ant-btn, .ant-table-cell:not(.paper-table *), .ant-alert, .ant-tag, .ant-upload-drag, .ant-card, .ant-card-head, .ant-input-number, .ant-select, .ant-input-affix-wrapper").evaluateAll(elements =>
          [...new Set(elements.filter(el => el.getClientRects().length && getComputedStyle(el).borderWidth !== "0px").map(el => el.classList[0]))]);
        if (borders.length) results[path].push(`unexpected borders: ${borders.join(", ")}`);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
        if (overflow > 0) results[path].push(`overflow: ${overflow}px`);
        await page.screenshot({ path: testInfo.outputPath(`${path.replace(/[^\w-]/g, "-")}.png`) });
        if (path === "/search/standard") {
          await page.getByRole("button", { name: `论文信息 ${paper.title}` }).click();
          await expect(page.getByRole("dialog")).toBeVisible();
          results[`${path}/info`] = await contrastFailures(page);
          await page.screenshot({ path: testInfo.outputPath("paper-info.png"), fullPage: true });
        }
        if (path.startsWith("/reading/papers/")) {
          await page.getByRole("button", { name: "论文信息", exact: true }).click();
          await expect(page.getByRole("dialog", { name: "论文信息", exact: true })).toBeVisible();
          results[`${path}/info`] = await contrastFailures(page);
        }
      }
      await page.getByRole("button", { name: "连接与外观设置" }).click();
      await expect(page.getByRole("dialog", { name: "连接与外观", exact: true })).toBeVisible();
      results.settings = await contrastFailures(page);
      await testInfo.attach("contrast-audit", { body: JSON.stringify(results, null, 2), contentType: "application/json" });
      expect(Object.fromEntries(Object.entries(results).filter(([, failures]) => failures.length))).toEqual({});
    });
  }
}

test("system appearance responds live and a manual choice survives reload without losing drafts", async ({ page }) => {
  await page.route("**/api/papers?*", route => route.fulfill({ json: { total: 0, papers: [] } }));
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/search");
  const root = page.locator("html");
  await expect(root).toHaveAttribute("data-theme", "dark");
  await page.getByLabel("查询内容").fill("research draft");
  await page.emulateMedia({ colorScheme: "light" });
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.getByLabel("连接与外观设置").click();
  await page.getByText("深色", { exact: true }).click();
  await expect(root).toHaveAttribute("data-theme", "dark");
  await page.keyboard.press("Escape");
  await expect(page.getByLabel("查询内容")).toHaveValue("research draft");
  await page.reload();
  await expect(root).toHaveAttribute("data-theme", "dark");
});

test("result inspection follows selection, retries and preserves server ranking", async ({ page }) => {
  const results = [2021, 2024].map(year => ({ year, paper_id: String(year), title: `Paper ${year}`,
    authors: ["Chen"], score: 0.7, evidence: [], doi: "10.1000/example" }));
  await page.route("**/api/search", route => route.fulfill({ json: { results, total: 2, took_ms: 5 } }));
  let failed = false;
  await page.route("**/api/papers/*", route => {
    const paper = results.find(item => route.request().url().endsWith(item.paper_id))!;
    if (paper.year === 2024 && !failed) {
      failed = true;
      return route.fulfill({ status: 503, json: {} });
    }
    return route.fulfill({ json: { ...paper, abstract: `Abstract ${paper.year}` } });
  });
  await page.goto("/search?q=timing");
  await page.getByLabel("论文信息 Paper 2021").click();
  const panel = page.locator(".inspector");
  await expect(panel).toContainText("Abstract 2021");
  await page.getByLabel("论文信息 Paper 2024").click();
  await panel.getByRole("button", { name: /重\s*试/ }).click();
  await expect(panel).toContainText("Abstract 2024");
  await page.getByText("相关性优先", { exact: true }).click();
  await page.getByText("本页年份降序", { exact: true }).click();
  await expect(page.locator(".result-title a").first()).toHaveText("Paper 2024");
  await expect(panel.getByRole("button", { name: "上一篇" })).toBeDisabled();
  await panel.getByRole("button", { name: "下一篇" }).click();
  await expect(panel).toContainText("Abstract 2021");
  await expect(panel.getByRole("button", { name: "下一篇" })).toBeDisabled();
  await panel.getByRole("button", { name: "上一篇" }).click();
  await expect(panel).toContainText("Abstract 2024");
  await panel.getByLabel("关闭论文信息").click();
  await expect(panel).toHaveCount(0);
});

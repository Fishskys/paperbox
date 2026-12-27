import { readFile } from "node:fs/promises";
import { expect, test } from "./fixtures";
import { contrastFailures } from "./contrast";

const sample = { rss_bytes: 536870912, pss_bytes: null, processes: 3, partial: false, source: "container", container: "paperbox-postgres", reason: null };
const logs = Array.from({ length: 55 }, (_, index) => ({ id: String(index), timestamp: "2026-11-06T02:00:00Z", level: "ERROR", logger: "app.worker", request_id: `r${index}`, key_prefix: "admin", message: `failed ${index}\nTraceback:\n  failure details` }));

for (const width of [1440, 390]) {
  test(`status cards and log filters work at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.emulateMedia({ colorScheme: "dark" });
    let probes = 0;
    await page.route("**/health", route => {
      probes++;
      return route.fulfill({ json: { version: "test", degraded: false, services: { postgres: "ok", opensearch: "ok", embedding: "ok", rerank: "error", docling: "disabled" },
        dependencies: { embedding: { required: false }, rerank: { required: false, reason: "重排服务故障" } } } });
    });
    await page.route("**/api/admin/observability/memory", route => route.fulfill({ json: {
      measured_at: "2026-11-06T02:00:00Z", backend: { ...sample, source: "backend", container: null },
      dependencies: { postgres: sample, opensearch: { ...sample, container: "paperbox-opensearch", partial: true },
        embedding: { ...sample, container: "custom-shared-embedding" }, rerank: { ...sample, container: "custom-shared-embedding" },
        docling: { ...sample, source: "unavailable", container: null, rss_bytes: null, reason: "远程依赖，未采集本地内存" } },
    } }));
    const calls: URL[] = [];
    await page.route("**/api/admin/observability/logs**", route => {
      const url = new URL(route.request().url()); calls.push(url);
      const exporting = url.pathname.endsWith("/export");
      const offset = Number(url.searchParams.get("offset") || "0");
      const filtered = url.searchParams.get("q") ? logs.filter(entry => entry.message.includes(url.searchParams.get("q")!)) : logs;
      return route.fulfill({ json: { entries: exporting ? filtered : filtered.slice(offset, offset + 50), total: filtered.length, offset, limit: exporting ? filtered.length : 50,
        available: true, reason: null, truncated: true, scanned_bytes: 8388608, scan_limit_bytes: 8388608, measured_at: "2026-11-06T02:00:00Z" } });
    });
    await page.goto("/system/status");
    await expect(page).toHaveURL(/\/system\/observability$/);
    await expect(page.getByRole("heading", { name: "数据与日志" })).toBeVisible();
    await expect(page.locator(".system-metric-card")).toHaveCount(5);
    await expect(page.locator(".ant-card-head-title", { hasText: "Embedding" })).toHaveCount(1);
    await expect(page.locator(".ant-card-head-title", { hasText: "Docling" })).toBeVisible();
    const embedding = page.locator(".system-metric-card").filter({ has: page.locator(".ant-card-head-title", { hasText: "Embedding" }) });
    await expect(embedding.getByText("向量", { exact: true })).toBeVisible();
    await expect(embedding.getByText("重排", { exact: true })).toBeVisible();
    await expect(embedding.getByText("重排服务故障", { exact: true })).toBeVisible();
    await expect(embedding.getByText("可选依赖", { exact: true })).toHaveCount(2);
    await expect(embedding.locator(".system-memory-value")).toHaveCount(1);
    await expect(page.getByText("部分进程未采集")).toBeVisible();
    await expect(page.getByText("远程依赖，未采集本地内存")).toBeVisible();
    const columns = await page.locator(".system-status-grid").evaluate(element => getComputedStyle(element).gridTemplateColumns.split(" ").length);
    expect(columns).toBe(width === 1440 ? 3 : 1);
    await page.screenshot({ path: testInfo.outputPath("status.png"), fullPage: true });
    await page.getByRole("button", { name: "刷新状态" }).click();
    await expect.poll(() => probes).toBe(2);
    await page.getByRole("tab", { name: "日志", exact: true }).click();
    const defaults = await page.evaluate(() => {
      const start = new Date(), end = new Date();
      start.setDate(start.getDate() - 7);
      start.setHours(0, 0, 0, 0);
      end.setHours(23, 59, 59, 999);
      return [start.toISOString(), end.toISOString()];
    });
    const range = () => ["since", "until"].map(key => calls.at(-1)?.searchParams.get(key));
    await expect.poll(range).toEqual(defaults);
    await page.getByLabel("开始时间").click({ position: { x: 8, y: 10 } });
    const panel = page.locator(".ant-picker-panel-container");
    await expect(panel).toBeVisible();
    await expect(panel).toHaveCSS("background-color", "rgb(48, 48, 48)");
    await expect(panel).toBeInViewport({ ratio: 0.99 });
    await page.keyboard.press("Escape");
    await expect(page).toHaveURL(/tab=logs/);
    await expect(page.getByText(/未覆盖全部历史/)).toBeVisible();
    const pagers = page.locator(".system-log-table .ant-pagination");
    await expect(pagers).toHaveCount(2);
    await pagers.first().getByRole("listitem", { name: "2", exact: true }).click();
    await expect.poll(() => calls.at(-1)?.searchParams.get("offset")).toBe("50");
    await expect(page.locator(".system-log-table .ant-pagination-item-active")).toHaveText(["2", "2"]);
    const jump = pagers.first().locator(".ant-pagination-options-quick-jumper input");
    await jump.fill("1"); await jump.press("Enter");
    await expect.poll(() => calls.at(-1)?.searchParams.get("offset")).toBe("0");
    await expect(page.locator(".system-log-table .ant-pagination-item-active")).toHaveText(["1", "1"]);
    await pagers.last().getByRole("listitem", { name: "2", exact: true }).click();
    await expect.poll(() => calls.at(-1)?.searchParams.get("offset")).toBe("50");
    await page.getByLabel("关键词", { exact: true }).fill("failed");
    await page.getByLabel("模块", { exact: true }).fill("app.worker");
    await page.getByLabel("请求 ID", { exact: true }).fill("r1");
    await page.getByLabel("开始时间").fill("2026-11-06 00:00:00");
    await page.getByLabel("开始时间").press("Enter");
    await page.getByLabel("结束时间").fill("2026-11-07 00:00:00");
    await page.getByLabel("结束时间").press("Enter");
    await page.getByLabel("级别", { exact: true }).click();
    await page.locator(".ant-select-item-option").filter({ hasText: "ERROR" }).click();
    await page.getByRole("button", { name: "查询", exact: true }).click();
    await expect.poll(() => calls.at(-1)?.searchParams.get("logger")).toBe("app.worker");
    const last = calls.at(-1)!;
    expect(last.searchParams.get("level")).toBe("ERROR");
    expect(last.searchParams.get("request_id")).toBe("r1");
    expect(last.searchParams.get("since")).toBe(await page.evaluate(() => new Date("2026-11-06T00:00").toISOString()));
    expect(last.searchParams.get("offset")).toBe("0");
    await page.locator(".ant-table-row-expand-icon").first().click();
    await expect(page.getByText(/failure details/)).toBeVisible();
    const downloaded = page.waitForEvent("download");
    await page.getByRole("button", { name: "导出筛选结果" }).click();
    const download = await downloaded;
    const report = JSON.parse(await readFile((await download.path())!, "utf8"));
    expect(report.entries).toHaveLength(55);
    expect(report.truncated).toBe(true);
    expect(calls.at(-1)?.pathname).toMatch(/\/export$/);
    expect(calls.at(-1)?.searchParams.get("since")).toBe(last.searchParams.get("since"));
    await page.getByRole("button", { name: "重置", exact: true }).click();
    await expect.poll(range).toEqual(defaults);
    await expect(page.getByLabel("关键词", { exact: true })).toHaveValue("");
    await page.screenshot({ path: testInfo.outputPath("logs.png"), fullPage: true });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.addStyleTag({ content: "*,*::before,*::after{animation:none!important;transition:none!important}" });
    expect(await contrastFailures(page)).toEqual([]);
    await page.reload();
    await expect(page.getByRole("tab", { name: "日志", exact: true })).toHaveAttribute("aria-selected", "true");
    expect(probes).toBe(2);
  });
}

test("unconfigured logs and export errors are explicit", async ({ page }) => {
  await page.route("**/api/admin/observability/logs**", route => route.fulfill({ json: {
    entries: [], total: 0, offset: 0, limit: 50, available: false, reason: "未配置应用文件日志（LOG_FILE），暂无可读取日志", truncated: false,
    scanned_bytes: 0, scan_limit_bytes: 8388608, measured_at: "2026-11-06T02:00:00Z",
  } }));
  await page.goto("/system/observability?tab=logs");
  await expect(page.getByText(/未配置应用文件日志/)).toBeVisible();
  await expect(page.getByRole("button", { name: "导出筛选结果" })).toBeDisabled();
  await page.route("**/api/admin/observability/logs**", route => route.fulfill({ status: 500, json: { detail: "读取失败" } }));
  await page.getByRole("button", { name: "刷新日志" }).click();
  await expect(page.getByText("读取失败", { exact: true })).toBeVisible();
  await page.getByLabel("开始时间").fill("2026-11-07 00:00:00");
  await page.getByLabel("开始时间").press("Enter");
  await page.getByLabel("结束时间").fill("2026-11-06 00:00:00");
  await page.getByLabel("结束时间").press("Enter");
  await page.getByRole("button", { name: "查询", exact: true }).click();
  await expect(page.getByText("开始时间不能晚于结束时间", { exact: true })).toBeVisible();
});

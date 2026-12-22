import { expect, test } from "./fixtures";

test("retry replays the failed page with its submitted filters", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route("**/api/search", route => {
    requests.push(route.request().postDataJSON());
    return requests.length === 1 ? route.fulfill({ status: 503, json: {} }) :
      route.fulfill({ json: { total: 0, took_ms: 2, results: [] } });
  });
  await page.goto("/search?q=clock&recall_k=30&top_k=10&page=2&doi=10.1234/test");
  await page.getByRole("button", { name: /重\s*试/ }).click();
  await expect(page.getByText("没有匹配的论文")).toBeVisible();
  expect(requests[1]).toEqual(requests[0]);
});

test("pagination uses submitted page size until a new search is submitted", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route("**/api/search", (route) => {
    const body = route.request().postDataJSON();
    requests.push(body);
    return route.fulfill({ json: { total: 35, recalled_papers: 35, took_ms: 1, mode: "hybrid",
      results: [{ paper_id: `p-${body.offset}`, title: `Result ${body.offset}`, authors: [], evidence: [] }],
    } });
  });
  await page.goto("/search?q=timing&recall_k=35&top_k=20");
  await expect(page.getByRole("link", { name: "Result 0", exact: true })).toBeVisible();
  const pageSize = page.getByRole("spinbutton", { name: "每页结果数" });
  await pageSize.fill("10");
  await expect(page.locator(".ant-pagination-item")).toHaveText(["1", "2", "1", "2"]);
  expect(requests).toHaveLength(1);
  await page.locator(".ant-pagination-item-2").last().click();
  await expect(page.getByRole("link", { name: "Result 20", exact: true })).toBeVisible();
  expect(requests.at(-1)).toMatchObject({ top_k: 20, offset: 20 });
  await pageSize.fill("10");
  await page.getByRole("button", { name: "搜索论文" }).click();
  await expect.poll(() => requests.at(-1)).toMatchObject({ top_k: 10, offset: 0 });
  await expect(page.locator(".ant-pagination-item")).toHaveText(["1", "2", "3", "4", "1", "2", "3", "4"]);
  await page.locator(".ant-pagination-item-2").first().click();
  await expect(page.getByRole("link", { name: "Result 10", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("link", { name: "Result 10", exact: true })).toBeVisible();
  expect(requests.at(-1)).toMatchObject({ top_k: 10, offset: 10 });
});

test("smart search starts with ten recalled papers and ten results per page", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route("**/api/search", (route) => {
    requests.push(route.request().postDataJSON());
    return route.fulfill({ json: { total: 10, total_scope: "candidate_window", took_ms: 20,
      mode: "hybrid", backend: "native", recalled_papers: 10,
      results: [{ paper_id: "p-default", title: "Default result", authors: [], evidence: [] }],
    } });
  });
  await page.goto("/search?q=timing");
  await expect(page.getByRole("spinbutton", { name: "召回论文数" })).toHaveValue("10");
  await expect(page.getByRole("spinbutton", { name: "每页结果数" })).toHaveValue("10");
  await expect(page.getByRole("link", { name: "Default result", exact: true })).toBeVisible();
  expect(requests.at(-1)).toMatchObject({ recall_k: 10, top_k: 10, offset: 0 });
  await page.getByRole("textbox", { name: "查询内容" }).fill("flash TDC");
  await page.getByRole("button", { name: "搜索论文" }).click();
  await expect.poll(() => requests.at(-1)).toMatchObject({ query: "flash TDC", recall_k: 10, top_k: 10 });
  await page.reload();
  await expect(page.getByRole("spinbutton", { name: "召回论文数" })).toHaveValue("10");
  await expect(page.getByRole("link", { name: "Default result", exact: true })).toBeVisible();
});

test("smart search preserves a paper recall pool across pages and reports rerank fallback", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route("**/api/search", (route) => {
    const body = route.request().postDataJSON(); requests.push(body);
    return route.fulfill({ json: { total: 200, took_ms: 20, mode: "keyword", backend: "native", recalled_papers: 35,
      rerank: { enabled: false, status: "disabled" }, rewrite: { applied: false },
      results: [{ paper_id: `p-${body.offset}`, title: `Result ${body.offset}`, authors: [], evidence: [] }],
    } });
  });
  await page.goto("/search?q=timing&mode=keyword&recall_k=35&top_k=20&rerank=true");
  await expect(page.getByText("重排：服务未启用", { exact: true })).toBeVisible();
  await page.locator(".ant-pagination-item-2").first().click();
  await expect(page.getByRole("link", { name: "Result 20", exact: true })).toBeVisible();
  expect(requests.at(-1)).toMatchObject({ recall_k: 35, top_k: 20, offset: 20, rewrite: false, backend: "native" });
  await page.reload();
  await expect(page).toHaveURL(/page=2/);
  await expect(page.getByRole("link", { name: "Result 20", exact: true })).toBeVisible();
});

test("reference exclusion defaults on and restores across pagination and reload", async ({ page }) => {
  const requests: Record<string, unknown>[] = [];
  await page.route("**/api/search", (route) => {
    const body = route.request().postDataJSON();
    requests.push(body);
    return route.fulfill({ json: { total: 35, took_ms: 20, mode: "hybrid", backend: "native", recalled_papers: 35,
      results: [{ paper_id: `p-${body.offset}`, title: `Result ${body.offset}`, authors: [], evidence: [] }],
    } });
  });
  await page.goto("/search?q=timing&recall_k=35&top_k=20");
  const exclude = page.getByRole("switch", { name: "排除参考文献" });
  await expect(exclude).toBeChecked();
  await expect(page.getByRole("link", { name: "Result 0", exact: true })).toBeVisible();
  expect(requests.at(-1)?.filters).not.toHaveProperty("include_references");
  await exclude.click();
  await page.getByRole("button", { name: "搜索论文" }).click();
  await expect.poll(() => requests.at(-1)?.filters).toHaveProperty("include_references", true);
  await page.locator(".ant-pagination-item-2").first().click();
  await expect(page.getByRole("link", { name: "Result 20", exact: true })).toBeVisible();
  await page.reload();
  await expect(exclude).not.toBeChecked();
  await expect(page.getByRole("link", { name: "Result 20", exact: true })).toBeVisible();
  expect(requests.at(-1)?.filters).toHaveProperty("include_references", true);
  await exclude.click();
  await page.getByRole("button", { name: "搜索论文" }).click();
  await expect(page).not.toHaveURL(/include_references=/);
  await expect.poll(() => requests.at(-1)?.filters).not.toHaveProperty("include_references");
  await expect(page.getByRole("link", { name: "Result 0", exact: true })).toBeVisible();
});

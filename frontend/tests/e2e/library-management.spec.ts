import { expect, test } from "./fixtures";

for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
  test(`metadata save remains visible and retries failed writes at ${viewport.width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize(viewport);
    let paper = { paper_id: "save-test", title: "A converter", authors: ["Alice Smith"], year: 2020, status: "INDEXED", files: [{ mime_type: "application/pdf" }] };
    let attempts = 0;
    await page.route("**/api/papers?*", (route) => route.fulfill({ json: { total: 1, papers: [paper] } }));
    await page.route("**/api/papers/save-test", (route) => route.fulfill({ json: paper }));
    await page.route("**/api/papers/save-test/metadata", (route) => {
      if (route.request().method() !== "PATCH") return route.fulfill({ json: { sources: [], provenance: {} } });
      attempts++;
      if (attempts === 1) return route.fulfill({ status: 500, json: { detail: "保存失败，请重试" } });
      expect(route.request().postDataJSON()).toEqual({ title: "Corrected converter" });
      paper = { ...paper, title: "Corrected converter" };
      return route.fulfill({ json: { rejected: [] } });
    });
    await page.goto("/manage/library?paper=save-test");
    const drawer = page.getByRole("dialog", { name: "管理论文", exact: true });
    const save = drawer.getByRole("button", { name: "保存元数据", exact: true });
    await expect(save).toBeInViewport();
    await drawer.getByLabel("标题", { exact: true }).fill("Corrected converter");
    await drawer.getByLabel("摘要", { exact: true }).scrollIntoViewIfNeeded();
    await expect(save).toBeInViewport();
    await page.screenshot({ path: testInfo.outputPath("metadata-save-scrolled.png"), fullPage: true });
    await save.click();
    await expect(drawer.getByText("保存失败，请重试", { exact: true })).toBeVisible();
    await expect(drawer.getByLabel("标题", { exact: true })).toHaveValue("Corrected converter");
    await save.click();
    await expect(drawer.getByText(/元数据已保存/)).toBeVisible();
    await page.reload();
    await expect(drawer.getByLabel("标题", { exact: true })).toHaveValue("Corrected converter");
    expect(attempts).toBe(2);
  });
}

test("shell original upload confirms the chosen paper and exposes its job", async ({ page }) => {
  const shell = { paper_id: "shell-upload", title: "Imported shell", authors: [], status: "AWAITING_FILE", files: [] };
  let uploads = 0;
  let completed = false;
  await page.route("**/api/jobs/attachment-job", (route) => route.fulfill({ json: { job_id: "attachment-job", stage: completed ? "COMPLETED" : "QUEUED", progress: completed ? 100 : 0 } }));
  await page.route("**/api/papers?*", (route) => route.fulfill({ json: { total: 1, papers: [shell] } }));
  await page.route("**/api/papers/shell-upload", (route) => route.fulfill({ json: completed ? { ...shell, status: "INDEXED", files: [{ mime_type: "application/pdf" }] } : shell }));
  await page.route("**/api/papers/shell-upload/metadata", (route) => route.fulfill({ json: { sources: [], provenance: {} } }));
  await page.route("**/api/papers/shell-upload/file", (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["content-type"]).toContain("multipart/form-data");
    uploads++;
    return route.fulfill({ status: 202, json: { job_id: "attachment-job", paper_id: shell.paper_id, status: "RECEIVED" } });
  });
  await page.goto("/manage/library?status=AWAITING_FILE");
  await page.getByRole("button", { name: "管理论文 Imported shell", exact: true }).click();
  const drawer = page.getByRole("dialog", { name: "管理论文", exact: true });
  await drawer.locator('input[type="file"]').setInputFiles({ name: "my-original.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7 test") });
  const confirmation = page.getByRole("dialog", { name: "补传原文", exact: true });
  await expect(confirmation.getByText("论文：Imported shell", { exact: true })).toBeVisible();
  await expect(confirmation.getByText("文件：my-original.pdf", { exact: true })).toBeVisible();
  expect(uploads).toBe(0);
  await confirmation.getByRole("button", { name: "确认上传", exact: true }).click();
  await expect(drawer.getByText(/原文补传任务已接收/)).toBeVisible();
  await expect(drawer.getByRole("link", { name: "查看任务", exact: true })).toHaveAttribute("href", "/manage/jobs?job=attachment-job");
  await expect(drawer.getByRole("button", { name: "补传原文", exact: true })).toBeDisabled();
  expect(uploads).toBe(1);
  completed = true;
  await expect(drawer.getByText("任务已完成，论文状态已刷新。", { exact: true })).toBeVisible();
  await expect(drawer.getByText("待补充 PDF 原文", { exact: true })).toHaveCount(0);
  await page.goto("/library");
  await expect(page.getByRole("button", { name: "补传原文", exact: true })).toHaveCount(0);
});

test("management filters shell and processing states and preserves filters on reload", async ({ page }) => {
  const requests: URL[] = [];
  await page.route("**/api/papers?*", (route) => {
    const url = new URL(route.request().url());
    requests.push(url);
    return route.fulfill({ json: {
      total: 100,
      papers: [{ paper_id: "shell", title: "Clock shell", authors: ["Chen"], status: url.searchParams.get("status"), files: [] }],
    } });
  });
  await page.goto("/manage/library?q=clock&author=Chen&page=3");
  await expect(page.getByLabel("筛选作者", { exact: true })).toHaveCount(0);
  await expect(page.getByText("作者：Chen", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "待补原文", exact: true }).click();
  await expect(page).toHaveURL(/status=AWAITING_FILE/);
  expect(new URL(page.url()).searchParams.has("page")).toBe(false);
  await expect(page.getByRole("button", { name: "管理论文 Clock shell", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "待补原文", exact: true })).toHaveAttribute("aria-selected", "true");
  for (const [label, value] of [["待处理", "PENDING"], ["处理中", "PROCESSING"], ["失败", "FAILED"]]) {
    await page.getByRole("tab", { name: label, exact: true }).click();
    await expect.poll(() => requests.at(-1)?.searchParams.get("status")).toBe(value);
  }
  expect(requests.every((url) => url.searchParams.get("q") === "clock" && url.searchParams.get("author") === "Chen")).toBe(true);
  await page.locator(".active-paper-filters .ant-tag-close-icon").click();
  await expect.poll(() => requests.at(-1)?.searchParams.has("author")).toBe(false);
  await page.getByRole("combobox", { name: "定位字段" }).click();
  await page.locator(".ant-select-item-option-content").getByText("作者", { exact: true }).click();
  await expect.poll(() => requests.at(-1)?.searchParams.get("scope")).toBe("authors");
});

test("management prioritizes every state and locates papers by DOI without catalog facets", async ({ page }) => {
  const requests: URL[] = [];
  await page.route("**/api/papers?*", (route) => {
    requests.push(new URL(route.request().url()));
    return route.fulfill({ json: { total: 100, papers: [{ paper_id: "managed", title: "Managed paper", authors: ["Chen"], doi: "10.1234/clock", status: "INDEXED", files: [{ mime_type: "application/pdf" }] }] } });
  });
  await page.goto("/manage/library?author=Chen&page=3");
  await expect(page.getByRole("columnheader", { name: "原文", exact: true })).toBeVisible();
  await expect(page.getByRole("columnheader", { name: "年份", exact: true })).toHaveCount(0);
  await expect(page.getByRole("combobox", { name: "筛选期刊或会议" })).toHaveCount(0);
  for (const [label, value] of [["待补原文", "AWAITING_FILE"], ["失败", "FAILED"], ["处理中", "PROCESSING"], ["待处理", "PENDING"], ["已存储", "STORED"], ["已索引", "INDEXED"], ["全部", null]]) {
    await page.getByRole("tab", { name: label!, exact: true }).click();
    await expect.poll(() => requests.at(-1)?.searchParams.get("status")).toBe(value);
    expect(new URL(page.url()).searchParams.has("page")).toBe(false);
  }
  await page.getByRole("combobox", { name: "定位字段" }).click();
  await page.locator(".ant-select-item-option-content").getByText("DOI", { exact: true }).click();
  await page.getByLabel("快速定位论文").fill("10.1234/clock");
  await page.getByLabel("快速定位论文").press("Enter");
  await expect.poll(() => requests.at(-1)?.searchParams.get("q")).toBe("10.1234/clock");
  expect(requests.at(-1)?.searchParams.get("scope")).toBe("doi");
  expect(requests.every((url) => url.searchParams.get("author") === "Chen" && !url.searchParams.has("facets"))).toBe(true);
  const count = requests.length;
  await page.getByRole("button", { name: "刷新论文列表" }).click();
  await expect.poll(() => requests.length).toBe(count + 1);
  expect(requests.at(-1)?.searchParams.get("q")).toBe("10.1234/clock");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("immediate search preserves the newly selected field", async ({ page }) => {
  const requests: URL[] = [];
  await page.route("**/api/papers?*", route => {
    requests.push(new URL(route.request().url()));
    return route.fulfill({ json: { total: 0, papers: [] } });
  });
  await page.goto("/manage/library");
  await page.getByRole("combobox", { name: "定位字段" }).click();
  const doi = page.locator('.ant-select-item-option').filter({ hasText: "DOI" });
  await doi.hover();
  await expect(doi).not.toHaveAttribute("title", "DOI");
  // Deliver both interactions in one turn so a deferred navigation cannot hide the race.
  await doi.evaluate(option => {
    (option as HTMLElement).click();
    const input = document.querySelector<HTMLInputElement>('input[aria-label="快速定位论文"]')!;
    input.value = "10.1234/clock";
    input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true }));
  });
  await expect.poll(() => requests.filter(url => url.searchParams.get("q"))).not.toHaveLength(0);
  expect(requests.filter(url => url.searchParams.get("q")).map(url => url.searchParams.get("scope"))).toEqual(["doi"]);
});

test("library management edits only changed fields and previews destructive actions", async ({
  page,
}) => {
  let paper = {
    paper_id: "managed",
    title: "Original title",
    authors: ["Chen"],
    doi: "10.1234/example",
    year: 2024,
    status: "INDEXED",
    files: [{ mime_type: "application/pdf" }],
  };
  const writes: { method: string; path: string; body: unknown }[] = [];
  let deleted = false;
  await page.route("**/api/papers?*", (route) =>
    route.fulfill({
      json: { total: deleted ? 0 : 1, papers: deleted ? [] : [paper] },
    }),
  );
  await page.route("**/api/papers/managed", (route) => {
    if (route.request().method() === "DELETE") {
      deleted = true;
      writes.push({ method: "DELETE", path: "paper", body: null });
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: paper });
  });
  await page.route("**/api/papers/managed/metadata*", (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (request.method() === "PATCH") {
      const body = request.postDataJSON();
      writes.push({ method: "PATCH", path: "metadata", body });
      paper = { ...paper, ...body };
      return route.fulfill({
        json: { fields: Object.keys(body), rejected: [] },
      });
    }
    if (request.method() === "DELETE") {
      writes.push({ method: "DELETE", path: url.search, body: null });
      if (url.searchParams.get("dry_run") === "false")
        paper = { ...paper, title: "", authors: [], doi: "" };
      return route.fulfill({
        json: { source_rows: 2, provenance_rows: 5, identifier_rows: 1 },
      });
    }
    return route.fulfill({
      json: {
        paper_id: "managed",
        values: {},
        sources: [
          {
            source_id: "source",
            source_type: "manual",
            source_ref: "manual:one",
          },
        ],
        provenance: {
          title: [
            {
              provenance_id: "claim",
              value: paper.title,
              is_current: true,
              decided_by: "manual",
            },
          ],
        },
      },
    });
  });
  await page.goto("/manage/library");
  await page
    .getByRole("button", { name: "管理论文 Original title", exact: true })
    .click();
  const drawer = page.getByRole("dialog", { name: "管理论文", exact: true });
  await expect(drawer.getByRole("button", { name: "保存元数据", exact: true })).toBeInViewport();
  await drawer.getByLabel("标题", { exact: true }).fill("Updated title");
  await drawer.getByRole("button", { name: "保存元数据", exact: true }).click();
  await expect(drawer.getByText("元数据已保存，检索结果将自动同步。")).toBeVisible();
  expect(writes[0]).toEqual({
    method: "PATCH",
    path: "metadata",
    body: { title: "Updated title" },
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(async () => {
      const box = await drawer.boundingBox();
      return !!box && box.x >= 0 && box.x + box.width <= 391;
    })
    .toBe(true);
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(
    drawer.getByRole("heading", { name: "Updated title", exact: true }),
  ).toBeVisible();
  await drawer.getByRole("tab", { name: "来源与历史", exact: true }).click();
  await expect(drawer.getByText("manual:one", { exact: true })).toBeVisible();
  await drawer.getByRole("tab", { name: "操作", exact: true }).click();
  await drawer.getByRole("button", { name: "清除元数据", exact: true }).click();
  const confirmation = page.getByRole("dialog", {
    name: "清除元数据",
    exact: true,
  });
  await expect(
    confirmation.getByText("字段历史", { exact: true }),
  ).toBeVisible();
  await confirmation.getByRole("button", { name: /^取\s*消$/ }).click();
  expect(
    writes.filter((write) => write.path === "?dry_run=false"),
  ).toHaveLength(0);
  await drawer.getByRole("button", { name: "清除元数据", exact: true }).click();
  await confirmation
    .getByRole("button", { name: "确认执行", exact: true })
    .click();
  await expect(
    drawer.getByText("元数据已清除，PDF 原文与正文保留，检索结果将自动同步。"),
  ).toBeVisible();
  await expect(
    drawer.getByRole("heading", { name: "未命名论文", exact: true }),
  ).toBeVisible();
  expect(
    writes.filter((write) => write.path === "?dry_run=false"),
  ).toHaveLength(1);
  await drawer.getByRole("tab", { name: "操作", exact: true }).click();
  await drawer.getByRole("button", { name: "删除论文", exact: true }).click();
  await page
    .getByRole("dialog", { name: "删除论文", exact: true })
    .getByRole("button", { name: "确认执行", exact: true })
    .click();
  await expect(drawer).toHaveCount(0);
  await expect(page.getByText("暂无论文", { exact: true })).toBeVisible();
  expect(writes.at(-1)).toEqual({
    method: "DELETE",
    path: "paper",
    body: null,
  });
});

test("single-paper maintenance previews extraction and queues an inspectable reindex task", async ({
  page,
}) => {
  const paper = {
    paper_id: "managed",
    title: "Maintenance paper",
    authors: [],
    status: "INDEXED",
    files: [{ mime_type: "application/pdf" }],
  };
  await page.route("**/api/papers?*", (route) =>
    route.fulfill({ json: { total: 1, papers: [paper] } }),
  );
  await page.route("**/api/papers/managed", (route) =>
    route.fulfill({ json: paper }),
  );
  await page.route("**/api/papers/managed/metadata", (route) =>
    route.fulfill({ json: { sources: [], provenance: {} } }),
  );
  const extraction: boolean[] = [];
  await page.route("**/api/papers/managed/metadata/reextract", (route) => {
    const dry = route.request().postDataJSON().dry_run;
    extraction.push(dry);
    return route.fulfill({
      json: {
        dry_run: dry,
        changed_papers: 1,
        failed: 0,
        changes: [{ field: "year", new: 2025 }],
        errors: [],
      },
    });
  });
  await page.route("**/api/papers/managed/reindex", (route) =>
    route.fulfill({
      status: 202,
      json: { job_id: "rebuild-job", status: "QUEUED" },
    }),
  );
  await page.goto("/manage/library?paper=managed");
  const drawer = page.getByRole("dialog", { name: "管理论文", exact: true });
  await drawer.getByRole("tab", { name: "操作", exact: true }).click();
  await drawer
    .getByRole("button", { name: "重新提取元数据", exact: true })
    .click();
  await expect(
    page
      .getByRole("dialog", { name: "重新提取元数据", exact: true })
      .getByText("2025", { exact: true }),
  ).toBeVisible();
  expect(extraction).toEqual([true]);
  await page
    .getByRole("dialog", { name: "重新提取元数据", exact: true })
    .getByRole("button", { name: "确认执行", exact: true })
    .click();
  await expect(
    drawer.getByText("已更新 1 篇，失败 0 篇", { exact: true }),
  ).toBeVisible();
  expect(extraction).toEqual([true, false]);
  await drawer.getByRole("tab", { name: "操作", exact: true }).click();
  await drawer.getByRole("button", { name: "重建索引", exact: true }).click();
  await page
    .getByRole("dialog", { name: "重建索引", exact: true })
    .getByRole("button", { name: "确认执行", exact: true })
    .click();
  await expect(
    drawer.getByRole("link", { name: "查看任务", exact: true }),
  ).toHaveAttribute("href", "/manage/jobs?job=rebuild-job");
});

test("metadata-only papers do not request a missing PDF", async ({ page }) => {
  let fileCalls = 0;
  await page.route("**/api/papers/shell", (route) =>
    route.fulfill({
      json: {
        paper_id: "shell",
        title: "Pending original",
        authors: [],
        status: "AWAITING_FILE",
        files: [],
      },
    }),
  );
  await page.route("**/api/papers/shell/file", (route) => {
    fileCalls++;
    return route.fulfill({ status: 404 });
  });
  await page.goto("/reading/papers/shell");
  await expect(
    page.getByText("待补充 PDF 原文", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "下载原文", exact: true }),
  ).toBeDisabled();
  expect(fileCalls).toBe(0);
});

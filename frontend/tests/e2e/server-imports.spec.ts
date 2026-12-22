import { expect, test } from "./fixtures";

test("mixed PDF and ZIP files use separate endpoints and preserve archive reports", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/papers/ingest/files", route => {
    calls++;
    expect(route.request().postDataBuffer()?.toString()).toContain('name="files"; filename="one.pdf"');
    return route.fulfill({ status: 202, json: { accepted: 0, duplicate: 1, rejected: 0,
      results: [{ filename: "one.pdf", status: "duplicate" }] } });
  });
  await page.route("**/api/papers/ingest/compressed", (route) => {
    calls++;
    expect(route.request().postDataBuffer()?.toString()).toContain('name="file"; filename="papers.ZIP"');
    expect(route.request().headers()["content-type"]).toContain("multipart/form-data");
    return route.fulfill({ status: 202, json: { accepted: 1, duplicate: 0, rejected: 0,
      entries_rejected: 1, results: [{ filename: "paper.pdf", status: "accepted", job_id: "zip-job" }] } });
  });
  await page.goto("/imports/new");
  await page.locator("input[type=file]").setInputFiles([
    { name: "papers.ZIP", mimeType: "application/octet-stream", buffer: Buffer.from("PK\x03\x04") },
    { name: "one.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7") },
    { name: "bad.pdf", mimeType: "application/pdf", buffer: Buffer.from("PK\x03\x04") },
  ]);
  expect(calls).toBe(0);
  await page.getByRole("button", { name: "开始上传" }).click();
  await expect(page.getByText("已在库中", { exact: true })).toBeVisible();
  await expect(page.getByText(/文件内容与扩展名不符/)).toBeVisible();
  await expect(page.getByText(/接收 1，重复 0，拒绝 1/)).toBeVisible();
  expect(calls).toBe(2);
  await page.getByRole("button", { name: "查看报告" }).click();
  await expect(page.getByRole("button", { name: "下载报告" })).toBeVisible();
  await expect(page.getByRole("link", { name: "查看任务", exact: true })).toHaveAttribute("href", "/manage/jobs?job=zip-job");
});

test("directory apply requires a current preview and confirmation", async ({ page }) => {
  const requests: { root: string; dry_run: boolean }[] = [];
  await page.route("**/api/papers/ingest/dir", (route) => {
    const input = route.request().postDataJSON(); requests.push(input);
    return route.fulfill({ json: { dry_run: input.dry_run, accepted: 1, duplicate: 0, rejected: 0,
      matched: 1, jobs: [{ filename: "a.pdf", status: "accepted", job_id: input.dry_run ? undefined : "dir-job" }] } });
  });
  await page.goto("/imports/new");
  await page.getByText("目录", { exact: true }).click();
  await page.getByLabel("服务端目录", { exact: true }).fill("/allowed/a");
  await expect(page.getByRole("button", { name: "正式导入目录" })).toBeDisabled();
  await page.getByRole("button", { name: "预览目录" }).click();
  await expect(page.getByRole("button", { name: "正式导入目录" })).toBeEnabled();
  await page.getByLabel("服务端目录", { exact: true }).fill("/allowed/b");
  await expect(page.getByRole("button", { name: "正式导入目录" })).toBeDisabled();
  await page.getByRole("button", { name: "预览目录" }).click();
  await expect(page.getByRole("button", { name: "正式导入目录" })).toBeEnabled();
  await page.getByRole("button", { name: "正式导入目录" }).click();
  expect(requests).toHaveLength(2);
  await page.getByRole("dialog").getByRole("button", { name: "确认导入" }).click();
  await expect(page.getByRole("link", { name: "查看任务", exact: true })).toBeVisible();
  expect(requests.map((item) => item.dry_run)).toEqual([true, true, false]);
  expect(requests[2].root).toBe("/allowed/b");
});

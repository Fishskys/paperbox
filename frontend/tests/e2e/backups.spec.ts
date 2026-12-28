import { expect, test } from "./fixtures";

test("creation gives immediate feedback and polls stage progress after a transient error", async ({ page }) => {
  let polls = 0;
  let started = false;
  let accept!: () => void;
  const waiting = new Promise<void>(resolve => { accept = resolve; });
  await page.route("**/api/admin/backups", async route => {
    if (route.request().method() === "POST") {
      await waiting;
      started = true;
      return route.fulfill({ status: 202, json: { accepted: true } });
    }
    if (started && ++polls === 1) return route.fulfill({ status: 503 });
    const busy = started && polls === 2;
    return route.fulfill({ json: { busy, failed: false, message: busy ? "备份全文与向量索引" : started ? "备份完成" : "",
      elapsed_seconds: 65, progress: busy ? { completed: 10, total: 40, unit: "条" } : null,
      schedule: { time: "03:00", enabled: false, keep: 7 }, server_time: "2026-12-28T08:00:00+08:00", backups: [] } });
  });
  await page.goto("/system/backups");
  await page.getByRole("button", { name: "新建备份" }).click();
  await expect(page.getByText("正在提交备份任务")).toBeVisible();
  accept();
  await expect(page.getByText(/10 \/ 40 条/)).toBeVisible({ timeout: 8000 });
  await expect(page.getByText("25%")).toBeVisible();
  await expect(page.getByText(/备份完成/)).toBeVisible();
});

test("deletion requires confirmation and refreshes the list", async ({ page }) => {
  let removed = false;
  await page.route("**/api/admin/backups**", async route => {
    if (route.request().method() === "DELETE") {
      expect(new URL(route.request().url()).pathname).toBe("/api/admin/backups/sample");
      removed = true;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: { busy: false, failed: false, message: "", server_time: "2026-12-28T08:00:00+08:00",
      schedule: { time: "03:00", enabled: false, keep: 7 }, backups: removed ? [] : [{ id: "sample", version: "0.11.0", size: 5242880,
        kind: "manual", created: "2026-12-28T04:00:00Z", documents: 181 }] } });
  });
  await page.goto("/system/backups");
  const remove = page.getByRole("button", { name: "删除", exact: true });
  await remove.click();
  await page.getByRole("dialog").getByRole("button", { name: /取\s*消/ }).click();
  expect(removed).toBe(false);
  await remove.click();
  await page.getByRole("button", { name: "永久删除" }).click();
  await expect(page.getByText("备份已删除")).toBeVisible();
  await expect(page.getByText("暂无备份")).toBeVisible();
});

test("backup scheduling and explicit restore confirmation", async ({ page }) => {
  const calls: string[] = [];
  await page.route("**/api/admin/backups**", async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (req.method() === "POST") {
      calls.push(path);
      if (path.endsWith("restore")) expect(req.postDataJSON()).toEqual({ confirm: "RESTORE" });
      if (path.endsWith("schedule")) expect(req.postDataJSON().enabled).toBe(true);
      return route.fulfill({ json: { accepted: true } });
    }
    return route.fulfill({ json: { busy: false, failed: false, message: "", server_time: "2026-12-28T08:00:00+08:00",
      schedule: { time: "03:00", enabled: false, keep: 7 }, backups: [{ id: "sample", version: "0.11.0", size: 5242880,
        kind: "manual", created: "2026-12-28T04:00:00Z", documents: 181 }] } });
  });
  await page.goto("/system/observability?tab=backups");
  await expect(page).toHaveURL(/\/system\/backups$/);
  await expect(page.locator('.sidebar a[href="/system/backups"]')).toHaveText("备份与恢复");
  await expect(page.getByRole("heading", { name: "备份与恢复" })).toBeVisible();
  await expect(page.getByText("5.00 MiB")).toBeVisible();
  await page.getByRole("switch", { name: "定时备份" }).click();
  await page.getByRole("button", { name: "保存计划" }).click();
  await expect(page.getByText("定时设置已保存")).toBeVisible();
  await page.getByRole("button", { name: "新建备份" }).click();
  await page.getByRole("button", { name: "恢复", exact: true }).click();
  const confirm = page.getByRole("button", { name: "确认恢复" });
  await expect(confirm).toBeDisabled();
  await page.getByLabel("恢复确认").fill("RESTORE");
  await confirm.click();
  await expect.poll(() => calls).toEqual(["/api/admin/backups/schedule", "/api/admin/backups", "/api/admin/backups/sample/restore"]);
});

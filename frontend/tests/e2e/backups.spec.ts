import { expect, test } from "./fixtures";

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

import { expect, test } from "./fixtures";

test("dimension detection fills only the draft and preserves it on failure", async ({page}) => {
  let saves = 0;
  await page.route("**/api/settings", route => {
    if (route.request().method() === "PATCH") saves++;
    return route.fulfill({json:{revision:"initial", fields:[{
      key:"embedding_providers", label:"向量提供商", group:"模型提供商", section:"向量模型", kind:"providers",
      value:[], options:[], restart:true, overridden:false, pending:false,
    }]}});
  });
  let calls = 0;
  await page.route("**/api/settings/embedding/dimension", route => {
    expect(route.request().postDataJSON()).toMatchObject({model:"demo",url:"https://example.org"});
    return ++calls === 1 ? route.fulfill({json:{dimension:7}}) : route.fulfill({status:502,json:{detail:"探测失败"}});
  });
  await page.goto("/system/settings");
  await page.getByText("新增提供商").click();
  await page.getByLabel("服务地址").fill("https://example.org");
  await page.getByLabel("模型名称").fill("demo");
  const detect = page.getByRole("button",{name:"自动检测"});
  await detect.click();
  await expect(page.getByLabel("向量维度")).toHaveValue("7");
  await detect.click();
  await expect(page.getByText("探测失败")).toBeVisible();
  await expect(page.getByLabel("向量维度")).toHaveValue("7");
  expect(saves).toBe(0);
});

test("merged categories show deployment and named connections without counters", async ({page}) => {
  const common = {options:[], restart:true, overridden:false, pending:false};
  const provider = {...common, group:"模型提供商", kind:"providers"};
  const url = "https://example.org";
  await page.route("**/api/settings", route => route.fulfill({json:{revision:"initial", fields:[
    {...provider, key:"embedding_providers", label:"向量提供商", section:"向量模型",
      deployment:{model:"deployed-vector", url, dimension:7}, value:[{name:"named",model:"custom",url,dimension:8}]},
    {...provider, key:"rerank_providers", label:"精排提供商", section:"精排模型",
      deployment:{model:"deployed-ranker", url}, value:[]},
    {...common, group:"导入与队列", section:"压缩包", key:"ingest_archive_max_files", kind:"integer", label:"文件数上限", value:20},
  ]}}));
  await page.goto("/system/settings");
  await expect(page.locator(".settings-layout nav button")).toHaveText(["模型提供商", "导入与队列"]);
  await expect(page.locator(".runtime-settings header")).not.toContainText("项配置");
  for (const name of ["deployed-vector", "named", "deployed-ranker"]) {
    await expect(page.getByText(name,{exact:true})).toBeVisible();
  }
  await page.getByLabel("搜索配置").fill("压缩包");
  await expect(page.getByRole("heading", {name:"导入与队列"})).toBeVisible();
  await expect(page.getByLabel("文件数上限")).toBeVisible();
});

import { expect, identity, test } from "./fixtures";

for (const width of [1440, 390]) {
  test(`read-only citation preview and copy work at ${width}px`, async ({ page }) => {
    const downloads: string[] = [];
    page.on("download", file => downloads.push(file.suggestedFilename()));
    await page.setViewportSize({ width, height: 900 });
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    if (width === 390) await page.addInitScript(() => {
      const clipboard = navigator.clipboard;
      Object.defineProperty(window, "readTestClipboard", { value: () => clipboard.readText() });
      Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true });
    });
    await page.route("**/api/auth/context", route => route.fulfill({ json: identity("read") }));
    await page.route("**/api/papers/citation-paper", route => route.fulfill({ json: { paper_id: "citation-paper", title: "A Converter", authors: ["Alice Smith"], status: "AWAITING_FILE", files: [] } }));
    const formats: string[] = [];
    await page.route("**/api/papers/citation-paper/citation?*", route => {
      expect(route.request().method()).toBe("GET");
      const format = new URL(route.request().url()).searchParams.get("format")!;
      formats.push(format);
      return route.fulfill({ contentType: "text/plain", body: format === "text" ? "Alice Smith. A Converter. 2020." : format === "bibtex" ? "@misc{paper, title={A Converter}}" : "TY  - GEN\nTI  - A Converter\nER  -\n" });
    });
    await page.goto("/reading/papers/citation-paper");
    await page.getByRole("button", { name: "复制引用", exact: true }).click();
    await expect(page.getByText("引用已复制", { exact: true })).toBeVisible();
    const copied = () => width === 390
      ? page.evaluate(() => (window as unknown as { readTestClipboard: () => Promise<string> }).readTestClipboard())
      : page.evaluate(() => navigator.clipboard.readText());
    expect(await copied()).toBe("Alice Smith. A Converter. 2020.");
    await page.getByRole("button", { name: "引用格式" }).click();
    for (const [label, content] of [["BibTeX", "@misc{paper, title={A Converter}}"], ["RIS", "TY  - GEN\nTI  - A Converter\nER  -\n"]]) {
      await page.getByText(label, { exact: true }).click();
      await expect(page.getByRole("textbox", { name: "引用内容" })).toHaveValue(content);
      await page.getByRole("button", { name: "复制内容" }).click();
      await expect.poll(copied).toBe(content);
    }
    expect(downloads).toEqual([]);
    expect(formats).toEqual(["text", "bibtex", "ris"]);
    await expect(page.getByRole("link", { name: "论文库管理", exact: true })).toHaveCount(0);
  });
}

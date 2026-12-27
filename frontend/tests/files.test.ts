import { expect, test } from "vitest";
import { paperFilename } from "../src/files";

test("PDF downloads follow the server's DOI or Unicode title", () => {
  expect(paperFilename('attachment; filename="10.1234_ADC.pdf"', 'id')).toBe('10.1234_ADC.pdf');
  expect(paperFilename(`attachment; filename="_.pdf"; filename*=UTF-8''%E8%AE%BA%E6%96%87.pdf`, 'id')).toBe('论文.pdf');
  expect(paperFilename(null, 'id')).toBe('id.pdf');
});

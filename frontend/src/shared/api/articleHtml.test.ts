import { describe, expect, it } from "vitest";
import { sanitizeArticleHtml } from "./articleHtml";

describe("shared article renderer", () => {
  it("preserves supported embeds and ordinary content", () => {
    const html = sanitizeArticleHtml('<h2>Diagram</h2><p>Evidence</p><iframe src="https://drive.google.com/file/d/demo/preview"></iframe><iframe src="https://www.youtube.com/embed/demo"></iframe>');
    expect(html).toContain("<h2>Diagram</h2>");
    expect(html.match(/<iframe/g)).toHaveLength(2);
    expect(html).toContain('loading="lazy"');
  });
  it("removes executable content and unapproved embeds", () => {
    const html = sanitizeArticleHtml('<script>alert(1)</script><img src="/images/diagram.png" onerror="alert(1)"><a href="javascript:alert(1)">link</a><iframe src="https://evil.test/embed/demo"></iframe><iframe srcdoc="<script>evil()</script>"></iframe>');
    expect(html).not.toMatch(/script|onerror|iframe|evil/);
    expect(html).toContain('/images/diagram.png');
  });
});

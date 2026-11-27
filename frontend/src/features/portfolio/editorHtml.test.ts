// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { Quill } from 'react-quill-new';
import { embedVideoLinkLines, registerArticleFormats, toEditorHtml, toggleCaption, toStoredHtml, videoEmbedUrl } from './editorHtml';

const LINKED = '<figure><a href="https://cdn.example/a.png"><img src="https://cdn.example/a.png" alt="Diagram A"></a><figcaption>Caption with <code>code</code> and a <a href="https://example.com/x">link</a>.</figcaption></figure>';
const PLAIN = '<figure><img src="https://cdn.example/b.png" alt="Diagram B"><figcaption>Second caption.</figcaption></figure>';
const NO_CAPTION = '<figure><a href="https://cdn.example/c.png"><img src="https://cdn.example/c.png" alt="Diagram C"></a></figure>';

// jsdom has no innerText, which Quill uses to serialize code blocks.
Object.defineProperty(HTMLElement.prototype, 'innerText', { configurable: true, get() { return this.textContent; } });

// jsdom has no layout, which Quill asks for when it moves the selection.
const noRect = { x: 0, y: 0, top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0, toJSON() { return this; } };
Range.prototype.getBoundingClientRect = () => noRect as DOMRect;
Range.prototype.getClientRects = () => [] as unknown as DOMRectList;

// What the backend sanitizer removes anyway, plus whitespace between blocks.
const canonical = (html: string) => html
  .replace(/ (rel|target|data-language)="[^"]*"/g, '')
  .replace(/>\s+</g, '><')
  .trim();

// Run HTML through a real Quill instance the way the admin editor does.
function throughQuill(stored: string, edit?: (quill: any) => void) {
  registerArticleFormats(Quill);
  const host = document.createElement('div');
  document.body.append(host);
  const quill = new (Quill as any)(host);
  quill.on('text-change', (delta: unknown, _old: unknown, source: string) => embedVideoLinkLines(quill, delta, source));
  quill.setContents(quill.clipboard.convert({ html: toEditorHtml(stored) }));
  edit?.(quill);
  return toStoredHtml(quill.getSemanticHTML());
}

describe('editor figure round trip', () => {
  it('turns figures into an image paragraph and a marked caption paragraph', () => {
    const editor = toEditorHtml(`<p>Before</p>${LINKED}`);
    expect(editor).not.toContain('<figure');
    expect(editor).toContain('<p class="ql-caption-figure">Caption with <code>code</code>');
  });

  it('restores figures and captions without Quill', () => {
    const stored = `<h2>Title</h2><p>Before</p>${LINKED}<p>Between</p>${PLAIN}${NO_CAPTION}<p>After</p>`;
    expect(toStoredHtml(toEditorHtml(stored))).toBe(stored);
  });

  it('keeps figures, captions, inline formats and code blocks through Quill', () => {
    const stored = `<h2>Title</h2><p>Before <strong>bold</strong> and <code>code</code>.</p>${LINKED}<p>Between</p>${PLAIN}${NO_CAPTION}<pre>a = 1\nb = a × 2</pre><p>After</p>`;
    const saved = canonical(throughQuill(stored));
    expect(saved).toContain(canonical(LINKED));
    expect(saved).toContain(canonical(PLAIN));
    expect(saved).toContain(canonical(NO_CAPTION));
    expect(saved).toContain('<p>Before <strong>bold</strong> and <code>code</code>.</p>');
    expect(saved).toMatch(/<pre>\s*a = 1\nb = a × 2\s*<\/pre>/);
    expect(saved).not.toContain('ql-caption');
  });

  it('keeps the figure when a paragraph elsewhere is edited', () => {
    const saved = canonical(throughQuill(`<p>Before</p>${LINKED}<p>After</p>`, quill => quill.insertText(0, 'Edited ', 'user')));
    expect(saved).toContain('<p>Edited Before</p>');
    expect(saved).toContain(canonical(LINKED));
  });

  it('wraps a newly inserted image in a figure and drops orphan captions', () => {
    expect(toStoredHtml('<p><img src="https://cdn.example/new.png"></p><p>Text</p>')).toBe('<figure><img src="https://cdn.example/new.png"></figure><p>Text</p>');
    expect(toStoredHtml('<p>Text</p><p class="ql-caption-figure">Left over</p>')).toBe('<p>Text</p><p>Left over</p>');
  });

  it('writes ordinary spaces', () => {
    expect(toStoredHtml('<p>a&nbsp;b</p>')).toBe('<p>a b</p>');
  });

  const TABLE = '<table><thead><tr><th>Path</th><th colspan="2">p95</th></tr></thead><tbody><tr><td>Read</td><td>873 ms</td><td>542 ms</td></tr></tbody></table>';
  const VIDEO = '<iframe class="ql-video" src="https://www.youtube.com/embed/dQw4w9WgXcQ"></iframe>';

  it('keeps a table intact while the text around it is edited', () => {
    const saved = canonical(throughQuill(`<p>Before</p>${TABLE}<p>After</p>`, quill => quill.insertText(0, 'Edited ', 'user')));
    expect(saved).toBe(`<p>Edited Before</p>${TABLE}<p>After</p>`);
  });

  it('keeps a captioned video figure and a bare video', () => {
    const stored = `<p>Before</p><figure>${VIDEO}<figcaption>Demo walkthrough.</figcaption></figure><p>Between</p>${VIDEO}<p>After</p>`;
    expect(canonical(throughQuill(stored))).toBe(stored);
  });

  it('turns a pasted video link into an embed and lets the next line become its caption', () => {
    const saved = canonical(throughQuill('<p>Intro</p>', quill => {
      quill.insertText(quill.getLength() - 1, '\nhttps://youtu.be/dQw4w9WgXcQ?si=abc', 'user');
      expect(quill.root.querySelector('iframe.ql-video')?.getAttribute('src')).toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
      const end = quill.getLength() - 1;
      quill.insertText(end, 'Demo walkthrough.', 'user');
      quill.setSelection(end + 1, 0);
      toggleCaption(quill);
    }));
    expect(saved).toBe(`<p>Intro</p><figure>${VIDEO}<figcaption>Demo walkthrough.</figcaption></figure>`);
  });

  it('leaves a link inside a sentence alone', () => {
    const saved = canonical(throughQuill('<p>Intro</p>', quill => quill.insertText(0, 'See https://youtu.be/dQw4w9WgXcQ for the demo. ', 'user')));
    expect(saved).not.toContain('<iframe');
  });

  it('recognizes supported video links only', () => {
    expect(videoEmbedUrl('https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s')).toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
    expect(videoEmbedUrl('https://www.youtube.com/shorts/dQw4w9WgXcQ')).toBe('https://www.youtube.com/embed/dQw4w9WgXcQ');
    expect(videoEmbedUrl('https://drive.google.com/file/d/1AbC_d-9/view?usp=sharing')).toBe('https://drive.google.com/file/d/1AbC_d-9/preview');
    expect(videoEmbedUrl('https://vimeo.com/123456')).toBeNull();
    expect(videoEmbedUrl('http://youtu.be/dQw4w9WgXcQ')).toBeNull();
    expect(videoEmbedUrl('https://evil.test/watch?v=dQw4w9WgXcQ')).toBeNull();
  });
});

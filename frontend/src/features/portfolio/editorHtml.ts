import DOMPurify from 'dompurify';

// Quill has no blot for <figure>, <figcaption> or <table>, so loading stored article HTML directly
// flattens them and the next save loses them. The editor therefore works on an equivalent form
// and converts back when saving:
//   <figure>MEDIA<figcaption>TEXT</figcaption></figure>  <->  MEDIA block + <p class="ql-caption-figure">TEXT</p>
//   <table>…</table>                                     <->  <div class="ql-table-block"><table>…</table></div>
// MEDIA is an image paragraph or a video iframe. A table block is shown as it is and kept intact;
// its cells are not editable in this editor.

const CAPTION_CLASS = 'ql-caption-figure';
const TABLE_CLASS = 'ql-table-block';

/** The embeddable URL for a supported YouTube or Google Drive link, else null. Mirrors the backend. */
export function videoEmbedUrl(link: string): string | null {
  let url: URL;
  try { url = new URL(link.trim()); } catch { return null; }
  if (url.protocol !== 'https:' || url.username || url.password) return null;
  const host = url.hostname.replace(/^(www|m)\./, '');
  let id: string | null = null;
  if (host === 'youtu.be') id = url.pathname.replace(/^\/|\/$/g, '');
  else if (host === 'youtube.com' || host === 'youtube-nocookie.com') {
    if (url.pathname === '/watch') id = url.searchParams.get('v');
    else {
      const parts = url.pathname.replace(/^\/|\/$/g, '').split('/');
      if (parts.length === 2 && ['embed', 'shorts', 'live'].includes(parts[0])) id = parts[1];
    }
  } else if (host === 'drive.google.com') {
    const match = url.pathname.match(/^\/file\/d\/([A-Za-z0-9_-]+)(?:\/[a-z]*)?$/);
    return match ? `https://drive.google.com/file/d/${match[1]}/preview` : null;
  }
  return id && /^[A-Za-z0-9_-]{11}$/.test(id) ? `https://www.youtube.com/embed/${id}` : null;
}

// Registers what the editor needs to keep captions, tables and videos. Safe to call more than once.
// Does nothing when no Quill class is available (component tests replace the editor).
export function registerArticleFormats(Quill: any) {
  if (!Quill?.import) return;
  const Parchment = Quill.import('parchment');
  const caption = new Parchment.ClassAttributor('caption', 'ql-caption', { scope: Parchment.Scope.BLOCK });
  const BlockEmbed = Quill.import('blots/block/embed');
  class TableBlock extends BlockEmbed {
    static blotName = 'tableblock';
    static tagName = 'DIV';
    static className = TABLE_CLASS;
    static create(value: string) {
      const node = super.create() as HTMLElement;
      node.setAttribute('contenteditable', 'false');
      node.innerHTML = DOMPurify.sanitize(value || '');
      return node;
    }
    static value(node: HTMLElement) { return node.innerHTML; }
    html() { return (this as any).domNode.innerHTML; }
  }
  // Quill serializes a video as a plain link; an article needs the playable iframe.
  const Video = Quill.import('formats/video');
  class ArticleVideo extends Video {
    html() {
      const frame = document.createElement('iframe');
      frame.className = 'ql-video';
      frame.setAttribute('src', (this as any).domNode.getAttribute('src') || '');
      return frame.outerHTML;
    }
  }
  Quill.register({ 'formats/caption': caption, 'formats/tableblock': TableBlock, 'formats/video': ArticleVideo }, true);
}

const parse = (html: string) => new DOMParser().parseFromString(`<body>${html}</body>`, 'text/html');

export function toEditorHtml(storedHtml: string): string {
  if (!/<(figure|table|iframe)[\s>]/i.test(storedHtml)) return storedHtml;
  const doc = parse(storedHtml);
  doc.querySelectorAll('figure').forEach(figure => {
    const caption = figure.querySelector('figcaption');
    caption?.remove();
    const frame = figure.querySelector('iframe');
    let media: HTMLElement;
    if (frame) media = frame;
    else {
      media = doc.createElement('p');
      media.append(...Array.from(figure.childNodes));
    }
    const blocks: HTMLElement[] = [media];
    if (caption) {
      const text = doc.createElement('p');
      text.className = CAPTION_CLASS;
      text.append(...Array.from(caption.childNodes));
      blocks.push(text);
    }
    figure.replaceWith(...blocks);
  });
  doc.querySelectorAll('iframe').forEach(frame => frame.classList.add('ql-video'));
  doc.querySelectorAll('table').forEach(table => {
    if (table.parentElement?.closest('table')) return;
    const block = doc.createElement('div');
    block.className = TABLE_CLASS;
    table.replaceWith(block);
    block.append(table);
  });
  return doc.body.innerHTML;
}

// A paragraph that holds only an image, optionally wrapped in a link.
const isImageParagraph = (p: Element) => {
  if (p.textContent?.trim()) return false;
  if (p.children.length !== 1) return false;
  const child = p.children[0];
  return child.tagName === 'IMG' || (child.tagName === 'A' && child.children.length === 1 && child.children[0].tagName === 'IMG');
};

// The caption paragraph that directly follows a media block, if any.
function takeCaption(doc: Document, media: Element): HTMLElement | null {
  const next = media.nextElementSibling;
  if (next?.tagName !== 'P' || !next.classList.contains(CAPTION_CLASS)) return null;
  next.remove();
  if (!next.textContent?.trim()) return null;
  const caption = doc.createElement('figcaption');
  caption.append(...Array.from(next.childNodes));
  return caption;
}

export function toStoredHtml(editorHtml: string): string {
  // Quill 2.0.3 getSemanticHTML() writes every space as &nbsp;; store ordinary spaces instead.
  const html = editorHtml.replaceAll('&nbsp;', ' ');
  if (!/<(img|iframe)[\s>]/i.test(html) && !html.includes(CAPTION_CLASS) && !html.includes(TABLE_CLASS)) return html;
  const doc = parse(html);
  doc.querySelectorAll(`div.${TABLE_CLASS}`).forEach(block => block.replaceWith(...Array.from(block.childNodes)));
  doc.querySelectorAll('p').forEach(p => {
    if (!isImageParagraph(p)) return;
    const figure = doc.createElement('figure');
    const caption = takeCaption(doc, p);
    figure.append(...Array.from(p.childNodes));
    if (caption) figure.append(caption);
    p.replaceWith(figure);
  });
  doc.querySelectorAll('iframe').forEach(frame => {
    // Keep only what the article stores; the reader adds playback attributes when it renders.
    for (const name of frame.getAttributeNames()) if (name !== 'src' && name !== 'class') frame.removeAttribute(name);
    if (frame.parentElement?.tagName === 'FIGURE') return;
    const caption = takeCaption(doc, frame);
    if (!caption) return;
    const figure = doc.createElement('figure');
    frame.replaceWith(figure);
    figure.append(frame, caption);
  });
  // A caption whose image or video was deleted becomes an ordinary paragraph.
  doc.querySelectorAll(`p.${CAPTION_CLASS}`).forEach(p => p.removeAttribute('class'));
  return doc.body.innerHTML.replaceAll('&nbsp;', ' ');
}

/** Toolbar action: mark the current paragraph as the caption of the image or video above it. */
export function toggleCaption(quill: any) {
  const range = quill.getSelection(true);
  if (!range) return;
  quill.format('caption', quill.getFormat(range).caption ? false : 'figure', 'user');
}

/**
 * Replace a line that holds only a supported video link with the playable embed, so the preview
 * appears while editing. Runs after a paste or after Enter, not on every keystroke.
 */
export function embedVideoLinkLines(quill: any, delta: any, source: string) {
  if (source !== 'user') return;
  const triggered = (delta?.ops || []).some((op: any) => typeof op.insert === 'string' && (op.insert.includes('\n') || op.insert.length >= 12));
  if (!triggered) return;
  for (const line of quill.getLines()) {
    if (line.statics?.blotName !== 'block') continue;
    const text = (line.domNode.textContent || '').trim();
    if (!text.startsWith('https://')) continue;
    const embed = videoEmbedUrl(text);
    if (!embed) continue;
    const index = quill.getIndex(line);
    quill.deleteText(index, line.length() - 1, 'user');
    quill.insertEmbed(index, 'video', embed, 'user');
    quill.setSelection(index + 1, 0, 'silent');
    return embedVideoLinkLines(quill, { ops: [{ insert: '\n' }] }, source);
  }
}

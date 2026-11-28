import { Image, message } from 'antd';
import { CloseOutlined } from '@ant-design/icons';
import { useEffect, useRef, useState, type ReactNode } from 'react';

const COPY_LINK_ICON = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>';

function headingSlug(text: string): string {
  return text.normalize('NFKD').replace(/\p{M}/gu, '').replace(/[đĐ]/g, 'd')
    .toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-+|-+$/g, '') || 'section';
}

/** Reading interactions are shared by every public post, without rewriting saved HTML. */
export function ArticleReader({ children, contentKey = children }: { children: ReactNode; contentKey?: unknown }) {
  const root = useRef<HTMLElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const imageNodes = useRef<HTMLImageElement[]>([]);
  const [images, setImages] = useState<{ src: string; alt: string }[]>([]);
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);

  useEffect(() => {
    const article = root.current;
    if (!article) return;
    const restore: (() => void)[] = [];
    const attribute = (node: HTMLElement, name: string, value: string) => {
      const previous = node.getAttribute(name);
      node.setAttribute(name, value);
      restore.push(() => previous === null ? node.removeAttribute(name) : node.setAttribute(name, previous));
    };

    const headings = Array.from(article.querySelectorAll<HTMLElement>('h1, .article-body h2, .article-body h3, .article-body h4, .article-body h5, .article-body h6'));
    const used = new Set(Array.from(document.querySelectorAll<HTMLElement>('[id]')).filter(node => !headings.includes(node)).map(node => node.id));
    for (const heading of headings) {
      const text = heading.textContent?.trim() || 'Section';
      const base = heading.id || headingSlug(text);
      let id = base;
      for (let suffix = 2; used.has(id); suffix++) id = `${base}-${suffix}`;
      used.add(id);
      attribute(heading, 'id', id);
      const row = document.createElement('div');
      row.className = 'article-heading-row';
      heading.before(row);
      row.append(heading);
      const link = document.createElement('a');
      link.className = 'article-heading-link';
      link.href = `#${encodeURIComponent(id)}`;
      // Keep links already supplied by an author valid rather than nesting anchors.
      if (!heading.querySelector('a')) {
        link.append(...Array.from(heading.childNodes));
        heading.append(link);
      }
      const copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'article-heading-copy';
      copy.dataset.sectionLink = id;
      copy.setAttribute('aria-label', `Copy link to ${text}`);
      copy.title = 'Copy section link';
      copy.innerHTML = COPY_LINK_ICON;
      row.append(copy);
      restore.push(() => {
        if (link.parentNode === heading) link.replaceWith(...Array.from(link.childNodes));
        row.replaceWith(heading);
      });
    }

    // A table fills the reading column when it fits and scrolls inside it when it does not.
    for (const table of Array.from(article.querySelectorAll<HTMLTableElement>('.article-body table'))) {
      if (table.parentElement?.classList.contains('article-table-scroll')) continue;
      const frame = document.createElement('div');
      frame.className = 'article-table-scroll';
      table.before(frame);
      frame.append(table);
      restore.push(() => frame.replaceWith(table));
    }

    const nodes = Array.from(article.querySelectorAll<HTMLImageElement>('.article-body img, img.case-study-cover'));
    imageNodes.current = nodes;
    setImages(nodes.map((image, index) => {
      attribute(image, 'data-article-image', String(index));
      const trigger = image.closest('a') || image;
      const alt = image.alt || image.closest('figure')?.querySelector('figcaption')?.textContent?.trim() || `Article image ${index + 1}`;
      attribute(trigger, 'role', 'button');
      attribute(trigger, 'tabindex', '0');
      attribute(trigger, 'aria-haspopup', 'dialog');
      attribute(trigger, 'aria-label', `Enlarge image: ${alt}`);
      let src = image.getAttribute('src') || '';
      const href = image.closest('a')?.getAttribute('href');
      if (href && /\.(avif|gif|jpe?g|png|svg|webp)(?:[?#]|$)/i.test(href)) {
        try {
          const url = new URL(href, window.location.href);
          if (['http:', 'https:'].includes(url.protocol)) src = url.href;
        } catch { /* Keep the image source when an author's link is malformed. */ }
      }
      return { src, alt };
    }));

    const scrollToSection = () => {
      let id: string;
      try { id = decodeURIComponent(window.location.hash.slice(1)); } catch { return; }
      if (id) Array.from(article.querySelectorAll<HTMLElement>('[id]')).find(node => node.id === id)?.scrollIntoView({ block: 'start' });
    };
    // Article content arrives asynchronously, after the browser's first hash lookup.
    scrollToSection();
    window.addEventListener('hashchange', scrollToSection);
    return () => {
      window.removeEventListener('hashchange', scrollToSection);
      restore.reverse().forEach(undo => undo());
    };
  }, [contentKey]);

  function enlarge(target: EventTarget | null): boolean {
    if (!(target instanceof Element)) return false;
    const image = target.closest<HTMLImageElement>('img[data-article-image]')
      || target.closest('a[aria-haspopup="dialog"]')?.querySelector<HTMLImageElement>('img[data-article-image]');
    if (!image) return false;
    const index = imageNodes.current.indexOf(image);
    if (index < 0) return false;
    opener.current = image.closest('a') || image;
    opener.current.focus({ preventScroll: true });
    setCurrent(index);
    setOpen(true);
    return true;
  }

  async function copySection(id: string) {
    const url = new URL(window.location.href);
    url.hash = encodeURIComponent(id);
    try {
      await navigator.clipboard.writeText(url.href);
      message.success('Section link copied');
    } catch {
      message.error('Could not copy the link. Click the heading and copy the address bar instead.');
    }
  }

  return <article className="case-study" ref={root}
    onClickCapture={event => {
      const copy = event.target instanceof Element ? event.target.closest<HTMLElement>('[data-section-link]') : null;
      if (copy) {
        event.preventDefault();
        void copySection(copy.dataset.sectionLink!);
      } else if (enlarge(event.target)) {
        event.preventDefault();
        event.stopPropagation();
      }
    }}
    onKeyDownCapture={event => {
      if ((event.key === 'Enter' || event.key === ' ') && enlarge(event.target)) {
        event.preventDefault();
        event.stopPropagation();
      }
    }}>
    {children}
    <Image.PreviewGroup items={images} styles={{ popup: { mask: { backgroundColor: "rgba(0, 0, 0, 0.85)" } } }} preview={{
      zIndex: 2000,
      open, current, alt: images[current]?.alt || 'Article image', onOpenChange: setOpen, onChange: setCurrent,
      closeIcon: <span aria-label="Close image preview"><CloseOutlined /></span>,
      afterOpenChange: visible => { if (!visible) opener.current?.focus({ preventScroll: true }); },
    }} />
  </article>;
}

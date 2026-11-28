import { expect, test, type Page } from '@playwright/test';

/*
 * Article layout contract, checked in a real browser at phone, tablet, laptop and desktop sizes.
 * Text, tables, images and captions share one reading column: the same left and right edge.
 * A table fills that column when it fits and scrolls inside it when it does not; the page itself never
 * scrolls sideways. Edges are measured on what a reader sees (cell borders, image, caption), not on
 * element boxes, because a block-level table can report a wide box around narrower cells.
 */

const svg = (width: number, height: number) => `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><rect width="${width}" height="${height}" fill="#edf3eb"/></svg>`;
const paragraph = '<p>The gateway and the application run on separate hosts, and each request passes through two Nginx layers before it reaches FastAPI and PostgreSQL.</p>';
const post = {
  id: 'layout-example', title: 'Article layout fixture', summary: 'Tables, figures and captions in one reading column',
  context: 'Personal project', year: '2026', project_type: 'Personal project', technologies: ['Nginx'],
  thumbnail: null, contributions: ['Layout fixture'], sections: [], evidence: [], limitations: [], status: 'published', archive: false,
  body_html: `<h2>Hosts</h2>${paragraph}
    <table><thead><tr><th>EC2 host</th><th>Instance type</th><th>vCPUs</th><th>RAM</th><th>Role</th></tr></thead>
      <tbody><tr><td>Public subnet</td><td>t4g.nano</td><td>2</td><td>0.5 GiB</td><td>Nginx gateway</td></tr>
      <tr><td>Private subnet</td><td>t3.small</td><td>2</td><td>2 GiB</td><td>Application and supporting containers</td></tr></tbody></table>
    ${paragraph}
    <figure><img src="https://cdn.example.test/wide.svg" alt="Wide architecture diagram"><figcaption>The first change reduced TCP connection churn between the two hosts.</figcaption></figure>
    ${paragraph}
    <table><thead><tr><th>30 RPS comparison</th><th>Before</th><th>After</th></tr></thead>
      <tbody><tr><td>Client p99 latency</td><td>1,640 ms</td><td>399 ms</td></tr></tbody></table>
    <figure><img src="https://cdn.example.test/small.svg" alt="Small chart"><figcaption>A small image stays centered.</figcaption></figure>
    ${paragraph}`,
};

const viewports = [
  { width: 1920, height: 1080 }, { width: 1440, height: 900 }, { width: 1366, height: 768 }, { width: 1280, height: 800 },
  { width: 1024, height: 768 }, { width: 820, height: 1180 }, { width: 768, height: 1024 },
  { width: 390, height: 844 }, { width: 375, height: 812 }, { width: 320, height: 640 },
];
/** The assistant docks beside the page from 1280px; below that it floats over the page and does not change the layout. */
const DOCK_MIN_WIDTH = 1280;
const MAX_COLUMN = 760;

async function openArticle(page: Page) {
  await page.route('https://cdn.example.test/**', route => route.fulfill({
    contentType: 'image/svg+xml', body: route.request().url().endsWith('wide.svg') ? svg(1600, 800) : svg(240, 160),
  }));
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    if (route.request().method() !== 'GET') return route.fulfill({ status: 204 });
    let json: unknown = {};
    if (path === '/api/projects') json = [post];
    else if (path === `/api/projects/${post.id}`) json = post;
    else if (path === '/api/health') json = { status: 'ok', chat: 'configured' };
    else if (path === '/api/analytics/public_stats') json = { total: 0, paths: {} };
    await route.fulfill({ json });
  });
  await page.goto(`/projects/${post.id}`);
  await expect(page.locator('.article-body table')).toHaveCount(2);
  // Web fonts change text and table widths, so measure only after they have loaded.
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction(() => Array.from(document.querySelectorAll<HTMLImageElement>('.article-body img')).every(image => image.complete && image.naturalWidth > 0));
}

async function setAssistant(page: Page, open: boolean) {
  const panel = page.locator('.floating-chat-header');
  if ((await panel.isVisible()) === open) return;
  await (open ? page.locator('.floating-chat-toggle') : panel.getByRole('button', { name: 'Close Portfolio Assistant' })).click();
  await expect(panel).toBeVisible({ visible: open });
}

/** Collects every layout rule the page breaks; an empty list means the layout holds. */
function layoutProblems(page: Page) {
  return page.evaluate(() => {
    const edges = (node: Element) => { const box = node.getBoundingClientRect(); return { left: box.left, right: box.right, width: box.width }; };
    const near = (a: number, b: number) => Math.abs(a - b) <= 1.5;
    const problems: string[] = [];
    const column = edges(document.querySelector('.article-body p')!);
    const bodyFont = parseFloat(getComputedStyle(document.querySelector('.article-body p')!).fontSize);
    const pageWidth = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
    if (pageWidth > window.innerWidth) problems.push(`page scrolls sideways: ${pageWidth}px content in a ${window.innerWidth}px window`);
    if (column.width > 760 + 1) problems.push(`reading column is ${column.width}px, wider than 760px`);

    document.querySelectorAll('.article-body p, .article-body h2').forEach((node, index) => {
      const box = edges(node);
      if (!near(box.left, column.left)) problems.push(`text block ${index} starts at ${box.left}, column at ${column.left}`);
    });

    document.querySelectorAll('.article-body table').forEach((table, index) => {
      // Without the reader's scroll frame the table itself is the box to judge; its layout is still measured.
      const wrapped = table.parentElement!.classList.contains('article-table-scroll');
      if (!wrapped) problems.push(`table ${index} has no scroll frame`);
      const frame = wrapped ? table.parentElement! : table;
      const frameBox = edges(frame);
      if (!near(frameBox.left, column.left) || !near(frameBox.right, column.right)) {
        problems.push(`table ${index} frame spans ${frameBox.left}-${frameBox.right}, column ${column.left}-${column.right}`);
      }
      const cells = table.querySelector('tr')!.children;
      const first = edges(cells[0]), last = edges(cells[cells.length - 1]);
      if (!near(first.left, column.left)) problems.push(`table ${index} cells start at ${first.left}, column at ${column.left}`);
      const scrolls = frame.scrollWidth > frame.clientWidth + 1;
      if (!scrolls && !near(last.right, column.right)) problems.push(`table ${index} cells end at ${last.right}, column at ${column.right}`);
      if (scrolls && !['auto', 'scroll'].includes(getComputedStyle(frame).overflowX)) problems.push(`table ${index} is wider than the column but cannot scroll`);
    });

    document.querySelectorAll('.article-body figure').forEach((figure, index) => {
      const image = figure.querySelector('img')!;
      const box = edges(image);
      if (box.left < column.left - 1.5 || box.right > column.right + 1.5) problems.push(`image ${index} spans ${box.left}-${box.right}, column ${column.left}-${column.right}`);
      if (image.naturalWidth >= column.width && !near(box.width, column.width)) problems.push(`wide image ${index} is ${box.width}px, column ${column.width}px`);
      if (image.naturalWidth < column.width && !near(box.left - column.left, column.right - box.right)) problems.push(`small image ${index} is not centered`);
      const caption = figure.querySelector('figcaption');
      if (caption) {
        const captionBox = edges(caption);
        if (!near(captionBox.left, column.left) || !near(captionBox.right, column.right)) problems.push(`caption ${index} spans ${captionBox.left}-${captionBox.right}, column ${column.left}-${column.right}`);
        if (parseFloat(getComputedStyle(caption).fontSize) >= bodyFont) problems.push(`caption ${index} is as large as body text`);
      }
    });
    return { problems, column: column.width };
  });
}

for (const viewport of viewports) {
  const assistantStates = viewport.width >= DOCK_MIN_WIDTH ? [false, true] : [false];
  for (const docked of assistantStates) {
    test(`article layout at ${viewport.width}×${viewport.height}${docked ? ' with the assistant docked' : ''}`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await openArticle(page);
      await setAssistant(page, docked);
      if (docked) await expect(page.locator('.portfolio-app--chat-docked')).toHaveCount(1);
      const { problems, column } = await layoutProblems(page);
      expect(problems, `layout problems at ${viewport.width}px`).toEqual([]);
      if (viewport.width >= DOCK_MIN_WIDTH && !docked) expect(column).toBeCloseTo(MAX_COLUMN, 0);
    });
  }
}

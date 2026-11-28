import { expect, test, type Page } from '@playwright/test';

/** The assistant may start open or closed depending on screen size; these tests read with it closed. */
async function closeAssistant(page: Page) {
  const header = page.locator('.floating-chat-header');
  if (await header.isVisible()) await header.getByRole('button', { name: 'Close Portfolio Assistant' }).click();
  await expect(header).toBeHidden();
}

const imageUrl = 'https://cdn.example.test/reading-workflow.svg';
const illustration = '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="500"><rect width="1000" height="500" fill="#edf3eb"/><text x="70" y="260" font-size="42">PostgreSQL → Alembic → pytest</text></svg>';
const post = {
  id: 'reading-example', title: 'A database-aware CI workflow', summary: 'Article reader fixture',
  context: 'Academic lab', year: '2026', project_type: 'Academic project', technologies: ['PostgreSQL'],
  thumbnail: 'https://cdn.example.test/cover.svg', contributions: [], sections: [], evidence: [], limitations: [], status: 'published', archive: false,
  body_html: '<h2>Overview</h2>' + '<p>Context for the engineering decision and its documented implementation. This paragraph keeps the target section below the initial viewport.</p>'.repeat(12)
    + `<h2>Backend CI</h2><p>Migrate before tests.</p><a href="${imageUrl}" target="_blank"><img src="${imageUrl}" alt="Database workflow" /></a>`
    + '<h3>Results</h3><p>Database validation completes before application checks.</p><div style="height:900px"></div>',
};

for (const viewport of [{ width: 1440, height: 1000 }, { width: 393, height: 852 }, { width: 430, height: 932 }, { width: 768, height: 1024 }]) {
  test.describe(`Article reading at ${viewport.width}×${viewport.height}`, () => {
    test.use({ viewport });
    test.beforeEach(async ({ page }) => {
      await page.route('https://cdn.example.test/**', route => route.fulfill({ contentType: 'image/svg+xml', body: illustration }));
      await page.route('**/api/**', async route => {
        const path = new URL(route.request().url()).pathname;
        if (!path.startsWith('/api/')) return route.continue();
        let json: unknown = {};
        if (path === '/api/projects') json = [post];
        else if (path === '/api/projects/reading-example') {
          await new Promise(resolve => setTimeout(resolve, 150));
          json = post;
        } else if (path === '/api/health') json = { status: 'ok', chat: 'configured' };
        else if (path === '/api/analytics/public_stats') json = { total: 0, paths: {} };
        await route.fulfill({ json });
      });
    });

    test('opens, zooms and closes a linked image without navigation or losing reading position', async ({ page, context }) => {
      await page.goto('/projects/reading-example#backend-ci');
      await expect(page.getByRole('heading', { name: 'Backend CI', exact: true })).toBeVisible();
      await closeAssistant(page);
      const trigger = page.getByRole('button', { name: 'Enlarge image: Database workflow', exact: true });
      await trigger.scrollIntoViewIfNeeded();
      const y = await page.evaluate(() => window.scrollY);
      await trigger.click();
      const dialog = page.getByRole('dialog', { name: 'Database workflow' });
      await expect(dialog).toBeVisible();
      await expect(page).toHaveURL(/\/projects\/reading-example#backend-ci$/);
      expect(context.pages()).toHaveLength(1);
      const image = dialog.getByAltText('Database workflow');
      await expect(image).toBeVisible();
      await expect(image).toHaveAttribute('src', imageUrl);
      const toggle = await page.locator('.floating-chat-toggle').boundingBox();
      expect(await page.evaluate(({ x, y }) => !!document.elementFromPoint(x, y)?.closest('[role="dialog"]'), { x: toggle!.x + toggle!.width / 2, y: toggle!.y + toggle!.height / 2 })).toBe(true);
      const original = await image.getAttribute('style');
      await image.dblclick();
      await expect(image).not.toHaveAttribute('style', original || '');
      await dialog.getByRole('button', { name: 'Close image preview' }).click();
      await expect(dialog).not.toBeVisible();
      await expect(trigger).toBeFocused();
      expect(Math.abs(await page.evaluate(() => window.scrollY) - y)).toBeLessThan(3);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    });

    test('copies a section URL and opens that exact section after an asynchronous reload', async ({ page, context }) => {
      await context.grantPermissions(['clipboard-read', 'clipboard-write']);
      await page.goto('/projects/reading-example');
      await expect(page.getByRole('heading', { name: post.title, exact: true })).toBeVisible();
      await closeAssistant(page);
      await page.getByRole('button', { name: 'Copy link to Backend CI', exact: true }).click();
      const url = await page.evaluate(() => navigator.clipboard.readText());
      expect(url).toBe(`${new URL(page.url()).origin}/projects/reading-example#backend-ci`);
      await page.goto(url);
      const heading = page.getByRole('heading', { name: 'Backend CI', exact: true });
      await expect(heading).toBeVisible();
      await expect.poll(async () => (await heading.boundingBox())?.y ?? -1).toBeGreaterThanOrEqual(0);
      await expect.poll(async () => (await heading.boundingBox())?.y ?? 9999).toBeLessThan(210);
      await page.reload();
      await expect(heading).toBeVisible();
      await expect.poll(async () => (await heading.boundingBox())?.y ?? 9999).toBeLessThan(210);
    });
  });
}

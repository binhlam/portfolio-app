import { expect, test } from '@playwright/test';

for (const width of [393, 767, 768, 1440]) {
  test.describe(`Portfolio Assistant at ${width}px`, () => {
    test.use({ viewport: { width, height: 1024 } });

    test('uses the viewport default and preserves explicit choices during navigation', async ({ page }) => {
      await page.route('**/api/**', async route => {
        const path = new URL(route.request().url()).pathname;
        if (!path.startsWith('/api/')) return route.continue();
        let json: unknown = {};
        if (path === '/api/projects') json = [];
        if (path === '/api/health') json = { status: 'ok', chat: 'configured' };
        if (path === '/api/analytics/public_stats') json = { total: 0, paths: {} };
        await route.fulfill({ json });
      });
      await page.goto('/projects');
      const panel = page.locator('#portfolio-assistant');
      const toggle = page.locator('.floating-chat-toggle');
      await expect(toggle).toHaveAttribute('aria-expanded', String(width >= 768));
      if (width < 768) {
        await expect(panel).not.toBeVisible();
        await expect(toggle).toHaveAccessibleName('Open Portfolio Assistant');
        await expect(toggle).toContainText('AI chat');
        await expect(toggle.locator('[aria-label="message"]')).toBeVisible();
        await toggle.click();
        await expect(panel).toBeVisible();
      } else {
        await expect(panel).toBeVisible();
      }

      await panel.getByRole('button', { name: 'Close Portfolio Assistant' }).click();
      await expect(panel).not.toBeVisible();
      await page.getByRole('link', { name: 'Portfolio.', exact: true }).click();
      await expect(page).toHaveURL(/\/about$/);
      await expect(panel).not.toBeVisible();
      await toggle.click();
      await expect(panel).toBeVisible();
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');

      // Changing the viewport must not override a visitor's explicit choice.
      await page.setViewportSize({ width: width < 768 ? 1440 : 393, height: 1024 });
      await expect(panel).toBeVisible();
      await panel.getByRole('button', { name: 'Close Portfolio Assistant' }).click();
      await expect(panel).not.toBeVisible();
    });
  });
}

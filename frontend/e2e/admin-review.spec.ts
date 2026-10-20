import { test, expect } from "@playwright/test";
async function send(page: any, text: string) {
  await page.getByRole("textbox", { name: "Message Admin Agent" }).fill(text);
  await page.getByRole("button", { name: "Send message" }).click();
}
async function project(request: any) {
  return (await request.get("http://127.0.0.1:8848/api/projects/alpha")).json();
}
test.beforeEach(async ({ page, request }) => {
  expect(
    (await request.post("http://127.0.0.1:8848/__test__/reset")).ok(),
  ).toBeTruthy();
  const login = await request.post(
    "http://127.0.0.1:8848/api/analytics/login",
    { data: { credential: "dev-local-admin" } },
  );
  expect(login.ok()).toBeTruthy();
  await page.context().addCookies((await request.storageState()).cookies);
  await page.goto("/admin/projects");
  await expect(
    page.getByRole("heading", { name: "Projects Management" }),
  ).toBeVisible();
});
test("refine repeatedly, approve exact result, refresh page; minimize and restore one conversation", async ({
  page,
  request,
}) => {
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("navigation", { name: "Admin navigation" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Open chat" })).toHaveCount(0);
  await page.getByRole("button", { name: "Minimize Admin Agent" }).click();
  await page.getByRole("button", { name: "Admin Agent", exact: true }).click();
  await send(page, "title First draft");
  await expect(
    page.getByRole("heading", { name: "First draft", exact: true }),
  ).toBeVisible();
  expect((await project(request)).title).toBe("Alpha project");
  await send(page, "title Second draft");
  await expect(
    page.getByRole("heading", { name: "Second draft", exact: true }),
  ).toBeVisible();
  await send(page, "title Final draft");
  await expect(
    page.getByRole("heading", { name: "Final draft", exact: true }),
  ).toBeVisible();
  expect((await project(request)).title).toBe("Alpha project");
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Changes saved" }),
  ).toBeVisible();
  expect((await project(request)).title).toBe("Final draft");
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await expect(
    page.getByRole("link", { name: "Final draft", exact: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Portfolio." }).click();
  await expect(page).toHaveURL(/\/about$/);
  await expect(
    page.getByRole("navigation", { name: "Main navigation" }),
  ).toBeVisible();
});
test("close/reload preserves draft and transcript, reject has no database effect", async ({
  page,
  request,
}) => {
  await send(page, "title Reject this");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Close review", exact: true }).click();
  await page.getByRole("button", { name: /Review draft/ }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Reject this", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("title Reject this", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Draft rejected" }),
  ).toBeVisible();
  expect((await project(request)).title).toBe("Alpha project");
});
test("profile navigation and two draft revisions update the actual form only after approval", async ({
  page,
  request,
}) => {
  await send(page, "profile First profile title");
  await expect(page).toHaveURL(/\/admin\/profile$/);
  await expect(
    page.getByText("First profile title", { exact: true }),
  ).toBeVisible();
  await send(page, "profile Final profile title");
  await expect(
    page.getByText("Final profile title", { exact: true }),
  ).toBeVisible();
  expect(
    (
      await (
        await request.get("http://127.0.0.1:8848/api/analytics/profile")
      ).json()
    ).title,
  ).toBe("Engineer");
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Changes saved" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await expect(page.locator("#title")).toHaveValue("Final profile title");
});
test("dashboard create, refine and select persists through the server", async ({
  page,
}) => {
  await page.getByRole("link", { name: "Dashboard", exact: true }).click();
  await send(page, "dashboard First dashboard");
  await expect(
    page.getByRole("heading", { name: "First dashboard", exact: true }),
  ).toBeVisible();
  await send(page, "dashboard Final dashboard");
  await expect(
    page.getByRole("heading", { name: "Final dashboard", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Changes saved" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Done", exact: true }).click();
  await page.getByRole("combobox", { name: "Select dashboard" }).click();
  await page.getByText("Final dashboard", { exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Final dashboard", exact: true }),
  ).toBeVisible();
});
test("archived toggle defaults off and reordering visible projects preserves archived slot", async ({
  page,
  request,
}) => {
  await expect(
    page.getByRole("link", { name: "Archived project", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Move Beta project up" }).click();
  await expect(
    page.getByRole("button", { name: "Move Beta project up" }),
  ).toBeDisabled();
  await page.getByRole("switch", { name: "Show archived posts" }).click();
  await expect(
    page.getByRole("link", { name: "Archived project", exact: true }),
  ).toBeVisible();
  const rows = await (
    await request.get(
      "http://127.0.0.1:8848/api/projects?status=&include_archived=true",
    )
  ).json();
  expect(rows.map((p: any) => p.id)).toEqual(["beta", "hidden", "alpha"]);
});
for (const width of [390, 768, 1024, 1440, 1920])
  test(`review fits ${width}px and keeps chat and decisions accessible`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    await send(page, "title Responsive draft");
    await expect(
      page.getByRole("heading", { name: "Responsive draft", exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Approve changes" }),
    ).toBeInViewport();
    if (width <= 900) {
      const views = page.getByRole("navigation", { name: "Review workspace view" });
      await expect(views.getByRole("button", { name: "Draft", exact: true })).toHaveAttribute("aria-pressed", "true");
      await views.getByRole("button", { name: "Chat", exact: true }).click();
      await expect(views.getByRole("button", { name: "Chat", exact: true })).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByRole("button", { name: "Approve changes" })).toBeInViewport();
    }
    await expect(
      page.getByRole("textbox", { name: "Message Admin Agent" }),
    ).toBeInViewport();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow).toBe(false);
    await expect
      .poll(
        async () => (await page.getByRole("dialog").boundingBox())?.y ?? 999,
      )
      .toBeLessThan(24);
    await expect
      .poll(
        async () => (await page.getByRole("dialog").boundingBox())?.width ?? 0,
      )
      .toBeGreaterThan(width * 0.9);
    await page.screenshot({
      animations: "disabled",
      path: `/tmp/portfolio-admin-review-${width}.png`,
      fullPage: true,
    });
    await page.getByRole("textbox", { name: "Message Admin Agent" }).focus();
    await page.keyboard.press("Tab");
    expect(
      await page.evaluate(
        () => !!document.activeElement?.closest('[role="dialog"]'),
      ),
    ).toBe(true);
  });

test("lost approval response recovers saved state without applying twice", async ({
  page,
  request,
}) => {
  await send(page, "title Recover approval");
  await expect(page.getByRole("dialog")).toBeVisible();
  let approvals = 0;
  await page.route("**/api/admin/agent/proposals/*/approve", async (route) => {
    approvals++;
    await route.fetch();
    await route.abort("failed");
  });
  await page.getByRole("button", { name: "Approve changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Changes saved" }),
  ).toBeVisible();
  expect(approvals).toBe(1);
  expect((await project(request)).revision).toBe(2);
});

test("720 by 500 CSS viewport reflows review with approval and chat operable", async ({
  page,
}) => {
  // Reflow equivalent of a 1440x1000 viewport at 200% desktop zoom.
  await page.setViewportSize({ width: 720, height: 500 });
  await send(page, "title Zoom review");
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Approve changes" }),
  ).toBeInViewport();
  const views = page.getByRole("navigation", { name: "Review workspace view" });
  await views.getByRole("button", { name: "Chat", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Message Admin Agent" })).toBeInViewport();
  await page
    .getByRole("textbox", { name: "Message Admin Agent" })
    .fill("title Zoom revised");
  await page.getByRole("button", { name: "Send message" }).click();
  await expect(page.getByRole("button", { name: "Approve changes" })).toBeEnabled();
  await views.getByRole("button", { name: "Draft", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Zoom revised", exact: true }),
  ).toBeVisible();
});


const uploadedImage = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAFAAAAAoCAIAAADmAupWAAAAV0lEQVR4nOXOMQEAMAyAMIbySp+L9iAK8hhSJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZiJEZivA5s+9xQANBBxwvEAAAAAElFTkSuQmCC", "base64");
for (const width of [390, 1440]) {
  test(`attached thumbnail enters transcript, can be refined and approved at ${width}px`, async ({page, request}) => {
    await page.setViewportSize({width, height: 900});
    await page.route("https://cdn.example.test/**", route => route.fulfill({body: uploadedImage, contentType: "image/png"}));
    const original = await project(request);
    let release: () => void = () => {};
    const gate = new Promise<void>(r => {release = r;});
    await page.route("**/api/admin/agent/chat-upload", async route => {await gate; await route.continue();});
    await page.locator('input[type="file"]').setInputFiles({name: "thumbnail.png", mimeType: "image/png", buffer: uploadedImage});
    await send(page, "thumbnail alpha");
    await expect(page.getByRole("textbox", {name: "Message Admin Agent"})).toHaveValue("");
    await expect(page.getByRole("button", {name: "Remove attachment"})).toHaveCount(0);
    await expect(page.getByLabel("Attached file: thumbnail.png")).toBeVisible();
    release();
    await expect(page.getByRole("dialog")).toBeVisible();
    const preview = page.getByRole("img", {name: "Thumbnail for Alpha project"});
    await expect(preview).toBeVisible();
    await expect(preview).toHaveJSProperty("naturalWidth", 80);
    expect((await project(request)).thumbnail).toBe(original.thumbnail);
    if (width < 900) await page.getByRole("button", {name: "Chat", exact: true}).click();
    await expect(page.getByLabel("Attached file: thumbnail.png")).toBeVisible();
    await send(page, "title Refined thumbnail project");
    if (width < 900) await page.getByRole("button", {name: "Draft", exact: true}).click();
    await expect(page.getByRole("heading", {name: "Refined thumbnail project", exact: true})).toBeVisible();
    await page.getByRole("button", {name: "Approve changes"}).click();
    await expect(page.getByRole("heading", {name: "Changes saved"})).toBeVisible();
    const saved = await project(request);
    expect(saved.thumbnail).toMatch(/^https:\/\/cdn\.example\.test\/images\//);
    expect(saved.body_html).toBe(original.body_html);
    expect(saved.sections).toEqual(original.sections);
    expect(saved.title).toBe("Refined thumbnail project");
    expect((await (await request.get("http://127.0.0.1:8848/__test__/image-uploads")).json()).count).toBe(1);
    await page.screenshot({path: `/tmp/portfolio-thumbnail-review-${width}.png`, fullPage: true});
  });

  test(`profile photo and contact/experience refinements share one approval at ${width}px`, async ({page, request}) => {
    await page.setViewportSize({width, height: 900});
    await page.route("https://cdn.example.test/**", route => route.fulfill({body: uploadedImage, contentType: "image/png"}));
    await page.locator('input[type="file"]').setInputFiles({name: "profile.png", mimeType: "image/png", buffer: uploadedImage});
    await send(page, "profile photo");
    await expect(page).toHaveURL(/\/admin\/profile$/);
    await expect(page.getByRole("dialog").getByRole("img", {name: "Profile", exact: true})).toBeVisible();
    if (width < 900) await page.getByRole("button", {name: "Chat", exact: true}).click();
    await send(page, "profile contact and experience");
    if (width < 900) await page.getByRole("button", {name: "Draft", exact: true}).click();
    await expect(page.getByRole("dialog").getByText("requested@example.test", {exact: true})).toBeVisible();
    expect((await (await request.get("http://127.0.0.1:8848/api/analytics/profile")).json()).email).not.toBe("requested@example.test");
    await page.getByRole("button", {name: "Approve changes"}).click();
    await expect(page.getByRole("heading", {name: "Changes saved"})).toBeVisible();
    const saved = await (await request.get("http://127.0.0.1:8848/api/analytics/profile")).json();
    expect(saved.photo_base64).toMatch(/^https:\/\/cdn\.example\.test\/images\//);
    expect(saved.linkedin).toBe("https://linkedin.com/in/requested");
    expect(saved.experience.map((e: any) => e.company)).toEqual(["Existing team", "User supplied company"]);
    await page.screenshot({path: `/tmp/portfolio-profile-photo-review-${width}.png`, fullPage: true});
    await page.getByRole("button", {name: "Done", exact: true}).click();
    await expect(page.locator('.admin-profile-editor img[alt="Profile"]')).toHaveAttribute("src", saved.photo_base64);
  });
}

test("attached thumbnail survives reload and rejection never uploads", async ({page, request}) => {
  const original = await project(request);
  await page.locator('input[type="file"]').setInputFiles({name: "reject.png", mimeType: "image/png", buffer: uploadedImage});
  await send(page, "thumbnail alpha");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("img", {name: "Thumbnail for Alpha project"})).toBeVisible();
  await expect(page.getByLabel("Attached file: reject.png")).toBeVisible();
  await page.getByRole("button", {name: "Reject", exact: true}).click();
  await expect(page.getByRole("heading", {name: "Draft rejected"})).toBeVisible();
  expect((await project(request)).thumbnail).toBe(original.thumbnail);
  expect((await (await request.get("http://127.0.0.1:8848/__test__/image-uploads")).json()).count).toBe(0);
});

import DOMPurify from "dompurify";

/** Shared by the draft and public article. Keep only the supported safe embeds. */
export function sanitizeArticleHtml(html: string): string {
  const template = document.createElement("template");
  template.innerHTML = DOMPurify.sanitize(html, {
    ADD_TAGS: ["iframe"],
    ADD_ATTR: ["allowfullscreen", "loading", "referrerpolicy"],
  });
  for (const frame of template.content.querySelectorAll("iframe")) {
    let allowed = false;
    try {
      const url = new URL(frame.getAttribute("src") || "");
      allowed = url.protocol === "https:" && !url.username && !url.password && (
        (url.hostname === "www.youtube.com" && url.pathname.startsWith("/embed/")) ||
        (url.hostname === "drive.google.com" && url.pathname.startsWith("/file/d/") && url.pathname.endsWith("/preview"))
      );
    } catch { /* Invalid embed URLs are removed. */ }
    if (!allowed) frame.remove();
    else {
      frame.setAttribute("loading", "lazy");
      // Stored embeds carry only src; add what the player needs for full screen and playback.
      frame.setAttribute("allowfullscreen", "");
      frame.setAttribute("allow", "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share");
      frame.setAttribute("referrerpolicy", "strict-origin-when-cross-origin");
      if (!frame.title) frame.title = "Embedded media";
    }
  }
  return template.innerHTML;
}

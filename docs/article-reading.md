# Public article reading interactions

All public project detail pages use `ArticleReader`, including existing posts
and future posts. The reader changes rendered DOM only; stored article HTML,
publication status, and image/CDN URLs remain unchanged.

## Image preview

Cover images and inline article images open an Ant Design image preview on the
same page. A direct image link supplies the full-size source when present;
otherwise the original image source is used. Text/document links and author
avatars retain their ordinary behavior. Close with X, Escape, or the backdrop;
zoom controls and gallery navigation are provided. The preview appears above
the floating chatbot, locks background scrolling, and restores focus without
changing the route/hash or reading position.

## Heading links

The article title and body headings H2–H6 have section IDs, heading links, and
separate accessible copy buttons. Existing unique IDs are retained. Generated
IDs derive from heading text, with numeric suffixes for duplicates and conflict
avoidance for existing page IDs. Renaming a heading without a persisted ID can
change its generated URL; retain an explicit ID when editing to preserve that URL.

Copy writes the full current article URL with its encoded fragment. Direct
links and reloads scroll to the heading after asynchronous content rendering;
subsequent hash changes also work. Missing or malformed fragments leave the
article readable. A clipboard failure displays instructions for copying the
heading link from the address bar.

## Validation

Unit coverage includes linked/unlinked/cover images, prevented CDN navigation,
X/Escape/focus restoration, ordinary links and avatar exclusions, heading ID
uniqueness, existing IDs, clipboard URLs and asynchronous hash handling.
Browser coverage checks zoom/close/scroll position and copied/reloaded section
links at desktop 1440×1000, iPhone 14 Pro 393×852, iPhone 14 Pro Max 430×932,
and iPad 768×1024 viewport sizes, using disposable fixture data.

# Private diagram library

Canonical URL: `/diagrams/index.html`. The previous dated index redirects here. The admin menu links to the canonical URL.

HTML, `.puml` sources and the manifest live under `backend/data/diagrams`, outside the public frontend directory. PNGs remain public because the portfolio articles display them. `/diagrams/*` is proxied to FastAPI in Vite development and preview. A production host must route `/diagrams/*` to FastAPI too; do not publish the backend data directory as static files.

The diagram routes require an opaque, random HttpOnly session cookie, issued only after verifying the Google ID token (signature, expiry, issuer and configured audience), verified email, and database admin role. Role is checked on every private resource request. Sessions expire after eight hours and are revoked on logout. Sessions are process-local; restarting the backend requires signing in again. Legacy localStorage/bearer tokens do not grant diagram access. The pre-existing token contract for other admin screens is retained; this change does not claim those other APIs have been migrated to session authentication.

Set backend `GOOGLE_CLIENT_ID` to the same public OAuth client ID as frontend `VITE_GOOGLE_CLIENT_ID`. Unauthenticated library visits redirect to sign-in and return to the canonical URL after successful authentication. Unauthenticated source downloads return 401. Responses are not cached.

References: [Google token verification](https://google-auth.readthedocs.io/en/latest/_modules/google/oauth2/id_token.html), [Vite preview proxy](https://vite.dev/config/preview-options.html#preview-proxy).

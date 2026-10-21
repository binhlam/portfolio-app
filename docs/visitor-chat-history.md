# Visitor Chat history

The admin menu opens Diagram Library and System Monitoring directly in the same tab. The intermediate routes resolve the configured destination through an authenticated API and replace themselves in browser history.

Visitor Chat is a separate, authenticated admin page. It stores submitted questions, the returned answer or public error message, timestamp, question source (Typed or Suggested), article context, IP and approximate country. Selecting a suggested question marks it Suggested; editing it before submission changes it to Typed. Retry preserves the original source. No keystrokes, model reasoning, credentials or full traces are collected. Records are never supplied to the public chatbot or MCP knowledge tools.

Records start after deployment. They remain until manually deleted through the admin page; there is no automatic expiry. Deletion removes the live database record. Existing database backup retention is unchanged. A notice appears in the visitor chatbot before submission. The admin page paginates results and displays questions and answers as text.

Opening Admin registers that connection's public IP in a private database exclusion list, so subsequent anonymous tests from the same connection are excluded too. Previously registered admin IPs remain excluded. Local/private addresses and authenticated admin chat requests are not recorded. No personal IP is committed to Git. Country aggregation hides Local/Unknown/blank countries and registered admin IPs, while preserving other visitors from Germany. Other dashboard totals and historical page-view rows are unchanged. Country lookup uses the existing analytics geolocation provider. IPs/countries are approximate network identifiers, not unique people.

The deployed ingress must append the actual peer to X-Forwarded-For at each Nginx hop. Identity resolution walks backwards past private proxy hops to the observed public peer, rather than accepting a client-supplied first address or CF-Connecting-IP. Do not expose the backend directly to public traffic. Local previews no longer replace a local address with the server's Internet IP.

Chat history is saved after the response, with a bounded country lookup. Storage failure does not fail the chat response; it emits a content-free warning. This is best-effort usage history, not a durable audit trail: process termination or a database outage can lose a record. HTTP validation failures and rejected busy requests are not recorded.

## Deployment

Use the existing PR, CI and CD flow. Alembic revision `20261021_visitor_chat` adds `analytics_excluded_ips` and `visitor_chat_events`. If a separate schema owner and limited runtime role are configured, run the existing `python -m scripts.grant_runtime_access --role <runtime-role>` with the owner configuration after migration. The helper grants SELECT/INSERT on exclusions and SELECT/INSERT/DELETE on chat history. No new service, CI step, model call or production benchmark is required.

After deployment, open Admin once from the connection to exclude, then check Visitor Chat. The IP exclusion registration reports a visible retry warning if it fails. No previous conversations can be recovered by this feature. Rolling back application code can leave the tables intact; downgrading this migration deletes saved history.

# Phase-safe evidence handoff

Session-derived refinements for staged person-public-profile workflows:

1. Finish every child collection phase before closing its parent. A parent phase must not be marked done while any child is running; after the final child completes, explicitly close the parent before report generation.
2. For a confirmed social account, collect the profile with the platform MCP first, then collect posts with that platform's post/timeline MCP. A username-scan hit alone is not identity proof, and posts should not be collected from accounts that remain unconfirmed.
3. Preserve the exact post ID, timestamp, and source URL returned by the platform tool. A search snippet or status URL is only a lead until the post is fetched; do not present unfetched text as a verbatim quotation.
4. Mark the report phase complete before emitting the report body, and perform structured tagging only after the report body has been emitted. Use controlled dimensions; insufficient evidence is unknown, not a guessed yes/no.
5. Treat follower counts and similar profile metrics as retrieval-time snapshots, recording the retrieval date/time rather than presenting them as stable biography facts.

These checks prevent orphaned running phases, unsupported social-account attribution, and stale metrics being mistaken for durable biography facts.

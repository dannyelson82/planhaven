# ADR 0024: AI apps add files

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

The maintainer (2026-12-11): let AI apps upload files, such as a manual an app found or a photo
the person gave it. Until now MCP had no file tools at all (S§7.18). MCP tool calls are JSON,
so a file has to travel either inside the call (base64) or somewhere else. The JSON body limit
is 1 MB, and some AI apps can make plain HTTP requests while others can't.

## Options considered

1. **Inline only.** Simple and works with every app, but base64 makes files a third bigger and
   every byte passes through the model, so it only suits small files.
2. **Upload link only.** Any size up to `MAX_UPLOAD_MB`, but only apps that can make an HTTP
   request can use it, and it needs a new token type and route.
3. **Both** (the maintainer's choice, "both ways").

## Decision

- `planhaven_add_file`: up to 1 MB in base64. `/mcp` takes bodies up to 2 MB (the JSON limit
  elsewhere is unchanged). It's an ordinary write: approve-first connections store it as a
  suggestion, and it's applied when the person approves.
- `planhaven_upload_link`: a one-time `phv_upl_` token for one file in one project (or a list
  item of it), sent as `Authorization: Bearer` to `PUT /api/v1/ai/upload` with the raw bytes.
  It lasts 15 minutes and works once. Only its hash is stored (`ai_upload_links`, system-only
  RLS). It's spent atomically, and only while the connection is live, can write and applies
  changes at once. Approve-first connections can't get links: nothing would wait for approval.
- Either way the file goes through the normal upload pipeline as the person: rights checked
  again, `local_ai_only` projects refused, type checks, metadata removed, the per-person upload
  rate limit and `MAX_UPLOAD_MB`. It's recorded as a `file_added` AI change with Undo.
- The new prefix is in the secret-scanning pattern, `.gitleaks.toml` and log redaction.

## Consequences

- AI apps can add files but still can't download them (no raw file download, S§7.18).
- An approve-first suggestion with a file holds up to about 1.4 MB of base64 until it's decided.
- A leaked link can add one file, once, within 15 minutes, to the project it was made for; the
  person can undo it, and disconnecting the app ends its links.

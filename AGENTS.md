# WikiDocs Project Guidelines

This repository provides a project-scoped Antigravity skill for managing WikiDocs books, pages, and blog posts directly through the official WikiDocs `/napi` REST API.

## Security Rules (Mandatory)
- **Never** ask the user to paste `WIKIDOCS_API_TOKEN` in chat.
- **Never** print, echo, log, commit, or write `WIKIDOCS_API_TOKEN` into any file (including `.env`, scripts, or responses).
- If `WIKIDOCS_API_TOKEN` is missing in the environment, emit a `<credential-card>` with `kind="http_secret"`, `allowed-hosts="wikidocs.net"`, and `env-var="WIKIDOCS_API_TOKEN"` so the user can store it securely without exposing the secret to disk or chat history.

## Push & Publish Approval (Strict — Zero Exceptions)
- **Never run `git push` without explicit user review and approval.** Always show `git status`, a concise summary of changes, and the diff first, then wait for the user's explicit go-ahead before pushing to GitHub.
- **Never push/write changes to WikiDocs (`create-page`, `update-page`, `renumber-pages --apply`, `create-blog`, `update-blog`, `upload-page-image`, `upload-blog-image`) without explicit user review and approval.** Always show the full draft or `--dry-run` diff first and wait for confirmation.

## Workflow Rules
- Always use the `wikidocs` skill (`.agents/skills/wikidocs/SKILL.md`) and its bundled CLI (`.agents/skills/wikidocs/scripts/wikidocs_cli.py`) for all WikiDocs operations.
- Before creating or editing a book page, consult `.agents/skills/wikidocs/references/formatting_guide.md` and validate the markdown with `validate-content`.
- Before calling `update-page` or `update-blog`, inspect the current content first (`get-page` / `get-blog`) and present a `--dry-run` diff for user approval.
- Never guess or fabricate a `page_id` when using `update-page`. Use `create-page` for new pages and `update-page` strictly for verified existing page IDs.

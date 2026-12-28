---
name: wikidocs
description: >-
  Manage WikiDocs books, pages, images, and blog posts via the official WikiDocs
  /napi REST API using a zero-dependency Python 3 CLI. Activate whenever the user
  asks to list, inspect, search, analyze, create, edit, renumber, validate, or
  upload images for WikiDocs books, pages, or blog posts.
---

# WikiDocs Management Skill

Use the bundled zero-dependency CLI at `.agents/skills/wikidocs/scripts/wikidocs_cli.py`
to interact with the WikiDocs `/napi` API (`https://wikidocs.net/napi`).

## 1. Authentication & Secret Safety

- The CLI reads `WIKIDOCS_API_TOKEN` from the environment and sends `Authorization: Token <token>` exclusively to `https://wikidocs.net/napi`.
- **Never** print, echo, log, or write `WIKIDOCS_API_TOKEN` to any file.
- Check whether the token is present via a boolean check (`test -n "${WIKIDOCS_API_TOKEN:-}" && echo set || echo unset`) or by running the CLI command.
- If `WIKIDOCS_API_TOKEN` is unset (the CLI exits with error code `MISSING_TOKEN`), **do not ask the user to paste the token in chat**. Instead, emit the following tag on its own line and stop so the user can save it securely:

<credential-card kind="http_secret" label="WikiDocs API Token" allowed-hosts="wikidocs.net" env-var="WIKIDOCS_API_TOKEN" reason="위키독스 API(wikidocs.net) 책/페이지/블로그 조회 및 수정을 위해 인증 토큰을 안전하게 주입합니다."></credential-card>

## 2. Critical Safety Rules

0. **Mandatory Review Before Any Push or Publish (Strict)**:
   - **WikiDocs writes**: Never execute `create-page`, `update-page` (without `--dry-run`), `renumber-pages --apply`, `create-blog`, `update-blog` (without `--dry-run`), `upload-page-image`, or `upload-blog-image` until the user has reviewed the full draft or `--dry-run` diff and explicitly approved.
   - **Git pushes**: Never execute `git push` until the user has reviewed the modified files/diff and explicitly approved.
1. **Create vs. Update**:
   - Use `create-page` ONLY to add a new page (`PUT /napi/pages/-1/`).
   - Use `update-page` ONLY for a verified existing `page_id` (`PUT /napi/pages/{page_id}/`).
   - Never guess or invent a `page_id` if an operation was interrupted.
2. **Always Pass Full Content on Update**:
   - `update-page` replaces the full `content` string (it does not accept `old_str`/`new_str` patches). Always inspect the existing page with `get-page` first, build the complete updated markdown (write to a temp file and pass `--content-file` for multi-line markdown), and pass `--dry-run` first when making substantial edits.
3. **WikiDocs Book Formatting & Draft Template**:
   - Book pages and blog posts use different rendering rules.
   - Before writing or editing any **book page**, read `.agents/skills/wikidocs/references/formatting_guide.md` (or run `wikidocs_cli.py formatting-guide`) and run `validate-content` on the draft markdown before uploading.
   - When drafting new pages for **LLM Quick Flow (`book_id: 20690`)**, follow `.agents/skills/wikidocs/references/llm_quick_flow_template.md` as the default draft structure and tone.
4. **Bulk Renumbering**:
   - `renumber-pages` runs in **dry-run mode by default** and prints unified diffs. Always show the dry-run plan/diff to the user and get confirmation before running with `--apply`.
5. **Global Page IDs**:
   - WikiDocs `page_id` values are globally unique across all of WikiDocs, not just within a single book.

## 3. CLI Command Reference

Run all commands with `python3 .agents/skills/wikidocs/scripts/wikidocs_cli.py <command> [args]`.
All commands output structured JSON (except `formatting-guide`).

### Book Management

| Command | Usage |
| :--- | :--- |
| `list-books` | `wikidocs_cli.py list-books` |
| `book-info` | `wikidocs_cli.py book-info <book_id>` |
| `book-structure` | `wikidocs_cli.py book-structure <book_id> [--max-depth 2]` |
| `search-pages` | `wikidocs_cli.py search-pages <book_id> "<query>" [--max-results 20]` |
| `cache-status` | `wikidocs_cli.py cache-status <book_id>` |
| `get-page` | `wikidocs_cli.py get-page <page_id>` |
| `create-page` | `wikidocs_cli.py create-page --book-id <id> --subject "<title>" --content-file <path> [--parent-id 0] [--open Y\|N]` |
| `update-page` | `wikidocs_cli.py update-page --page-id <id> [--subject "<title>"] [--content-file <path>] [--parent-id <id>] [--open Y\|N] [--dry-run]` |
| `renumber-pages` | `wikidocs_cli.py renumber-pages --book-id <id> (--start-page-id <pid> [--offset 1] \| --changes-json '<json>' \| --changes-file <path>) [--apply]` |
| `upload-page-image` | `wikidocs_cli.py upload-page-image --page-id <id> --file <image_path>` |
| `validate-content` | `wikidocs_cli.py validate-content --file <markdown_path> [--ebook]` |
| `formatting-guide` | `wikidocs_cli.py formatting-guide` |

### Blog Management

| Command | Usage |
| :--- | :--- |
| `blog-profile` | `wikidocs_cli.py blog-profile` |
| `blog-list` | `wikidocs_cli.py blog-list [--page 1]` |
| `get-blog` | `wikidocs_cli.py get-blog <blog_id>` |
| `create-blog` | `wikidocs_cli.py create-blog --title "<title>" --content-file <path> [--private] [--tags "tag1,tag2"]` |
| `update-blog` | `wikidocs_cli.py update-blog --blog-id <id> [--title "<title>"] [--content-file <path>] [--public \| --private] [--tags "..."] [--dry-run]` |
| `upload-blog-image` | `wikidocs_cli.py upload-blog-image --blog-id <id> --file <image_path>` |

## 4. Standard Workflows

### Exploring & Editing a Book Page
1. `list-books` → identify `book_id`.
2. `book-structure <book_id> --max-depth 3` or `search-pages <book_id> "<keyword>"` → find `page_id`.
3. `get-page <page_id>` → inspect current `subject`, `content`, `parent_id`, `open_yn`.
4. Read `.agents/skills/wikidocs/references/formatting_guide.md`.
5. Write the full revised markdown to a temporary file (e.g. `/tmp/page_draft.md`) and run `validate-content --file /tmp/page_draft.md`.
6. Run `update-page --page-id <id> --content-file /tmp/page_draft.md --dry-run` to inspect the diff, then run without `--dry-run` to apply.

### Inserting a New Section & Shifting Numbers
1. `book-structure <book_id> --max-depth 3` → locate the first page to shift (`start_page_id`).
2. `renumber-pages --book-id <id> --start-page-id <pid> --offset 1` → review the unified diffs with the user.
3. After user confirmation, run the exact same command with `--apply`.
4. Create the new page with `create-page`.

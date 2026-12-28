#!/usr/bin/env python3
"""Zero-dependency Python 3 CLI for the official WikiDocs /napi REST API.

Implements the complete feature set of ychoi-kr/wikidocs-mcp (books, pages,
search, caching, bulk renumbering, image uploads, blog management, formatting
guide, and markdown validation) using only the Python standard library.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import mimetypes
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WIKIDOCS_API_URL = "https://wikidocs.net/napi"
DEFAULT_TIMEOUT = 30


# ---------------------------------------------------------------------------
# HTTP Client (stdlib urllib, zero external dependencies)
# ---------------------------------------------------------------------------


def get_api_token() -> Optional[str]:
    """Return WIKIDOCS_API_TOKEN from environment without ever logging it."""
    token = os.environ.get("WIKIDOCS_API_TOKEN", "").strip()
    return token or None


def build_multipart_body(
    fields: Dict[str, Any],
    file_field: str,
    file_path: str,
) -> Tuple[bytes, str]:
    """Build a multipart/form-data payload using only standard library tools."""
    boundary = f"----WikiDocsBoundary{uuid.uuid4().hex}"
    chunks: List[bytes] = []

    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8")
        )
        chunks.append(f"{value}\r\n".encode("utf-8"))

    filename = os.path.basename(file_path)
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    with open(file_path, "rb") as fp:
        file_bytes = fp.read()

    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        (
            f'Content-Disposition: form-data; name="{file_field}"; '
            f'filename="{filename}"\r\n'
        ).encode("utf-8")
    )
    chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    chunks.append(file_bytes)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))

    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def make_api_request(
    method: str,
    endpoint: str,
    data: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """Send an authenticated JSON request to https://wikidocs.net/napi."""
    api_token = token if token is not None else get_api_token()
    if not api_token:
        return {
            "error": "MISSING_TOKEN",
            "message": "WIKIDOCS_API_TOKEN 환경변수가 설정되지 않았습니다.",
        }

    method_upper = method.upper()
    if method_upper not in ("GET", "POST", "PUT", "DELETE"):
        return {"error": "INVALID_METHOD", "message": f"지원되지 않는 HTTP 메소드: {method}"}

    url = f"{WIKIDOCS_API_URL}{endpoint}"
    headers = {
        "Authorization": f"Token {api_token}",
        "Accept": "application/json",
    }

    body: Optional[bytes] = None
    if data is not None and method_upper in ("POST", "PUT"):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"

    req = urllib.request.Request(url, data=body, headers=headers, method=method_upper)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            if not raw.strip():
                return {"status": "ok", "http_status": resp.status}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")[:500]
        except Exception:
            pass
        if exc.code == 401:
            return {
                "error": "UNAUTHORIZED",
                "status_code": 401,
                "message": "인증에 실패했습니다. WIKIDOCS_API_TOKEN이 유효한지 확인하세요.",
            }
        if exc.code == 403:
            return {
                "error": "FORBIDDEN",
                "status_code": 403,
                "message": "해당 리소스에 대한 권한이 없습니다.",
            }
        if exc.code == 404:
            return {
                "error": "NOT_FOUND",
                "status_code": 404,
                "message": "요청한 리소스를 찾을 수 없습니다.",
            }
        if exc.code == 422:
            return {
                "error": "UNPROCESSABLE_CONTENT",
                "status_code": 422,
                "message": "요청 데이터가 잘못되었습니다.",
                "details": err_body,
            }
        return {
            "error": f"HTTP_ERROR_{exc.code}",
            "status_code": exc.code,
            "message": str(exc.reason),
            "details": err_body,
        }
    except urllib.error.URLError as exc:
        return {"error": "NETWORK_ERROR", "message": str(exc.reason)}
    except Exception as exc:
        return {"error": "REQUEST_FAILED", "message": str(exc)}


def upload_image(
    endpoint: str,
    file_path: str,
    fields: Dict[str, Any],
    token: Optional[str] = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Dict[str, Any]:
    """Upload an image file via multipart/form-data."""
    api_token = token if token is not None else get_api_token()
    if not api_token:
        return {
            "error": "MISSING_TOKEN",
            "message": "WIKIDOCS_API_TOKEN 환경변수가 설정되지 않았습니다.",
        }

    if not os.path.exists(file_path):
        return {"error": "FILE_NOT_FOUND", "message": f"파일을 찾을 수 없습니다: {file_path}"}

    body, content_type = build_multipart_body(fields, "file", file_path)
    url = f"{WIKIDOCS_API_URL}{endpoint}"
    headers = {
        "Authorization": f"Token {api_token}",
        "Content-Type": content_type,
        "Accept": "application/json",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {"status": "ok"}
    except urllib.error.HTTPError as exc:
        return {
            "error": f"HTTP_ERROR_{exc.code}",
            "status_code": exc.code,
            "message": str(exc.reason),
        }
    except Exception as exc:
        return {"error": "UPLOAD_FAILED", "message": str(exc)}


def put_page(page_id: int, data: Dict[str, Any], token: Optional[str] = None) -> Dict[str, Any]:
    """PUT /napi/pages/{page_id}/ (page_id=-1 for creating a new page)."""
    payload = dict(data)
    payload["depth"] = 0
    payload["seq"] = 0
    return make_api_request("PUT", f"/pages/{page_id}/", payload, token=token)


# ---------------------------------------------------------------------------
# Book Cache & Search Utilities
# ---------------------------------------------------------------------------


def flatten_pages(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flatten nested WikiDocs page tree in pre-order depth-first order."""
    flat: List[Dict[str, Any]] = []
    stack = list(reversed(pages))
    while stack:
        node = stack.pop()
        flat.append(node)
        children = node.get("children") or []
        for child in reversed(children):
            stack.append(child)
    return flat


class BookCache:
    """File-based cache for WikiDocs book payloads (24h default TTL)."""

    def __init__(self, cache_dir: Optional[str] = None) -> None:
        if cache_dir is None:
            cache_dir = os.path.join(os.path.expanduser("~"), ".wikidocs_mcp_cache")
        self.cache_dir = cache_dir
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
        except OSError:
            self.cache_dir = tempfile.mkdtemp(prefix="wikidocs_mcp_")

    def _cache_path(self, book_id: int) -> str:
        return os.path.join(self.cache_dir, f"book_{book_id}.json")

    def _meta_path(self, book_id: int) -> str:
        return os.path.join(self.cache_dir, f"book_{book_id}_meta.json")

    def is_cache_valid(self, book_id: int, max_age_hours: int = 24) -> bool:
        meta_path = self._meta_path(book_id)
        if not os.path.exists(meta_path):
            return False
        try:
            with open(meta_path, "r", encoding="utf-8") as fp:
                meta = json.load(fp)
            cached_at = datetime.fromisoformat(meta.get("cached_at", ""))
            return datetime.now() - cached_at < timedelta(hours=max_age_hours)
        except Exception:
            return False

    def save_book_data(self, book_id: int, book_data: Dict[str, Any]) -> None:
        flat_pages = flatten_pages(book_data.get("pages", []))
        with open(self._cache_path(book_id), "w", encoding="utf-8") as fp:
            json.dump(book_data, fp, ensure_ascii=False, indent=2)
        meta = {
            "cached_at": datetime.now().isoformat(),
            "total_pages": len(flat_pages),
            "book_subject": book_data.get("subject", ""),
            "checksum": hashlib.md5(
                json.dumps(book_data, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
        }
        with open(self._meta_path(book_id), "w", encoding="utf-8") as fp:
            json.dump(meta, fp, ensure_ascii=False, indent=2)

    def load_book_data(self, book_id: int) -> Optional[Dict[str, Any]]:
        path = self._cache_path(book_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as fp:
                return json.load(fp)
        except Exception:
            return None

    def invalidate_book(self, book_id: int) -> None:
        for path in (self._cache_path(book_id), self._meta_path(book_id)):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass

    def get_cache_info(self, book_id: int) -> Dict[str, Any]:
        meta_path = self._meta_path(book_id)
        if not os.path.exists(meta_path):
            return {"cached": False}
        try:
            with open(meta_path, "r", encoding="utf-8") as fp:
                meta = json.load(fp)
            return {
                "cached": True,
                "cached_at": meta.get("cached_at"),
                "total_pages": meta.get("total_pages", 0),
                "book_subject": meta.get("book_subject", ""),
                "is_valid": self.is_cache_valid(book_id),
            }
        except Exception:
            return {"cached": False}


class PageSearcher:
    """Relevance-scored keyword search and TOC extraction over cached book data."""

    def __init__(self, cache: BookCache) -> None:
        self.cache = cache

    @staticmethod
    def normalize_text(text: str) -> str:
        if not text:
            return ""
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"[^\w\s가-힣]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text.lower()

    def _relevance_score(self, page: Dict[str, Any], query_norm: str) -> float:
        subject = self.normalize_text(page.get("subject", ""))
        content = self.normalize_text(page.get("content", ""))
        score = 0.0

        if query_norm in subject:
            score += 10.0
            if query_norm == subject:
                score += 5.0

        content_matches = content.count(query_norm)
        if content_matches > 0:
            score += content_matches * 2.0

        for word in query_norm.split():
            if len(word) > 1:
                if word in subject:
                    score += 3.0
                score += content.count(word) * 0.5
        return score

    def _match_type(self, page: Dict[str, Any], query_norm: str) -> str:
        subject = self.normalize_text(page.get("subject", ""))
        content = self.normalize_text(page.get("content", ""))
        if query_norm in subject:
            return "title_match"
        if query_norm in content:
            return "content_match"
        return "partial_match"

    def _content_preview(self, content: str, query: str, context_length: int = 100) -> str:
        if not content or not query:
            return content[:context_length] + "..." if len(content) > context_length else content
        idx = content.lower().find(query.lower())
        if idx == -1:
            return content[:context_length] + "..." if len(content) > context_length else content
        start = max(0, idx - context_length // 2)
        end = min(len(content), idx + len(query) + context_length // 2)
        preview = content[start:end]
        if start > 0:
            preview = "..." + preview
        if end < len(content):
            preview = preview + "..."
        return preview

    def search_pages(
        self, book_id: int, query: str, max_results: int = 20
    ) -> List[Dict[str, Any]]:
        book_data = self.cache.load_book_data(book_id)
        if not book_data:
            return []
        query_norm = self.normalize_text(query)
        if not query_norm:
            return []

        results: List[Dict[str, Any]] = []
        for page in flatten_pages(book_data.get("pages", [])):
            score = self._relevance_score(page, query_norm)
            if score > 0:
                results.append(
                    {
                        "id": page.get("id"),
                        "subject": page.get("subject", ""),
                        "content_preview": self._content_preview(page.get("content", ""), query),
                        "depth": page.get("depth", 0),
                        "parent_id": page.get("parent_id"),
                        "seq": page.get("seq", 0),
                        "relevance_score": score,
                        "match_type": self._match_type(page, query_norm),
                    }
                )
        results.sort(key=lambda item: item["relevance_score"], reverse=True)
        return results[:max_results]

    def get_book_structure(self, book_id: int, max_depth: int = 2) -> List[Dict[str, Any]]:
        book_data = self.cache.load_book_data(book_id)
        if not book_data:
            return []
        structure: List[Dict[str, Any]] = []
        for page in flatten_pages(book_data.get("pages", [])):
            depth = page.get("depth", 0)
            if depth <= max_depth:
                structure.append(
                    {
                        "id": page.get("id"),
                        "subject": page.get("subject", ""),
                        "depth": depth,
                        "parent_id": page.get("parent_id"),
                        "seq": page.get("seq", 0),
                        "has_content": bool(page.get("content", "").strip()),
                    }
                )
        return structure


# ---------------------------------------------------------------------------
# Renumbering Utilities
# ---------------------------------------------------------------------------


def get_page_number(subject: str) -> Optional[str]:
    """Extract leading hierarchical section number (e.g. '5.2. 설치' -> '5.2')."""
    match = re.match(r"^(\d+(?:\.\d+)*)", subject.strip())
    return match.group(1) if match else None


def replace_prefix(number: str, old_prefix: str, new_prefix: str) -> str:
    if number.startswith(old_prefix):
        return new_prefix + number[len(old_prefix) :]
    return number


def find_parent(pages: List[Dict[str, Any]], target_id: int) -> Optional[Dict[str, Any]]:
    for page in pages:
        for child in page.get("children", []):
            if child.get("id") == target_id:
                return page
            found = find_parent([child], target_id)
            if found:
                return found
    return None


def _create_descendant_plan(
    pages: List[Dict[str, Any]],
    parent_old_number: str,
    parent_new_number: str,
) -> List[Dict[str, Any]]:
    plan: List[Dict[str, Any]] = []
    for page in pages:
        old_num = get_page_number(page.get("subject", ""))
        if old_num and old_num.startswith(parent_old_number + "."):
            new_num = replace_prefix(old_num, parent_old_number, parent_new_number)
            if new_num != old_num:
                plan.append(
                    {
                        "page_id": page["id"],
                        "subject": page.get("subject", ""),
                        "old_number": old_num,
                        "new_number": new_num,
                    }
                )
            if page.get("children"):
                plan.extend(
                    _create_descendant_plan(
                        page["children"], parent_old_number, parent_new_number
                    )
                )
    return plan


def create_renumbering_plan(
    book_data: Dict[str, Any],
    start_page_id: int,
    offset: int = 1,
) -> List[Dict[str, Any]]:
    """Build sequential renumbering plan for start_page_id, following siblings, and descendants."""
    pages = book_data.get("pages", [])
    parent = find_parent(pages, start_page_id)
    siblings = parent.get("children", []) if parent else pages

    start_index = next((i for i, p in enumerate(siblings) if p.get("id") == start_page_id), -1)
    if start_index == -1:
        return []

    target_siblings = siblings[start_index:]
    base_parts: Optional[List[str]] = None
    start_last_num: Optional[int] = None

    if start_index > 0:
        prev_num = get_page_number(siblings[start_index - 1].get("subject", ""))
        if prev_num:
            parts = prev_num.split(".")
            try:
                start_last_num = int(parts[-1]) + offset + 1
                base_parts = parts[:-1]
            except ValueError:
                pass

    if base_parts is None or start_last_num is None:
        first_num = get_page_number(target_siblings[0].get("subject", ""))
        if not first_num:
            return []
        parts = first_num.split(".")
        try:
            start_last_num = int(parts[-1]) + offset
            base_parts = parts[:-1]
        except ValueError:
            return []

    plan: List[Dict[str, Any]] = []
    current_last = start_last_num
    for page in target_siblings:
        old_num = get_page_number(page.get("subject", ""))
        if not old_num:
            continue
        new_num = ".".join(base_parts + [str(current_last)])
        if new_num != old_num:
            plan.append(
                {
                    "page_id": page["id"],
                    "subject": page.get("subject", ""),
                    "old_number": old_num,
                    "new_number": new_num,
                }
            )
        if page.get("children"):
            plan.extend(_create_descendant_plan(page["children"], old_num, new_num))
        current_last += 1

    return plan


def apply_renumbering(
    subject: str,
    content: str,
    old_number: str,
    new_number: str,
) -> Tuple[str, str, bool]:
    """Replace leading section number in subject and markdown headings in content."""
    changed = False
    new_subject = subject
    new_content = content

    subject_stripped = subject.strip()
    subject_pattern = re.compile(r"^" + re.escape(old_number) + r"(?=\D|$)")
    if subject_pattern.match(subject_stripped):
        new_subject = subject_pattern.sub(new_number, subject_stripped, count=1)
        changed = new_subject != subject

    header_pattern = re.compile(
        r"^(#+\s+)" + re.escape(old_number) + r"(?=\D|$)",
        re.MULTILINE,
    )
    if header_pattern.search(content):
        replaced = header_pattern.sub(r"\g<1>" + new_number, content)
        if replaced != content:
            new_content = replaced
            changed = True

    return new_subject, new_content, changed


def generate_diff(original: str, modified: str, filename: str = "text") -> str:
    return "\n".join(
        difflib.unified_diff(
            original.splitlines(),
            modified.splitlines(),
            fromfile=f"Original {filename}",
            tofile=f"Modified {filename}",
            lineterm="",
        )
    )


# ---------------------------------------------------------------------------
# WikiDocs Markdown Content Validator
# ---------------------------------------------------------------------------


def validate_wikidocs_content(content: str, ebook: bool = False) -> Dict[str, Any]:
    """Validate draft markdown against WikiDocs book rendering rules."""
    errors: List[Dict[str, Any]] = []
    warnings: List[Dict[str, Any]] = []

    lines = content.splitlines()
    in_fence = False
    prev_non_empty_type = "empty"  # empty | text | list | heading | fence | tip
    in_list = False

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()

        # Track fenced code blocks
        if re.match(r"^\s*```", line):
            indent = len(line) - len(line.lstrip(" "))
            if not in_fence:
                if in_list and indent >= 2:
                    errors.append(
                        {
                            "line": idx,
                            "rule": "LIST_FENCED_CODE",
                            "message": "리스트 내부에서는 백틱(```) 코드 블록 대신 8칸 들여쓰기를 사용해야 합니다.",
                        }
                    )
                if prev_non_empty_type == "text":
                    warnings.append(
                        {
                            "line": idx,
                            "rule": "BLANK_LINE_BEFORE_CODE",
                            "message": "본문 바로 뒤 코드 블록 앞에는 빈 줄 한 줄을 삽입하는 것이 안전합니다.",
                        }
                    )
                in_fence = True
            else:
                in_fence = False
            prev_non_empty_type = "fence"
            continue

        if in_fence:
            continue

        if not stripped:
            prev_non_empty_type = "empty"
            continue

        # 1. H1 check
        if re.match(r"^#\s+", stripped):
            errors.append(
                {
                    "line": idx,
                    "rule": "NO_H1",
                    "message": "책 본문에서는 H1(# ) 대신 H2(##) 또는 H3(###)부터 사용해야 합니다.",
                }
            )
            in_list = False
            prev_non_empty_type = "heading"
            continue

        if re.match(r"^#{2,6}\s+", stripped):
            in_list = False
            prev_non_empty_type = "heading"
            continue

        # 2. List checks
        is_list_item = bool(re.match(r"^\s*([-*+]|\d+\.)\s+", line))
        if is_list_item:
            if prev_non_empty_type == "text":
                errors.append(
                    {
                        "line": idx,
                        "rule": "BLANK_LINE_BEFORE_LIST",
                        "message": "본문 바로 뒤에 리스트를 작성할 때는 빈 줄 한 줄을 먼저 삽입해야 합니다.",
                    }
                )
            in_list = True
            prev_non_empty_type = "list"
        else:
            if not line.startswith("    "):
                in_list = False
            prev_non_empty_type = "tip" if stripped.startswith("[[") else "text"

        # 3. Inline MathJax spaces inside $...$ (ignore $$...$$)
        line_no_block_math = re.sub(r"\$\$.*?\$\$", "", line)
        for match in re.finditer(r"(?<!\$)\$(?!\$)([^\n$]+?)(?<!\$)\$(?!\$)", line_no_block_math):
            inner = match.group(1)
            if inner.startswith(" ") or inner.endswith(" "):
                warnings.append(
                    {
                        "line": idx,
                        "rule": "INLINE_MATH_SPACES",
                        "message": "인라인 수식($수식$)에서 $ 안쪽 앞뒤 공백을 제거해야 합니다.",
                    }
                )

        # 4. Escaped tilde warning
        if r"\~" in line:
            warnings.append(
                {
                    "line": idx,
                    "rule": "ESCAPED_TILDE",
                    "message": "위키독스에서는 물결표(~)가 일반 문자로 처리되므로 \\~ 대신 ~를 사용하세요.",
                }
            )

        # 5. E-book HTML img check
        if ebook and re.search(r"<img\b", line, re.IGNORECASE):
            errors.append(
                {
                    "line": idx,
                    "rule": "EBOOK_NO_HTML_IMG",
                    "message": "전자책(PDF) 호환성을 위해 <img> HTML 태그 대신 마크다운 이미지 문법(![]())을 사용하세요.",
                }
            )

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# High-Level Command Handlers
# ---------------------------------------------------------------------------


def _ensure_book_cached(book_id: int, cache: BookCache, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
    if not force_refresh and cache.get_cache_info(book_id).get("cached"):
        return None
    book_data = make_api_request("GET", f"/books/{book_id}/")
    if "error" in book_data:
        return book_data
    cache.save_book_data(book_id, book_data)
    return None


def _read_text_arg(text: Optional[str], file_path: Optional[str]) -> Optional[str]:
    if file_path is not None:
        if file_path == "-":
            return sys.stdin.read()
        return Path(file_path).read_text(encoding="utf-8")
    return text


def cmd_list_books(args: argparse.Namespace) -> Dict[str, Any]:
    page = getattr(args, "page", 1)
    endpoint = "/books/" if page == 1 else f"/books/?page={page}"
    res = make_api_request("GET", endpoint)
    if isinstance(res, dict) and "error" in res:
        return res
    if isinstance(res, dict) and "items" in res:
        books = res.get("items") or []
        return {
            "books": books,
            "total_count": res.get("total", len(books)),
            "page": res.get("page", page),
            "page_size": res.get("page_size", len(books)),
            "has_next": res.get("has_next", False),
        }
    books = res if isinstance(res, list) else []
    return {"books": books, "total_count": len(books)}


def cmd_book_info(args: argparse.Namespace) -> Dict[str, Any]:
    cache = BookCache()
    book_data = make_api_request("GET", f"/books/{args.book_id}/")
    if "error" not in book_data:
        cache.save_book_data(args.book_id, book_data)
        flat = flatten_pages(book_data.get("pages", []))
        return {
            "book_id": args.book_id,
            "subject": book_data.get("subject", ""),
            "summary": book_data.get("summary", ""),
            "total_pages": len(flat),
            "status": "ready",
            "data_source": "api",
        }

    cached = cache.load_book_data(args.book_id)
    if cached:
        flat = flatten_pages(cached.get("pages", []))
        info = cache.get_cache_info(args.book_id)
        return {
            "book_id": args.book_id,
            "subject": cached.get("subject", ""),
            "summary": cached.get("summary", ""),
            "total_pages": len(flat),
            "status": "ready",
            "data_source": "cache",
            "cached_at": info.get("cached_at"),
            "warning": "API 요청 실패로 로컬 캐시 데이터를 반환했습니다.",
        }
    return book_data


def cmd_book_structure(args: argparse.Namespace) -> Dict[str, Any]:
    cache = BookCache()
    err = _ensure_book_cached(args.book_id, cache, force_refresh=args.refresh)
    if err:
        return err
    searcher = PageSearcher(cache)
    structure = searcher.get_book_structure(args.book_id, args.max_depth)
    info = cache.get_cache_info(args.book_id)
    return {
        "book_id": args.book_id,
        "book_subject": info.get("book_subject", ""),
        "total_pages": info.get("total_pages", 0),
        "max_depth": args.max_depth,
        "structure": structure,
    }


def cmd_search_pages(args: argparse.Namespace) -> Dict[str, Any]:
    if not args.query.strip():
        return {"error": "INVALID_QUERY", "message": "검색어를 입력해주세요."}
    cache = BookCache()
    err = _ensure_book_cached(args.book_id, cache, force_refresh=args.refresh)
    if err:
        return err
    searcher = PageSearcher(cache)
    results = searcher.search_pages(args.book_id, args.query, args.max_results)
    info = cache.get_cache_info(args.book_id)
    return {
        "query": args.query,
        "book_id": args.book_id,
        "book_subject": info.get("book_subject", ""),
        "total_matches": len(results),
        "results": results,
    }


def cmd_cache_status(args: argparse.Namespace) -> Dict[str, Any]:
    cache = BookCache()
    return {"book_id": args.book_id, "cache_info": cache.get_cache_info(args.book_id)}


def cmd_get_page(args: argparse.Namespace) -> Dict[str, Any]:
    return make_api_request("GET", f"/pages/{args.page_id}/")


def cmd_create_page(args: argparse.Namespace) -> Dict[str, Any]:
    content = _read_text_arg(args.content, args.content_file)
    if content is None:
        return {"error": "MISSING_CONTENT", "message": "--content 또는 --content-file을 지정하세요."}
    payload = {
        "id": 0,
        "subject": args.subject,
        "content": content,
        "parent_id": args.parent_id,
        "depth": 0,
        "seq": 0,
        "book_id": args.book_id,
        "open_yn": args.open_yn,
    }
    res = put_page(-1, payload)
    if "error" not in res:
        BookCache().invalidate_book(args.book_id)
    return res


def cmd_update_page(args: argparse.Namespace) -> Dict[str, Any]:
    content = _read_text_arg(args.content, args.content_file)
    if all(v is None for v in (args.subject, content, args.parent_id, args.open_yn)):
        return {
            "error": "NO_UPDATE_FIELDS",
            "message": "subject, content, parent_id, open_yn 중 하나 이상을 지정해야 합니다.",
        }

    current = make_api_request("GET", f"/pages/{args.page_id}/")
    if "error" in current:
        return current

    payload = {
        "id": args.page_id,
        "subject": args.subject if args.subject is not None else current.get("subject", ""),
        "content": content if content is not None else current.get("content", ""),
        "parent_id": args.parent_id if args.parent_id is not None else current.get("parent_id", 0),
        "open_yn": args.open_yn if args.open_yn is not None else current.get("open_yn", "Y"),
        "book_id": current.get("book_id", 0),
    }

    delta_fields = [
        k for k in ("subject", "content", "parent_id", "open_yn") if payload[k] != current.get(k)
    ]
    if not delta_fields:
        return {"error": "NO_CHANGES", "message": "변경된 값이 없습니다."}

    if args.dry_run:
        diff = generate_diff(
            f"Subject: {current.get('subject', '')}\n\n{current.get('content', '')}",
            f"Subject: {payload['subject']}\n\n{payload['content']}",
            filename=f"Page {args.page_id}",
        )
        return {
            "dry_run": True,
            "page_id": args.page_id,
            "updated_fields": delta_fields,
            "diff": diff,
        }

    res = put_page(args.page_id, payload)
    if "error" not in res:
        if current.get("book_id"):
            BookCache().invalidate_book(current["book_id"])
        res["updated_fields"] = delta_fields
    return res


def cmd_renumber_pages(args: argparse.Namespace) -> Dict[str, Any]:
    cache = BookCache()
    changes: List[Dict[str, Any]] = []

    if args.start_page_id is not None:
        err = _ensure_book_cached(args.book_id, cache, force_refresh=True)
        if err:
            return err
        book_data = cache.load_book_data(args.book_id)
        if not book_data:
            return {"error": "BOOK_LOAD_FAILED", "message": "책 데이터를 불러올 수 없습니다."}
        changes = create_renumbering_plan(book_data, args.start_page_id, offset=args.offset)
        if not changes:
            return {
                "book_id": args.book_id,
                "dry_run": not args.apply,
                "executed_count": 0,
                "results": [],
                "message": "변경 대상 페이지가 없습니다.",
            }
    elif args.changes_json:
        changes = json.loads(args.changes_json)
    elif args.changes_file:
        changes = json.loads(Path(args.changes_file).read_text(encoding="utf-8"))
    else:
        return {
            "error": "MISSING_CHANGES",
            "message": "--start-page-id, --changes-json, 또는 --changes-file 중 하나를 지정하세요.",
        }

    dry_run = not args.apply
    results: List[Dict[str, Any]] = []

    for item in changes:
        page_id = item.get("page_id")
        old_num = item.get("old_number")
        new_num = item.get("new_number")
        new_subject_input = item.get("new_subject")

        if not page_id:
            results.append({"error": "Missing page_id", "item": item})
            continue

        detail = make_api_request("GET", f"/pages/{page_id}/")
        if "error" in detail:
            results.append({"page_id": page_id, "error": detail.get("message", "조회 실패")})
            continue

        current_subject = detail.get("subject", "")
        current_content = detail.get("content", "")
        if not old_num:
            old_num = get_page_number(current_subject)
        if not new_num and new_subject_input:
            new_num = get_page_number(new_subject_input)

        if not old_num or not new_num:
            results.append(
                {
                    "page_id": page_id,
                    "error": "페이지 번호를 식별할 수 없습니다.",
                    "current_subject": current_subject,
                }
            )
            continue

        new_subject, new_content, changed = apply_renumbering(
            current_subject, current_content, old_num, new_num
        )
        if not changed:
            results.append(
                {"page_id": page_id, "status": "skipped", "reason": "No changes detected"}
            )
            continue

        if dry_run:
            diff = generate_diff(
                f"Subject: {current_subject}\n\n{current_content}",
                f"Subject: {new_subject}\n\n{new_content}",
                filename=f"Page {page_id}",
            )
            results.append(
                {
                    "page_id": page_id,
                    "old_number": old_num,
                    "new_number": new_num,
                    "diff": diff,
                }
            )
        else:
            update_payload = {
                "id": page_id,
                "subject": new_subject,
                "content": new_content,
                "parent_id": detail.get("parent_id", 0),
                "open_yn": detail.get("open_yn", "Y"),
                "book_id": args.book_id,
            }
            res = put_page(page_id, update_payload)
            if "error" not in res:
                results.append(
                    {
                        "page_id": page_id,
                        "status": "updated",
                        "old_number": old_num,
                        "new_number": new_num,
                    }
                )
            else:
                results.append({"page_id": page_id, "error": res.get("message", "Update failed")})

    if not dry_run and results:
        cache.invalidate_book(args.book_id)

    return {
        "book_id": args.book_id,
        "dry_run": dry_run,
        "executed_count": len(results),
        "results": results,
    }


def cmd_upload_page_image(args: argparse.Namespace) -> Dict[str, Any]:
    return upload_image("/images/upload/", args.file, {"page_id": args.page_id})


def cmd_validate_content(args: argparse.Namespace) -> Dict[str, Any]:
    content = _read_text_arg(args.content, args.file)
    if content is None:
        return {"error": "MISSING_CONTENT", "message": "--content 또는 --file을 지정하세요."}
    return validate_wikidocs_content(content, ebook=args.ebook)


def cmd_formatting_guide(_args: argparse.Namespace) -> str:
    guide_path = Path(__file__).resolve().parent.parent / "references" / "formatting_guide.md"
    if guide_path.exists():
        return guide_path.read_text(encoding="utf-8")
    return "formatting_guide.md 파일을 찾을 수 없습니다."


def cmd_blog_profile(_args: argparse.Namespace) -> Dict[str, Any]:
    return make_api_request("GET", "/blog/profile/")


def cmd_blog_list(args: argparse.Namespace) -> Dict[str, Any]:
    return make_api_request("GET", f"/blog/list/{args.page}")


def cmd_get_blog(args: argparse.Namespace) -> Dict[str, Any]:
    return make_api_request("GET", f"/blog/{args.blog_id}")


def cmd_create_blog(args: argparse.Namespace) -> Dict[str, Any]:
    content = _read_text_arg(args.content, args.content_file)
    if content is None:
        return {"error": "MISSING_CONTENT", "message": "--content 또는 --content-file을 지정하세요."}
    payload = {
        "title": args.title,
        "content": content,
        "is_public": not args.private,
        "tags": args.tags,
    }
    return make_api_request("POST", "/blog/create/", payload)


def cmd_update_blog(args: argparse.Namespace) -> Dict[str, Any]:
    content = _read_text_arg(args.content, args.content_file)
    is_public_override: Optional[bool] = None
    if args.public:
        is_public_override = True
    elif args.private:
        is_public_override = False

    if all(v is None for v in (args.title, content, is_public_override, args.tags)):
        return {
            "error": "NO_UPDATE_FIELDS",
            "message": "title, content, public/private, tags 중 하나 이상을 지정해야 합니다.",
        }

    current = make_api_request("GET", f"/blog/{args.blog_id}")
    if "error" in current:
        return current

    current_title = current.get("title", current.get("subject", ""))
    current_content = current.get("content", "")
    current_public = current.get("is_public", True)
    raw_tags = current.get("tags", "")
    current_tags = ",".join(raw_tags) if isinstance(raw_tags, list) else str(raw_tags or "")

    payload = {
        "title": args.title if args.title is not None else current_title,
        "content": content if content is not None else current_content,
        "is_public": is_public_override if is_public_override is not None else current_public,
        "tags": args.tags if args.tags is not None else current_tags,
    }

    if args.dry_run:
        diff = generate_diff(
            f"Title: {current_title}\n\n{current_content}",
            f"Title: {payload['title']}\n\n{payload['content']}",
            filename=f"Blog {args.blog_id}",
        )
        return {"dry_run": True, "blog_id": args.blog_id, "payload_preview": {**payload, "content": "<omitted>"}, "diff": diff}

    return make_api_request("PUT", f"/blog/{args.blog_id}/", payload)


def cmd_upload_blog_image(args: argparse.Namespace) -> Dict[str, Any]:
    return upload_image("/blog/images/upload/", args.file, {"blog_id": args.blog_id})


# ---------------------------------------------------------------------------
# Argument Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wikidocs_cli.py",
        description="Zero-dependency WikiDocs /napi CLI for Antigravity",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Book commands
    p = sub.add_parser("list-books", help="내 위키독스 책 목록 조회")
    p.add_argument("--page", type=int, default=1)
    p.set_defaults(func=cmd_list_books)

    p = sub.add_parser("book-info", help="특정 책 기본 정보 조회 및 캐시 저장")
    p.add_argument("book_id", type=int)
    p.set_defaults(func=cmd_book_info)

    p = sub.add_parser("book-structure", help="책 목차 구조 요약")
    p.add_argument("book_id", type=int)
    p.add_argument("--max-depth", type=int, default=2)
    p.add_argument("--refresh", action="store_true", help="캐시를 무시하고 최신 목차 조회")
    p.set_defaults(func=cmd_book_structure)

    p = sub.add_parser("search-pages", help="책 페이지 키워드 검색")
    p.add_argument("book_id", type=int)
    p.add_argument("query", type=str)
    p.add_argument("--max-results", type=int, default=20)
    p.add_argument("--refresh", action="store_true", help="캐시를 무시하고 최신 데이터에서 검색")
    p.set_defaults(func=cmd_search_pages)

    p = sub.add_parser("cache-status", help="책 캐시 상태 확인")
    p.add_argument("book_id", type=int)
    p.set_defaults(func=cmd_cache_status)

    p = sub.add_parser("get-page", help="특정 페이지 내용 조회")
    p.add_argument("page_id", type=int)
    p.set_defaults(func=cmd_get_page)

    p = sub.add_parser("create-page", help="새 페이지 생성")
    p.add_argument("--book-id", type=int, required=True)
    p.add_argument("--subject", type=str, required=True)
    p.add_argument("--content", type=str, default=None)
    p.add_argument("--content-file", type=str, default=None)
    p.add_argument("--parent-id", type=int, default=0)
    p.add_argument("--open", dest="open_yn", choices=["Y", "N"], default="Y")
    p.set_defaults(func=cmd_create_page)

    p = sub.add_parser("update-page", help="기존 페이지 안전 수정")
    p.add_argument("--page-id", type=int, required=True)
    p.add_argument("--subject", type=str, default=None)
    p.add_argument("--content", type=str, default=None)
    p.add_argument("--content-file", type=str, default=None)
    p.add_argument("--parent-id", type=int, default=None)
    p.add_argument("--open", dest="open_yn", choices=["Y", "N"], default=None)
    p.add_argument("--dry-run", action="store_true", help="실제 수정 없이 diff만 출력")
    p.set_defaults(func=cmd_update_page)

    p = sub.add_parser("renumber-pages", help="페이지 번호 일괄 변경 (기본 dry-run)")
    p.add_argument("--book-id", type=int, required=True)
    p.add_argument("--start-page-id", type=int, default=None)
    p.add_argument("--offset", type=int, default=1)
    p.add_argument("--changes-json", type=str, default=None)
    p.add_argument("--changes-file", type=str, default=None)
    p.add_argument("--apply", action="store_true", help="실제로 API에 변경 사항 반영")
    p.set_defaults(func=cmd_renumber_pages)

    p = sub.add_parser("upload-page-image", help="페이지용 이미지 업로드")
    p.add_argument("--page-id", type=int, required=True)
    p.add_argument("--file", type=str, required=True)
    p.set_defaults(func=cmd_upload_page_image)

    p = sub.add_parser("validate-content", help="위키독스 마크다운 포매팅 규칙 사전 검증")
    p.add_argument("--content", type=str, default=None)
    p.add_argument("--file", type=str, default=None)
    p.add_argument("--ebook", action="store_true", help="전자책(PDF) 호환성 규칙 포함")
    p.set_defaults(func=cmd_validate_content)

    p = sub.add_parser("formatting-guide", help="위키독스 책 마크다운 포매팅 가이드 출력")
    p.set_defaults(func=cmd_formatting_guide, raw_output=True)

    # Blog commands
    p = sub.add_parser("blog-profile", help="블로그 프로필 조회")
    p.set_defaults(func=cmd_blog_profile)

    p = sub.add_parser("blog-list", help="블로그 포스트 목록 조회")
    p.add_argument("--page", type=int, default=1)
    p.set_defaults(func=cmd_blog_list)

    p = sub.add_parser("get-blog", help="특정 블로그 포스트 조회")
    p.add_argument("blog_id", type=int)
    p.set_defaults(func=cmd_get_blog)

    p = sub.add_parser("create-blog", help="새 블로그 포스트 작성")
    p.add_argument("--title", type=str, required=True)
    p.add_argument("--content", type=str, default=None)
    p.add_argument("--content-file", type=str, default=None)
    p.add_argument("--private", action="store_true", help="비공개로 작성")
    p.add_argument("--tags", type=str, default="")
    p.set_defaults(func=cmd_create_blog)

    p = sub.add_parser("update-blog", help="기존 블로그 포스트 안전 수정")
    p.add_argument("--blog-id", type=int, required=True)
    p.add_argument("--title", type=str, default=None)
    p.add_argument("--content", type=str, default=None)
    p.add_argument("--content-file", type=str, default=None)
    vis = p.add_mutually_exclusive_group()
    vis.add_argument("--public", action="store_true", help="공개로 변경")
    vis.add_argument("--private", action="store_true", help="비공개로 변경")
    p.add_argument("--tags", type=str, default=None)
    p.add_argument("--dry-run", action="store_true", help="실제 수정 없이 diff만 출력")
    p.set_defaults(func=cmd_update_blog)

    p = sub.add_parser("upload-blog-image", help="블로그용 이미지 업로드")
    p.add_argument("--blog-id", type=int, required=True)
    p.add_argument("--file", type=str, required=True)
    p.set_defaults(func=cmd_upload_blog_image)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    result = args.func(args)

    if getattr(args, "raw_output", False):
        print(result)
        return 0

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if isinstance(result, dict) and "error" in result:
        return 2 if result["error"] == "MISSING_TOKEN" else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = (
    Path(__file__).resolve().parent.parent
    / ".agents"
    / "skills"
    / "wikidocs"
    / "scripts"
)
sys.path.insert(0, str(SCRIPT_DIR))

import wikidocs_cli as cli  # noqa: E402


SAMPLE_BOOK = {
    "id": 100,
    "subject": "파이썬 MCP 실전 가이드",
    "summary": "테스트용 책",
    "pages": [
        {
            "id": 1,
            "subject": "5.1. 개요",
            "content": "## 5.1. 개요\n\n비동기 프로그래밍 소개",
            "depth": 1,
            "parent_id": 0,
            "seq": 1,
            "children": [],
        },
        {
            "id": 2,
            "subject": "5.2. 설치하기",
            "content": "## 5.2. 설치하기\n\nMCP 서버 설치 방법",
            "depth": 1,
            "parent_id": 0,
            "seq": 2,
            "children": [
                {
                    "id": 3,
                    "subject": "5.2.1. 환경변수",
                    "content": "### 5.2.1. 환경변수\n\n토큰 설정",
                    "depth": 2,
                    "parent_id": 2,
                    "seq": 1,
                    "children": [],
                }
            ],
        },
        {
            "id": 4,
            "subject": "5.3. 실행하기",
            "content": "## 5.3. 실행하기\n\n실행 예제",
            "depth": 1,
            "parent_id": 0,
            "seq": 3,
            "children": [],
        },
    ],
}


class WikiDocsCliTests(unittest.TestCase):
    def test_flatten_pages_preserves_preorder(self) -> None:
        flat = cli.flatten_pages(SAMPLE_BOOK["pages"])
        self.assertEqual([p["id"] for p in flat], [1, 2, 3, 4])

    def test_cache_and_search_and_structure(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cache = cli.BookCache(cache_dir=tmpdir)
            cache.save_book_data(100, SAMPLE_BOOK)
            info = cache.get_cache_info(100)
            self.assertTrue(info["cached"])
            self.assertEqual(info["total_pages"], 4)

            searcher = cli.PageSearcher(cache)
            results = searcher.search_pages(100, "설치하기")
            self.assertGreaterEqual(len(results), 1)
            self.assertEqual(results[0]["id"], 2)
            self.assertEqual(results[0]["match_type"], "title_match")

            structure_depth1 = searcher.get_book_structure(100, max_depth=1)
            self.assertEqual([p["id"] for p in structure_depth1], [1, 2, 4])

            cache.invalidate_book(100)
            self.assertFalse(cache.get_cache_info(100)["cached"])

    def test_renumbering_plan_and_apply(self) -> None:
        plan = cli.create_renumbering_plan(SAMPLE_BOOK, start_page_id=2, offset=1)
        self.assertEqual(
            [(p["page_id"], p["old_number"], p["new_number"]) for p in plan],
            [
                (2, "5.2", "5.3"),
                (3, "5.2.1", "5.3.1"),
                (4, "5.3", "5.4"),
            ],
        )

        subj, body, changed = cli.apply_renumbering(
            "5.2. 설치하기",
            "## 5.2. 설치하기\n\n본문",
            "5.2",
            "5.3",
        )
        self.assertTrue(changed)
        self.assertEqual(subj, "5.3. 설치하기")
        self.assertIn("## 5.3. 설치하기", body)

    def test_validate_content_rules(self) -> None:
        bad_md = (
            "# 잘못된 H1\n\n"
            "본문 바로 뒤 리스트\n"
            "- 항목 1\n"
            "    ```python\n"
            "    print(1)\n"
            "    ```\n\n"
            "인라인 수식 $ x + y $ 그리고 \\~물결\n"
            '<img src="a.png">\n'
        )
        res = cli.validate_wikidocs_content(bad_md, ebook=True)
        self.assertFalse(res["valid"])
        error_rules = {e["rule"] for e in res["errors"]}
        warn_rules = {w["rule"] for w in res["warnings"]}
        self.assertIn("NO_H1", error_rules)
        self.assertIn("BLANK_LINE_BEFORE_LIST", error_rules)
        self.assertIn("LIST_FENCED_CODE", error_rules)
        self.assertIn("EBOOK_NO_HTML_IMG", error_rules)
        self.assertIn("INLINE_MATH_SPACES", warn_rules)
        self.assertIn("ESCAPED_TILDE", warn_rules)

        good_md = "## 정상 제목\n\n본문입니다.\n\n- 항목 1\n- 항목 2\n\n수식 $x+y$ 입니다.\n"
        res_good = cli.validate_wikidocs_content(good_md, ebook=True)
        self.assertTrue(res_good["valid"])
        self.assertEqual(res_good["warning_count"], 0)

    def test_missing_token_returns_error_without_network(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            res = cli.make_api_request("GET", "/books/")
            self.assertEqual(res["error"], "MISSING_TOKEN")

    def test_multipart_body_encoding(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(b"\x89PNG\r\n\x1a\n")
            path = tf.name
        try:
            body, ctype = cli.build_multipart_body({"page_id": 42}, "file", path)
            self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
            self.assertIn(b'name="page_id"', body)
            self.assertIn(b"42", body)
            self.assertIn(b'name="file"', body)
            self.assertIn(b"image/png", body)
        finally:
            os.remove(path)

    def test_update_page_dry_run_preserves_existing_fields(self) -> None:
        fake_current = {
            "id": 99,
            "subject": "원래 제목",
            "content": "원래 내용",
            "parent_id": 10,
            "open_yn": "Y",
            "book_id": 100,
        }
        with mock.patch.object(cli, "make_api_request", return_value=fake_current):
            args = cli.build_parser().parse_args(
                ["update-page", "--page-id", "99", "--content", "수정 내용", "--dry-run"]
            )
            res = cli.cmd_update_page(args)
            self.assertTrue(res["dry_run"])
            self.assertEqual(res["updated_fields"], ["content"])
            self.assertIn("-원래 내용", res["diff"])
            self.assertIn("+수정 내용", res["diff"])

    def test_list_books_handles_paginated_dict_response(self) -> None:
        fake_response = {
            "items": [{"id": 20690, "subject": "LLM Quick Flow", "open_yn": "Y"}],
            "total": 1,
            "page": 1,
            "page_size": 20,
            "has_next": False,
        }
        with mock.patch.object(cli, "make_api_request", return_value=fake_response):
            args = cli.build_parser().parse_args(["list-books"])
            res = cli.cmd_list_books(args)
            self.assertEqual(res["total_count"], 1)
            self.assertEqual(res["books"][0]["id"], 20690)
            self.assertFalse(res["has_next"])


if __name__ == "__main__":
    unittest.main()

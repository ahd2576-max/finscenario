import json
import tempfile
import unittest
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi import HTTPException, Response

from backend import main as web_api
from backend.collect_news import collect_news, normalize_article, read_api_key
from backend.main import read_news


def article(title, url, published_at):
    return {
        "title": title,
        "url": url,
        "publishedAt": published_at,
        "description": "뉴스 소개",
        "source": {"name": "뉴스 출처"},
    }


class CollectNewsTests(unittest.TestCase):
    def test_normalize_article_rejects_non_web_urls(self):
        normalized = normalize_article(
            article("뉴스", "javascript:alert(1)", "2026-11-30T00:00:00Z"),
            "경제",
        )
        self.assertIsNone(normalized)

    def test_collect_news_combines_categories_and_deduplicates_urls(self):
        responses = [
            {"articles": [
                article("경제 뉴스", "https://news.example/economy", "2026-11-29T15:00:00Z"),
                article("중복 뉴스", "https://news.example/shared", "2026-11-30T02:00:00Z"),
                article("이전 뉴스", "https://news.example/older", "2026-11-29T14:59:59Z"),
            ]},
            {"articles": [
                article("시사 뉴스", "https://news.example/current", "2026-11-30T14:59:59Z"),
                article("중복 뉴스", "https://news.example/shared", "2026-11-30T02:00:00Z"),
                article("당일 뉴스", "https://news.example/today", "2026-11-30T15:00:00Z"),
            ]},
        ]
        mocked_responses = [
            BytesIO(json.dumps(response).encode("utf-8"))
            for response in responses
        ]
        fixed_time = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)

        with (
            patch("backend.collect_news.urlopen", side_effect=mocked_responses) as request,
            patch("backend.collect_news.time.sleep"),
        ):
            edition = collect_news("not-a-real-key", now=fixed_time)

        for call in request.call_args_list:
            sent_request = call.args[0]
            query = parse_qs(urlsplit(sent_request.full_url).query)
            self.assertEqual(query["from"], ["2026-11-29T15:00:00+00:00"])
            self.assertEqual(query["to"], ["2026-11-30T14:59:59.999+00:00"])
            self.assertNotIn("apikey", query)
            self.assertEqual(sent_request.get_header("X-api-key"), "not-a-real-key")
        self.assertEqual(len(edition["articles"]), 3)
        self.assertEqual(
            [item["category"] for item in edition["articles"]],
            ["시사", "경제", "경제"],
        )
        self.assertEqual(edition["news_date"], "2026-11-30")
        self.assertEqual(edition["collected_at"], "2026-12-01T09:00:00+09:00")

    def test_read_api_key_accepts_quoted_env_value(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {}, clear=True):
            env_file = Path(directory) / ".env"
            env_file.write_text('GNEWS_API_KEY="test-value" # comment\n', encoding="utf-8-sig")
            self.assertEqual(read_api_key(env_file), "test-value")

    def test_read_news_returns_empty_edition_before_first_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            missing_file = Path(directory) / "news.json"
            with patch("backend.main.NEWS_FILE", missing_file):
                self.assertEqual(
                    read_news(),
                    {"provider": "GNews", "collected_at": None, "articles": []},
                )


class NewsChatTests(unittest.TestCase):
    def test_chat_uses_only_selected_article_and_preserves_follow_up_context(self):
        first, _ = normalize_article(article("첫 번째 기사", "https://example.org/first", "2026-11-29T06:00:00Z"), "경제")
        second, _ = normalize_article(article("두 번째 기사", "https://example.org/second", "2026-11-29T08:00:00Z"), "시사")
        edition = {"collected_at": "2026-11-30T09:00:00+09:00", "articles": [first, second]}
        answer = {"output": [{"type": "message", "content": [{"type": "output_text", "text": "기사의 설명입니다."}]}]}
        history = [{"question": "무슨 뜻인가요?", "answer": "맥락을 살펴보겠습니다."}]
        payload = web_api.ChatRequest(question="그 이유는 무엇인가요?", history=history)
        with (
            patch.object(web_api, "read_news", return_value=edition),
            patch.object(web_api.ARTICLE_STORE, "statuses", return_value={}),
            patch.object(web_api.ARTICLE_STORE, "get", return_value=None),
            patch.object(web_api, "read_env_value", return_value="test-key"),
            patch.object(web_api, "openai_request", return_value=answer) as provider,
        ):
            self.assertEqual(len(web_api.news_feed(Response())["articles"]), 2)
            self.assertEqual(web_api.chat(second["id"], payload, Response()), {"answer": "기사의 설명입니다."})
            context = json.loads(provider.call_args.args[2]["input"])
            self.assertEqual(context["article"]["title"], second["title"])
            self.assertEqual(context["history"], history)
            self.assertEqual(context["question"], payload.question)
            with self.assertRaises(HTTPException) as missing:
                web_api.chat("a" * 24, payload, Response())
            self.assertEqual(missing.exception.status_code, 404)
            provider.assert_called_once()


if __name__ == "__main__":
    unittest.main()

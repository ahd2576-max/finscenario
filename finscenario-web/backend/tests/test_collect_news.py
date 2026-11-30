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


class NewsLessonTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_edition_updates_lessons_and_preserves_existing_activity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            news_path = root / "news.json"
            with patch.object(web_api, "NEWS_FILE", news_path), patch.object(web_api, "DATABASE", root / "learning.sqlite3"):
                async with web_api.lifespan(web_api.app):
                    def publish(title, url, day):
                        item, _ = normalize_article(article(title, url, f"2026-11-{day}T06:00:00Z"), "경제")
                        news_path.write_text(json.dumps({
                            "news_date": f"2026-11-{day}",
                            "collected_at": f"2026-11-{day}T18:00:00Z",
                            "articles": [item],
                        }), encoding="utf-8")
                        return item

                    first = publish("집값 하락과 공공 매입 검토", "https://example.org/house", 28)
                    response = Response()
                    initial = web_api.bootstrap(response)
                    learner = response.headers["set-cookie"].split("=", 1)[1].split(";", 1)[0]
                    self.assertEqual(len(initial["issues"]), 1)
                    issue = initial["issues"][0]
                    issue_id = issue["id"]
                    self.assertEqual(issue["news_article_id"], first["id"])
                    self.assertIn("공공 매입", issue["debate_question"])
                    self.assertEqual(len(issue["scenarios"]), 3)
                    self.assertEqual(initial["activity"]["counts"][issue_id], [0, 0, 0])
                    web_api.save_issue(issue_id, web_api.Flag(active=True), learner)
                    self.assertEqual(
                        web_api.vote(issue_id, web_api.Ballot(scenario=1), learner)["counts"][issue_id], [0, 1, 0],
                    )
                    web_api.create_post(issue_id, web_api.Opinion(
                        scenario=1, claim="지원 지역을 좁힙니다", evidence="지역별 임대료를 비교합니다",
                        type="논리적 추론",
                    ), learner)
                    def add_legacy_activity(activity):
                        activity["saved"].append("rates")
                        activity["read"].append("chips")
                        activity["votes"]["rates"] = 0
                        activity["posts"]["chips"] = [{"id": "old-post"}]
                        activity["helpful"].append("old-post")

                    web_api.update_activity(learner, add_legacy_activity)

                    publish("관세 인상과 수입 단가 변동", "https://example.org/trade", 29)
                    latest = web_api.bootstrap(Response(), learner)
                    new_issue = latest["issues"][0]
                    self.assertNotEqual(new_issue["id"], issue_id)
                    self.assertIn("관세", new_issue["debate_question"])
                    self.assertNotEqual(new_issue["scenarios"], issue["scenarios"])
                    self.assertEqual(latest["archived_issues"], [issue])
                    self.assertEqual(latest["activity"]["counts"][new_issue["id"]], [0, 0, 0])
                    self.assertEqual(latest["activity"]["votes"][issue_id], 1)
                    self.assertEqual(len(latest["activity"]["posts"][issue_id]), 1)
                    self.assertEqual(web_api.get_issue(issue_id, Response()), issue)
                    self.assertEqual(web_api.require_issue(issue_id), issue_id)
                    self.assertEqual(latest["activity"]["saved"], [issue_id])
                    self.assertEqual(latest["activity"]["read"], [])
                    self.assertEqual(latest["activity"]["votes"], {issue_id: 1})
                    self.assertEqual(set(latest["activity"]["posts"]), {issue_id})
                    self.assertEqual(latest["activity"]["helpful"], [])
                    for old_id in ("rates", "chips"):
                        with self.assertRaises(HTTPException) as removed:
                            web_api.get_issue(old_id, Response())
                        self.assertEqual(removed.exception.status_code, 404)
                    with self.assertRaises(HTTPException) as raised:
                        web_api.set_closed(new_issue["id"], web_api.Flag(active=True), learner)
                    self.assertEqual(raised.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()

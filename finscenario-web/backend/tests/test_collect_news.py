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
from backend.collect_news import body_priority, collect_news, normalize_article, read_api_key
from backend.main import read_news
from backend.publisher import extract_article, fetch_publisher_article
from backend.reading_report import make_report


def article(title, url, published_at):
    return {
        "title": title,
        "url": url,
        "publishedAt": published_at,
        "description": "뉴스 소개",
        "source": {"name": "뉴스 출처"},
    }


def substantial_body():
    return "\n\n".join(
        f"{index}번째 문단입니다. " + "공식 자료의 수치로 정책의 변화와 배경을 설명합니다. " * 6
        for index in range(1, 8)
    )


class CollectNewsTests(unittest.TestCase):
    def test_normalize_article_rejects_non_web_urls(self):
        normalized = normalize_article(
            article("뉴스", "javascript:alert(1)", "2026-11-30T00:00:00Z"),
            "경제",
        )
        self.assertIsNone(normalized)

    def test_collect_news_selects_learning_topics_and_deduplicates_articles(self):
        responses = [
            {"articles": [
                article("기준금리 동결의 의미", "https://www.hankyung.com/economy", "2026-11-29T15:00:00Z"),
                article("관세 인상이 수출에 미치는 영향", "https://www.ytn.co.kr/shared", "2026-11-30T02:00:00Z"),
                article("예전 기준금리 소식", "https://www.yna.co.kr/older", "2026-11-29T14:59:59Z"),
                article("연예인 이혼에 재산분할 논란", "https://www.yna.co.kr/gossip", "2026-11-30T08:00:00Z"),
                article("통화정책과 인플레이션", "https://www.yna.co.kr.fake.example/spoof", "2026-11-30T09:00:00Z"),
                article("예산안 금융지원", "https://www.yna.co.kr/brief", "2026-11-30T09:00:00Z"),
            ]},
            {"articles": [
                article("전세가율과 전세보증금", "https://www.hani.co.kr/home", "2026-11-30T14:59:59Z"),
                article("관세 인상이 수출에 미치는 영향", "https://www.ytn.co.kr/shared", "2026-11-30T02:00:00Z"),
                article("기준금리 동결의 의미", "https://www.yna.co.kr/reprint", "2026-11-30T03:00:00Z"),
                article("회사채 토큰증권 발행 절차", "https://www.hankyung.com/token", "2026-11-30T06:00:00Z"),
                article("토큰증권은 코인과 어떻게 다른가", "https://www.yna.co.kr/token-related", "2026-11-30T07:00:00Z"),
                article("당일 기준금리 발표", "https://www.yna.co.kr/today", "2026-11-30T15:00:00Z"),
            ]},
            {"articles": []},
        ]
        mocked_responses = [
            BytesIO(json.dumps(response).encode("utf-8"))
            for response in responses
        ]
        fixed_time = datetime(2026, 12, 1, 0, tzinfo=timezone.utc)

        def enrich(items):
            self.assertTrue(all("example" not in item["url"] for item in items))
            return [{**item, "content_source": "publisher",
                     "content": "속보 한 문장입니다." if item["url"].endswith("/brief") else substantial_body()}
                    for item in items]

        with (
            patch("backend.collect_news.urlopen", side_effect=mocked_responses) as request,
            patch("backend.collect_news.time.sleep"),
            patch("backend.collect_news.enrich_articles", side_effect=enrich),
        ):
            edition = collect_news("not-a-real-key", now=fixed_time)

        for index, call in enumerate(request.call_args_list):
            sent_request = call.args[0]
            url = urlsplit(sent_request.full_url)
            query = parse_qs(url.query)
            self.assertEqual(query["from"], ["2026-11-29T15:00:00+00:00"])
            self.assertEqual(query["to"], ["2026-11-30T14:59:59.999+00:00"])
            self.assertNotIn("apikey", query)
            self.assertEqual(sent_request.get_header("X-api-key"), "not-a-real-key")
            self.assertEqual(url.path, "/api/v4/top-headlines")
            self.assertEqual(query["category"], ["business"])
            self.assertEqual(query["page"], [str(index + 1)])
        self.assertEqual(len(edition["articles"]), 4)
        self.assertTrue(all(item["category"] == "경제" for item in edition["articles"]))
        self.assertEqual({item["topic"] for item in edition["articles"]}, {"금리·물가", "환율·무역", "주거·가계", "금융·투자"})
        self.assertEqual(sum("토큰증권" in item["title"] for item in edition["articles"]), 1)
        self.assertTrue(all(item["source"] != "뉴스 출처" for item in edition["articles"]))
        self.assertEqual(edition["news_date"], "2026-11-30")
        self.assertEqual(edition["collected_at"], "2026-12-01T09:00:00+09:00")

    def test_body_priority_rejects_snippets_and_repeated_paragraphs(self):
        body = substantial_body()
        self.assertIsNotNone(body_priority({"content": body, "content_source": "publisher"}))
        self.assertIsNone(body_priority({"content": body, "content_source": "gnews", "content_truncated": True}))
        duplicated = (body.split("\n\n")[0] + "\n\n") * 12
        self.assertIsNone(body_priority({"content": duplicated, "content_source": "publisher"}))

    def test_collection_excludes_person_led_headlines_before_fetching_bodies(self):
        published_at = "2026-11-30T06:00:00Z"
        articles = [
            article('李대통령 "집값 하락 대비 공공매입 검토"', "https://www.yna.co.kr/a", published_at),
            article('李대통령 "반도체 과잉생산 우려"', "https://www.yna.co.kr/b", published_at),
            article('[경제] 이재명 "재정 지원 확대"', "https://www.yna.co.kr/c", published_at),
            article('김 총재가 밝힌 기준금리 인상 전망', "https://www.yna.co.kr/d", published_at),
            article('가계부채 증가세, 대통령실의 대출 정책도 변수', "https://www.yna.co.kr/e", published_at),
            article('채권시장 변동성이 회사채 발행에 미치는 영향', "https://www.yna.co.kr/f", published_at),
            article('기준금리 동결에도 환율이 오른 배경', "https://www.yna.co.kr/g", published_at),
        ]
        articles[2]["description"] = "이재명 대통령은 재정 지원 정책을 확대하겠다고 밝혔다."
        articles[4]["description"] = "이재명 대통령이 최근 언급한 대출 정책이 지표에 미칠 영향을 살폈다."

        with (
            patch("backend.collect_news.fetch_articles", side_effect=[articles, []]),
            patch("backend.collect_news.time.sleep"),
            patch("backend.collect_news.enrich_articles", side_effect=lambda items: [
                {**item, "content_source": "publisher", "content": substantial_body()} for item in items
            ]) as enrich,
        ):
            edition = collect_news("not-a-real-key", now=datetime(2026, 12, 1, tzinfo=timezone.utc))

        expected = {item["url"] for item in articles[4:]}
        self.assertEqual({item["url"] for item in enrich.call_args.args[0]}, expected)
        self.assertEqual({item["url"] for item in edition["articles"]}, expected)

    def test_query_article_identifiers_distinguish_articles_and_ignore_tracking(self):
        base = "https://news.einfomax.co.kr/news/articleView.html"
        when = "2026-11-30T00:00:00Z"
        def id_for(query):
            return normalize_article(article("제목", f"{base}?{query}", when), "경제")[0]["id"]
        self.assertNotEqual(id_for("idxno=11"), id_for("idxno=12"))
        self.assertEqual(id_for("idxno=11"), id_for("utm_source=foo&idxno=11"))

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


class NewsReaderTests(unittest.IsolatedAsyncioTestCase):
    def test_reading_report_excludes_asked_topic_but_keeps_related_sources(self):
        sample = {"title": "OPEC+ 원유 생산 쿼터 동결", "topic": "산업·에너지", "description": "원유 수급과 가격 전망"}
        reference = {"label": "공개 검색 자료", "url": "https://ko.wikipedia.org/wiki/Example"}
        with patch("backend.reading_report.search_public_reference", return_value=reference) as search:
            initial = make_report(sample, [])["sections"]
            updated = make_report(sample, ["기사에서 원유 재고가 무슨 뜻인가요?"])["sections"]
            chips = make_report({"title": "반도체 팹 증설과 과잉생산 우려", "topic": "산업·에너지"}, [])["sections"]
        self.assertTrue(any("원유 재고" in item["heading"] for item in initial))
        self.assertTrue(updated)
        self.assertFalse(any("원유 재고" in item["heading"] for item in updated))
        self.assertTrue(any("여유 생산능력" in item["heading"] for item in updated))
        self.assertTrue(all(item["sources"][0]["url"].startswith("https://") and reference in item["sources"] for item in updated))
        self.assertTrue(all("무슨 뜻" not in call.args[0] for call in search.call_args_list))
        self.assertTrue(any("공급 과잉" in item["heading"] for item in chips))
        self.assertFalse(any("원유" in item["heading"] for item in chips))

    def test_publisher_body_uses_visible_paragraphs_and_respects_access_controls(self):
        page = b'<html><body><aside>Sidebar</aside><article id="story"><p>First</p><p hidden>Hidden</p><p>Second</p></article></body></html>'
        body, _ = extract_article(page, "utf-8", "https://example.org/", "//*[@id='story']")
        self.assertEqual(body, "First\n\nSecond")
        paid = page.replace(b'id="story"', b'id="story" class="paywall"')
        self.assertEqual(extract_article(paid, "utf-8", "https://example.org/", "//*[@id='story']"), ("", ""))
        item = {"url": "https://www.hani.co.kr/example", "content": "excerpt", "content_truncated": True}
        with patch("backend.publisher.robots_for") as robots, patch("backend.publisher.download") as download:
            robots.return_value.can_fetch.return_value = False
            self.assertEqual(fetch_publisher_article(item), item)
            download.assert_not_called()

    def test_normalize_article_preserves_full_content_and_marks_excerpt(self):
        raw = article("뉴스", "https://example.org/long", "2026-11-29T06:00:00Z")
        raw["content"] = "첫 문단\n\n다음 문단"
        full, _ = normalize_article(raw, "경제")
        self.assertEqual(full["content"], raw["content"])
        self.assertFalse(full["content_truncated"])
        raw["content"] += "... [1,234 chars]"
        partial, _ = normalize_article(raw, "경제")
        self.assertEqual(partial["content"], full["content"])
        self.assertTrue(partial["content_truncated"])

    async def test_reader_retains_article_and_uses_its_body_for_chat(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            news_path = root / "news.json"
            with patch.object(web_api, "NEWS_FILE", news_path), patch.object(web_api, "DATABASE", root / "learning.sqlite3"):
                async with web_api.lifespan(web_api.app):
                    def publish(title, url, day):
                        raw = article(title, url, f"2026-11-{day}T06:00:00Z")
                        raw["content"] = f"{title}\n\n원문 둘째 문단입니다."
                        item, _ = normalize_article(raw, "경제")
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
                    first_id = first["id"]
                    self.assertEqual(initial["news"]["articles"][0]["id"], first_id)
                    self.assertNotIn("content", initial["news"]["articles"][0])
                    self.assertEqual(web_api.get_article(first_id)["content"], first["content"])
                    web_api.update_activity(first_id, "saved", web_api.Flag(active=True), learner)
                    publish("관세 인상과 수입 단가 변동", "https://example.org/trade", 29)
                    latest = web_api.bootstrap(Response(), learner)
                    self.assertEqual(latest["archived_articles"][0]["id"], first_id)
                    self.assertEqual(latest["activity"]["saved"], [first_id])
                    self.assertEqual(web_api.reading_activity({"saved": [f"news-{first_id}-{'a' * 12}", "rates"]})["saved"], [first_id])
                    question = web_api.ReaderQuestion(question="공공 매입이 무엇인가요?", selection="공공 매입")
                    with patch.object(web_api.reader, "answer", return_value="공공기관이 사들이는 것입니다.") as answer:
                        reply = web_api.explain_article(first_id, question, learner, Response())
                    self.assertEqual(reply["answer"], "공공기관이 사들이는 것입니다.")
                    answer.assert_called_once_with(first, question.question, "공공 매입", [])
                    pasted = web_api.ReaderQuestion(question="이 문장이 무슨 뜻인가요?", pasted_text="직접 붙여넣은 글입니다.")
                    with patch.object(web_api.reader, "answer", return_value="설명") as answer:
                        web_api.explain_article(first_id, pasted, learner, Response())
                    self.assertEqual(answer.call_args.args[0]["content"], pasted.pasted_text)
                    self.assertEqual(web_api.get_article(first_id)["content"], first["content"])
                    with self.assertRaises(HTTPException) as raised:
                        web_api.get_article("rates")
                    self.assertEqual(raised.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()

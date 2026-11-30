import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response

from backend import main
from backend.article_ai import parse_chat
from backend.learning import HighlightBatch, HighlightCreate, HighlightEdit, HighlightRange, KeywordClick, LearningStore


ARTICLE = {"id": "d" * 24, "title": "야간 버스", "description": "새 노선이 운영됩니다."}


class ArticleLearningTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = LearningStore(Path(directory.name) / "learning.sqlite3")
        self.store.initialize()
        for override in (
            patch.object(main, "LEARNING_STORE", self.store),
            patch.object(main, "read_news", return_value={"articles": [ARTICLE]}),
        ):
            override.start()
            self.addCleanup(override.stop)

    def test_cookie_scoping_persistence_editing_and_keywords(self):
        response = Response()
        self.assertEqual(main.article_learning(ARTICLE["id"], response), {"highlights": [], "keywords": []})
        cookie = response.headers["set-cookie"]
        learner = cookie.split("=", 1)[1].split(";", 1)[0]
        self.assertIn("HttpOnly", cookie)
        self.assertEqual(main.require_learner(learner), learner)
        activity = '{"read": ["a-previous-article"]}'
        with self.store.connect() as connection:
            connection.execute("UPDATE learners SET activity = ? WHERE id = ?", (activity, learner))
        highlight = HighlightCreate(paragraph=2, start_offset=5, end_offset=8, quote="가😀", color="green", memo="메모")
        created = main.add_highlight(ARTICLE["id"], highlight, learner)["highlights"][0]
        other = self.store.new_learner()
        with self.assertRaises(HTTPException) as failure:
            main.edit_highlight(ARTICLE["id"], created["id"], HighlightEdit(color="yellow", memo=""), other)
        self.assertEqual(failure.exception.status_code, 404)
        self.assertEqual(self.store.records(other, ARTICLE["id"]), {"highlights": [], "keywords": []})
        edited = main.edit_highlight(
            ARTICLE["id"], created["id"], HighlightEdit(color="yellow", memo="수정"), learner
        )["highlights"][0]
        self.assertEqual((edited["memo"], edited["color"], edited["created_at"]),
                         ("수정", "yellow", created["created_at"]))
        for keyword in ("DLSS", "dlss", "레이 트레이싱"):
            main.click_keyword(ARTICLE["id"], KeywordClick(keyword=keyword), learner)
        reopened = LearningStore(self.store.path)
        reopened.initialize()
        record = reopened.records(learner, ARTICLE["id"])
        self.assertCountEqual(record["keywords"], ["DLSS", "레이 트레이싱"])
        self.assertEqual(record["highlights"], [edited])
        self.assertEqual(reopened.records(learner, "e" * 24), {"highlights": [], "keywords": []})
        with self.store.connect() as connection:
            value = connection.execute("SELECT activity FROM learners WHERE id = ?", (learner,)).fetchone()["activity"]
        self.assertEqual(value, activity)
        self.assertEqual(main.remove_highlight(ARTICLE["id"], created["id"], learner)["highlights"], [])
        batch = HighlightBatch(color="yellow", memo="여러 문단", ranges=[
            HighlightRange(paragraph=1, start_offset=0, end_offset=2, quote="첫째"),
            HighlightRange(paragraph=2, start_offset=0, end_offset=2, quote="둘째"),
        ])
        grouped = main.add_highlight(ARTICLE["id"], batch, learner)["highlights"]
        self.assertEqual(len({item["group_id"] for item in grouped}), 1)
        self.assertEqual(main.remove_highlight(ARTICLE["id"], grouped[1]["id"], learner)["highlights"], [])

    def test_initial_recommendations_are_shared_and_persisted_by_revision(self):
        questions = ["심야 노선은 무엇인가요?", "승객의 이동 시간에는 어떤 변화가 생기나요?", "다른 도시는 어떻게 적용할 수 있나요?"]
        generated = {"follow_up_questions": questions, "keywords": ["노선", "대중교통", "심야"]}
        result = {"output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(generated, ensure_ascii=False)}
        ]}]}
        with (
            patch.object(main, "openai_key", return_value="test-key"),
            patch.object(main, "openai_request", return_value=result) as provider,
            patch.object(main.ARTICLE_STORE, "get", return_value=None),
        ):
            self.assertEqual(main.initial_recommendations(ARTICLE["id"], Response()), generated)
            self.assertEqual(main.initial_recommendations(ARTICLE["id"], Response()), generated)
            provider.assert_called_once()
            with patch.object(main, "read_news", return_value={"articles": [{**ARTICLE, "title": "갱신된 기사"}]}):
                self.assertEqual(main.initial_recommendations(ARTICLE["id"], Response()), generated)
            self.assertEqual(provider.call_count, 2)

    def test_chat_falls_back_to_answer_and_filters_already_asked_questions(self):
        raw = "JSON 형식을 사용하지 않은 답변입니다."
        self.assertEqual(parse_chat(raw, []), {"answer": raw})
        self.assertEqual(parse_chat('{"answer":"본문 답변","keywords":[', []), {"answer": "본문 답변"})
        self.assertEqual(parse_chat('{"answer":"답변","keywords":"잘못된 형식"}', []), {"answer": "답변"})
        result = parse_chat(json.dumps({
            "answer": "답변",
            "follow_up_questions": ["심야 버스란 무엇인가요?", "다른 도시에서는 언제 운행하나요?", "지역에 어떤 영향이 있나요?"],
            "keywords": ["DLSS", "dlss", "노선"],
        }), ["심야 버스란 무엇인가요!"])
        self.assertNotIn("심야 버스란 무엇인가요?", result["follow_up_questions"])
        self.assertEqual(result["keywords"], ["DLSS", "노선"])

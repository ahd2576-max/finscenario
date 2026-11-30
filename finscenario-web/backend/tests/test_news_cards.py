import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageFont

from backend.news_cards import NewsCards, font_paths, source_version


class NewsCardRevisionTests(unittest.TestCase):
    def test_distinct_articles_revisions_and_repeated_collection(self):
        first = {"id": "a" * 24, "title": "Rail service delayed", "description": "Track inspection"}
        second = {"id": "b" * 24, "title": "Factory opens", "description": "A new factory opens"}
        updated = {**first, "title": "Rail service resumes", "content": "Inspection is finished"}
        repeated = {**updated, "content": "  Inspection is finished  ", "published_at": "2026-11-30T09:00:00Z"}
        same_card = {**updated, "description": "Reporter credit changed"}

        def summary(_, article):
            return {"headline": article["title"], "summary": article["content"] or article["description"],
                    "headline_2": "What changed", "summary_2": article["content"] or article["description"],
                    "scene_1": article["title"], "scene_2": article["content"] or article["description"]}

        def background(_, brief, panel):
            colors = {first["title"]: ("#428ba1", "#17196b"), second["title"]: ("#7c6138", "#895232"),
                      updated["title"]: ("#258051", "#18423a")}
            result = io.BytesIO()
            color = colors[brief["headline"]][panel - 1]
            Image.new("RGB", (1536, 864), color).save(result, format="PNG")
            return result.getvalue()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            regular, bold = font_paths()
            if not regular.is_file():
                regular = bold = root / "test-font.ttf"
                regular.write_bytes(ImageFont.load_default().font_bytes)
            cards = NewsCards(root / "test.sqlite3", root / "images")
            cards.api_key = "mocked"
            with closing(sqlite3.connect(cards.database)) as connection, connection:
                cards.initialize(connection)

            def status(article):
                return cards.status(article["id"], source_version(article))

            def pixels(card, article, index=0):
                *_, version, panel = card["images"][index]["url"].split("/")
                with Image.open(cards.image_path(article["id"], version, int(panel.removesuffix(".webp")))) as image:
                    self.assertEqual(image.size, (1080, 1080))
                    text_area = image.crop((64, 137, 820, 500))
                    self.assertTrue(any(high - low > 50 for low, high in text_area.getextrema()))
                    return image.getpixel((750, 700))

            with (patch("backend.news_cards.font_paths", return_value=(regular, bold)),
                  patch("backend.news_cards.summarize", side_effect=summary) as summarize,
                  patch("backend.news_cards.illustrate", side_effect=background) as illustrate):
                cards.enqueue([first, second])
                self.assertTrue(cards.process_one())
                self.assertTrue(cards.is_queued(second["id"], source_version(second)))
                # A new edition and worker can arrive before the previous edition finishes.
                cards = NewsCards(cards.database, cards.directory)
                cards.api_key = "mocked"
                self.assertTrue(cards.process_one([first]))
                self.assertFalse(cards.is_queued(second["id"], source_version(second)))
                original = status(first)
                other = status(second)
                self.assertEqual(len(original["images"]), 2)
                self.assertNotEqual(original["images"][1]["alt"], other["images"][1]["alt"])
                self.assertNotEqual(pixels(original, first), pixels(other, second))
                self.assertNotEqual(pixels(original, first), pixels(original, first, 1))
                self.assertEqual(status(updated)["state"], "pending")
                self.assertTrue(cards.process_one([updated, second]))
                changed = status(updated)
                self.assertNotEqual(original["images"][0]["url"], changed["images"][0]["url"])
                self.assertNotEqual(original["images"][1]["alt"], changed["images"][1]["alt"])
                self.assertNotEqual(pixels(original, first), pixels(changed, updated))
                self.assertNotEqual(pixels(original, first, 1), pixels(changed, updated, 1))

                # A late completion still writes only to its own article revision.
                cards.generate(first, first["id"], source_version(first))
                self.assertEqual(status(updated), changed)
                self.assertEqual(status(repeated), changed)
                self.assertFalse(cards.process_one([repeated, second]))
                self.assertTrue(cards.process_one([same_card, second]))
                self.assertEqual(status(same_card), changed)
                self.assertEqual(summarize.call_count, 4)
                self.assertEqual(illustrate.call_count, 6)

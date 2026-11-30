"""Collect and cache metadata from official Korean Economic Daily and Bank of Korea feeds."""

import argparse
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen


KST = timezone(timedelta(hours=9))
MEDIA_FEEDS = {
    "증권": "https://www.hankyung.com/feed/finance",
    "경제": "https://www.hankyung.com/feed/economy",
    "부동산": "https://www.hankyung.com/feed/realestate",
}
BOK_FEEDS = {
    "통화정책": "https://www.bok.or.kr/portal/bbs/P0000559/news.rss?menuNo=200690",
    "경제통계": "https://www.bok.or.kr/portal/bbs/B0000501/news.rss?menuNo=201264",
}
MEDIA_PUBLISHER = "한국경제"
BOK_PUBLISHER = "한국은행"
NEWS_FILE = Path(os.environ.get("FINSCENARIO_NEWS_FILE", Path(__file__).parent / "data" / "news.json"))
FRESHNESS = timedelta(hours=24)
BOK_LOOKBACK = timedelta(days=7)
ARTICLE_PATH = re.compile(r"/article/[a-zA-Z0-9]+/?")
BOK_POST_PATH = re.compile(r"/portal/bbs/(?:P0000559|B0000501)/view\.do")
FEED_LIMIT = 2_000_000
logger = logging.getLogger(__name__)


def official_url(value, publisher):
    try:
        parsed = urlsplit(value.strip())
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    if publisher == MEDIA_PUBLISHER:
        if parsed.netloc.lower() in {"www.hankyung.com", "hankyung.com"} and ARTICLE_PATH.fullmatch(parsed.path):
            return f"https://www.hankyung.com{parsed.path.rstrip('/')}"
        return None
    if parsed.netloc.lower() not in {"www.bok.or.kr", "bok.or.kr"} or not BOK_POST_PATH.fullmatch(parsed.path):
        return None
    query = parse_qs(parsed.query)
    required = {key: query.get(key, []) for key in ("nttId", "menuNo")}
    if any(len(values) != 1 or not re.fullmatch(r"[0-9]+", values[0]) for values in required.values()):
        return None
    return f"https://www.bok.or.kr{parsed.path}?{urlencode(required, doseq=True)}"


def parse_article(item, category, publisher):
    title = " ".join((item.findtext("title") or "").split())
    url = official_url(item.findtext("link") or "", publisher)
    if not title or url is None:
        return None
    try:
        published = parsedate_to_datetime(item.findtext("pubDate") or "")
    except (ValueError, TypeError, OverflowError):
        return None
    if published.tzinfo is None:
        return None
    return published, {
        "title": title,
        "publisher": publisher,
        "published_at": published.astimezone(KST).isoformat(timespec="seconds"),
        "author": " ".join((item.findtext("author") or "").split()) or None,
        "category": category,
        "url": url,
    }


def collect_group(now, feeds, publisher, lookback):
    candidates = []
    successful = 0
    for category, address in feeds.items():
        try:
            request = Request(address, headers={"User-Agent": "FINSCENARIO/1.0 RSS reader"})
            with urlopen(request, timeout=12) as response:
                content = response.read(FEED_LIMIT + 1)
            if len(content) > FEED_LIMIT:
                raise ValueError("RSS 응답 크기 초과")
            root = ET.fromstring(content)
            channel_title = root.findtext("./channel/title") or ""
            channel_label = publisher if publisher == MEDIA_PUBLISHER else "한국은행 통합 홈페이지"
            if channel_label not in [part.strip() for part in channel_title.split("|")]:
                raise ValueError("공식 RSS 발행처를 확인할 수 없습니다.")
            entries = [entry for item in root.findall("./channel/item")
                       if (entry := parse_article(item, category, publisher)) is not None]
            if not entries:
                raise ValueError("발행 시각과 원문 링크가 확인된 기사가 없습니다.")
        except (URLError, TimeoutError, ET.ParseError, ValueError) as error:
            logger.warning("RSS 수집 실패 (%s · %s): %s", publisher, category, error)
            continue
        successful += 1
        candidates.extend(article for published, article in entries if now - lookback <= published <= now)

    if not successful or (not candidates and successful < len(feeds)):
        return None

    articles = []
    seen_urls = set()
    seen_titles = set()
    for article in sorted(candidates, key=lambda value: value["published_at"], reverse=True):
        title_key = re.sub(r"[^\w]", "", article["title"].casefold()) or article["title"]
        if article["url"] in seen_urls or title_key in seen_titles:
            continue
        seen_urls.add(article["url"])
        seen_titles.add(title_key)
        articles.append(article)
        if len(articles) == 5:
            break
    return {"collected_at": now.astimezone(KST).isoformat(timespec="seconds"), "articles": articles}


def preserve_group(group):
    return {"collected_at": group["collected_at"], "articles": group["articles"]}


def collect(now):
    media = collect_group(now, MEDIA_FEEDS, MEDIA_PUBLISHER, FRESHNESS)
    releases = collect_group(now, BOK_FEEDS, BOK_PUBLISHER, BOK_LOOKBACK)
    if media is None and releases is None:
        raise RuntimeError("RSS 목록을 확인하지 못해 마지막 수집 결과를 보존했습니다.")
    previous = read_news()
    return {**(media if media is not None else preserve_group(previous)),
            "releases": releases if releases is not None else preserve_group(previous["releases"])}


def save_news(snapshot):
    NEWS_FILE.parent.mkdir(parents=True, exist_ok=True)
    path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=NEWS_FILE.parent, delete=False) as pending:
            path = Path(pending.name)
            json.dump(snapshot, pending, ensure_ascii=False, indent=2)
            pending.write("\n")
        path.replace(NEWS_FILE)
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def group_view(group, now):
    empty = {"collected_at": None, "articles": [], "stale": False}
    if not isinstance(group, dict) or not group.get("collected_at"):
        return empty
    try:
        collected = datetime.fromisoformat(group["collected_at"])
        if collected.tzinfo is None or not isinstance(group["articles"], list):
            raise ValueError("잘못된 기사 캐시 형식")
    except (ValueError, TypeError, KeyError):
        logger.exception("기사 캐시를 읽을 수 없습니다.")
        return empty
    return {**preserve_group(group), "stale": now - collected >= FRESHNESS}


def read_news():
    try:
        snapshot = json.loads(NEWS_FILE.read_text(encoding="utf-8"))
        if not isinstance(snapshot, dict):
            raise ValueError("잘못된 기사 캐시 형식")
    except FileNotFoundError:
        snapshot = {}
    except (OSError, ValueError):
        logger.exception("기사 캐시를 읽을 수 없습니다.")
        snapshot = {}
    now = datetime.now(KST)
    return {**group_view(snapshot, now), "releases": group_view(snapshot.get("releases"), now)}


def main():
    parser = argparse.ArgumentParser(description="한국경제 기사와 한국은행 보도자료 RSS 수집")
    parser.add_argument("--log-file", type=Path, help="수집 로그 파일 경로")
    args = parser.parse_args()
    if args.log_file:
        args.log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=args.log_file, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        snapshot = collect(datetime.now(KST))
        save_news(snapshot)
    except (RuntimeError, OSError) as error:
        logger.error("뉴스 수집 실패: %s", error)
        raise SystemExit(1) from error
    logger.info("수집 결과 저장 · 한국경제 %d건 (%s) · 한국은행 %d건 (%s)",
                len(snapshot["articles"]), snapshot["collected_at"],
                len(snapshot["releases"]["articles"]), snapshot["releases"]["collected_at"])


if __name__ == "__main__":
    main()

"""Build the latest RSS briefing with the Python standard library."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

FEEDS = {
    "증권": "https://www.hankyung.com/feed/finance",
    "경제": "https://www.hankyung.com/feed/economy",
    "부동산": "https://www.hankyung.com/feed/realestate",
}
TEMPLATES = {
    "work": ("갑질", "이직", "근무시간"),
    "cooling": ("AI 냉각", "데이터센터 냉각"),
    "senior": ("실버타운", "노인주거"),
    "etf": ("ETF", "상장지수펀드"),
    "health": ("비만약", "비만 치료제", "비만치료제"),
    "housing": ("주택담보대출", "전세", "아파트 매매", "기준금리"),
    "travel": ("해외여행", "국제선", "원달러 환율", "원·달러 환율"),
    "cafe": ("원두", "커피 가격"),
    "commute": ("주유비", "휘발유 가격", "유류비"),
    "shop": ("소비심리", "가전 할인"),
}
FALLBACKS = {"증권": "etf", "경제": "shop", "부동산": "housing"}
KST = timezone(timedelta(hours=9))
OUTPUT = Path(__file__).resolve().parent / "data" / "today.json"


class DescriptionText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def description_text(item):
    parser = DescriptionText()
    parser.feed(item.findtext("description") or "")
    parser.close()
    return " ".join(" ".join(parser.parts).split())


def title_key(title):
    return re.sub(r"[^0-9a-z가-힣]", "", title.lower())


def match_template(title):
    return next((key for key, terms in TEMPLATES.items()
                 if any(term.casefold() in title.casefold() for term in terms)), None)


def collect(now):
    candidates = []
    successful = 0
    for category, address in FEEDS.items():
        try:
            request = Request(address, headers={"User-Agent": "FINSCENARIO/1.0 RSS reader"})
            with urlopen(request, timeout=15) as response:
                root = ET.fromstring(response.read())
        except (URLError, TimeoutError, ET.ParseError) as exc:
            print(f"피드 수집 실패 ({category}): {exc}")
            continue
        successful += 1
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            url = (item.findtext("link") or "").strip()
            if not title or urlsplit(url).scheme not in {"http", "https"}:
                continue
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "")
            except (TypeError, ValueError):
                continue
            if published.tzinfo is None or not now - timedelta(hours=24) <= published <= now:
                continue
            template = match_template(title)
            canonical = urlsplit(url).netloc.lower() + urlsplit(url).path.rstrip("/")
            candidates.append((published, canonical, {
                "id": hashlib.sha256(canonical.encode()).hexdigest()[:24],
                "title": title,
                "url": url,
                "source": "한국경제",
                "category": category,
                "published_at": published.astimezone(KST).strftime("%Y-%m-%d %H:%M KST"),
                "description": description_text(item),
                "template": template,
                "fallback_template": FALLBACKS[category],
            }))
    if not successful:
        raise SystemExit("모든 RSS 피드 수집 실패. 기존 편집판을 보존합니다.")
    articles, urls, titles = [], set(), set()
    for _, canonical, article in sorted(candidates, key=lambda entry: entry[0], reverse=True):
        key = title_key(article["title"])
        if canonical in urls or key in titles:
            continue
        urls.add(canonical)
        titles.add(key)
        articles.append(article)
        if len(articles) == 5:
            break
    return articles


def main():
    now = datetime.now(KST)
    articles = collect(now)
    closes_at = (now + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0)
    save_briefing({
        "collected_at": now.isoformat(),
        "voting_closes_at": closes_at.isoformat(),
        "articles": articles,
    })
    print(f"RSS 기사 {len(articles)}건 저장")


def save_briefing(briefing):
    OUTPUT.parent.mkdir(exist_ok=True)
    payload = json.dumps(briefing, ensure_ascii=False, indent=2)
    pending = OUTPUT.with_suffix(OUTPUT.suffix + ".tmp")
    pending.write_text(payload + "\n", encoding="utf-8")
    pending.replace(OUTPUT)


if __name__ == "__main__":
    main()

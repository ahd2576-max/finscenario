import argparse
import hashlib
import json
import os
import shlex
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "data" / "news.json"
KST = timezone(timedelta(hours=9))
CATEGORIES = {"business": "경제", "general": "시사"}
ARTICLES_PER_CATEGORY = 5


def normalize_article(item, category):
    if not isinstance(item, dict):
        return None

    title = item.get("title")
    url = item.get("url")
    source = item.get("source")
    published_at = item.get("publishedAt")
    if not all(isinstance(value, str) and value.strip()
               for value in (title, url, published_at)):
        return None
    if not isinstance(source, dict) or not isinstance(source.get("name"), str):
        return None

    try:
        parsed_url = urlsplit(url)
        hostname = parsed_url.hostname
    except ValueError:
        return None
    if parsed_url.scheme not in {"http", "https"} or not hostname:
        return None
    if "\\" in url or any(char.isspace() or ord(char) < 32 for char in url):
        return None
    try:
        published = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        try:
            published = parsedate_to_datetime(published_at)
        except (TypeError, ValueError):
            return None
    if published.tzinfo is None:
        published = published.replace(tzinfo=timezone.utc)

    canonical = f"{parsed_url.netloc.lower()}{parsed_url.path.rstrip('/')}"
    description = item.get("description")
    content = item.get("content")
    return {
        "id": hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24],
        "category": category,
        "title": title.strip(),
        "description": description.strip() if isinstance(description, str) else "",
        "content": content.strip() if isinstance(content, str) else "",
        "url": url,
        "source": source["name"].strip(),
        "published_at": published.astimezone(timezone.utc).isoformat(),
    }, published


def fetch_category(api_key, category, start, end):
    query = urlencode({
        "category": category,
        "lang": "ko",
        "country": "kr",
        "max": ARTICLES_PER_CATEGORY,
        "from": start.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "to": (end - timedelta(milliseconds=1)).astimezone(timezone.utc).isoformat(timespec="milliseconds"),
    })
    request = Request(
        f"https://gnews.io/api/v4/top-headlines?{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": "FINSCENARIO/1.0",
        },
    )
    request.add_unredirected_header("X-Api-Key", api_key)
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"GNews {category} 요청 실패 (HTTP {exc.code})") from None
    except URLError:
        raise RuntimeError(f"GNews {category} 요청에 연결할 수 없습니다.") from None
    except TimeoutError:
        raise RuntimeError(f"GNews {category} 요청 시간이 초과되었습니다.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError(f"GNews {category} 응답을 읽을 수 없습니다.") from None

    if isinstance(payload, dict) and payload.get("errors"):
        raise RuntimeError(f"GNews {category} 요청이 거부되었습니다.")
    if not isinstance(payload, dict) or not isinstance(payload.get("articles"), list):
        raise RuntimeError(f"GNews {category} 응답 형식이 올바르지 않습니다.")
    return payload["articles"]


def collect_news(api_key, now=None):
    collected_at = (now or datetime.now(KST)).astimezone(KST)
    end = collected_at.replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=1)
    collected = []
    seen = set()
    for index, (api_category, display_category) in enumerate(CATEGORIES.items()):
        if index:
            time.sleep(1)
        for item in fetch_category(api_key, api_category, start, end):
            normalized = normalize_article(item, display_category)
            if normalized is None:
                continue
            article, published = normalized
            if not start <= published < end or article["id"] in seen:
                continue
            seen.add(article["id"])
            collected.append((published, article))

    if not collected:
        raise RuntimeError(f"GNews에서 {start.date()}에 발행된 뉴스를 받지 못했습니다.")

    collected.sort(key=lambda entry: entry[0], reverse=True)
    return {
        "provider": "GNews",
        "news_date": start.date().isoformat(),
        "collected_at": collected_at.isoformat(),
        "articles": [article for _, article in collected],
    }


def save_news(edition):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=OUTPUT.parent, suffix=".tmp", delete=False,
    )
    pending = Path(handle.name)
    try:
        with handle:
            json.dump(edition, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        pending.replace(OUTPUT)
    finally:
        pending.unlink(missing_ok=True)


def read_api_key(env_file):
    return read_env_value("GNEWS_API_KEY", env_file)


def read_env_value(key, env_file):
    api_key = os.environ.get(key, "").strip()
    if api_key or env_file is None:
        return api_key

    try:
        lines = env_file.read_text(encoding="utf-8-sig").splitlines()
        for line in lines:
            name, separator, value = line.strip().removeprefix("export ").partition("=")
            if separator and name.strip() == key:
                fields = shlex.split(value, comments=True)
                if len(fields) == 1:
                    return fields[0].strip()
                break
    except (OSError, UnicodeError, ValueError):
        raise RuntimeError(f".env의 {key} 설정을 읽을 수 없습니다.") from None
    return ""


def main():
    parser = argparse.ArgumentParser(description="전날의 한국 뉴스 수집")
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        api_key = read_api_key(args.env_file)
        if not api_key:
            raise RuntimeError("GNEWS_API_KEY 환경 변수 또는 .env 설정이 필요합니다.")
        edition = collect_news(api_key)
        save_news(edition)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    print(f"GNews {edition['news_date']} 뉴스 {len(edition['articles'])}건 저장")


if __name__ == "__main__":
    main()

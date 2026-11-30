import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import normalize
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import Request, urlopen

from .config import setting
from .publisher import enrich_articles, verified_publisher


BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "data" / "news.local.json"
PUBLIC_OUTPUT = BASE / "data" / "news.json"
KST = timezone(timedelta(hours=9))
MAX_ARTICLES = 10
MAX_PER_TOPIC = 3
MAX_PAGES = 10
MAX_BODY_CANDIDATES = 36
MIN_BODY_LENGTH = 1100
MIN_PARAGRAPHS = 5
TOPICS = {
    "금리·물가": ("기준금리", "금리", "물가", "인플레이션", "디플레이션", "통화정책", "양적완화",
                 "구매력", "소비자물가지수", "실질금리", "금리차", "물가지수"),
    "환율·무역": ("환율", "외환보유액", "관세", "수출", "수입", "무역수지", "경상수지",
                 "보호무역", "통상", "원화가치", "원달러", "fta"),
    "금융·투자": ("국채", "채권", "회사채", "토큰증권", "가계부채", "신용등급", "etf", "예금자보호",
                 "자본시장", "주주환원", "배당", "공매도", "상장", "유동성", "증자", "대출",
                 "연금", "금융상품", "금융소비자"),
    "산업·에너지": ("공급망", "원유", "opec", "국제유가", "쿼터", "생산량", "원자재", "설비투자",
                   "산업정책", "수급", "전력시장", "탄소배출권", "산업보조금", "감산", "가동률", "과잉생산"),
    "재정·일자리": ("추경", "재정", "고용", "실업률", "최저임금", "성장률", "gdp", "세수",
                   "조세", "소득세", "노동시장", "국민소득", "생산성", "예산안", "국가채무"),
    "주거·가계": ("전세", "임대료", "공공매입", "전월세", "부동산", "주택공급", "공공임대",
                 "주거비", "주택담보", "청약", "전세가율", "집값", "분양가", "종부세", "종합부동산세"),
}
PERSONAL_NEWS = re.compile(r"재산분할|이혼|열애|청혼|드라마|예능|리마스터|연예|운세|부고")
PERSON_ROLE = r"(?:대통령|부통령|부총리|총리|장관|차관|의원|당대표|원내대표|위원장|후보|부총재|총재|부회장|회장|사장|CEO)"
ROLE_END = r"(?=$|[^\w]|[이가은는의을를도](?=$|[^\w]))"
PERSON_HEADLINE = re.compile(
    rf"^(?:[가-힣一-龯]\s*|(?:[가-힣]{{2,8}}\s+){{0,3}}){PERSON_ROLE}{ROLE_END}", re.IGNORECASE,
)
PERSON_INTRO = re.compile(
    rf"^([가-힣]{{2,6}}(?:[ \t]+[가-힣]{{1,6}}){{0,2}})[ \t]+{PERSON_ROLE}{ROLE_END}", re.IGNORECASE,
)
EXPLANATORY = re.compile(r"왜|어떻게|무슨뜻|쉽게|원리|배경|의미|쟁점|영향|전망|분석|제도|정책|비교")
SENSATIONAL = re.compile(r"어쩌나|날아갔다|대박|급등주|혼자다른나라|전권|인사권")
SHARED_STORIES = ("공공매입", "토큰증권", "opec")
REPORTING_CLUES = ("자료", "통계", "조사", "보고서", "전년", "전월", "집계", "비교", "배경", "영향", "전망")
TRACKING_PARAMETERS = {"ref", "source", "fbclid", "gclid", "sid", "utm"}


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
    article_params = sorted((key, value) for key, value in parse_qsl(parsed_url.query)
                            if key.casefold() not in TRACKING_PARAMETERS and not key.casefold().startswith("utm_"))
    if article_params:
        canonical += "?" + urlencode(article_params)
    description = item.get("description")
    content = item.get("content")
    content = content.strip() if isinstance(content, str) else ""
    truncated = re.search(r"(?:\.{3}|…)\s*\[\+?[\d,]+\s+chars?\]\s*$", content, re.IGNORECASE)
    return {
        "id": hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24],
        "category": category,
        "title": title.strip(),
        "description": description.strip() if isinstance(description, str) else "",
        "content": content[:truncated.start()].rstrip() if truncated else content,
        "content_truncated": bool(truncated),
        "content_source": "gnews" if content else "",
        "image": item.get("image") if isinstance(item.get("image"), str) else "",
        "url": url,
        "source": source["name"].strip(),
        "published_at": published.astimezone(timezone.utc).isoformat(),
    }, published


def fetch_articles(api_key, page, start, end):
    query = urlencode({
        "category": "business",
        "page": page,
        "lang": "ko",
        "country": "kr",
        "max": MAX_ARTICLES,
        "nullable": "description,content,image",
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
        raise RuntimeError(f"GNews 경제 기사 요청 실패 (HTTP {exc.code})") from None
    except URLError:
        raise RuntimeError("GNews 경제 기사 요청에 연결할 수 없습니다.") from None
    except TimeoutError:
        raise RuntimeError("GNews 경제 기사 요청 시간이 초과되었습니다.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("GNews 경제 기사 응답을 읽을 수 없습니다.") from None

    if isinstance(payload, dict) and payload.get("errors"):
        raise RuntimeError("GNews 경제 기사 요청이 거부되었습니다.")
    if not isinstance(payload, dict) or not isinstance(payload.get("articles"), list):
        raise RuntimeError("GNews 경제 기사 응답 형식이 올바르지 않습니다.")
    return payload["articles"]


def compact(text):
    return re.sub(r"[^\w]", "", text.casefold())


def person_led(article):
    title = normalize("NFKC", article["title"])
    title = re.sub(r"^(?:\[[^\]]+\]\s*)+", "", title).lstrip("\"'“‘「『 ")
    if PERSON_HEADLINE.match(title):
        return True

    # A headline can name the speaker without their title, then give the role in the lead.
    intro = PERSON_INTRO.match(normalize("NFKC", article["description"]))
    if intro is None:
        return False
    name = intro[1]
    return re.match(rf"^{re.escape(name)}{ROLE_END}", title) is not None


def learning_priority(article):
    title = compact(article["title"])
    description = compact(article["description"])
    if (PERSONAL_NEWS.search(title) or person_led(article)
            or article["title"].startswith(("[단상]", "[인사]", "[사설]", "[기고]", "[칼럼]"))):
        return None
    scores = {
        topic: 5 * sum(term in title for term in terms)
        + 2 * sum(term in description and term not in title for term in terms)
        for topic, terms in TOPICS.items()
    }
    topic = max(scores, key=scores.get)
    if scores[topic] < 4:
        return None
    score = scores[topic] + min(3, len(EXPLANATORY.findall(title)) * 2) - min(4, len(SENSATIONAL.findall(title)) * 2)
    return (score, topic, title) if score >= 4 else None


def body_priority(article):
    if article.get("content_source") != "publisher" or article.get("content_truncated"):
        return None
    paragraphs = set()
    for paragraph in re.split(r"\n\s*\n", article.get("content") or ""):
        paragraph = " ".join(paragraph.split())
        if len(paragraph) >= 45:
            paragraphs.add(paragraph)
    length = sum(len(paragraph) for paragraph in paragraphs)
    if length < MIN_BODY_LENGTH or len(paragraphs) < MIN_PARAGRAPHS:
        return None
    cues = sum(any(clue in paragraph for paragraph in paragraphs) for clue in REPORTING_CLUES)
    return min(length, 4200) // 180 + min(8, cues) * 2


def collect_news(api_key, now=None):
    collected_at = (now or datetime.now(KST)).astimezone(KST)
    end = collected_at.replace(hour=0, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=1)
    candidates = {}
    errors = []
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            time.sleep(1.1)
        try:
            items = fetch_articles(api_key, page, start, end)
        except RuntimeError as error:
            errors.append(str(error))
            if page == 1:
                raise
            continue
        if not items:
            break
        for item in items:
            normalized = normalize_article(item, "경제")
            if normalized is None:
                continue
            article, published = normalized
            source = verified_publisher(article["url"])
            if not source or not start <= published < end:
                continue
            priority = learning_priority(article)
            if priority is None:
                continue
            score, topic, headline = priority
            candidates.setdefault(article["id"], (score, published, headline, {**article, "source": source, "topic": topic}))

    if not candidates:
        raise RuntimeError(errors[0] if errors else f"GNews에서 {start.date()}에 발행된 경제 학습 기사를 찾지 못했습니다.")

    ranked = sorted(candidates.values(), key=lambda entry: (entry[0], entry[1]), reverse=True)
    shortlist = ranked[:MAX_BODY_CANDIDATES]
    verified = []
    for (score, published, headline, _), article in zip(shortlist, enrich_articles([entry[3] for entry in shortlist])):
        if (depth := body_priority(article)) is not None:
            verified.append((score + depth, published, headline, article))
    if not verified:
        raise RuntimeError(f"{start.date()}에 발행된 기사 중 출처와 본문 분량 기준을 충족한 기사가 없습니다. 이전 편집판을 유지합니다.")
    ranked = sorted(verified, key=lambda entry: (entry[0], entry[1]), reverse=True)
    collected = []
    seen_titles = []
    seen_stories = set()
    # First choose one article per topic, then use remaining slots for the best
    # articles. That keeps a single event from monopolizing the edition.
    for per_topic in (1, MAX_PER_TOPIC):
        for _, _, headline, article in ranked:
            if len(collected) >= MAX_ARTICLES:
                break
            if sum(item["topic"] == article["topic"] for item in collected) >= per_topic:
                continue
            if any(headline == other or SequenceMatcher(None, headline, other).ratio() >= .86 for other in seen_titles):
                continue
            stories = {marker for marker in SHARED_STORIES if marker in headline}
            if stories & seen_stories:
                continue
            collected.append(article)
            seen_titles.append(headline)
            seen_stories.update(stories)
    return {
        "provider": "GNews",
        "news_date": start.date().isoformat(),
        "collected_at": collected_at.isoformat(),
        "articles": collected,
    }


def save_news(edition, destination=None):
    destination = destination or OUTPUT
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=destination.parent, suffix=".tmp", delete=False,
    )
    pending = Path(handle.name)
    try:
        with handle:
            json.dump(edition, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        pending.replace(destination)
    finally:
        pending.unlink(missing_ok=True)


def read_api_key(env_file):
    return setting("GNEWS_API_KEY", [env_file] if env_file else [])


def main():
    parser = argparse.ArgumentParser(description="전날의 한국 뉴스 수집")
    parser.add_argument("--env-file", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--metadata-only", action="store_true", help="GitHub에 게시할 기사 정보만 저장")
    mode.add_argument("--refresh-body", action="store_true", help="현재 기사 목록에 공개 원문을 다시 가져옴")
    args = parser.parse_args()
    try:
        if args.refresh_body:
            try:
                edition = json.loads(OUTPUT.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raise RuntimeError("먼저 로컬 뉴스 편집판을 수집해 주세요.") from None
        else:
            api_key = read_api_key(args.env_file)
            if not api_key:
                raise RuntimeError("GNEWS_API_KEY 환경 변수 또는 .env 설정이 필요합니다.")
            edition = collect_news(api_key)
        if args.metadata_only:
            edition["articles"] = [
                {key: value for key, value in item.items() if key not in {"content", "content_truncated", "content_source", "image"}}
                for item in edition["articles"]
            ]
            save_news(edition, PUBLIC_OUTPUT)
        else:
            if args.refresh_body:
                edition["articles"] = enrich_articles(edition["articles"])
            save_news(edition)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    print(f"GNews {edition['news_date']} 뉴스 {len(edition['articles'])}건 저장")


if __name__ == "__main__":
    main()

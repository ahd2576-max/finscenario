import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from lxml import etree, html
from trafilatura import extract


USER_AGENT = "FINSCENARIO"
VERIFIED_PUBLISHERS = {
    "biz.chosun.com": "조선비즈",
    "imnews.imbc.com": "MBC 뉴스",
    "news.einfomax.co.kr": "연합인포맥스",
    "news.jtbc.co.kr": "JTBC 뉴스",
    "news.kbs.co.kr": "KBS 뉴스",
    "news.sbs.co.kr": "SBS 뉴스",
    "www.chosun.com": "조선일보",
    "www.donga.com": "동아일보",
    "www.edaily.co.kr": "이데일리",
    "www.hani.co.kr": "한겨레",
    "www.hankyung.com": "한국경제",
    "www.hankookilbo.com": "한국일보",
    "www.khan.co.kr": "경향신문",
    "www.mk.co.kr": "매일경제",
    "www.mt.co.kr": "머니투데이",
    "www.news1.kr": "뉴스1",
    "www.newsis.com": "뉴시스",
    "www.sedaily.com": "서울경제",
    "www.segye.com": "세계일보",
    "www.yna.co.kr": "연합뉴스",
    "www.yonhapnewstv.co.kr": "연합뉴스TV",
    "www.ytn.co.kr": "YTN",
}
ARTICLE_BODY = {
    "enews.imbc.com": None,
    "biz.chosun.com": None,
    "imnews.imbc.com": None,
    "ko.gamegpu.com": None,
    "news.einfomax.co.kr": "//*[@id='article-view-content-div']",
    "weekly.chosun.com": "//*[@id='article-view-content-div']",
    "www.hani.co.kr": "//*[contains(concat(' ', normalize-space(@class), ' '), ' article-text ')]",
    "www.hankyung.com": "//*[@id='articletxt']",
    "www.mt.co.kr": None,
    "www.segye.com": None,
    "www.yna.co.kr": None,
    "www.vegannews.co.kr": "//*[@id='news_body_area']",
    "www.ytn.co.kr": None,
}
PAYWALL = re.compile(r"(?:^|[\s_-])(?:paywall|subscriber-only|premium-only)(?:$|[\s_-])", re.I)
BLOCKS = {"div", "p", "section", "h2", "h3", "h4", "li", "blockquote", "figure", "figcaption"}


def verified_publisher(url):
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.username is None and parts.port in (None, 443):
            return VERIFIED_PUBLISHERS.get(parts.hostname)
    except ValueError:
        pass
    return None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url, limit):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,text/plain"})
    with build_opener(NoRedirect()).open(request, timeout=8) as response:
        document = response.read(limit + 1)
        if len(document) > limit:
            raise ValueError("Publisher response exceeded the byte limit")
        return document, response.headers.get_content_charset()


@lru_cache(maxsize=32)
def robots_for(host):
    parser = RobotFileParser()
    try:
        body, charset = download(f"https://{host}/robots.txt", 500_000)
        parser.parse(body.decode(charset or "utf-8", errors="replace").splitlines())
    except HTTPError as error:
        if error.code not in (404, 410):
            return None
        parser.allow_all = True
    except (OSError, LookupError, ValueError):
        return None
    return parser


def has_access_restriction(document):
    for element in document.xpath('//*[@id or @class]'):
        if PAYWALL.search(f"{element.get('id', '')} {element.get('class', '')}"):
            return True
    for script in document.xpath('//script[@type="application/ld+json"]/text()'):
        if re.search(r'"isAccessibleForFree"\s*:\s*(?:false|"false")', script, re.I):
            return True
    return False


def visible_text(element):
    parts = ["\n"] if element.tag in BLOCKS or element.tag == "br" else []
    if element.text:
        parts.append(element.text)
    for child in element:
        parts.extend(visible_text(child))
        if child.tail:
            parts.append(child.tail)
    if element.tag in BLOCKS:
        parts.append("\n")
    return parts


def extract_article(body, charset, url, selector):
    parser = html.HTMLParser(encoding=charset) if charset else html.HTMLParser()
    document = html.fromstring(body, parser=parser)
    if has_access_restriction(document):
        return "", ""
    images = document.xpath('//meta[@property="og:image"]/@content')
    image = urljoin(url, images[0]) if images else ""
    for element in document.xpath(
        '//*[not(self::html or self::body) and (self::script or self::style or self::noscript or self::iframe'
        ' or self::nav or self::form or @hidden or @aria-hidden="true" or contains(@style, "display:none")'
        ' or contains(@style, "display: none"))]'
    ):
        if element.getparent() is not None:
            element.drop_tree()
    regions = document.xpath(selector) if selector else []
    text = "".join(visible_text(regions[0])) if regions else extract(
        document, url=url, favor_precision=True, include_comments=False, include_tables=True,
    )
    paragraphs = [" ".join(line.split()) for line in (text or "").splitlines()]
    return "\n\n".join(line for line in paragraphs if line), image


def https_image(value):
    if not isinstance(value, str) or "\\" in value or any(char.isspace() for char in value):
        return ""
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme == "https" and re.search(r"[a-z]", host.rsplit(".", 1)[-1])
                and "." in host and not host.endswith((".local", ".localhost", ".internal"))
                and parsed.username is None and parsed.port in (None, 443)):
            return value
    except ValueError:
        pass
    return ""


def fetch_publisher_article(article):
    url = article["url"]
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (parts.scheme != "https" or (host not in ARTICLE_BODY and host not in VERIFIED_PUBLISHERS) or parts.username is not None
                or parts.port not in (None, 443)):
            return article
        robots = robots_for(host)
        for _ in range(2):
            if robots is None or not robots.can_fetch(USER_AGENT, url):
                return article
            try:
                body, charset = download(url, 3_000_000)
                break
            except HTTPError as error:
                location = error.headers.get("Location")
                if error.code not in (301, 302, 307, 308) or not location:
                    raise
                target = urljoin(url, location)
                redirected = urlsplit(target)
                if (redirected.scheme != "https" or redirected.hostname != host or redirected.username is not None
                        or redirected.port not in (None, 443)):
                    return article
                url = target
        else:
            return article
        text, image = extract_article(body, charset, url, ARTICLE_BODY.get(host))
    except (OSError, LookupError, ValueError, etree.LxmlError):
        return article
    if not article.get("image") and (image := https_image(image)):
        article = {**article, "image": image}
    if len(text) < max(300, len(article.get("content") or "") + 50) or "이용권을 구매" in text or "구독 후 읽을" in text:
        return article
    return {**article, "content": text, "content_truncated": False, "content_source": "publisher"}


def enrich_articles(articles):
    prepared = [{**article, "image": https_image(article.get("image"))} for article in articles]
    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(fetch_publisher_article, prepared))

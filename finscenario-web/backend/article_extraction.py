import asyncio
import ipaddress
import re
import socket

import aiohttp
import nh3
import trafilatura
from aiohttp.abc import AbstractResolver
from lxml import etree, html
from yarl import URL


MIN_BODY_LENGTH = 200
MAX_PAGE_BYTES = 4 * 1024 * 1024
TRUNCATION_MARKER = re.compile(r"\[\s*\+?\s*\d[\d,]*\s+chars?\s*\]\s*$", re.IGNORECASE)
HEADINGS = {"head", "h1", "h2", "h3", "h4", "h5", "h6"}
LISTS = {"list", "ul", "ol"}
PARAGRAPHS = {"p", "quote", "blockquote", "pre", "code", "figcaption", "dt", "dd"}
LINE_BREAKS = {"br", "lb"}
PUBLISHER_NOTE = re.compile(
    r"^(?:제보는\s+카카오톡\b|<?저작권자\b|©|copyright\b)|"
    r"^(?:AD|광고|※[^\n]{1,30}온라인 기사입니다\.|"
    r"전체 내용을 이해하기 위해서는 기사 본문과 함께 읽어야 합니다\.|"
    r"(?:[가-힣]{2,12}\s+(?:기자|특파원)\s+)?[\w.+-]+@[\w.-]+\.[a-z]{2,})$",
    re.IGNORECASE,
)
ARTICLE_HTML = nh3.Cleaner(
    tags=HEADINGS - {"head"} | LISTS - {"list"} | PARAGRAPHS |
    {"article", "section", "div", "li", "dl", "figure", "br", "strong", "b", "em", "i", "span"},
    clean_content_tags={
        "script", "style", "iframe", "object", "embed", "svg", "math", "template", "noscript", "nav", "aside", "footer",
    },
    attributes={"ol": {"start"}},
    link_rel=None,
)
PRUNE = [
    "//aside | //nav | //footer | //form | //iframe",
    "//*[@role='complementary' or @role='navigation']",
    """//*[contains(@class,'related-') or contains(@id,'related-')
            or contains(@class,'recommended-') or contains(@class,'recommend-')
            or contains(@class,'comment') or contains(@id,'comment')
            or contains(@class,'advertisement') or contains(@class,'article-ad')
            or contains(@class,'author-bio') or contains(@class,'author-profile')
            or contains(@class,'reporter-profile') or contains(@class,'byline')
            or contains(@class,'reporter-info')]""",
]
NON_PUBLIC_IPV6 = tuple(ipaddress.ip_network(value) for value in ("2001::/32", "2002::/16"))
PUBLIC_IPV6 = ipaddress.ip_network("2000::/3")


class ExtractionError(Exception):
    pass


def is_public_ip(value):
    address = ipaddress.ip_address(value)
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped:
            return is_public_ip(address.ipv4_mapped)
        if address not in PUBLIC_IPV6 or any(address in network for network in NON_PUBLIC_IPV6):
            return False
    return address.is_global and not address.is_multicast


def public_url(value):
    if not isinstance(value, str) or not value or "\\" in value or any(
        character.isspace() or ord(character) < 32 for character in value
    ):
        raise ExtractionError("blocked_url")
    try:
        target = URL(value)
        host = (target.raw_host or "").rstrip(".").lower()
        port = target.port
    except ValueError:
        raise ExtractionError("blocked_url") from None
    if (
        target.scheme not in {"http", "https"} or target.user is not None or target.password is not None
        or not host or "%" in host or host == "localhost" or host.endswith((".localhost", ".local"))
        or port != (443 if target.scheme == "https" else 80)
    ):
        raise ExtractionError("blocked_url")
    try:
        allowed = is_public_ip(host)
    except ValueError:
        # aiohttp can treat numeric-looking hostnames as literals and skip its resolver.
        allowed = ":" not in host and not host.replace(".", "").isdigit()
    if not allowed:
        raise ExtractionError("blocked_address")
    return target.with_fragment(None)


class PublicResolver(AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        addresses = await asyncio.get_running_loop().getaddrinfo(
            host, port, family=family, type=socket.SOCK_STREAM,
        )
        if not addresses or any(not is_public_ip(address[0]) for _, _, _, _, address in addresses):
            raise ExtractionError("blocked_address")
        # aiohttp connects directly to these verified addresses while validating TLS for the hostname.
        return [
            {"hostname": host, "host": address[0], "port": port, "family": address_family,
             "proto": protocol, "flags": socket.AI_NUMERICHOST}
            for address_family, _, protocol, _, address in addresses
        ]

    async def close(self):
        pass


def publisher_session():
    return aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(resolver=PublicResolver(), use_dns_cache=False, force_close=True),
        cookie_jar=aiohttp.DummyCookieJar(),
        trust_env=False,
        auto_decompress=False,
        headers={"User-Agent": "FINSCENARIO/1.0", "Accept": "text/html, application/xhtml+xml",
                 "Accept-Encoding": "identity"},
    )


async def fetch_publisher(session, url):
    target = public_url(url)
    async with asyncio.timeout(10):
        for _ in range(6):
            async with session.get(target, allow_redirects=False) as response:
                if response.status in {301, 302, 303, 307, 308} and response.headers.get("Location"):
                    try:
                        location = URL(response.headers["Location"])
                        target = public_url(str(target.join(location)))
                    except ValueError:
                        raise ExtractionError("blocked_url") from None
                    continue
                if response.status != 200:
                    raise ExtractionError(f"http_{response.status}")
                if response.content_type not in {"text/html", "application/xhtml+xml"}:
                    raise ExtractionError("not_html")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ExtractionError("unsupported_encoding")
                if response.content_length is not None and response.content_length > MAX_PAGE_BYTES:
                    raise ExtractionError("page_too_large")
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    body.extend(chunk)
                    if len(body) > MAX_PAGE_BYTES:
                        raise ExtractionError("page_too_large")
                return bytes(body), str(target)
    raise ExtractionError("too_many_redirects")


def text_blocks(text):
    return [{"kind": "paragraph", "text": line.strip()} for line in (text or "").splitlines() if line.strip()]


def inner_text(node):
    parts = [node.text or ""]
    for child in node:
        parts.append("\n" if child.tag in LINE_BREAKS else inner_text(child))
        parts.append(child.tail or "")
    return "".join(parts)


def element_blocks(node):
    tag = node.tag
    if tag in LISTS:
        items = [list(children_blocks(item)) for item in node if item.tag in {"li", "item"}]
        ordered = tag == "ol" or (tag == "list" and node.get("rend", "").startswith("ol"))
        items = [item for item in items if item]
        if items:
            yield {"kind": "list", "ordered": ordered, "start": node.get("start"), "items": items}
    elif tag in HEADINGS | PARAGRAPHS:
        text = inner_text(node).strip()
        if text:
            yield {"kind": "heading" if tag in HEADINGS else "paragraph", "text": text}
    else:
        yield from children_blocks(node)


def children_blocks(node):
    # Keep inline text together and flush it before the next structural element.
    inline = [node.text or ""]
    for child in node:
        if child.tag in HEADINGS | LISTS | PARAGRAPHS | {"article", "section", "div", "dl", "figure"}:
            yield from text_blocks("".join(inline))
            inline.clear()
            yield from element_blocks(child)
        else:
            inline.append("\n" if child.tag in LINE_BREAKS else inner_text(child))
        inline.append(child.tail or "")
    yield from text_blocks("".join(inline))


def blocks_text(blocks):
    return "\n\n".join(
        "\n".join(blocks_text(item) for item in block["items"]) if block["kind"] == "list" else block["text"]
        for block in blocks
    )


def provided_blocks(value):
    if not isinstance(value, str) or not value.strip():
        return []
    if not nh3.is_html(value):
        return text_blocks(value)
    return list(children_blocks(html.fragment_fromstring(ARTICLE_HTML.clean(value), create_parent="div")))


def gnews_body(article):
    blocks = provided_blocks(article.get("content"))
    body = blocks_text(blocks)
    description = blocks_text(provided_blocks(article.get("description")))
    if len(body) < MIN_BODY_LENGTH or TRUNCATION_MARKER.search(body) or " ".join(body.split()) == " ".join(description.split()):
        return []
    return blocks


def extract_publisher(page, url):
    extracted = trafilatura.extract(
        page, url=url, output_format="xml", include_comments=False, include_tables=False,
        include_links=False, include_formatting=True, favor_precision=True, prune_xpath=PRUNE,
    )
    if not extracted:
        raise ExtractionError("no_body")
    root = etree.fromstring(extracted.encode(), parser=etree.XMLParser(resolve_entities=False, no_network=True))
    main = root.find("main")
    if main is None:
        raise ExtractionError("no_body")
    blocks = [block for block in children_blocks(main) if not PUBLISHER_NOTE.search(block.get("text", ""))]
    if len(blocks_text(blocks)) < MIN_BODY_LENGTH:
        raise ExtractionError("too_short")
    return blocks

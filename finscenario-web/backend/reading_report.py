import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Background:
    heading: str
    topics: tuple[str, ...]
    terms: tuple[str, ...]
    clues: tuple[str, ...]
    explanation: str
    check: str
    publisher: str
    url: str
    lookup: str


BACKGROUNDS = (
    Background("공급 충격을 완충하는 여유 생산능력", ("산업·에너지",), ("여유생산능력", "잉여생산능력"),
               ("원유", "opec", "쿼터", "감산"),
               "산유국이 단기간에 늘릴 수 있는 생산량이 많으면 갑작스러운 공급 차질을 메우기가 수월합니다. 이 여유가 작으면 공급 불안이 가격에 더 민감하게 반영될 수 있습니다.",
               "생산 목표와 실제 생산량, 필요할 때 추가할 수 있는 양을 각각 구분해 보세요.",
               "미국 에너지정보청 · OPEC 공급과 유가", "https://www.eia.gov/finance/markets/crudeoil/supply-opec.php", "석유 수출국 기구"),
    Background("원유 재고가 가격에 주는 신호", ("산업·에너지",), ("원유재고", "석유재고", "재고"),
               ("원유", "opec", "유가", "감산"),
               "저장해 둔 원유는 공급이 부족할 때 꺼내 쓸 수 있습니다. 다만 재고 증가가 생산 확대 때문인지 소비 감소 때문인지는 재고 수치만으로 판단하기 어렵습니다.",
               "같은 계절의 평년 재고, 실제 생산량, 소비 흐름을 같이 살펴보세요.",
               "미국 에너지정보청 · 석유 재고와 수급", "https://www.eia.gov/finance/markets/crudeoil/balance.php", "석유 비축"),
    Background("환율이 바꾸는 수입 비용", ("환율·무역", "금리·물가"), ("환율", "원화가치", "평가절하"),
               ("환율", "관세", "수입", "원유", "달러"),
               "해외 상품 가격이 같더라도 달러당 필요한 원화가 늘어나면 원화 기준 수입 비용이 높아질 수 있습니다. 계약 통화와 환율을 미리 고정했는지도 영향을 줍니다.",
               "가격이 달러 기준인지 원화 기준인지, 환율과 원자재 가격 중 어느 쪽이 움직였는지 확인해 보세요.",
               "KDI 경제교육·정보센터 · 환율", "https://eiec.kdi.re.kr/material/conceptList.do?idx=1537", "환율"),
    Background("관세 외에도 작동하는 무역 장벽", ("환율·무역",), ("비관세장벽", "수입규제", "fta", "보호무역"),
               ("관세", "수출", "수입", "무역"),
               "수입 시장에 접근하는 비용은 관세율만으로 결정되지 않습니다. 수입 물량 제한, 인증 기준, 자유무역협정의 적용 여부도 거래 조건을 바꿀 수 있습니다.",
               "기사에 등장한 조치가 가격에 붙는 세금인지, 거래 자체에 적용되는 기준이나 제한인지 비교해 보세요.",
               "KDI 경제교육·정보센터 · 보호무역", "https://eiec.kdi.re.kr/material/conceptList.do?idx=1428", "보호 무역"),
    Background("회사채 금리와 신용 위험", ("금융·투자",), ("회사채", "신용등급", "신용위험", "신용스프레드"),
               ("회사채", "토큰증권", "채권", "대출"),
               "회사채는 기업에 돈을 빌려주는 증서입니다. 투자자는 회사가 약속한 돈을 제때 갚을 가능성과 채권의 만기를 함께 보고 요구 금리를 결정합니다.",
               "발행 형식보다 발행 기업, 만기, 원리금 지급 조건이 어떻게 다른지 먼저 확인해 보세요.",
               "KDI 경제교육·정보센터 · 신용등급과 채권 금리", "https://eiec.kdi.re.kr/material/conceptList.do?idx=1824", "회사채"),
    Background("발행시장과 유통시장의 차이", ("금융·투자",), ("발행시장", "유통시장", "채권거래"),
               ("회사채", "토큰증권", "금융상품", "자본시장"),
               "발행시장에서는 기업이나 정부가 처음 발행한 증권으로 자금을 조달합니다. 유통시장에서는 이미 발행된 증권을 투자자끼리 사고팝니다.",
               "기사의 제도 변화가 기업의 자금 조달 방식에 관한 것인지, 투자자가 거래하는 방식에 관한 것인지 나눠 보세요.",
               "KDI 경제교육·정보센터 · 채권의 발행과 거래", "https://eiec.kdi.re.kr/material/conceptList.do?idx=1846", "채권"),
    Background("디지털 증권의 투자자 권리", ("금융·투자",), ("토큰증권", "디지털증권", "sto"),
               ("토큰증권", "블록체인", "조각투자"),
               "증권의 기록 방식이 디지털로 바뀌어도 투자자 권리는 기초가 되는 증권과 계약 조건에 달려 있습니다. 금융당국의 제도 자료에서는 발행·유통 규율을 따로 확인할 수 있습니다.",
               "디지털 기록 방식 자체보다 보유자가 갖는 권리, 적용 법규, 발행과 거래의 조건을 확인해 보세요.",
               "금융위원회 · 토큰증권 발행·유통 안내", "https://fsc.go.kr/no010101/79386", "증권"),
    Background("금융상품 설명과 소비자 보호", ("금융·투자",), ("설명의무", "적합성원칙", "금융소비자보호법"),
               ("금융상품", "금소법", "금융소비자", "금감원", "상품설계"),
               "금융상품을 이해하려면 표시 수익률뿐 아니라 원금 손실이 생기는 조건과 중도 해지 비용도 확인해야 합니다. 금융당국은 상품에 따라 적용되는 판매 단계의 보호 기준을 안내합니다.",
               "기사의 보호 대책이 상품을 만드는 단계의 조치인지, 판매할 때 위험을 설명하는 조치인지 구분해 보세요.",
               "금융위원회 · 금융상품 판매와 설명의무", "https://www.fsc.go.kr/po020201/75644", "금융 상품"),
    Background("생산설비 확대와 공급 과잉", ("산업·에너지",), ("과잉생산", "초과공급", "공급과잉"),
               ("과잉생산", "반도체팹", "설비투자", "생산설비", "초과공급", "가동률"),
               "기업이 시설을 늘려도 수요가 함께 늘지 않으면 현재 가격에 판매할 수 있는 양보다 생산 가능한 양이 많아질 수 있습니다. 재고 증가나 가동률 하락은 그 차이를 살필 때 활용할 수 있는 지표입니다.",
               "계획된 생산 능력과 실제 생산량을 구분하고, 어느 제품의 수요가 부족하다고 보는지 확인해 보세요.",
               "KDI 경제교육·정보센터 · 수요와 공급", "https://eiec.kdi.re.kr/material/conceptList.do?idx=126", "수요와 공급"),
    Background("매매가격과 전세가격을 따로 보는 이유", ("주거·가계",), ("주택가격지수", "매매가격지수", "전세가격지수"),
               ("집값", "전세", "종부세", "부동산", "공공매입"),
               "주택을 사려는 수요와 임차하려는 수요는 서로 다르게 움직일 수 있습니다. 한국부동산원은 매매·전세·월세의 가격 변화를 나눠 조사합니다.",
               "같은 지역과 기간의 지표끼리 비교하고, 전국 평균과 특정 지역 사례를 구분해 보세요.",
               "한국부동산원 · 전국주택가격동향조사", "https://www.reb.or.kr/reb/cm/cntnts/cntntsView.do?cntntsId=1033&mi=10333", "주택 가격 지수"),
    Background("전세보증금과 선순위 채권", ("주거·가계",), ("전세보증", "선순위채권", "보증금반환"),
               ("전세", "집값", "임대", "주거"),
               "주택이 경매 등에 넘어가면 보증금보다 먼저 갚아야 하는 채권이 있을 수 있습니다. 그래서 전세보증금의 위험을 살필 때 주택 가격과 이미 설정된 권리를 함께 확인합니다.",
               "보증 가입 조건은 주택 유형과 계약 상황에 따라 달라지므로 실제 적용 기준은 공식 안내에서 확인해 보세요.",
               "주택도시보증공사 · 전세보증금반환보증", "https://www.khug.or.kr/hug/web/ig/dr/igdr000001.jsp", "전세"),
    Background("기준금리가 경제에 전달되는 시간", ("금리·물가", "금융·투자"), ("기준금리", "통화정책", "파급시차"),
               ("금리", "물가", "대출", "시장금리"),
               "기준금리 변화는 시장금리와 금융기관의 거래 조건을 거쳐 소비와 투자에 전달될 수 있습니다. 금융시장과 실물경제의 반응 시점은 같지 않을 수 있습니다.",
               "정책 발표일, 예금·대출금리 변화, 소비·물가 움직임을 시간 순서대로 비교해 보세요.",
               "한국은행 · 통화정책 효과의 파급", "https://www.bok.or.kr/portal/main/contents.do?menuNo=200289", "통화 정책"),
    Background("경기 변화와 정부 지출", ("재정·일자리",), ("재정정책", "추가경정예산", "추경"),
               ("고용", "성장률", "재정", "추경", "세금", "예산"),
               "정부 지출과 조세는 가계·기업이 사용할 수 있는 돈과 경제 전체의 수요에 영향을 줄 수 있습니다. 지출 시점과 지원 대상에 따라 효과가 달라집니다.",
               "예산 논의, 확정, 실제 집행을 구분하고 어떤 집단을 대상으로 하는지 확인해 보세요.",
               "KDI 경제교육·정보센터 · 경기순환과 재정정책", "https://eiec.kdi.re.kr/material/conceptList.do?idx=150", "재정 정책"),
)


def compact(value):
    return re.sub(r"[^\w]", "", value.casefold())


@lru_cache(maxsize=48)
def search_public_reference(term):
    query = urlencode({"action": "query", "generator": "search", "gsrsearch": term, "gsrnamespace": 0,
                       "gsrlimit": 4, "prop": "info", "inprop": "url", "formatversion": 2, "format": "json"})
    request = Request(f"https://ko.wikipedia.org/w/api.php?{query}",
                      headers={"User-Agent": "FINSCENARIO/1.0 (local educational news reader)", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=4) as response:
            result = json.loads(response.read(120_000))
    except (OSError, ValueError):
        return None
    for page in (result.get("query", {}).get("pages", []) if isinstance(result, dict) else []):
        title, url = page.get("title", ""), page.get("fullurl", "")
        parts = urlsplit(url)
        if compact(term) in compact(title) and parts.scheme == "https" and parts.netloc == "ko.wikipedia.org":
            return {"label": f"위키백과 · {title}", "url": url}
    return None


def make_report(article, questions):
    heading = compact(article["title"])
    context = compact(article.get("description") or "")
    body = compact((article.get("content") or "")[:2400])
    asked = [compact(question) for question in questions]
    ranked = []
    for item in BACKGROUNDS:
        if any(term in query for query in asked for term in item.terms):
            continue
        headline_matches = sum(clue in heading for clue in item.clues)
        supporting_matches = sum(clue in context or clue in body for clue in item.clues)
        topic_match = article.get("topic") in item.topics
        if headline_matches or supporting_matches >= 2 or (topic_match and supporting_matches):
            ranked.append((4 * headline_matches + 2 * int(topic_match) + min(supporting_matches, 3), item))
    selected = [item for _, item in sorted(ranked, key=lambda entry: entry[0], reverse=True)[:3]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        related = list(pool.map(search_public_reference, (item.lookup for item in selected)))
    sections = []
    for item, result in zip(selected, related):
        sources = [{"label": item.publisher, "url": item.url}]
        if result:
            sources.append(result)
        sections.append({"heading": item.heading, "explanation": item.explanation, "check": item.check, "sources": sources})
    return {"sections": sections}

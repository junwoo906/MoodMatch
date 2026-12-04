"""공식 공개 데이터에서 장소를 받아 places.json을 새로 만든다. 필요할 때 직접 실행한다.

- 전시: 서울 열린데이터광장 「서울시 문화행사 정보」 (분류 '전시/미술')
  API에 소개글이 비어 있으면 서울문화포털 상세 페이지(robots.txt 허용 경로)에서 소개글을 가져온다.
- 팝업: 같은 API에서 제목에 '팝업'이 들어간 행사
        + 롯데월드몰 공식 사이트 행사 목록(robots.txt 전체 허용, '팝업'·'엔터테인먼트' 분류만)
        + 네이버 검색 API(뉴스, NAVER API HUB)에서 팝업 오픈 기사를 찾아 이름·기간·지역을 뽑는다 (기간을 못 뽑은 기사는 버림)
- 카페: 한국관광공사 TourAPI (KorService2)
- 공방(B버전용): TourAPI 공예체험·전통문화체험·공방/공예품점 중 소개글에 '직접 만들기'와 공예가 함께 나오는 곳(상설)
        + 서울시 공공서비스예약 「문화체험」의 공예·만들기 원데이 클래스 (접수 중·안내 중, 성인도 갈 수 있는 것만, 공식 운영 기간)
        + 카카오 로컬 API(키워드 검색)로 찾은 서울의 개인 공방 (반지·도자기·향수·캔들·가죽·목공 등, 커플 데이트로 많이 가는 곳)
          카카오는 소개글을 주지 않아서, 검색한 공방 종류와 업종 분류로 짧은 소개글을 규칙대로 만든다.
        A버전 화면은 팝업·전시·카페만 보여 주므로 공방은 B버전에만 나온다.
- 사진(image): 각 출처가 주는 대표 이미지 주소. 뉴스 팝업은 사진이 없어 None.
- 좌표(lat, lon): API가 주는 좌표. 롯데월드몰은 건물 위치, 뉴스 팝업은 기사에 나온 동네의 대표 지점.

API 키는 프로젝트 폴더의 .env 파일에 넣는다 (git에 올라가지 않음).
    SEOUL_API_KEY=...   (없으면 테스트용 'sample' 키로 5건만 받음)
    TOUR_API_KEY=...    (없으면 카페는 건너뜀)
    NAVER_CLIENT_ID=... / NAVER_CLIENT_SECRET=...   (없으면 뉴스 팝업은 건너뜀)
    KAKAO_REST_API_KEY=...   (없으면 카카오 개인 공방은 건너뜀)

실행: python demo/fetch_places.py
      python demo/fetch_places.py --kakao   (카카오 개인 공방만 새로 받아 workshops.json에 합침. places.json·A버전은 그대로)
"""
import html
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8")
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

OUT_FILE = Path(__file__).with_name("places.json")         # A·B 공통: 전시·팝업·카페
WORKSHOP_FILE = Path(__file__).with_name("workshops.json")  # B버전만: 공방 (A의 장소 수·지역 목록에 섞이지 않게 따로)
TODAY = date.today().isoformat()

SEOUL_URL = "http://openapi.seoul.go.kr:8088/{key}/json/culturalEventInfo/{start}/{end}/{code}/{title}"
SEOUL_PAGE = 1000  # 한 번에 받을 수 있는 최대 건수 (sample 키는 5건)
PORTAL_URL = "https://culture.seoul.go.kr/culture/culture/cultureEvent/view.do?cultcode={}&menuNo=200008"

TOUR_URL = "https://apis.data.go.kr/B551011/KorService2"
TOUR_COMMON = {"MobileOS": "ETC", "MobileApp": "MoodMatch", "_type": "json"}
SEOUL_REGION = "11"            # 법정동 시도 코드: 서울
CAFE_CATEGORY = ("FD", "FD05")  # 분류체계 대/중분류: 음식 > 카페/찻집 (lclsSystmCode2로 확인함)
CAFE_LIMIT = 30                # 카페는 소개글을 한 곳씩 따로 받아야 하고, 전시·팝업보다 많아지지 않게 개수를 제한

# 공방: TourAPI 분류(lclsSystmCode2로 확인함) — 기타공예체험, 전통문화체험, 공방/공예품점
WORKSHOP_CATEGORIES = [("EX", "EX02", "EX020400"), ("EX", "EX01", "EX010100"), ("SH", "SH05", "SH050100")]
MAKE_WORDS = r"원데이|클래스|체험|만들|프로그램"  # 직접 해 볼 수 있다는 말
CRAFT_WORDS = r"공방|공예|도자|도예|목공|가죽|금속|유리|한지|자수|매듭|칠보|염색|향수|캔들|디퓨저|뜨개|직조|옻칠|발효|화실|그림|흙"
CLASS_URL = "http://openapi.seoul.go.kr:8088/{key}/json/ListPublicReservationCulture/1/1000/"
CLASS_KINDS = ("교육체험", "문화행사", "전시/관람")  # 숲·공원·농장 체험, 키즈카페는 공방과 거리가 멀어 제외
CLASS_OPEN = ("접수중", "안내중")                    # 예약마감·접수종료·일시중지는 갈 수 없어서 제외
CLASS_TITLE = r"공방|공예|도자|도예|목공|가죽|금속|유리|한지|자수|매듭|칠보|염색|향수|캔들|키링|리스|만들기|비누|석고|뜨개|라탄|민화|서예|캘리|판화|드로잉"
KAKAO_URL = "https://dapi.kakao.com/v2/local/search/keyword.json"
# 카카오 개인 공방: (검색어, 소개글). 검색어마다 정확도 순 상위 KAKAO_PER_KEYWORD곳만 (공방이 결과를 다 차지하지 않게)
KAKAO_KEYWORDS = [
    ("반지공방", "커플링과 반지를 직접 만들어 보는 반지 공방. 연인과 커플 데이트로 많이 가는 원데이 클래스"),
    ("은공예 공방", "은반지·팔찌 같은 은 액세서리를 직접 만드는 은공예 공방. 커플 아이템 만들기"),
    ("도자기공방", "물레를 돌리고 흙으로 그릇과 컵을 직접 빚어 보는 도자기 공방 원데이 클래스"),
    ("향수공방", "나만의 향을 골라 향수를 직접 만들어 보는 향수 공방. 서로에게 어울리는 향 만들기"),
    ("캔들공방", "향초와 캔들, 디퓨저를 직접 만드는 캔들 공방 원데이 클래스"),
    ("가죽공방", "지갑·카드지갑·키링 같은 가죽 소품을 직접 만드는 가죽 공방"),
    ("목공방", "나무를 깎고 다듬어 소품과 가구를 직접 만드는 목공방 체험"),
    ("유리공방", "유리를 녹이고 불어 컵과 오브제를 만드는 유리 공방 체험"),
    ("레진아트 공방", "레진으로 반짝이는 소품과 액세서리를 만드는 레진아트 공방"),
    ("플라워 원데이클래스", "꽃다발과 꽃 소품을 직접 만들어 보는 플라워 클래스"),
]
KAKAO_PER_KEYWORD = 8
KAKAO_SKIP = r"학원|아카데미|자격증|액자|표구|도매|재료"  # 데이트로 가기 어려운 곳(학원·재료 가게 등)은 뺀다
KAKAO_SHOP = r"공방|공예|클래스|아뜰리에|아틀리에|스튜디오|체험|플라워|플로리스트|캔들|향수|도예|도자기|목공|레진|가죽|유리"
ADULT_OK = r"성인|제한없음|누구나|일반"            # 대상에 이 말이 없으면(어린이·가족만) 제외
LOCAL_ONLY = r"구민|주민|재직|회원"                 # 그 동네 주민·회원만 갈 수 있는 클래스는 제외
LWT_URL = "https://www.lwt.co.kr/api/event/list?lang=KO&pageNum=1&pageRow=100&type="
LWT_TYPE = {"POP_UP": "팝업", "ENTERTAINMENT": "전시"}  # 할인·매장 이벤트는 제외

# 2026-07-31부터 검색 API 새 키는 네이버 클라우드 NAVER API HUB에서만 발급 (응답 형식은 키 발급 후 확인)
NAVER_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
# 비용 안전장치: 네이버 검색 API 무료 한도(월 775,000건, 일 25,000건)보다 훨씬 낮게 잡고,
# 호출할 때마다 횟수를 파일에 기록해 이 선을 넘으면 더 부르지 않는다. 절대 유료 구간에 가지 않게.
NAVER_DAILY_LIMIT = 20000    # 무료 일 한도(25,000)의 80%
NAVER_MONTHLY_LIMIT = 700000 # 무료 월 한도(775,000)의 약 90% (콘솔 한도 설정과 같게)
USAGE_FILE = Path(__file__).with_name(".api_usage.json")  # git에 올라가지 않음
NAVER_QUERIES = ["팝업스토어 오픈", "팝업스토어 개최", "팝업스토어 운영", "팝업 오픈 예정",
                 "성수 팝업스토어", "더현대 서울 팝업", "홍대 팝업스토어", "잠실 팝업스토어", "롯데월드몰 팝업",
                 "신세계 강남 팝업", "현대백화점 무역센터 팝업", "롯데백화점 본점 팝업", "코엑스 팝업",
                 "한남동 팝업", "압구정 팝업스토어", "도산 팝업", "연남동 팝업", "여의도 팝업", "명동 팝업", "용산 팝업스토어"]
# 기사에 나온 장소 이름 → (구, 위도, 경도). 지도용 좌표는 그 동네의 대표 지점(대략). 서울이 아닌 곳은 버린다
PLACE_GU = {
    "신세계백화점 강남점": ("서초구", 37.5045, 127.0049), "신세계 강남점": ("서초구", 37.5045, 127.0049),
    "연무장": ("성동구", 37.5430, 127.0560), "아이파크몰": ("용산구", 37.5296, 126.9646),
    "신세계 강남": ("서초구", 37.5045, 127.0049), "센트럴시티": ("서초구", 37.5045, 127.0049),
    "고속터미널": ("서초구", 37.5045, 127.0049), "무역센터": ("강남구", 37.5087, 127.0600),
    "도산": ("강남구", 37.5240, 127.0350), "북촌": ("종로구", 37.5826, 126.9830), "서촌": ("종로구", 37.5800, 126.9700),
    "광화문": ("종로구", 37.5720, 126.9769), "목동": ("양천구", 37.5263, 126.8750), "신도림": ("구로구", 37.5088, 126.8913),
    "건대": ("광진구", 37.5404, 127.0692), "커먼그라운드": ("광진구", 37.5404, 127.0692), "서울역": ("용산구", 37.5547, 126.9707),
    "마곡": ("강서구", 37.5600, 126.8250), "문래": ("영등포구", 37.5180, 126.8950), "왕십리": ("성동구", 37.5612, 127.0371),
    "성수": ("성동구", 37.5445, 127.0560), "서울숲": ("성동구", 37.5444, 127.0374),
    "더현대": ("영등포구", 37.5259, 126.9284), "여의도": ("영등포구", 37.5219, 126.9245), "IFC몰": ("영등포구", 37.5251, 126.9255),
    "홍대": ("마포구", 37.5563, 126.9236), "연남": ("마포구", 37.5660, 126.9250), "합정": ("마포구", 37.5496, 126.9139),
    "망원": ("마포구", 37.5560, 126.9100), "잠실": ("송파구", 37.5133, 127.1001), "롯데월드몰": ("송파구", 37.5126, 127.1025),
    "코엑스": ("강남구", 37.5116, 127.0595), "압구정": ("강남구", 37.5271, 127.0285), "가로수길": ("강남구", 37.5208, 127.0230),
    "신사동": ("강남구", 37.5164, 127.0203), "강남": ("강남구", 37.4979, 127.0276), "청담": ("강남구", 37.5247, 127.0471),
    "명동": ("중구", 37.5636, 126.9850), "을지로": ("중구", 37.5660, 126.9910), "DDP": ("중구", 37.5665, 127.0092),
    "동대문": ("중구", 37.5665, 127.0092), "신세계백화점 본점": ("중구", 37.5609, 126.9810),
    "롯데백화점 본점": ("중구", 37.5647, 126.9817), "용산": ("용산구", 37.5299, 126.9648), "한남": ("용산구", 37.5345, 127.0026),
    "이태원": ("용산구", 37.5345, 126.9946), "삼청": ("종로구", 37.5826, 126.9817), "인사동": ("종로구", 37.5740, 126.9850),
    "익선": ("종로구", 37.5744, 126.9895), "신촌": ("서대문구", 37.5551, 126.9368),
    "타임스퀘어": ("영등포구", 37.5171, 126.9033), "영등포": ("영등포구", 37.5157, 126.9076),
}
LWT_COORD = (37.5126, 127.1025)  # 롯데월드몰


def won(text):
    """'성인 15,000원 / 청소년 10,000원' 같은 요금 글에서 가장 싼 금액. 못 찾으면 None(가격 미확인)."""
    nums = [int(n.replace(",", "")) for n in re.findall(r"(\d[\d,]*)\s*원", text or "")]
    return min(nums) if nums else None


def gu(addr):
    """주소에서 'OO구'를 뽑는다."""
    m = re.search(r"(\S+구)\b", addr or "")
    return m.group(1) if m else "서울"


def seoul_events(key, code=" ", title=" "):
    """서울시 문화행사 API를 끝까지 넘겨 가며 받는다."""
    rows, start = [], 1
    page = 5 if key == "sample" else SEOUL_PAGE
    while True:
        url = SEOUL_URL.format(key=key, start=start, end=start + page - 1,
                               code=quote(code, safe=""), title=quote(title, safe=""))
        for attempt in range(5):  # 가끔 빈 응답이 와서 조금씩 더 기다렸다가 다시 받는다
            try:
                data = requests.get(url, timeout=30).json().get("culturalEventInfo")
                break
            except (requests.RequestException, ValueError):
                if attempt == 4:
                    raise
                time.sleep(5 * (attempt + 1))
        if not data:  # 결과 없음(INFO-200) 등
            break
        rows += data["row"]
        start += page
        if key == "sample" or start > data["list_total_count"]:
            break
    return rows


def portal_desc(cultcode):
    """서울문화포털 행사 상세 페이지에서 '상세보기' 아래 소개글을 가져온다."""
    time.sleep(0.5)  # 서버에 부담을 주지 않게 천천히
    try:
        page = requests.get(PORTAL_URL.format(cultcode), timeout=20).text
    except requests.RequestException:
        return ""
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", page, flags=re.S)
    text = " ".join(html.unescape(text).split())
    _, found, after = text.partition("상세보기")
    return after[:300] if found else ""


def coord(a, b):
    """두 숫자 중 위도(30~40)를 앞에 놓아 (위도, 경도)로. 없거나 이상하면 (None, None)."""
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return None, None
    lat, lon = (a, b) if 30 < a < 40 else (b, a)
    return (lat, lon) if 30 < lat < 40 and 120 < lon < 135 else (None, None)


def from_seoul(row, kind):
    start, end = row["STRTDATE"][:10], row["END_DATE"][:10]
    if end >= "2090":  # 끝나는 날을 2099-12-31처럼 넣은 상설 전시는 기간 없이(앱에 '상설'로 표시)
        start = end = None
    cult = re.search(r"cultcode=(\d+)", row["HMPG_ADDR"])
    desc = " ".join(t for t in (row["PROGRAM"], row["ETC_DESC"]) if t.strip())
    if len(desc) < 50 and cult and (end is None or end >= TODAY):  # API 소개글이 비어 있는 경우가 많아 포털에서 보충
        desc = portal_desc(cult.group(1)) or desc
    if len(desc) < 20:  # 그래도 없으면 제목·장소로 대신
        desc = f"{row['TITLE']}. {row['PLACE']}에서 열리는 {row['CODENAME']} 행사. {desc}".strip()
    desc = f"{row['TITLE']}. {desc}" if row["TITLE"] not in desc else desc
    return {
        "id": f"seoul-{cult.group(1) if cult else row['TITLE']}",
        "name": row["TITLE"],
        "type": kind,
        "region": row["GUNAME"] or gu(row["PLACE"]),
        "start": start,
        "end": end,
        "price": 0 if row["IS_FREE"] == "무료" else won(row["USE_FEE"]),
        "desc": desc,
        "place": row["PLACE"],
        "source": row["ORG_LINK"] or row["HMPG_ADDR"],
        "image": row["MAIN_IMG"] or None,
        **dict(zip(("lat", "lon"), coord(row["LAT"], row["LOT"]))),
    }


def fetch_seoul(key):
    # API에 분류(전시/미술)를 넘기면 일부만 돌려줘서(338건 중 진행 중 19건, 전체에서 고르면 91건),
    # 전체 목록을 받아 아직 안 끝난 행사 중에서 직접 고른다
    rows = [r for r in seoul_events(key) if r["END_DATE"][:10] >= TODAY]
    exhibitions = [from_seoul(r, "전시") for r in rows if r["CODENAME"] == "전시/미술"]
    popups = [from_seoul(r, "팝업") for r in rows
              if "팝업" in r["TITLE"] and r["CODENAME"] != "교육/체험"]  # '팝업북 만들기' 같은 수업은 제외
    return exhibitions, popups


def tour(op, key, **params):
    for attempt in range(4):  # 가끔 빈 응답이 와서 조금씩 더 기다렸다가 다시 받는다
        try:
            r = requests.get(f"{TOUR_URL}/{op}", params={"serviceKey": key, **TOUR_COMMON, **params}, timeout=30)
            body = r.json()["response"]["body"]
            break
        except (requests.RequestException, ValueError, KeyError):
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    items = body["items"]["item"] if body.get("items") else []
    return items if isinstance(items, list) else [items]


def fetch_lwt():
    """롯데월드몰 행사 목록(JSON)에서 팝업과 전시성 행사를 가져온다."""
    try:
        items = requests.get(LWT_URL, timeout=20).json()
    except (requests.RequestException, ValueError):
        print("롯데월드몰 행사 목록을 받지 못했습니다.")
        return []
    places = []
    for it in items:
        name = re.sub(r"^B?\d+F\s+", "", it["eventNm"]["ko"].strip())  # 'B1F 아티드 POP-UP' → 층은 place에 있으니 뺀다
        if it["type"] not in LWT_TYPE or re.search(r"외국인|Foreign", name):
            continue
        body = clean((it.get("content") or {}).get("ko") or "")
        loc = (it.get("loc") or "롯데월드몰").strip()
        places.append({
            "id": f"lwt-{it['seq']}",
            "name": name,
            "type": LWT_TYPE[it["type"]],
            "region": "송파구",
            "start": it["startDate"].replace(".", "-"),
            "end": it["endDate"].replace(".", "-"),
            "price": None,
            "desc": f"{name}. {loc}에서 열리는 행사. {body}"[:300],
            "place": loc,
            "source": "https://www.lwt.co.kr",
            "image": f"https://www.lwt.co.kr{it['thumbImgUri']}" if it.get("thumbImgUri") else None,
            "lat": LWT_COORD[0], "lon": LWT_COORD[1],
        })
    return places


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", text)).split())


def news_period(text, pub):
    """기사 글에서 운영 기간을 뽑는다. '11월 20일부터 12월 7일까지', '21일부터 다음달 3일까지',
    '11월 26일~2027년 1월 4일', '12월 7일까지' 등. 시작일이 없으면 기사 날짜(pub)부터로 본다.
    연도가 없으면 기사 연도로 정하고, 기사보다 두 달 이상 이른 달이면 다음 해로 본다. 못 찾으면 None."""
    if re.search(r"지난\s?달|지난\s*\d{1,2}월", text):  # 이미 지난 행사 이야기
        return None
    day = r"(?:(\d{4})년\s*)?(?:(\d{1,2})월|(다음\s?달|내달))?\s*(\d{1,2})일"
    m = re.search(day + r"\s*(?:부터|~|-|–)\s*" + day + r"(?:\s*까지)?", text)
    if m:
        start_g, end_g = m.groups()[:4], m.groups()[4:]
    else:
        m = re.search(day + r"\s*까지", text)
        if not m or not (m.group(2) or m.group(3)):  # '7일까지'처럼 달이 없으면 믿기 어려워 버림
            return None
        start_g, end_g = None, m.groups()

    def to_date(g, base_month):
        y, mon, next_month, d = g
        mon = int(mon) if mon else (pub.month % 12 + 1 if next_month else base_month)
        y = int(y) if y else pub.year + (1 if mon < pub.month - 1 else 0)
        return date(y, mon, int(d))

    try:
        start = to_date(start_g, pub.month) if start_g else pub
        end = to_date(end_g, start.month)
    except ValueError:
        return None
    if end < start and not end_g[0]:  # '12월 20일~1월 15일': 해를 넘김
        end = end.replace(year=end.year + 1)
    if not start <= end or (start - pub).days > 90:  # 석 달 넘게 뒤에 시작한다는 건 연도를 잘못 읽었을 가능성
        return None
    return start.isoformat(), end.isoformat()


STOP_WORDS = {"팝업", "팝업스토어", "스토어", "서울", "오픈", "운영", "진행", "선보여", "선보인다", "개최", "오는",
              "까지", "부터", "에서", "있다", "한다", "이번", "브랜드", "매장", "공식", "기념"}


def words(text):
    return {w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text)} - STOP_WORDS


def same_popup(a, b):
    """같은 지역에 기간이 겹치고, 기사 낱말이 충분히 겹치면 같은 팝업을 다룬 다른 기사로 본다."""
    if a["region"] != b["region"] or a["end"] < b["start"] or b["end"] < a["start"]:
        return False
    na, nb = (re.sub(r"\s|스토어", "", x["name"]) for x in (a, b))
    if na in nb or nb in na:  # 이름이 같거나 한쪽이 다른 쪽을 품으면 같은 팝업
        return True
    wa, wb = words(a["desc"]), words(b["desc"])
    return len(wa & wb) / max(1, min(len(wa), len(wb))) >= 0.3


QUOTE = r"['‘\"“]([^'’\"”]{2,30})['’\"”]"
# 제목에 이 지역이 나오면 서울 밖 팝업 기사로 보고 버린다 (본문의 '잠실에서 운영했던' 같은 지난 이야기로 서울로 잡히는 것 방지)
NOT_SEOUL = ("수원", "동탄", "판교", "분당", "성남", "용인", "하남", "고양", "일산", "부천", "안양", "의정부", "인천",
             "부산", "대구", "대전", "광주", "울산", "제주", "청주", "천안", "전주", "창원", "김해")


def news_name(title, body):
    """기사에서 팝업 이름을 뽑는다: 따옴표 안에 '팝업'이 든 이름, 또는 따옴표 이름 바로 뒤에 '팝업(스토어)'가 오는 것.
    못 찾으면 None (기사 제목을 이름으로 쓰면 지저분해서 버린다)."""
    text = f"{title} {body}"
    for m in re.finditer(QUOTE, text):
        q = m.group(1).strip()
        if "팝업" in q:
            return q
        after = re.match(r"\s*(팝업스토어|팝업)", text[m.end():])
        if after:
            return f"{q} {after.group(1)}"
    return None


SEOUL_GU = ("종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구",
            "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구",
            "서초구", "강남구", "송파구", "강동구")
# 이 말이 나오면 해외 팝업 기사로 보고 버린다 (서울 장소 이름이 우연히 섞여 서울로 잡히는 것 방지)
FOREIGN = ("도쿄", "시부야", "오사카", "일본", "日 ", "뉴욕", "미국", "런던", "상하이", "베이징", "중국", "홍콩",
           "싱가포르", "방콕", "대만", "타이베이", "멕시코", "댈러스")


def news_gu(text):
    """기사에 가장 먼저 나온 장소의 (구, 위도, 경도). 같은 자리에서 시작하면 긴 이름(더 구체적인 곳)을 고른다.
    기사에 'OO구'가 적혀 있는데 찾은 장소의 구와 다르면 어디서 하는지 확실하지 않아 None."""
    found = [(text.find(place), -len(place), info) for place, info in PLACE_GU.items() if place in text]
    # '신세계백화점 강남점' 안의 '강남'처럼 더 긴 장소 이름 속에 든 것은 따로 세지 않는다
    found = [f for f in found if not any(g[0] <= f[0] and f[0] - f[1] <= g[0] - g[1] and g[1] < f[1] for g in found)]
    if not found:
        return None
    info = min(found)[2]
    named = {g for g in SEOUL_GU if re.search(rf"(?<![가-힣]){g}", text)}
    if named and any(f[2][0] not in named for f in found):  # 적힌 구와 장소가 어긋나면 확실하지 않다
        return None
    return info


def naver_call_allowed():
    """오늘·이번 달 네이버 호출 횟수를 확인하고, 한도 안이면 1회를 기록하고 True."""
    usage = json.loads(USAGE_FILE.read_text(encoding="utf-8")) if USAGE_FILE.exists() else {}
    day, month = TODAY, TODAY[:7]
    used_day = usage.get("day", {}).get(day, 0)
    used_month = usage.get("month", {}).get(month, 0)
    if used_day >= NAVER_DAILY_LIMIT or used_month >= NAVER_MONTHLY_LIMIT:
        print(f"네이버 호출 안전 한도 도달 (오늘 {used_day}/{NAVER_DAILY_LIMIT}, 이번 달 {used_month}/{NAVER_MONTHLY_LIMIT}) → 더 부르지 않습니다.")
        return False
    usage["day"] = {day: used_day + 1}  # 오늘 것만 남긴다
    usage["month"] = {**usage.get("month", {}), month: used_month + 1}
    USAGE_FILE.write_text(json.dumps(usage), encoding="utf-8")
    return True


def fetch_news_popups(cid, secret):
    headers = {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": secret}
    popups = []
    for q in NAVER_QUERIES:
        if not naver_call_allowed():
            break
        r = requests.get(NAVER_URL, headers=headers, params={"query": q, "display": 100, "sort": "date"}, timeout=20)
        for it in r.json().get("items", []):
            title, body = clean(it["title"]), clean(it["description"])
            if ("팝업" not in title or re.search(r"성료|마무리|종료|막\s?내려", title)
                    or any(c in title for c in NOT_SEOUL) or any(c in title + body for c in FOREIGN)):
                continue
            pub = date(*time.strptime(it["pubDate"][5:16], "%d %b %Y")[:3])
            period, where = news_period(body + " " + title, pub), news_gu(title + " " + body)
            if not period or not where:  # 기간이나 서울 장소를 모르면 추천할 수 없어서 버린다
                continue
            name = news_name(title, body)
            if not name:
                continue
            item = {
                "id": f"news-{name}",
                "name": name,
                "type": "팝업",
                "region": where[0],
                "start": period[0],
                "end": period[1],
                "price": None,
                "desc": f"{title}. {body}",
                "place": "",
                "source": it["originallink"] or it["link"],
                "image": None,  # 뉴스 검색 API는 사진을 주지 않는다
                "lat": where[1], "lon": where[2],
            }
            if not any(same_popup(item, p) for p in popups):  # 같은 팝업을 다룬 다른 기사는 버림
                popups.append(item)
    return popups


def fetch_cafes(key):
    big, mid = CAFE_CATEGORY
    items = tour("areaBasedList2", key, lDongRegnCd=SEOUL_REGION, lclsSystm1=big, lclsSystm2=mid,
                 arrange="Q", numOfRows=CAFE_LIMIT, pageNo=1)  # Q: 수정일순(최근 정보 우선)
    cafes = []
    for it in items:
        detail = tour("detailCommon2", key, contentId=it["contentid"])
        overview = re.sub(r"<[^>]+>", " ", detail[0].get("overview", "")) if detail else ""
        if len(overview.strip()) < 20:  # 소개글이 없으면 분위기를 알 수 없어 제외
            continue
        cafes.append({
            "id": f"tour-{it['contentid']}",
            "name": it["title"],
            "type": "카페",
            "region": gu(it["addr1"]),
            "start": None,
            "end": None,
            "price": None,
            "desc": " ".join(overview.split())[:300],
            "place": it["addr1"],
            "source": f"https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid={it['contentid']}",
            "image": it.get("firstimage") or it.get("firstimage2") or None,
            **dict(zip(("lat", "lon"), coord(it.get("mapy"), it.get("mapx")))),
        })
    return cafes


def fetch_workshops(key):
    """TourAPI에서 상설 공방. 소개글에 직접 해 볼 수 있다는 말과 공예가 함께 나오는 곳만 (파는 가게·한복 대여 제외)."""
    shops = []
    for big, mid, small in WORKSHOP_CATEGORIES:
        for it in tour("areaBasedList2", key, lDongRegnCd=SEOUL_REGION, lclsSystm1=big, lclsSystm2=mid,
                       lclsSystm3=small, numOfRows=100, pageNo=1):
            detail = tour("detailCommon2", key, contentId=it["contentid"])
            overview = " ".join(re.sub(r"<[^>]+>", " ", detail[0].get("overview", "")).split()) if detail else ""
            if not (re.search(MAKE_WORDS, overview) and re.search(CRAFT_WORDS, it["title"] + overview)):
                continue
            shops.append({
                "id": f"tour-{it['contentid']}",
                "name": it["title"],
                "type": "공방",
                "region": gu(it["addr1"]),
                "start": None,
                "end": None,
                "price": None,
                "desc": overview[:300],
                "place": it["addr1"],
                "source": f"https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid={it['contentid']}",
                "image": it.get("firstimage") or it.get("firstimage2") or None,
                **dict(zip(("lat", "lon"), coord(it.get("mapy"), it.get("mapx")))),
            })
    return shops


def fetch_classes(key):
    """서울시 공공서비스예약의 공예·만들기 원데이 클래스. 운영 기간은 공식 값(SVCOPNBGNDT~SVCOPNENDDT).
    접수 중·안내 중이고 성인도 갈 수 있는 것만. 같은 이름(회차만 다른 것)은 하나로 합친다."""
    for attempt in range(5):  # 가끔 빈 응답이 와서 조금씩 더 기다렸다가 다시 받는다
        try:
            rows = requests.get(CLASS_URL.format(key=key), timeout=30).json()["ListPublicReservationCulture"]["row"]
            break
        except (requests.RequestException, ValueError, KeyError):
            if attempt == 4:
                print("서울시 공공서비스예약을 받지 못했습니다. (원데이 클래스 없이 저장)")
                return []
            time.sleep(5 * (attempt + 1))
    classes = {}
    for r in rows:
        start, end = r["SVCOPNBGNDT"][:10], r["SVCOPNENDDT"][:10]
        if (r["MINCLASSNM"] not in CLASS_KINDS or r["SVCSTATNM"] not in CLASS_OPEN or end < TODAY
                or not re.search(CLASS_TITLE, r["SVCNM"]) or not re.search(ADULT_OK, r["USETGTINFO"])
                or re.search(LOCAL_ONLY, r["USETGTINFO"])):
            continue
        # '[서울식물원/겨울축제/토요일/성인/12월] 뒤꽂이 만들기' → '[서울식물원] 뒤꽂이 만들기'
        name = re.sub(r"^\[([^/\]]+)[^\]]*\]\s*", r"[\1] ", r["SVCNM"].strip())
        # 이름 속 홍보 문구·정원 안내 빼기: '(12월)★키트 증정★…', '…( 정원 20명 / 대기 8명 )'
        name = re.sub(r"★[^★]*★|^\(\d+월\)|\s*\(\s*정원[^)]*\)", "", name).strip()
        if name in classes:  # 회차만 다른 같은 클래스: 기간을 넓힌다
            c = classes[name]
            c["start"], c["end"] = min(c["start"], start), max(c["end"], end)
            continue
        target = r["USETGTINFO"].strip()
        classes[name] = {
            "id": f"yeyak-{r['SVCID']}",
            "name": name,
            "type": "공방",
            "region": r["AREANM"] or gu(r["PLACENM"]),
            "start": start,
            "end": end,
            "price": 0 if r["PAYATNM"] == "무료" else None,
            "desc": f"{name}. {r['PLACENM']}에서 직접 만들어 보는 원데이 클래스. 대상: {target}. 서울시 공공서비스예약으로 신청한다.",
            "place": r["PLACENM"],
            "source": r["SVCURL"],
            "image": r["IMGURL"] or None,
            **dict(zip(("lat", "lon"), coord(r.get("Y"), r.get("X")))),
        }
    return list(classes.values())


def fetch_kakao_workshops(key):
    """카카오 로컬 키워드 검색으로 서울의 개인 공방. 주소가 서울이고, 이름이나 업종에 공방·클래스 같은 말이 있는 곳만.
    상설이라 기간은 없음(None). 사진·가격은 카카오가 주지 않아 None, 자세한 정보는 카카오맵 링크(source)로."""
    shops, seen = [], set()
    for keyword, about in KAKAO_KEYWORDS:
        found = []
        for page in (1, 2, 3):  # 한 페이지 15곳, 최대 3페이지(45곳)
            try:
                r = requests.get(KAKAO_URL, headers={"Authorization": f"KakaoAK {key}"},
                                 params={"query": f"서울 {keyword}", "page": page, "size": 15}, timeout=15)
                r.raise_for_status()
                body = r.json()
            except (requests.RequestException, ValueError) as e:
                print(f"카카오 '{keyword}' 검색 실패: {e}")
                break
            for d in body["documents"]:
                addr = d.get("road_address_name") or d.get("address_name") or ""
                if (d["id"] in seen or not addr.startswith("서울")
                        or not re.search(KAKAO_SHOP, d["place_name"] + d.get("category_name", ""))
                        or re.search(KAKAO_SKIP, d["place_name"] + d.get("category_name", ""))):
                    continue
                seen.add(d["id"])
                kind = d.get("category_name", "").split(" > ")[-1]
                found.append({
                    "id": f"kakao-{d['id']}",
                    "name": d["place_name"],
                    "type": "공방",
                    "region": gu(addr),
                    "start": None,
                    "end": None,
                    "price": None,
                    "desc": f"{d['place_name']}. {about}. {gu(addr)}에 있는 {kind} 개인 공방.",
                    "place": addr,
                    "source": d.get("place_url"),
                    "image": None,
                    **dict(zip(("lat", "lon"), coord(d.get("y"), d.get("x")))),
                })
            if body["meta"]["is_end"] or len(found) >= KAKAO_PER_KEYWORD:
                break
        print(f"  카카오 '{keyword}': {len(found[:KAKAO_PER_KEYWORD])}곳")
        shops += found[:KAKAO_PER_KEYWORD]
    return shops


def refresh_kakao_only():
    """--kakao: 카카오 개인 공방만 새로 받아 workshops.json에 합친다 (places.json은 건드리지 않는다)."""
    key = os.getenv("KAKAO_REST_API_KEY")
    if not key:
        print("KAKAO_REST_API_KEY가 .env에 없습니다.")
        return
    old = json.loads(WORKSHOP_FILE.read_text(encoding="utf-8")) if WORKSHOP_FILE.exists() else []
    kept = [w for w in old if not w["id"].startswith("kakao-")]  # 예전에 받은 카카오 공방은 새로 받은 것으로 바꾼다
    new = [k for k in fetch_kakao_workshops(key) if not any(k["name"] in w["name"] or w["name"] in k["name"] for w in kept)]
    WORKSHOP_FILE.write_text(json.dumps(kept + new, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{WORKSHOP_FILE.name} 저장: 공방 {len(kept) + len(new)}곳 (기존 {len(kept)} + 카카오 {len(new)})")
    import recommend
    recommend.build_vectors()


def main():
    seoul_key = os.getenv("SEOUL_API_KEY") or "sample"
    tour_key = os.getenv("TOUR_API_KEY")
    naver = (os.getenv("NAVER_CLIENT_ID"), os.getenv("NAVER_CLIENT_SECRET"))
    if seoul_key == "sample":
        print("SEOUL_API_KEY가 없어 테스트용 sample 키로 받습니다 (분류별 5건만).")

    exhibitions, popups = fetch_seoul(seoul_key)
    for p in fetch_lwt():
        (popups if p["type"] == "팝업" else exhibitions).append(p)
    if all(naver):
        popups += [n for n in fetch_news_popups(*naver) if not any(same_popup(n, p) for p in popups)]
    else:
        print("NAVER_CLIENT_ID/SECRET이 없어 뉴스 팝업은 건너뜁니다.")
    cafes = fetch_cafes(tour_key) if tour_key else []
    shops = fetch_workshops(tour_key) if tour_key else []
    workshops = shops + [c for c in fetch_classes(seoul_key)  # 상설 공방이 연 같은 프로그램은 한 번만
                         if not any(sh["name"] in c["name"] for sh in shops)]
    if not tour_key:
        print("TOUR_API_KEY가 없어 카페와 상설 공방은 건너뜁니다.")
    kakao_key = os.getenv("KAKAO_REST_API_KEY")
    if kakao_key:
        workshops += [k for k in fetch_kakao_workshops(kakao_key)
                      if not any(k["name"] in w["name"] or w["name"] in k["name"] for w in workshops)]
    else:
        print("KAKAO_REST_API_KEY가 없어 카카오 개인 공방은 건너뜁니다.")

    places, seen = [], set()
    for p in exhibitions + popups + cafes + workshops:
        if p["id"] in seen or (p["end"] and p["end"] < TODAY) or (p["end"] and p["start"] > p["end"]):
            continue  # 중복, 이미 끝난 곳, 기간이 잘못된 데이터 제외
        if "온라인" in p["place"]:
            continue  # 찾아갈 수 없는 온라인 전시
        if any(q["type"] == p["type"] != "카페" and q["start"] == p["start"] and q["end"] == p["end"]
               and len(words(q["name"]) & words(p["name"])) >= 2 for q in places):
            continue  # 같은 행사가 이름만 조금 다르게 두 번 올라온 것 (기간이 같고 이름 낱말이 겹침)
        seen.add(p["id"])
        places.append(p)

    shops = [p for p in places if p["type"] == "공방"]
    places = [p for p in places if p["type"] != "공방"]
    OUT_FILE.write_text(json.dumps(places, ensure_ascii=False, indent=2), encoding="utf-8")
    WORKSHOP_FILE.write_text(json.dumps(shops, ensure_ascii=False, indent=2), encoding="utf-8")
    count = {t: sum(p["type"] == t for p in places) for t in ("전시", "팝업", "카페")}
    print(f"{OUT_FILE.name} 저장: 총 {len(places)}곳 {count} (기준일 {TODAY})")
    print(f"{WORKSHOP_FILE.name} 저장: 공방 {len(shops)}곳 (B버전용)")

    import recommend  # 새 데이터의 임베딩을 미리 계산해 둔다 (웹이 AI 모델 없이 빨리 뜨게)
    recommend.build_vectors()


if __name__ == "__main__":
    refresh_kakao_only() if "--kakao" in sys.argv else main()

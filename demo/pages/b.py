"""MoodMatch B버전: 시작 화면 → 기본 정보(어디·누구랑·언제·지역) → A/B 취향 질문(밸런스 게임) → 찾는 중 → 결과.
결과 화면(추천 결과·스와이프·지도·전체 둘러보기·찜·코스)은 A버전(app.py)과 같다. 카페 대신 공방을 다룬다.
A버전은 demo/app.py와 git 태그 'A버전'에 그대로 있다. (이 파일을 고쳐도 A버전에는 영향 없음)

주소: A와 같은 사이트의 /b (Streamlit이 pages 폴더의 파일을 '/파일이름' 주소로 띄운다)
실행: streamlit run demo/app.py 후 브라우저에서 http://localhost:8501/b
"""
import json
import time
from datetime import date
from html import escape
from itertools import permutations
from math import asin, cos, radians, sin, sqrt

import streamlit as st

import recommend as rec

TYPES = ["팝업", "전시", "공방"]  # B버전은 카페 대신 공방
ACTIVITIES = ["체험", "사진", "굿즈", "관람", "음식"]
MOODS = ["귀여운", "조용한", "트렌디", "예술적", "레트로"]
COMPANIONS = ["혼자", "친구", "연인", "가족"]
BUDGETS = {"무료만": 0, "5천 원": 5000, "1만 원": 10000, "2만 원": 20000, "3만 원": 30000, "상관없음": 10**9}
TYPE_ICON = {"팝업": "🛍️", "전시": "🖼️", "공방": "🏺", "카페": "☕"}
TYPE_COLOR = {"팝업": "#FF3B30", "전시": "#AF52DE", "공방": "#34C759", "카페": "#FF9500"}  # 지도 핀 색
DESC_LEN = 110  # 카드에 보일 소개글 길이
TOP_N = 6       # 추천 개수 (2열로 3줄)
SOON_DAYS = 7   # 끝나기 7일 전부터 '곧 끝나요', 연 지 7일 안이면 'NEW'
BROWSE_PAGE = 12  # 전체 둘러보기에서 한 번에 보여 줄 개수

# 취향 유형 = 1순위 분위기(형용사) + 1순위 하고 싶은 것(명사)
TASTE_MOOD = {
    "귀여운": ("💗", "러블리", "귀엽고 사랑스러운 것에 마음이 끌리는"),
    "조용한": ("🌿", "힐링", "북적임보다 여유와 고요함을 즐기는"),
    "트렌디": ("⚡", "트렌디", "요즘 뜨는 곳은 꼭 먼저 가 보는"),
    "예술적": ("🎨", "감성 아트", "작품과 공간의 분위기에 빠져드는"),
    "레트로": ("📼", "레트로", "옛 감성과 아날로그를 사랑하는"),
}
TASTE_ACT = {"체험": "모험가", "사진": "포토그래퍼", "굿즈": "컬렉터", "관람": "감상가", "음식": "미식가"}

# 취향 질문 (A/B 밸런스 게임). ※ 예시 문구: 나중에 다듬는다. 최대 6~7개.
# 고른 쪽의 {보기: 점수}를 더해 하고 싶은 것(ACTIVITIES)·분위기(MOODS) 1~3순위를 정한다.
QUESTIONS = [
    {"q": "주말 오후, 더 끌리는 건?",
     "a": ("🖼️", "작품 앞에서 천천히", {"관람": 2, "예술적": 1}), "b": ("🛍️", "북적북적 구경하기", {"굿즈": 1, "트렌디": 1, "사진": 1})},
    {"q": "다녀오면 남기고 싶은 건?",
     "a": ("📸", "인생샷 가득한 앨범", {"사진": 2}), "b": ("🎁", "손에 든 한정 굿즈", {"굿즈": 2})},
    {"q": "더 좋은 분위기는?",
     "a": ("💗", "귀엽고 아기자기", {"귀여운": 2}), "b": ("😎", "세련되고 힙한", {"트렌디": 2})},
    {"q": "오늘 나는?",
     "a": ("🌿", "조용히 충전하고 싶어", {"조용한": 2}), "b": ("⚡", "신나게 발산하고 싶어", {"체험": 1, "트렌디": 1})},
    {"q": "끌리는 감성은?",
     "a": ("📼", "옛날 레트로", {"레트로": 2}), "b": ("🎨", "예술적인 감성", {"예술적": 2})},
    {"q": "보기 vs 만들기",
     "a": ("👀", "눈으로 즐기기", {"관람": 1, "사진": 1}), "b": ("🏺", "손으로 만들어 가기", {"체험": 2})},
    {"q": "사람 많은 곳은?",
     "a": ("🔥", "핫플이면 줄 서도 OK", {"트렌디": 1, "사진": 1}), "b": ("🍃", "한적한 곳이 좋아", {"조용한": 1, "관람": 1})},
]
LOADING_SEC = 2.2  # '찾아보는 중이에요' 화면을 보여 주는 시간

CSS_B = """
<style>
.hero.big { padding: 12vh 16px 34px; }
.bhead { text-align: center; color: var(--blue); font-weight: 700; font-size: 1.1rem; margin: 0 0 18px; }
.bhead.left { text-align: left; margin: 6px 0 0; }
.qtitle { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.02em; margin: 4px 0 14px; color: var(--ink); }
.st-key-start button { padding: 14px 0; font-size: 1.1rem; }
.st-key-basics { padding: 26px 26px 18px; background: #fff !important; border: none !important; border-radius: 22px !important;
                 box-shadow: 0 2px 12px rgba(0,0,0,.06); }
.st-key-basics:hover { transform: none; }

/* 진행 표시 */
.progress { display: flex; align-items: center; gap: 6px; justify-content: center; margin-bottom: 14px; }
.progress i { width: 26px; height: 6px; border-radius: 99px; background: #D2D2D7; display: block; }
.progress i.on { background: var(--blue); }
.progress span { color: var(--gray); font-size: .85rem; font-weight: 600; margin-left: 8px; }
/* 위: 질문 */
.qbox { background: #fff; border-radius: 26px; box-shadow: 0 2px 12px rgba(0,0,0,.06); text-align: center;
        font-size: 1.9rem; font-weight: 700; letter-spacing: -0.03em; color: var(--ink); padding: 46px 20px; margin-bottom: 16px; }
/* 아래: 큰 A / B 칸. 칸 전체가 버튼이고, 큰 글자 A·B는 버튼 글자 앞에 붙인다 */
.st-key-pick_a button, .st-key-pick_b button {
  height: 340px; border-radius: 26px; white-space: normal; font-size: 1.15rem; font-weight: 700;
  display: flex; flex-direction: column; justify-content: center; gap: 18px; color: var(--ink);
  box-shadow: 0 2px 12px rgba(0,0,0,.06); transition: transform .2s, box-shadow .2s, background .2s; }
.st-key-pick_a button { background: linear-gradient(160deg, #EAF3FF, #fff 70%); }
.st-key-pick_b button { background: linear-gradient(160deg, #FFEAF1, #fff 70%); }
.st-key-pick_a button::before, .st-key-pick_b button::before { font-size: 5rem; font-weight: 800; line-height: 1; }
.st-key-pick_a button::before { content: "A"; color: #0071E3; }
.st-key-pick_b button::before { content: "B"; color: #FF375F; }
.st-key-pick_a button:hover, .st-key-pick_b button:hover { transform: translateY(-4px); box-shadow: 0 12px 30px rgba(0,0,0,.12); color: var(--ink); }
.st-key-pick_a button:hover { background: linear-gradient(160deg, #D6E8FF, #fff 75%); }
.st-key-pick_b button:hover { background: linear-gradient(160deg, #FFD6E4, #fff 75%); }
.st-key-pick_a button:active, .st-key-pick_b button:active { transform: scale(.98); }
.st-key-back_q button, .st-key-back_intro button { background: none; color: var(--gray); font-weight: 500; }
/* 휴대폰에서도 A·B는 좌우로 반씩 (기본은 위아래로 쌓임) */
.st-key-quiz [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
.st-key-quiz [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }
/* 찾는 중 */
.loading { text-align: center; padding: 16vh 20px; font-size: 1.25rem; color: var(--ink); line-height: 1.8; }
.loading b { font-size: 1.8rem; }
.loading .spin { font-size: 64px; display: inline-block; animation: bob 1.1s ease-in-out infinite; }
@keyframes bob { 0%, 100% { transform: translateY(0) rotate(-12deg); } 50% { transform: translateY(-14px) rotate(12deg); } }
@media (max-width: 640px) {
  .qbox { font-size: 1.4rem; padding: 32px 14px; }
  .st-key-pick_a button, .st-key-pick_b button { height: 260px; font-size: 1rem; }
  .st-key-pick_a button::before, .st-key-pick_b button::before { font-size: 3.6rem; } }
</style>
"""

CSS = """
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css');
:root { --ink: #1D1D1F; --gray: #6E6E73; --line: #E5E5EA; --fill: #F5F5F7; --blue: #0071E3; }
html, body, [class*="st-"], button, input, textarea {
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Apple SD Gothic Neo", Pretendard, sans-serif;
  -webkit-font-smoothing: antialiased; letter-spacing: -0.01em; }
.block-container { padding-top: 2.4rem; padding-bottom: 3rem; max-width: 1180px; }
header[data-testid="stHeader"] { background: rgba(245,245,247,.72); backdrop-filter: saturate(180%) blur(20px); }

/* 첫 화면 큰 제목 */
.hero { text-align: center; padding: 34px 16px 30px; }
.hero .eyebrow { color: var(--blue); font-weight: 600; font-size: 1.05rem; margin-bottom: 6px; }
.hero h1 { font-size: 3.4rem; font-weight: 700; letter-spacing: -0.035em; line-height: 1.08; margin: 0; padding: 0;
           color: var(--ink); }
.hero h1 span { background: linear-gradient(90deg, #0071E3, #7C5CFF 50%, #FF375F);
                -webkit-background-clip: text; background-clip: text; color: transparent; }
.hero p { color: var(--gray); font-size: 1.25rem; margin: 14px 0 0; letter-spacing: -0.015em; }
.section { font-weight: 700; font-size: 1.35rem; letter-spacing: -0.02em; margin: 2px 0 12px; color: var(--ink); }
.section small { color: var(--gray); font-weight: 500; font-size: .9rem; }

/* 흰 카드 (질문지, 장소 카드) */
div[data-testid="stForm"], div[data-testid="stVerticalBlockBorderWrapper"] {
  background: #fff; border-radius: 22px; border: none !important;
  box-shadow: 0 2px 12px rgba(0,0,0,.06); transition: transform .25s ease, box-shadow .25s ease; }
div[data-testid="stVerticalBlockBorderWrapper"]:hover { transform: translateY(-3px); box-shadow: 0 10px 30px rgba(0,0,0,.10); }
div[data-testid="stForm"] { padding: 26px 24px; }

/* 버튼: 알약 모양, 주 버튼은 애플 파랑 */
.stButton button, .stFormSubmitButton button {
  border-radius: 980px; border: none; background: var(--fill); color: var(--ink); font-weight: 600; transition: all .2s; }
.stButton button:hover { background: #E8E8ED; color: var(--ink); }
.stFormSubmitButton button, .stButton button[kind="primary"] { background: var(--blue); color: #fff; padding: 10px 0; }
.stFormSubmitButton button:hover { background: #0077ED; color: #fff; }

/* 보기 선택: 애플식 세그먼트 버튼 */
.st-key-view [role="radiogroup"] { background: #E8E8ED; border-radius: 980px; padding: 4px; gap: 2px;
  display: flex; flex-wrap: nowrap; width: fit-content; max-width: 100%; overflow-x: auto; scrollbar-width: none;
  margin-bottom: 14px; }
.st-key-view [role="radiogroup"] > div { margin: 0 !important; flex: 0 0 auto; }
.st-key-view [data-testid="stRadioOption"] { border-radius: 980px; padding: 7px 15px; margin: 0 !important;
  cursor: pointer; transition: background .2s, box-shadow .2s; white-space: nowrap; }
.st-key-view [data-testid="stRadioOption"]:hover { background: rgba(255,255,255,.55); }
/* 라디오 동그라미 숨기기 (글자만 남김) */
.st-key-view [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) { display: none; }
.st-key-view [data-testid="stRadioOption"][data-selected="true"] { background: #fff; box-shadow: 0 1px 4px rgba(0,0,0,.12); }
.st-key-view [data-testid="stRadioOption"] p { font-weight: 600; font-size: .9rem; color: var(--ink); margin: 0; }
.st-key-view [data-testid="stRadioOption"]:not([data-selected="true"]) p { color: #424245; }

/* 나의 취향 유형: 검은 타일 */
.taste { background: #1D1D1F; color: #F5F5F7; border-radius: 22px; padding: 22px 26px; margin-bottom: 16px;
         display: flex; align-items: center; gap: 18px; }
.taste .emoji { font-size: 46px; }
.taste small { color: #A1A1A6; font-weight: 600; letter-spacing: .02em; }
.taste b { font-size: 1.6rem; letter-spacing: -0.025em;
           background: linear-gradient(90deg, #2997FF, #A78BFA 55%, #FF6482);
           -webkit-background-clip: text; background-clip: text; color: transparent; }

.thumb { width: 100%; height: 200px; object-fit: cover; border-radius: 16px; display: block; }
.noimg { height: 200px; border-radius: 16px; display: flex; align-items: center; justify-content: center;
         font-size: 64px; background: linear-gradient(135deg, #F5F5F7, #E8E8ED); }
.thumb.mini, .noimg.mini { height: 140px; font-size: 44px; }
.mtitle { font-weight: 600; font-size: .98rem; line-height: 1.35; margin: 10px 0 6px; height: 2.7em; overflow: hidden;
          display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; color: var(--ink); }
.title { font-size: 1.25rem; font-weight: 700; letter-spacing: -0.02em; line-height: 1.3; margin: 12px 0 8px; color: var(--ink); }
.rank { display: inline-block; background: var(--ink); color: #fff; border-radius: 999px;
        width: 26px; height: 26px; line-height: 26px; text-align: center; font-size: .82rem; margin-right: 8px;
        vertical-align: 2px; }
.chip { display: inline-block; padding: 3px 10px; margin: 0 4px 4px 0; border-radius: 999px;
        background: var(--fill); color: #424245; font-size: .78rem; font-weight: 500; }
.chip.soon { background: #FF3B30; color: #fff; font-weight: 700; }
.chip.new { background: #E3F0FF; color: var(--blue); font-weight: 600; }
.reason { background: var(--fill); border-radius: 12px; padding: 9px 12px; margin: 8px 0; font-size: .9rem; color: var(--ink); }
.reason small { color: var(--gray); }
.desc { color: var(--gray); font-size: .88rem; line-height: 1.55; margin: 4px 0; }
.desc a { color: var(--blue); font-weight: 500; text-decoration: none; }
.desc a:hover { text-decoration: underline; }
.step { display: flex; gap: 12px; align-items: center; }
.step .num { background: var(--blue); color: #fff; border-radius: 999px; min-width: 30px; height: 30px;
             line-height: 30px; text-align: center; font-weight: 600; }
.move { color: var(--gray); font-size: .85rem; margin: 2px 0 2px 42px; }
.empty { text-align: center; color: var(--gray); padding: 70px 20px; font-size: 1.02rem; line-height: 1.7; }
.empty div { font-size: 52px; margin-bottom: 8px; }
.swstat { display: flex; gap: 12px; margin-bottom: 16px; }
.swstat div { flex: 1; background: #fff; border-radius: 16px; padding: 12px 16px; box-shadow: 0 2px 12px rgba(0,0,0,.06); }
.swstat b { font-size: 1.6rem; display: block; letter-spacing: -0.02em; }
.swstat small { color: var(--gray); }
.tlabel { color: var(--gray); font-size: .85rem; font-weight: 600; margin: 10px 0 6px; }
.tbar { display: flex; align-items: center; gap: 10px; margin: 6px 0; font-size: .92rem; }
.tbar span { width: 52px; color: var(--ink); font-weight: 600; }
.tbar i { height: 10px; border-radius: 999px; display: block; transition: width .4s; }
@media (max-width: 640px) { .hero h1 { font-size: 2.3rem; } .hero p { font-size: 1.05rem; }
  .st-key-view [role="radiogroup"] { flex-wrap: wrap; border-radius: 20px; } }
</style>
"""


@st.cache_resource(show_spinner="추천 데이터를 불러오는 중…")
def load_data(version):
    """미리 계산한 벡터 표와 장소 데이터를 읽는다. AI 모델은 불러오지 않아서 금방 뜬다.
    version(데이터 파일 수정 시각)이 바뀌면 = 데이터를 새로 받으면 다시 읽는다."""
    model = rec.load_model()
    places = rec.load_places()  # A와 같은 전시·팝업·카페
    if rec.WORKSHOP_FILE.exists():  # B버전만 쓰는 공방
        places += json.loads(rec.WORKSHOP_FILE.read_text(encoding="utf-8"))
    return model, places, rec.embed_places(model, places)


def reason_text(best):
    """추천 이유(가장 크게 기여한 보기)를 문장으로"""
    if best.startswith("좋아요: "):
        return f"찜한 ‘{best[5:]}’와 비슷해요"
    if best in ACTIVITIES:
        return f"‘{best}’ 하고 싶은 마음과 가장 잘 맞아요"
    if best in MOODS:
        return f"‘{best}’ 분위기와 가장 잘 맞아요"
    return f"{best} 가기 좋은 곳이에요"


def period_text(p):
    if not p["start"] and not p["end"]:
        return "상설"
    return f"{p['start'] or ''} ~ {p['end'] or ''}"


def badge(p, day):
    """방문일 기준 '곧 끝나요'(끝나기 7일 이내) 또는 'NEW'(연 지 7일 이내) 배지. 없으면 None."""
    if p["end"]:
        left = (date.fromisoformat(p["end"]) - day).days
        if 0 <= left <= SOON_DAYS:
            return ("⏰ 오늘 마감" if left == 0 else f"⏰ D-{left} 곧 끝나요"), "soon"
    if p["start"] and 0 <= (day - date.fromisoformat(p["start"])).days <= SOON_DAYS:
        return "✨ NEW 새로 오픈", "new"
    return None


def taste_card(ans):
    emoji, adj, line = TASTE_MOOD[ans["mood_rank"][0]]
    noun = TASTE_ACT[ans["activity_rank"][0]]
    st.markdown(f'<div class="taste"><span class="emoji">{emoji}</span><div><small>나의 취향 유형</small><br>'
                f'<b>{adj} {noun}</b><br>{line} {noun} 타입이에요. '
                f'{ans["with"]} 가기 좋은 곳으로 골라 봤어요.</div></div>', unsafe_allow_html=True)


def km(a, b):
    """두 장소 사이 직선거리(km). 좌표가 없는 곳이 끼면 0으로 본다."""
    if a.get("lat") is None or b.get("lat") is None:
        return 0.0
    lat1, lon1, lat2, lon2 = map(radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(h))


def plan_course(ps):
    """찜한 곳을 이동 거리가 가장 짧은 순서로 (곳이 적으면 모든 순서를 비교, 많으면 가까운 곳부터 차례로)"""
    if len(ps) <= 7:
        return list(min(permutations(ps), key=lambda o: sum(km(a, b) for a, b in zip(o, o[1:]))))
    course, rest = [ps[0]], ps[1:]
    while rest:
        nxt = min(rest, key=lambda p: km(course[-1], p))
        rest.remove(nxt)
        course.append(nxt)
    return course


MAP_HTML = """
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
  html, body {{ margin: 0; }}
  #map {{ height: {height}px; border-radius: 16px; }}
  .leaflet-tile-pane {{ filter: saturate(.55) brightness(1.04); }}
  .pin {{ width: 28px; height: 28px; border-radius: 50%; color: #fff; font: 700 13px sans-serif;
          display: flex; align-items: center; justify-content: center; border: 2px solid #fff;
          box-shadow: 0 2px 6px rgba(0,0,0,.35); }}
</style>
<div id="map"></div>
<script>
  const pts = {points};
  const map = L.map("map", {{ scrollWheelZoom: false }});
  L.tileLayer("https://tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png", {{
    maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }}).addTo(map);
  pts.forEach(p => L.marker([p.lat, p.lon], {{ icon: L.divIcon({{ className: "",
      html: `<div class="pin" style="background:${{p.color}}">${{p.label}}</div>`, iconSize: [28, 28], iconAnchor: [14, 14] }}) }})
    .addTo(map).bindPopup(`<b>${{p.label}}. ${{p.name}}</b><br>${{p.info}}`));
  if ({path} && pts.length > 1) L.polyline(pts.map(p => [p.lat, p.lon]), {{ color: "#0071E3", weight: 4, opacity: .7 }}).addTo(map);
  if (pts.length > 1) map.fitBounds(pts.map(p => [p.lat, p.lon]), {{ padding: [40, 40] }});
  else map.setView([pts[0].lat, pts[0].lon], 15);
</script>
"""


def show_map(ps, path=False, height=420):
    """장소들을 번호 핀으로 지도(Leaflet + 무료 OpenStreetMap 지도, 키 필요 없음)에 표시. path=True면 순서대로 선을 잇는다."""
    ps = [p for p in ps if p.get("lat")]
    if not ps:
        st.info("지도에 표시할 좌표가 없어요.")
        return
    points = [{"lat": p["lat"], "lon": p["lon"], "label": i, "name": escape(p["name"]),
               "info": f"{TYPE_ICON.get(p['type'], '')} {p['type']} · {p['region']}", "color": TYPE_COLOR.get(p["type"], "#888")}
              for i, p in enumerate(ps, 1)]
    data = json.dumps(points, ensure_ascii=False).replace("</", "<\\/")  # 글 속 </script>가 코드를 끊지 않게
    st.iframe(MAP_HTML.format(points=data, path="true" if path else "false", height=height), height=height + 10)
    st.caption("핀 색: 🛍️ 팝업 빨강 · 🖼️ 전시 보라 · 🏺 공방 초록 · 핀을 누르면 이름이 나와요. "
               "뉴스로 찾은 팝업은 동네 대표 위치예요.")


def show_card(rank, p, score, best, day):
    with st.container(border=True):
        if p.get("image"):
            st.markdown(f'<img class="thumb" src="{escape(p["image"])}" alt="">', unsafe_allow_html=True)
        else:  # 사진이 없는 곳(뉴스로 찾은 팝업)은 종류 아이콘으로
            st.markdown(f'<div class="noimg">{TYPE_ICON.get(p["type"], "🎈")}</div>', unsafe_allow_html=True)

        price = "가격 미확인" if p["price"] is None else ("무료" if p["price"] == 0 else f"{p['price']:,}원")
        chips = [f"{TYPE_ICON.get(p['type'], '')} {p['type']}", f"📍 {p['region']}", f"💳 {price}", f"📅 {period_text(p)}"]
        b = badge(p, day)
        desc = p["desc"] if len(p["desc"]) <= DESC_LEN else p["desc"][:DESC_LEN] + "…"
        link = f' <a href="{escape(p["source"])}" target="_blank">공식 안내 →</a>' if p.get("source") else ""
        st.markdown(
            f'<div class="title"><span class="rank">{rank}</span>{escape(p["name"])}</div>'
            + (f'<span class="chip {b[1]}">{b[0]}</span>' if b else "")
            + "".join(f'<span class="chip">{escape(c)}</span>' for c in chips)
            + f'<div class="reason">💡 {escape(reason_text(best))} <small>(점수 {score:.2f})</small></div>'
            + f'<div class="desc">{escape(desc)}{link}</div>',
            unsafe_allow_html=True)

        fb = st.session_state.feedback
        liked = p["id"] in fb["liked"]
        c1, c2 = st.columns(2)
        if c1.button("❤️ 찜 취소" if liked else "🤍 찜하기", key=f"like{p['id']}", use_container_width=True):
            (fb["liked"].discard if liked else fb["liked"].add)(p["id"])
            st.rerun()
        if c2.button("👎 별로예요", key=f"dislike{p['id']}", use_container_width=True):
            fb["disliked"].add(p["id"])
            fb["liked"].discard(p["id"])
            st.rerun()


def show_course(places, day):
    fb = st.session_state.feedback
    by_id = {p["id"]: p for p in places}
    liked = [by_id[i] for i in fb["liked"] if i in by_id]
    if not liked:
        st.markdown('<div class="empty"><div>🤍</div>추천 카드에서 <b>찜하기</b>를 누르면 여기에 모여요.<br>'
                    '2곳 이상 찜하면 가까운 순서로 하루 코스를 짜 드려요.</div>', unsafe_allow_html=True)
        return
    course = plan_course(liked) if len(liked) > 1 else liked
    total = sum(km(a, b) for a, b in zip(course, course[1:]))
    st.markdown(f'<div class="section">🧭 오늘의 코스 · {len(course)}곳'
                + (f' · 총 이동 약 {total:.1f}km' if len(course) > 1 else "") + '</div>', unsafe_allow_html=True)
    for i, p in enumerate(course, 1):
        ok, why = rec.is_open(p, day.isoformat())
        note = "" if ok else f" <span class='chip soon'>방문일엔 {why}</span>"
        c1, c2 = st.columns([5, 1])
        c1.markdown(f'<div class="step"><span class="num">{i}</span><div><b>{TYPE_ICON.get(p["type"], "")} '
                    f'{escape(p["name"])}</b>{note}<br><small>{p["region"]} · {period_text(p)}</small></div></div>',
                    unsafe_allow_html=True)
        if c2.button("빼기", key=f"unlike{p['id']}", use_container_width=True):
            fb["liked"].discard(p["id"])
            st.rerun()
        if i < len(course):
            d = km(p, course[i])
            st.markdown(f'<div class="move">↓ {"🚶 걸어서" if d < 1.5 else "🚇 대중교통으로"} · 직선 {d:.1f}km</div>',
                        unsafe_allow_html=True)
    show_map(course, path=True)
    if fb["disliked"]:
        st.caption("👎 별로예요 표시: " + ", ".join(by_id[i]["name"] for i in fb["disliked"] if i in by_id))
    if st.button("찜·별로예요 모두 지우기"):
        st.session_state.feedback = {"liked": set(), "disliked": set()}
        st.rerun()


def show_mini(p, day, key=""):
    """전체 둘러보기용 작은 카드 (key: 같은 곳이 한 화면에 두 번 나올 때 버튼 이름이 겹치지 않게)"""
    with st.container(border=True):
        if p.get("image"):
            st.markdown(f'<img class="thumb mini" src="{escape(p["image"])}" alt="">', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="noimg mini">{TYPE_ICON.get(p["type"], "🎈")}</div>', unsafe_allow_html=True)
        price = "가격 미확인" if p["price"] is None else ("무료" if p["price"] == 0 else f"{p['price']:,}원")
        b = badge(p, day)
        link = f'<a href="{escape(p["source"])}" target="_blank">공식 안내 →</a>' if p.get("source") else ""
        st.markdown(
            f'<div class="mtitle">{escape(p["name"])}</div>'
            + (f'<span class="chip {b[1]}">{b[0]}</span>' if b else "")
            + f'<span class="chip">{TYPE_ICON.get(p["type"], "")} {p["type"]}</span>'
            + f'<span class="chip">📍 {p["region"]}</span><span class="chip">💳 {price}</span>'
            + f'<div class="desc">📅 {period_text(p)} · {link}</div>',
            unsafe_allow_html=True)
        liked = p["id"] in st.session_state.feedback["liked"]
        if st.button("❤️ 찜 취소" if liked else "🤍 찜하기", key=f"like{key}{p['id']}", use_container_width=True):
            (st.session_state.feedback["liked"].discard if liked else st.session_state.feedback["liked"].add)(p["id"])
            st.rerun()


def show_browse(places, day, ans):
    """고른 지역의 팝업·전시·카페 전체 목록 (방문일에 열려 있는 곳만)"""
    kinds = st.pills("종류", TYPES, selection_mode="multi", default=TYPES, key="browse_types",
                     format_func=lambda t: f"{TYPE_ICON[t]} {t}")
    c2, c3 = st.columns([2.4, 1])  # 종류 버튼은 한 줄을 다 쓰고, 지역·정렬은 그 아래 줄에
    picked = (ans or {}).get("regions") or []  # 질문지에서 고른 지역을 기본으로 (질문지가 바뀌면 새로 맞춤)
    regions = c2.multiselect("지역 (비워 두면 서울 전체)", sorted({p["region"] for p in places}),
                             default=picked, key=f"browse_regions_{'_'.join(picked)}")
    order = c3.selectbox("정렬", ["마감 임박순", "새로 오픈순", "이름순"], key="browse_order")

    items = [p for p in places if p["type"] in (kinds or TYPES) and (not regions or p["region"] in regions)
             and rec.is_open(p, day.isoformat())[0]]
    if order == "마감 임박순":
        items.sort(key=lambda p: p["end"] or "9999")  # 상설(카페)은 뒤로
    elif order == "새로 오픈순":
        items.sort(key=lambda p: p["start"] or "0000", reverse=True)
    else:
        items.sort(key=lambda p: p["name"])
    items.sort(key=lambda p: p["type"] not in ("팝업", "전시"))  # 어떤 순서든 팝업·전시가 먼저 (같은 종류 안의 순서는 그대로)

    count = {t: sum(p["type"] == t for p in items) for t in TYPES}
    st.markdown(f'<div class="section">📋 {", ".join(regions) if regions else "서울 전체"} · {day:%m월 %d일}에 갈 수 있는 곳 '
                f'{len(items)}곳 <small>(' + " · ".join(f"{TYPE_ICON[t]} {count[t]}" for t in TYPES) + ')</small></div>',
                unsafe_allow_html=True)
    if not items:
        st.info("조건에 맞는 곳이 없어요. 종류나 지역을 바꿔 보세요.")
        return
    # 방문일 기준 7일 안에 끝나는 팝업·전시를 목록 위에 따로 (팝업 먼저, 빨리 끝나는 순)
    soon = sorted((p for p in items if p["type"] in ("팝업", "전시") and p["end"]
                   and (date.fromisoformat(p["end"]) - day).days <= SOON_DAYS),
                  key=lambda p: (p["type"] != "팝업", p["end"]))[:3]
    if soon:
        st.markdown('<div class="section">⏰ 놓치기 전에! 곧 끝나는 팝업·전시</div>', unsafe_allow_html=True)
        for col, p in zip(st.columns(3, gap="small"), soon):
            with col:
                show_mini(p, day, key="soon")
        st.markdown('<div class="section">📋 전체 목록</div>', unsafe_allow_html=True)
    shown = st.session_state.setdefault("browse_n", BROWSE_PAGE)
    # 한 줄(3곳)씩 칸을 새로 만든다: 칸을 한 번만 나누면 휴대폰에서 칸째로 쌓여 1,4,7,…,2,5,8… 순서가 된다
    for row in range(0, min(shown, len(items)), 3):
        for col, p in zip(st.columns(3, gap="small"), items[row:min(row + 3, shown)]):
            with col:
                show_mini(p, day)
    if shown < len(items) and st.button(f"더 보기 ({shown}/{len(items)})", use_container_width=True):
        st.session_state.browse_n += BROWSE_PAGE
        st.rerun()


# ---------------- 스와이프로 취향 고르기 (Tinder 방식) ----------------
SWIPE_CSS = """
:host { font-family: -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", Pretendard, sans-serif; }
.wrap { display: flex; flex-direction: column; align-items: center; user-select: none; }
.deck { position: relative; width: 100%; max-width: 360px; height: 500px; }
.card { position: absolute; inset: 0; background: #fff; border-radius: 26px; overflow: hidden;
        box-shadow: 0 12px 36px rgba(0,0,0,.12); touch-action: none; cursor: grab;
        transition: transform .3s cubic-bezier(.2,.8,.2,1), opacity .3s; }
.card.dragging { transition: none; cursor: grabbing; }
.card.back1 { transform: translateY(14px) scale(.95); opacity: .9; }
.card.back2 { transform: translateY(28px) scale(.90); opacity: .6; }
.img { height: 270px; background: linear-gradient(135deg, #F5F5F7, #E8E8ED) center/cover no-repeat;
       display: flex; align-items: center; justify-content: center; font-size: 80px; pointer-events: none; }
.body { padding: 16px 20px; }
.name { font-size: 1.3rem; font-weight: 700; letter-spacing: -0.02em; color: #1D1D1F; line-height: 1.3;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.chips { margin: 8px 0 6px; }
.chip { display: inline-block; padding: 3px 10px; margin: 0 4px 4px 0; border-radius: 999px;
        background: #F5F5F7; color: #424245; font-size: .76rem; font-weight: 500; }
.chip.soon { background: #FF3B30; color: #fff; font-weight: 700; }
.chip.new { background: #E3F0FF; color: #0071E3; font-weight: 600; }
.reason { background: #F5F5F7; border-radius: 12px; padding: 8px 12px; font-size: .86rem; color: #1D1D1F; }
.desc { color: #6E6E73; font-size: .82rem; line-height: 1.5; margin-top: 8px;
        display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.stamp { position: absolute; top: 26px; padding: 6px 14px; border: 4px solid; border-radius: 12px;
         font-size: 1.6rem; font-weight: 800; opacity: 0; background: rgba(255,255,255,.85); }
.stamp.like { left: 22px; color: #34C759; transform: rotate(-14deg); }
.stamp.nope { right: 22px; color: #FF3B30; transform: rotate(14deg); }
.btns { display: flex; gap: 28px; margin-top: 22px; }
.btn { width: 64px; height: 64px; border-radius: 50%; border: none; background: #fff; font-size: 28px; cursor: pointer;
       box-shadow: 0 4px 16px rgba(0,0,0,.12); transition: transform .15s; }
.btn:hover { transform: scale(1.08); }
.btn:active { transform: scale(.95); }
.btn.nope { color: #FF3B30; }
.btn.like { color: #34C759; }
.hint { color: #6E6E73; font-size: .8rem; margin-top: 12px; }
.done { height: 500px; display: flex; flex-direction: column; align-items: center; justify-content: center;
        color: #6E6E73; text-align: center; line-height: 1.7; }
.done div { font-size: 56px; }
"""

SWIPE_JS = """
export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  parentElement.querySelector('.wrap')?.remove();  // 새 카드 묶음이 오면 처음부터 다시 그린다
  const wrap = document.createElement('div');
  wrap.className = 'wrap';
  parentElement.appendChild(wrap);
  const cards = (data && data.cards) || [];
  if (!cards.length) {
    wrap.innerHTML = '<div class="done"><div>🎉</div><b>조건에 맞는 곳을 모두 봤어요</b>' +
                     '찜한 곳은 ‘찜·코스’에서 하루 코스로 만들 수 있어요.</div>';
    return;
  }
  // 장소 글은 textContent로만 넣는다 (HTML로 해석되지 않게)
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
                                   if (text != null) e.textContent = text; return e; };
  const deck = el('div', 'deck');
  wrap.appendChild(deck);
  const shown = cards.slice(0, 3);
  for (let pos = shown.length - 1; pos >= 0; pos--) {   // 뒤 카드부터 쌓고 맨 앞(pos 0)을 마지막에
    const c = shown[pos];
    const card = el('div', 'card' + (pos ? ' back' + pos : ''));
    const img = el('div', 'img');
    if (c.image) img.style.backgroundImage = 'url("' + encodeURI(c.image) + '")'; else img.textContent = c.icon;
    const body = el('div', 'body');
    body.appendChild(el('div', 'name', c.name));
    const chips = el('div', 'chips');
    if (c.badge) chips.appendChild(el('span', 'chip ' + c.badge[1], c.badge[0]));
    c.chips.forEach(t => chips.appendChild(el('span', 'chip', t)));
    body.append(chips, el('div', 'reason', '💡 ' + c.reason), el('div', 'desc', c.desc));
    card.append(img, body, el('div', 'stamp like', '찜!'), el('div', 'stamp nope', '별로'));
    card.dataset.id = c.id;
    deck.appendChild(card);
  }
  const top = deck.lastChild;
  const like = top.querySelector('.stamp.like'), nope = top.querySelector('.stamp.nope');
  let sent = false;

  function fly(dir) {
    if (sent) return;
    sent = true;
    const s = dir === 'right' ? 1 : -1;
    top.style.transform = 'translateX(' + 600 * s + 'px) rotate(' + 30 * s + 'deg)';
    top.style.opacity = '0';
    (dir === 'right' ? like : nope).style.opacity = 1;
    deck.querySelectorAll('.card.back1').forEach(c => c.classList.remove('back1'));  // 뒤 카드가 앞으로
    setTimeout(() => setTriggerValue('swipe', { id: top.dataset.id, dir: dir, t: Date.now() }), 280);
  }

  let x0 = null, dx = 0;
  top.addEventListener('pointerdown', e => {
    x0 = e.clientX; dx = 0; top.classList.add('dragging'); top.setPointerCapture(e.pointerId);
  });
  top.addEventListener('pointermove', e => {
    if (x0 === null) return;
    dx = e.clientX - x0;
    top.style.transform = 'translateX(' + dx + 'px) rotate(' + dx / 18 + 'deg)';
    like.style.opacity = Math.max(0, Math.min(1, dx / 100));
    nope.style.opacity = Math.max(0, Math.min(1, -dx / 100));
  });
  const end = () => {
    if (x0 === null) return;
    x0 = null;
    top.classList.remove('dragging');
    if (Math.abs(dx) > 110) fly(dx > 0 ? 'right' : 'left');
    else { top.style.transform = ''; like.style.opacity = 0; nope.style.opacity = 0; }
  };
  top.addEventListener('pointerup', end);
  top.addEventListener('pointercancel', end);

  const btns = el('div', 'btns');
  const bNope = el('button', 'btn nope', '✕'), bLike = el('button', 'btn like', '♥');
  bNope.title = '별로예요 (←)';
  bLike.title = '찜하기 (→)';
  bNope.onclick = () => fly('left');
  bLike.onclick = () => fly('right');
  btns.append(bNope, bLike);
  wrap.append(btns, el('div', 'hint', '카드를 좌우로 밀거나, 버튼 또는 키보드 ← → 를 눌러요'));

  const onKey = e => {
    const tag = document.activeElement && document.activeElement.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    if (e.key === 'ArrowRight') fly('right');
    if (e.key === 'ArrowLeft') fly('left');
  };
  document.addEventListener('keydown', onKey);
  return () => document.removeEventListener('keydown', onKey);
}
"""

# A와 한 사이트에서 돌아가므로 부품 이름이 겹치지 않게 '_b'를 붙인다
swipe_deck = st.components.v2.component("moodmatch_swipe_b", css=SWIPE_CSS, js=SWIPE_JS)
SWIPE_STACK = 3  # 한 번에 겹쳐 보여 줄 카드 수


def on_swipe():
    """카드를 넘기면 (화면을 다시 그리기 전에) 찜 / 별로예요에 반영한다."""
    ev = (st.session_state.get("swipe_deck") or {}).get("swipe")
    if not ev or ev.get("t") == st.session_state.get("swipe_last_t"):
        return
    st.session_state.swipe_last_t = ev.get("t")
    fb = st.session_state.feedback
    if ev["dir"] == "right":
        fb["liked"].add(ev["id"])
    else:
        fb["disliked"].add(ev["id"])
        fb["liked"].discard(ev["id"])
    st.session_state.setdefault("swipe_log", []).append((ev["id"], ev["dir"]))


def swipe_card_data(p, best, day):
    price = "가격 미확인" if p["price"] is None else ("무료" if p["price"] == 0 else f"{p['price']:,}원")
    desc = p["desc"] if len(p["desc"]) <= DESC_LEN else p["desc"][:DESC_LEN] + "…"
    return {"id": p["id"], "name": p["name"], "image": p.get("image") or "", "icon": TYPE_ICON.get(p["type"], "🎈"),
            "chips": [f"{TYPE_ICON.get(p['type'], '')} {p['type']}", f"📍 {p['region']}", f"💳 {price}",
                      f"📅 {period_text(p)}"],
            "badge": badge(p, day), "reason": reason_text(best), "desc": desc}


def taste_bars(items, color):
    top = max(abs(v) for _, v in items) or 1
    return "".join(f'<div class="tbar"><span>{escape(o)}</span><i style="width:{max(6, abs(v) / top * 100):.0f}%;'
                   f'background:{color}"></i></div>' for o, v in items)


def show_swipe(model, places, place_vecs, ans, day):
    fb = st.session_state.feedback
    log = st.session_state.setdefault("swipe_log", [])
    deck, _ = rec.recommend(model, places, ans, top_n=SWIPE_STACK, place_vecs=place_vecs, liked=fb["liked"],
                            disliked=fb["disliked"], exclude=fb["liked"] | fb["disliked"], diverse=False)
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1:
        swipe_deck(data={"cards": [swipe_card_data(p, best, day) for p, _, best in deck]},
                   key="swipe_deck", on_swipe_change=on_swipe)
    with c2:
        n_like = sum(d == "right" for _, d in log)
        st.markdown(f'<div class="section">취향 학습 중</div>'
                    f'<div class="swstat"><div><b style="color:#34C759">♥ {n_like}</b><small>찜</small></div>'
                    f'<div><b style="color:#FF3B30">✕ {len(log) - n_like}</b><small>별로</small></div></div>',
                    unsafe_allow_html=True)
        prof = rec.taste_profile(model, places, place_vecs, fb["liked"], fb["disliked"], ACTIVITIES + MOODS)
        if not prof:
            st.markdown('<div class="desc">마음에 드는 카드를 <b>오른쪽</b>으로 넘겨 보세요. '
                        '넘길수록 다음 카드가 내 취향에 맞게 바뀌어요.</div>', unsafe_allow_html=True)
        else:
            like_side = [x for x in prof[:3] if x[1] > 0]
            dis_side = [x for x in prof[-2:] if x[1] < 0] if fb["disliked"] else []
            html = ""
            if like_side:
                html += '<div class="tlabel">반응으로 알아낸 취향</div>' + taste_bars(like_side, "#0071E3")
            if dis_side:
                html += '<div class="tlabel">덜 끌리는 것</div>' + taste_bars(dis_side[::-1], "#C7C7CC")
            st.markdown(html, unsafe_allow_html=True)
            st.caption("찜한 곳과 비슷한 곳은 점수를 올리고, 별로예요와 비슷한 곳은 내려서 다음 카드를 골라요. "
                       "‘🎯 추천 결과’도 다음 추천받기 때 이 반응을 반영해요.")
        if log and st.button("↩︎ 방금 넘긴 카드 되돌리기", use_container_width=True):
            pid, d = log.pop()
            (fb["liked"] if d == "right" else fb["disliked"]).discard(pid)
            st.rerun()


st.set_page_config(page_title="MoodMatch B", page_icon="🎈", layout="wide")
st.markdown(CSS + CSS_B, unsafe_allow_html=True)

model, places, place_vecs = load_data(tuple(f.stat().st_mtime if f.exists() else 0
                                            for f in (rec.PLACES_FILE, rec.WORKSHOP_FILE, rec.VECS_FILE)))
ss = st.session_state
ss.setdefault("feedback", {"liked": set(), "disliked": set()})
ss.setdefault("stage", "intro")   # intro → basics → quiz → loading → result
ss.setdefault("picks", [])        # 취향 질문마다 고른 쪽 ("a"/"b")
ss.setdefault("answers", None)


def go(stage):
    ss.stage = stage
    st.rerun()


def mini_header():
    st.markdown('<div class="bhead">MoodMatch</div>', unsafe_allow_html=True)


def build_answers():
    """기본 정보 + 취향 질문 답을 A버전 추천 계산이 받는 형식으로 바꾼다.
    고른 쪽의 점수를 보기별로 더해, 점수 높은 순으로 하고 싶은 것·분위기 1~3순위를 정한다."""
    score = {}
    for q, side in zip(QUESTIONS, ss.picks):
        for opt, w in q[side][2].items():
            score[opt] = score.get(opt, 0) + w
    rank = lambda opts: [o for o in sorted(opts, key=lambda o: -score.get(o, 0)) if score.get(o, 0) > 0][:3]
    return {"types": ss.b_types, "activity_rank": rank(ACTIVITIES) or ["관람"], "mood_rank": rank(MOODS) or ["트렌디"],
            "with": ss.b_with, "date": ss.b_date.isoformat(), "regions": ss.b_regions or None, "budget": 10**9}


# ① 시작 화면
if ss.stage == "intro":
    st.markdown('<div class="hero big"><div class="eyebrow">MoodMatch</div>'
                '<h1>오늘 기분에 꼭 맞는 곳,<br><span>지금 바로.</span></h1>'
                '<p>몇 가지만 골라 주세요. 지금 갈 수 있는 서울의 팝업·전시·공방 중에서<br>'
                '당신의 취향에 딱 맞는 곳을 찾아 드려요.</p></div>', unsafe_allow_html=True)
    _, mid, _ = st.columns([1.3, 1, 1.3])
    if mid.button("시작하기 →", type="primary", use_container_width=True, key="start"):
        go("basics")

# ② 기본 정보: 어디 · 누구랑 · 언제 · 지역(선택)
elif ss.stage == "basics":
    mini_header()
    _, mid, _ = st.columns([1, 2.2, 1])
    with mid, st.container(border=True, key="basics"):
        st.markdown('<div class="qtitle">먼저 몇 가지만 알려 주세요</div>', unsafe_allow_html=True)
        count = {t: sum(p["type"] == t for p in places) for t in TYPES}
        types = st.pills("1. 어디 갈까요? (여러 개 고를 수 있어요)", TYPES, selection_mode="multi",
                         default=ss.get("b_types", TYPES), key="in_types",
                         format_func=lambda t: f"{TYPE_ICON[t]} {t}" + ("" if count[t] else " (준비 중)"))
        with_ = st.pills("2. 누구랑 가요?", COMPANIONS, default=ss.get("b_with", "친구"), key="in_with")
        day = st.date_input("3. 언제 가요?", value=ss.get("b_date", date.today()), min_value=date.today(), key="in_date")
        regions = st.multiselect("4. 지역 (선택 · 고르지 않으면 서울 전체)", sorted({p["region"] for p in places
                                 if p["type"] in TYPES}), default=ss.get("b_regions", []), key="in_regions",
                                 placeholder="서울 전체")
        if st.button("다음으로 →", type="primary", use_container_width=True, key="next"):
            if not types or not with_:
                st.warning("어디 갈지와 누구랑 갈지를 골라 주세요.")
            else:
                ss.b_types, ss.b_with, ss.b_date, ss.b_regions = types, with_, day, regions
                ss.picks = []
                go("quiz")
        if st.button("← 처음으로", key="back_intro"):
            go("intro")

# ③ 취향 알아보기: 위에 질문, 아래 큰 A / B 칸 (칸 전체가 버튼)
elif ss.stage == "quiz":
    mini_header()
    i = len(ss.picks)
    q = QUESTIONS[i]
    _, mid, _ = st.columns([1, 2.6, 1])
    with mid, st.container(key="quiz"):
        dots = "".join(f'<i class="{"on" if k <= i else ""}"></i>' for k in range(len(QUESTIONS)))
        st.markdown(f'<div class="progress">{dots}<span>{i + 1} / {len(QUESTIONS)}</span></div>'
                    f'<div class="qbox">{escape(q["q"])}</div>', unsafe_allow_html=True)
        ca, cb = st.columns(2, gap="medium")
        if ca.button(f'{q["a"][0]}  {q["a"][1]}', key="pick_a", use_container_width=True):
            ss.picks.append("a")
            go("loading" if len(ss.picks) == len(QUESTIONS) else "quiz")
        if cb.button(f'{q["b"][0]}  {q["b"][1]}', key="pick_b", use_container_width=True):
            ss.picks.append("b")
            go("loading" if len(ss.picks) == len(QUESTIONS) else "quiz")
        if st.button("← 이전 질문" if i else "← 기본 정보로", key="back_q"):
            if i:
                ss.picks.pop()
                go("quiz")
            go("basics")

# ④ 찾는 중
elif ss.stage == "loading":
    mini_header()
    names = "·".join(ss.b_types)
    st.markdown(f'<div class="loading"><div class="spin">🔍</div><b>잠시만요!</b><br>'
                f'원하시는 {escape(names)}을 찾아보는 중이에요</div>', unsafe_allow_html=True)
    ss.answers = build_answers()
    ss.liked_at_submit = set(ss.feedback["liked"])
    time.sleep(LOADING_SEC)
    go("result")

# ⑤ 결과: A버전 결과 화면 그대로
else:
    ans, fb = ss.answers, ss.feedback
    visit = date.fromisoformat(ans["date"])
    c1, c2 = st.columns([4, 1])
    c1.markdown('<div class="bhead left">MoodMatch</div>', unsafe_allow_html=True)
    if c2.button("↺ 처음부터 다시", use_container_width=True, key="restart"):
        ss.picks, ss.answers = [], None
        go("basics")
    top, _ = rec.recommend(model, places, ans, top_n=TOP_N, place_vecs=place_vecs,
                           liked=ss.get("liked_at_submit", set()), disliked=fb["disliked"])
    taste_card(ans)
    # 탭은 숨은 탭의 지도가 빈 화면으로 그려질 때가 있어서, 고른 화면 하나만 그리는 선택 버튼을 쓴다
    views = {"rec": "🎯 추천 결과", "swipe": "💫 스와이프", "map": "🗺️ 지도로 보기", "browse": "📋 전체 둘러보기",
             "course": f"❤️ 찜·코스 ({len(fb['liked'])})"}
    view = st.radio("보기", list(views), format_func=views.get, horizontal=True,
                    label_visibility="collapsed", key="view")
    if view == "rec":
        st.caption("🤍 찜한 곳은 ‘찜·코스’에 모여요. 👎 별로예요는 바로 빼고 다른 곳으로 채워요.")
        if not top:
            st.info("조건에 맞는 곳이 없어요. ‘처음부터 다시’에서 날짜나 갈 곳을 바꿔 보세요.")
        # 한 줄(2장)씩 칸을 새로 만들어 1·2 / 3·4 / 5·6 순서로 (휴대폰에서도 1,2,3,4,5,6 차례로 쌓이게)
        for row in range(0, len(top), 2):
            for col, (i, (p, score, best)) in zip(st.columns(2, gap="medium"), enumerate(top[row:row + 2], row + 1)):
                with col:
                    show_card(i, p, score, best, visit)
    elif view == "swipe":
        show_swipe(model, places, place_vecs, ans, visit)
    elif view == "map":
        show_map([p for p, _, _ in top])
    elif view == "browse":
        show_browse(places, visit, ans)
    else:
        show_course(places, visit)

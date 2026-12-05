"""MoodMatch B버전: 시작 화면 → 기본 정보(어디·누구랑·언제·지역) → A/B 취향 질문(밸런스 게임) → 찾는 중 → 결과.
결과 화면(추천 결과·스와이프·지도·전체 둘러보기·찜·코스)은 A버전(app.py)과 같다. 카페 대신 공방을 다룬다.
A버전은 demo/app.py와 git 태그 'A버전'에 그대로 있다. (이 파일을 고쳐도 A버전에는 영향 없음)

주소: A와 같은 사이트의 /b (Streamlit이 pages 폴더의 파일을 '/파일이름' 주소로 띄운다)
실행: streamlit run demo/app.py 후 브라우저에서 http://localhost:8501/b
"""
import json
import random
import time
from datetime import date
from html import escape
from itertools import permutations
from math import asin, cos, exp, radians, sin, sqrt
from urllib.parse import quote

import streamlit as st

import importlib
import os

import recommend as rec

# 배포 서버는 코드를 새로 받아도 전에 불러 둔 recommend를 그대로 쓸 때가 있다
# (그러면 새로 넣은 relative 같은 기능이 없어서 결과 화면에서 TypeError). 파일이 바뀌었으면 다시 읽는다.
_rec_mtime = os.path.getmtime(rec.__file__)
if getattr(rec, "_loaded_mtime", None) != _rec_mtime:
    rec = importlib.reload(rec)
    rec._loaded_mtime = _rec_mtime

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

# 취향 질문 (A/B 밸런스 게임). 매번 새롭게 느끼도록 주제마다 말투를 3가지씩 두었다.
# - QUESTION_POOL: 누구랑 가든 맞는 공통 질문 (주제 14개)
# - COMPANION_POOL: 누구랑(혼자·친구·연인·가족)에 맞춘 전용 질문 (각 주제 5개)
# 할 때마다 전용 4개 + 공통 3개 주제를 무작위로 뽑아 말투 하나씩 고르고, 순서와 A·B 자리도 섞는다 (new_quiz).
# 고른 쪽의 {보기: 점수}를 더해 하고 싶은 것(ACTIVITIES)·분위기(MOODS) 1~3순위를 정한다. 같은 주제는 점수가 같다.
def ab(q, a, b):
    return [{"q": text, "a": (ae, at, a), "b": (be, bt, b)} for text, (ae, at), (be, bt) in q]


QUESTION_POOL = [
    ab([("주말 오후, 더 끌리는 건?", ("🖼️", "작품 앞에서 천천히"), ("🛍️", "북적북적 구경하기")),
        ("오늘의 산책 코스는?", ("🏛️", "조용한 미술관 한 바퀴"), ("🎪", "새로 연 팝업스토어 투어")),
        ("발길이 멈추는 곳은?", ("🎨", "마음을 울리는 그림 앞"), ("✨", "눈길 끄는 신상 진열대"))],
       {"관람": 2, "예술적": 1}, {"굿즈": 1, "트렌디": 1, "사진": 1}),
    ab([("다녀오면 남기고 싶은 건?", ("📸", "인생샷 가득한 앨범"), ("🎁", "손에 든 한정 굿즈")),
        ("집에 가는 길, 더 뿌듯한 건?", ("🤳", "갤러리에 쌓인 사진"), ("🛍️", "쇼핑백 속 기념품")),
        ("오늘을 하나만 남긴다면?", ("📷", "오늘 찍은 사진 한 장"), ("🧸", "기억할 소품 하나"))],
       {"사진": 2}, {"굿즈": 2}),
    ab([("더 좋은 분위기는?", ("💗", "귀엽고 아기자기"), ("😎", "세련되고 힙한")),
        ("끌리는 공간은?", ("🧁", "파스텔톤 동화 같은 곳"), ("🖤", "모노톤 감각적인 곳")),
        ("오늘의 옷차림 느낌은?", ("🎀", "사랑스럽게"), ("🧥", "시크하게"))],
       {"귀여운": 2}, {"트렌디": 2}),
    ab([("오늘 나는?", ("🌿", "조용히 충전하고 싶어"), ("⚡", "신나게 발산하고 싶어")),
        ("오늘의 에너지는?", ("🔋", "잔잔하게 쉬어 가기"), ("🎢", "텐션 높게 놀아 보기")),
        ("원하는 하루의 속도는?", ("🐢", "느긋하고 여유롭게"), ("🐇", "이것저것 바쁘게"))],
       {"조용한": 2}, {"체험": 1, "트렌디": 1}),
    ab([("끌리는 감성은?", ("📼", "옛날 레트로"), ("🎨", "예술적인 감성")),
        ("더 설레는 건?", ("📻", "빈티지 소품 가득한 골목"), ("🖌️", "작가의 손길이 담긴 작품")),
        ("사진 필터를 고른다면?", ("🎞️", "필름 카메라 느낌"), ("🌈", "몽환적인 아트 느낌"))],
       {"레트로": 2}, {"예술적": 2}),
    ab([("보기 vs 만들기", ("👀", "눈으로 즐기기"), ("🏺", "손으로 만들어 가기")),
        ("더 기억에 남을 것 같은 건?", ("🖼️", "멋진 걸 보고 오기"), ("🕯️", "직접 만든 걸 들고 오기")),
        ("오늘 두 손은?", ("🙌", "가볍게 비워 두고 싶어"), ("✂️", "부지런히 움직이고 싶어"))],
       {"관람": 1, "사진": 1}, {"체험": 2}),
    ab([("사람 많은 곳은?", ("🔥", "핫플이면 줄 서도 OK"), ("🍃", "한적한 곳이 좋아")),
        ("웨이팅이 1시간이라면?", ("⏳", "그래도 가 봐야지"), ("🚶", "다른 데 가자")),
        ("더 끌리는 장소는?", ("📍", "요즘 다들 가는 곳"), ("🗝️", "나만 알고 싶은 곳"))],
       {"트렌디": 1, "사진": 1}, {"조용한": 1, "관람": 1}),
    ab([("나들이에서 더 중요한 건?", ("🍰", "맛있는 먹거리"), ("🖼️", "볼거리 가득한 곳")),
        ("코스를 짠다면 먼저 찾는 건?", ("🍜", "근처 맛집"), ("🏛️", "근처 전시")),
        ("기억에 오래 남는 건?", ("😋", "그날 먹은 맛"), ("👀", "그날 본 장면"))],
       {"음식": 2}, {"관람": 1, "예술적": 1}),
    ab([("선물 받고 싶은 건?", ("🧸", "귀여운 캐릭터 인형"), ("🖼️", "감성 아트 포스터")),
        ("방을 꾸민다면?", ("🌷", "아기자기한 소품으로"), ("🪴", "작품 하나로 멋있게")),
        ("휴대폰 배경화면은?", ("🐰", "귀여운 캐릭터"), ("🌌", "분위기 있는 그림"))],
       {"귀여운": 2, "굿즈": 1}, {"예술적": 2}),
    ab([("더 끌리는 음악은?", ("📀", "LP로 듣는 옛날 노래"), ("🎧", "요즘 차트 1위")),
        ("가고 싶은 동네는?", ("🏮", "오래된 골목이 있는 동네"), ("🏙️", "새로 뜨는 핫한 동네")),
        ("카메라를 고른다면?", ("📷", "감성 필름 카메라"), ("📱", "최신 폰 카메라"))],
       {"레트로": 2}, {"트렌디": 2}),
    ab([("포토존 vs 체험존", ("📸", "예쁜 포토존"), ("🎯", "직접 해 보는 체험존")),
        ("전시장에서 더 오래 머무는 곳은?", ("🤳", "사진 찍기 좋은 벽"), ("🕹️", "만지고 해 보는 코너")),
        ("오늘의 목표는?", ("🖼️", "프로필 사진 건지기"), ("🛠️", "새로운 거 배워 보기"))],
       {"사진": 2}, {"체험": 2}),
    ab([("비 오는 날이라면?", ("☔", "창밖 보며 조용히"), ("🎠", "실내에서 신나게")),
        ("오늘 듣고 싶은 소리는?", ("🎻", "잔잔한 음악"), ("🥁", "신나는 비트")),
        ("쉬는 시간이 생기면?", ("📖", "조용한 곳에서 멍때리기"), ("🎳", "뭐라도 하면서 놀기"))],
       {"조용한": 2, "관람": 1}, {"귀여운": 1, "체험": 1}),
    ab([("만 원이 생긴다면?", ("🍦", "맛있는 간식"), ("🔑", "귀여운 키링")),
        ("팝업스토어에서 먼저 가는 곳은?", ("🧁", "한정 디저트 코너"), ("🛍️", "한정 굿즈 코너")),
        ("줄을 선다면 그 이유는?", ("🥐", "유명한 빵"), ("🎁", "한정판 굿즈"))],
       {"음식": 2}, {"굿즈": 2}),
    ab([("끌리는 소품샵은?", ("🕰️", "오래된 빈티지 가게"), ("🍓", "알록달록 캐릭터 샵")),
        ("더 갖고 싶은 건?", ("📟", "옛날 게임기"), ("🐻", "말랑한 인형")),
        ("편지를 쓴다면?", ("✉️", "빈티지 엽서에"), ("💌", "하트 스티커 붙인 카드에"))],
       {"레트로": 2}, {"귀여운": 2}),
]
COMPANION_POOL = {
    "연인": [
        ab([("기념일 데이트라면?", ("🕯️", "둘만의 차분한 시간"), ("🎈", "아기자기한 이벤트")),
            ("데이트 중 대화가 더 잘 되는 곳은?", ("🤫", "잔잔하고 조용한 곳"), ("🎶", "활기차고 재밌는 곳")),
            ("오늘 데이트 분위기는?", ("🌙", "차분하고 로맨틱하게"), ("🎡", "설레고 신나게"))],
           {"조용한": 2, "관람": 1}, {"귀여운": 1, "체험": 1}),
        ab([("커플로 남기고 싶은 건?", ("📸", "둘이 찍은 인생네컷"), ("💍", "커플 키링 맞추기")),
            ("100일 기념으로 남긴다면?", ("🎞️", "추억 사진 한가득"), ("🎁", "커플 아이템 하나")),
            ("데이트 끝, 손에 남는 건?", ("🤳", "서로 찍어 준 사진"), ("🧸", "둘이 고른 소품"))],
           {"사진": 2}, {"굿즈": 1, "귀여운": 1}),
        ab([("커플 데이트로 더 끌리는 건?", ("🏺", "같이 만드는 커플 공방"), ("🖼️", "나란히 걷는 전시")),
            ("서로를 더 알게 되는 건?", ("🛠️", "함께 무언가 만들기"), ("💬", "같은 작품 보고 이야기하기")),
            ("기념일 선물을 준다면?", ("💍", "직접 만든 커플 반지"), ("🎟️", "같이 보는 전시 티켓"))],
           {"체험": 2}, {"관람": 2}),
        ab([("데이트 장소로 더 설레는 곳은?", ("✨", "요즘 SNS에서 핫한 곳"), ("🕰️", "추억 돋는 레트로 감성")),
            ("커플 사진 콘셉트는?", ("💫", "트렌디한 화보 느낌"), ("🎞️", "옛날 영화 같은 느낌")),
            ("오늘 데이트룩은?", ("🧥", "힙하게 맞춘 시밀러룩"), ("👗", "클래식한 빈티지룩"))],
           {"트렌디": 2, "사진": 1}, {"레트로": 2}),
        ab([("우리에게 어울리는 장소는?", ("🎨", "감성 가득한 갤러리"), ("🍓", "아기자기한 캐릭터 팝업")),
            ("둘이 같이 보고 싶은 건?", ("🌌", "몽환적인 미디어아트"), ("🐻", "귀여운 캐릭터 전시")),
            ("커플 프사로 쓰고 싶은 건?", ("🖼️", "작품 앞 실루엣 사진"), ("🐰", "귀여운 캐릭터 옆 사진"))],
           {"예술적": 2}, {"귀여운": 2}),
    ],
    "친구": [
        ab([("친구랑 놀 때 우리는?", ("🎉", "시끌벅적 텐션 업"), ("☕", "수다 떨며 느긋하게")),
            ("오랜만에 만난 친구와?", ("🎢", "신나게 이것저것"), ("🌿", "천천히 걸으며 이야기")),
            ("단톡방 투표! 오늘은?", ("🔥", "무조건 핫플"), ("🍃", "조용한 데서 여유롭게"))],
           {"체험": 1, "트렌디": 1}, {"조용한": 1, "관람": 1}),
        ab([("친구랑 꼭 남기는 건?", ("📸", "우정 네컷 사진"), ("🎁", "똑같이 산 굿즈")),
            ("우정템을 고른다면?", ("🤳", "단체 셀카 한가득"), ("🔑", "우정 키링")),
            ("친구랑 다녀온 증거는?", ("📷", "단톡방에 올린 사진"), ("🛍️", "서로 사 준 기념품"))],
           {"사진": 2}, {"굿즈": 2}),
        ab([("친구랑 하고 싶은 건?", ("🎨", "같이 만들기 대결"), ("👀", "같이 구경하며 수다")),
            ("승부욕 발동?", ("🏆", "누가 더 잘 만드나 겨뤄 보기"), ("🙅", "그냥 편하게 구경")),
            ("친구 생일 선물이라면?", ("🕯️", "직접 만든 캔들"), ("🎟️", "같이 갈 전시 티켓"))],
           {"체험": 2}, {"관람": 1, "사진": 1}),
        ab([("친구랑 가는 곳은?", ("✨", "요즘 새로 연 팝업"), ("📼", "추억의 레트로 감성")),
            ("우정 사진 콘셉트는?", ("😎", "힙하고 트렌디하게"), ("🎞️", "옛날 교복 감성으로")),
            ("친구가 추천한다면?", ("🔥", "다들 가는 유명한 곳"), ("🏮", "오래된 골목 노포 감성"))],
           {"트렌디": 2}, {"레트로": 2}),
        ab([("친구랑 돌아다니다 먼저 사는 건?", ("🍡", "길거리 간식"), ("🧸", "귀여운 캐릭터 굿즈")),
            ("팝업에서 내 손에 든 건?", ("🧋", "한정 음료"), ("🐥", "귀여운 인형")),
            ("친구랑 나눠 갖고 싶은 건?", ("🍪", "맛있는 간식"), ("🎀", "귀여운 소품"))],
           {"음식": 2}, {"귀여운": 1, "굿즈": 1}),
    ],
    "가족": [
        ab([("가족과 함께라면?", ("🏺", "다 같이 만드는 체험"), ("🖼️", "함께 둘러보는 전시")),
            ("온 가족이 즐기려면?", ("🎨", "손으로 직접 해 보기"), ("👀", "신기한 거 구경하기")),
            ("가족 추억으로 남길 건?", ("🕯️", "같이 만든 작품"), ("🎟️", "같이 본 전시 티켓"))],
           {"체험": 2}, {"관람": 2}),
        ab([("부모님과 함께라면?", ("🌿", "여유롭고 편안하게"), ("🎉", "색다르고 신나게")),
            ("가족 나들이 속도는?", ("🐢", "쉬엄쉬엄 천천히"), ("🐇", "알차게 이곳저곳")),
            ("주말 가족 외출은?", ("🛋️", "붐비지 않는 곳에서 편하게"), ("🎡", "볼거리 많은 곳에서 신나게"))],
           {"조용한": 2}, {"체험": 1, "트렌디": 1}),
        ab([("부모님이 더 좋아하실 곳은?", ("📻", "옛 추억이 떠오르는 곳"), ("✨", "요즘 유행하는 곳")),
            ("가족사진 배경은?", ("🏮", "정겨운 옛날 골목"), ("🏙️", "세련된 요즘 공간")),
            ("온 가족 대화 주제는?", ("🎞️", "그때 그 시절 이야기"), ("📱", "요즘 뜨는 이야기"))],
           {"레트로": 2}, {"트렌디": 2}),
        ab([("가족 나들이에서 빠질 수 없는 건?", ("📸", "다 같이 찍는 가족사진"), ("🍱", "다 같이 먹는 맛있는 것")),
            ("집에 와서 더 이야기하는 건?", ("🖼️", "그날 찍은 사진"), ("😋", "그날 먹은 음식")),
            ("단톡방에 올릴 건?", ("📷", "가족 단체 사진"), ("🍰", "맛있게 먹은 간식 사진"))],
           {"사진": 2}, {"음식": 2}),
        ab([("가족이 함께 보기 좋은 건?", ("🐻", "귀여운 캐릭터 전시"), ("🎨", "멋진 미술 작품")),
            ("가족 선물로 사 온다면?", ("🧸", "귀여운 인형"), ("🖼️", "작품 엽서 세트")),
            ("아이 눈높이 vs 어른 취향?", ("🎈", "알록달록 귀여운 곳"), ("🖌️", "차분하고 예술적인 곳"))],
           {"귀여운": 2}, {"예술적": 2}),
    ],
    "혼자": [
        ab([("혼자만의 시간, 원하는 건?", ("🌿", "조용히 생각 정리"), ("⚡", "새로운 자극 받기")),
            ("혼자 나온 오늘은?", ("🎧", "이어폰 끼고 천천히"), ("🏃", "이곳저곳 부지런히")),
            ("오늘 나에게 필요한 건?", ("🛋️", "푹 쉬는 시간"), ("🎢", "두근거리는 설렘"))],
           {"조용한": 2, "관람": 1}, {"체험": 1, "트렌디": 1}),
        ab([("혼자 가기 좋은 곳은?", ("🖼️", "조용한 전시"), ("🏺", "원데이 클래스")),
            ("나를 위한 시간이라면?", ("🎨", "작품 보며 영감 받기"), ("🛠️", "새로운 거 배워 보기")),
            ("혼자서 더 집중되는 건?", ("👀", "작품 감상"), ("✂️", "손으로 만들기"))],
           {"관람": 2, "예술적": 1}, {"체험": 2}),
        ab([("혼자 다닐 때 남기는 건?", ("📷", "감성 사진"), ("🎁", "나에게 주는 선물")),
            ("나를 위한 기념품은?", ("🤳", "오늘의 셀카"), ("🛍️", "마음에 쏙 든 소품")),
            ("오늘 일기에 붙일 건?", ("🎞️", "직접 찍은 사진"), ("🎫", "티켓이랑 스티커"))],
           {"사진": 2}, {"굿즈": 2}),
        ab([("혼자 걷고 싶은 곳은?", ("🏮", "오래된 골목"), ("🏙️", "새로 생긴 거리")),
            ("혼자 듣는 플레이리스트는?", ("📀", "옛날 노래"), ("🎧", "최신 노래")),
            ("혼자 들르는 가게는?", ("🕰️", "빈티지 숍"), ("✨", "신상 팝업"))],
           {"레트로": 2}, {"트렌디": 2}),
        ab([("나에게 주는 선물은?", ("🖼️", "마음에 드는 아트 프린트"), ("🧸", "귀여운 인형")),
            ("오늘 기분 전환은?", ("🌌", "몽환적인 작품 보기"), ("🐰", "귀여운 거 보며 힐링")),
            ("내 방에 들이고 싶은 건?", ("🪴", "감성 오브제"), ("🎀", "귀여운 소품"))],
           {"예술적": 2}, {"귀여운": 2}),
    ],
}
# 누구랑에 어울리는 곳: 이름·소개글에 이 낱말이 있으면 추천 점수에 가산 (소개글 비교만으로는 잘 안 드러나서)
COMPANION_BOOST = {"연인": r"커플|연인|데이트|반지|향수", "친구": r"친구|우정|함께", "가족": r"가족|어린이|아이와|체험장",
                   "혼자": r"혼자|나만의"}
QUIZ_LEN = 7       # 한 번에 보여 줄 질문 수
COMPANION_N = 4    # 그중 누구랑에 맞춘 전용 질문 수 (나머지는 공통 질문)


def new_quiz(companion):
    """누구랑에 맞춘 전용 주제 4개 + 공통 주제 3개를 무작위로 뽑아 말투 하나씩 고르고, 순서와 A·B 자리를 섞는다."""
    own = COMPANION_POOL.get(companion, [])
    topics = random.sample(own, min(COMPANION_N, len(own)))
    topics += random.sample(QUESTION_POOL, QUIZ_LEN - len(topics))
    random.shuffle(topics)
    qs = [random.choice(variants) for variants in topics]
    return [q if random.random() < 0.5 else {"q": q["q"], "a": q["b"], "b": q["a"]} for q in qs]
LOADING_SEC = 2.2  # '찾아보는 중이에요' 화면을 보여 주는 시간
INTRO_SEC = 1.5    # 첫 화면을 보여 준 뒤 저절로 기본 정보로 넘어가는 시간 (CSS splash 애니메이션 길이와 같게)

CSS_B = """
<style>
.hero.big { padding: 12vh 16px 34px; }
/* 첫 화면: 스르륵 나타남 → 기본 정보 카드가 아래에서 스르륵 올라옴.
   (사라지는 효과는 넣지 않음: 첫 접속에 데이터 읽기가 길어지면 빈 화면이 보일 수 있어서) */
.splash { animation: splash .6s ease-out both; }
@keyframes splash { from { opacity: 0; transform: translateY(18px); filter: blur(6px); } to { opacity: 1; transform: none; filter: none; } }
.st-key-basics, .bhead { animation: fadeup .7s ease-out both; }
@keyframes fadeup { from { opacity: 0; transform: translateY(24px); } to { opacity: 1; transform: none; } }
.bhead { text-align: center; color: var(--blue); font-weight: 700; font-size: 1.1rem; margin: 0 0 18px; }
.bhead.left { text-align: left; margin: 6px 0 0; }
.qtitle { font-size: 1.5rem; font-weight: 700; letter-spacing: -0.02em; margin: 4px 0 14px; color: var(--ink); }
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

# 첫 화면 그림: 점선 데이트 길 위에 전시 액자 · 팝업 쇼핑백 · 공방 꽃병, 사이사이 떠다니는 하트와 반짝이
HEART = "M0 4C0 0-6 0-6 4C-6 7-2 9 0 11C2 9 6 7 6 4C6 0 0 0 0 4Z"
STAR = "M0-6L1.5-1.5L6 0L1.5 1.5L0 6L-1.5 1.5L-6 0L-1.5-1.5Z"
# 그림 조각 (첫 화면 그림과 '어디 갈까요?' 카드가 함께 쓴다)
DRAW_EXHIBIT = (  # 전시: 액자
    '<path d="M80 36L92 25L104 36" stroke="#B08A5B" stroke-width="1.5"/>'
    '<rect x="68" y="36" width="48" height="40" rx="4" fill="#fff" stroke="#B76E79" stroke-width="2"/>'
    '<rect x="74" y="42" width="36" height="28" rx="2" fill="#FBF0EE"/>'
    '<path d="M74 70L86 56L93 63L102 52L110 70Z" fill="#F6DDE1" stroke="#B76E79" stroke-width="1.5"/>'
    '<circle cx="101" cy="48" r="3" fill="#B08A5B"/>')
DRAW_POPUP = (  # 팝업: 하트 쇼핑백
    '<path d="M251 58C251 43 273 43 273 58" stroke="#B08A5B" stroke-width="2"/>'
    '<path d="M238 58H286L282 100H242Z" fill="#fff" stroke="#B76E79" stroke-width="2"/>'
    f'<path transform="translate(262 70) scale(1.3)" d="{HEART}" fill="#B76E79"/>')
DRAW_WORKSHOP = (  # 공방: 꽃 꽂은 도자기
    '<path d="M440 44C440 32 436 24 429 19" stroke="#B08A5B" stroke-width="1.5"/>'
    '<path d="M437 32C431 31 428 27 428 27C433 26 436 29 437 32Z" fill="#F1E4D3" stroke="#B08A5B" stroke-width="1"/>'
    '<circle cx="428" cy="17" r="4" fill="#F6DDE1" stroke="#B76E79" stroke-width="1.5"/>'
    '<path d="M433 44H447M435 44C435 54 422 58 422 76C422 92 432 100 440 100C448 100 458 92 458 76C458 58 445 54 445 44" fill="#fff" stroke="#B76E79" stroke-width="2"/>'
    '<path d="M425 74C431 70 435 78 441 74S451 70 455 74" stroke="#B08A5B" stroke-width="1.5"/>')
SVG_OPEN = '<svg xmlns="http://www.w3.org/2000/svg" fill="none" stroke-linecap="round" stroke-linejoin="round" '
SCENE_SVG = (
    SVG_OPEN + 'class="scene" viewBox="0 0 520 130">'
    '<path class="road" d="M10 114C90 126 160 98 262 112S440 126 510 104" stroke="#B08A5B" stroke-width="2" stroke-dasharray="1 8"/>'
    f'<g class="item i1">{DRAW_EXHIBIT}</g><g class="item i2">{DRAW_POPUP}</g><g class="item i3">{DRAW_WORKSHOP}</g>'
    # 떠다니는 하트 · 반짝이
    f'<g transform="translate(172 52)"><path class="fl f1" d="{HEART}" fill="#B76E79" opacity=".55"/></g>'
    f'<g transform="translate(352 44) scale(.8)"><path class="fl f2" d="{HEART}" fill="#B76E79" opacity=".4"/></g>'
    f'<g transform="translate(196 28) scale(.55)"><path class="fl f3" d="{HEART}" fill="#B08A5B" opacity=".5"/></g>'
    f'<g transform="translate(36 56)"><path class="tw t1" d="{STAR}" fill="#B08A5B" opacity=".6"/></g>'
    f'<g transform="translate(488 38) scale(.8)"><path class="tw t2" d="{STAR}" fill="#B08A5B" opacity=".6"/></g>'
    f'<g transform="translate(330 92) scale(.6)"><path class="tw t3" d="{STAR}" fill="#B76E79" opacity=".5"/></g>'
    '</svg>')

# '어디 갈까요?' 그림 카드: 종류별 버튼 key, 그림(필요한 부분만 잘라 보이게 viewBox), 고른 카드 꾸밈
TYPE_KEY = {"팝업": "type_popup", "전시": "type_exhibit", "공방": "type_workshop"}
TYPE_DRAW = {"팝업": (DRAW_POPUP, "230 38 64 66"), "전시": (DRAW_EXHIBIT, "60 20 64 64"),
             "공방": (DRAW_WORKSHOP, "408 10 64 94")}


def type_icon_css(t):
    draw, box = TYPE_DRAW[t]
    svg = SVG_OPEN + 'viewBox="' + box + '">' + draw + "</svg>"
    return ".st-key-" + TYPE_KEY[t] + ' button::before { background-image: url("data:image/svg+xml,' + quote(svg) + '"); }\n'


TYPE_CARD_CSS = "".join(type_icon_css(t) for t in TYPE_DRAW)

CSS_ROSE = """
<style>
/* ── B버전 디자인: 로제 & 샴페인 (크림 배경 + 로즈 핑크 + 샴페인 골드, 제목은 명조체) ──
   A버전 색(애플 파랑)은 위 CSS에 그대로 두고, 여기서 B 화면만 덮어쓴다 */
@import url('https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=Playfair+Display:ital,wght@1,600&display=swap');
:root { --ink: #4A2530; --gray: #8A6F74; --fill: #F6ECEA; --line: #EADBD8; --blue: #B76E79;
        --rose: #B76E79; --rose-dark: #A15C67; --rose-soft: #F6DDE1; --gold: #B08A5B; --gold-soft: #F1E4D3;
        --serif: 'Gowun Batang', serif; --shadow: 0 2px 14px rgba(183,110,121,.13); }
.stApp { background: #FBF5F2; }
header[data-testid="stHeader"] { background: rgba(251,245,242,.75); }

/* 첫 화면: 화면 한가운데에, 뒤에 은은한 로즈·샴페인 빛 */
.hero.big { min-height: 76vh; display: flex; flex-direction: column; justify-content: center; align-items: center;
            padding: 0 16px; position: relative; }
.hero.big::before { content: ""; position: absolute; inset: 8% 18%; z-index: -1; filter: blur(60px); opacity: .75;
  background: radial-gradient(circle at 30% 40%, #F6DDE1 0, transparent 55%),
              radial-gradient(circle at 70% 60%, #F1E4D3 0, transparent 55%); }
.hero .heart { color: var(--rose); font-size: 1.3rem; margin-bottom: 10px; opacity: .8; }
.hero .eyebrow { color: var(--rose); font-weight: 700; font-size: .85rem; letter-spacing: .22em; margin-bottom: 14px; }
.hero h1 { font-family: var(--serif); font-weight: 700; color: var(--ink); font-size: 3.6rem; line-height: 1.25; letter-spacing: -0.02em; }
.hero h1 em { font-style: normal; color: var(--rose); }
.hero p { color: var(--gray); font-size: 1.15rem; line-height: 1.7; margin-top: 18px; }
/* 첫 화면 그림: 액자·쇼핑백·꽃병이 차례로 톡톡 나타나고, 하트는 둥실, 반짝이는 반짝 */
.hero .scene { width: min(480px, 88vw); margin-top: 26px; overflow: visible; }
.scene .item { animation: pop .55s cubic-bezier(.3,1.4,.5,1) both; transform-box: fill-box; transform-origin: center bottom; }
.scene .i1 { animation-delay: .15s; } .scene .i2 { animation-delay: .3s; } .scene .i3 { animation-delay: .45s; }
@keyframes pop { from { opacity: 0; transform: translateY(10px) scale(.8); } to { opacity: 1; transform: none; } }
.scene .fl { animation: float 2.6s ease-in-out infinite; } .scene .f2 { animation-delay: -.9s; } .scene .f3 { animation-delay: -1.7s; }
@keyframes float { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-7px); } }
.scene .tw { animation: twinkle 1.8s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }
.scene .t2 { animation-delay: -.6s; } .scene .t3 { animation-delay: -1.2s; }
@keyframes twinkle { 0%, 100% { transform: scale(.7); opacity: .35; } 50% { transform: scale(1.1); opacity: .9; } }
/* 화면 네 귀퉁이에 은은한 하트·반짝이 */
.hero .deco { position: absolute; color: var(--rose); opacity: .25; font-size: 1.6rem; animation: float 3.2s ease-in-out infinite; }
.hero .deco.d1 { top: 12%; left: 14%; } .hero .deco.d2 { top: 18%; right: 15%; color: var(--gold); font-size: 1.2rem; animation-delay: -1s; }
.hero .deco.d3 { bottom: 16%; left: 20%; color: var(--gold); font-size: 1.1rem; animation-delay: -2s; }
.hero .deco.d4 { bottom: 12%; right: 18%; font-size: 1.9rem; animation-delay: -.5s; }

/* 머리글·제목은 명조체 */
.bhead { color: var(--rose); font-family: var(--serif); font-size: 1.25rem; }
.qtitle { font-family: var(--serif); color: var(--ink); }
.st-key-basics { box-shadow: var(--shadow); }

/* 버튼: 주 버튼은 로즈 */
.stButton button[kind="primary"], .stFormSubmitButton button { background: var(--rose); color: #fff; }
.stButton button[kind="primary"]:hover, .stFormSubmitButton button:hover { background: var(--rose-dark); color: #fff; }
.stButton button:hover { background: #F0E1DE; }
/* 고르는 알약(어디·누구랑)과 지역 태그도 로즈 */
[data-testid="stBaseButton-pillsActive"] { background: var(--rose) !important; border-color: var(--rose) !important; color: #fff !important; }
[data-testid="stBaseButton-pills"] { background: #fff !important; border-color: var(--line) !important; color: var(--gray) !important; }
span[data-baseweb="tag"] { background: var(--rose) !important; }

/* 질문 화면 */
.progress i { background: var(--line); }
.progress i.on { background: var(--rose); }
.qbox { font-family: var(--serif); color: var(--ink); box-shadow: var(--shadow); }
.st-key-pick_a button, .st-key-pick_b button { box-shadow: var(--shadow); color: var(--ink); }
.st-key-pick_a button { background: linear-gradient(160deg, #F6DDE1, #fff 75%); }
.st-key-pick_b button { background: linear-gradient(160deg, #F1E4D3, #fff 75%); }
.st-key-pick_a button:hover { background: linear-gradient(160deg, #F0CBD2, #fff 78%); }
.st-key-pick_b button:hover { background: linear-gradient(160deg, #EAD7BE, #fff 78%); }
.st-key-pick_a button:hover, .st-key-pick_b button:hover { box-shadow: 0 12px 30px rgba(183,110,121,.2); }
.st-key-pick_a button::before, .st-key-pick_b button::before { font-family: 'Playfair Display', serif; font-style: italic; font-weight: 600; }
.st-key-pick_a button::before { color: var(--rose); }
.st-key-pick_b button::before { color: var(--gold); }
.loading { color: var(--ink); }
.loading b { font-family: var(--serif); }

/* 결과 화면 */
div[data-testid="stVerticalBlockBorderWrapper"], div[data-testid="stForm"], .swstat div { box-shadow: var(--shadow); }
div[data-testid="stVerticalBlockBorderWrapper"]:hover { box-shadow: 0 10px 30px rgba(183,110,121,.18); }
.st-key-view [role="radiogroup"] { background: #F0E4E1; }
.taste { background: linear-gradient(135deg, #4A2530, #6B3A47); }
.taste small { color: #D9B9BF; }
.taste b { background: linear-gradient(90deg, #F6C9D1, #EBD3AE); -webkit-background-clip: text; background-clip: text; color: transparent;
           font-family: var(--serif); }
.title { font-family: var(--serif); }
.rank { background: var(--rose); }
.chip.new { background: var(--rose-soft); color: var(--rose-dark); }
.chip.soon { background: #B23A48; }
.reason { background: #FBF0EE; }
.noimg { background: linear-gradient(135deg, #FBF0EE, #F1E4D3); }
/* '어디 갈까요?' 그림 카드 3장 (칸 전체가 버튼. 고른 카드 꾸밈은 기본 정보 화면에서 그때그때 넣는다) */
.flabel { font-size: 14px; color: var(--ink); margin: 2px 0 8px; }
.flabel small { color: var(--gray); }
.st-key-types [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
.st-key-types [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }
.st-key-types button { height: 132px; border-radius: 18px; background: #fff !important; border: 1.5px solid var(--line) !important;
  display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 8px; position: relative;
  color: var(--gray) !important; font-weight: 700; transition: transform .2s, box-shadow .2s, border-color .2s, background .2s; }
.st-key-types button p { font-family: var(--serif); font-size: 1.02rem; }
.st-key-types button::before { content: ""; width: 62px; height: 62px; display: block; background: center / contain no-repeat;
  filter: grayscale(.7); opacity: .55; transition: filter .2s, opacity .2s, transform .2s; }
.st-key-types button:hover { border-color: var(--rose) !important; transform: translateY(-3px); box-shadow: var(--shadow); }
.st-key-types button:hover::before { filter: none; opacity: 1; transform: scale(1.06); }
@media (max-width: 640px) { .hero h1 { font-size: 2.3rem; } .hero p { font-size: 1rem; } .hero.big { min-height: 70vh; }
  .st-key-types button { height: 112px; } .st-key-types button::before { width: 48px; height: 48px; } }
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


@st.cache_resource(show_spinner=False)  # 첫 화면이 떠 있는 동안 읽으므로 따로 안내 문구를 띄우지 않는다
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
  if ({path} && pts.length > 1) L.polyline(pts.map(p => [p.lat, p.lon]), {{ color: "#B76E79", weight: 4, opacity: .7 }}).addTo(map);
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


def match_pct(score):
    """상대 점수(0 근처가 보통, 1 이상이면 아주 잘 맞음)를 보기 쉬운 50~99%로"""
    return max(50, min(99, round(100 / (1 + exp(-2.2 * score)))))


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
            + f'<div class="reason">💡 {escape(reason_text(best))} <small>(취향 일치 {match_pct(score)}%)</small></div>'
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
.chip.new { background: #F6DDE1; color: #A15C67; font-weight: 600; }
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
                            disliked=fb["disliked"], exclude=fb["liked"] | fb["disliked"], diverse=False,
                            relative=True)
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
                html += '<div class="tlabel">반응으로 알아낸 취향</div>' + taste_bars(like_side, "#B76E79")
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
st.markdown(CSS + CSS_B + CSS_ROSE, unsafe_allow_html=True)



def get_data():
    return load_data(tuple(f.stat().st_mtime if f.exists() else 0
                           for f in (rec.PLACES_FILE, rec.WORKSHOP_FILE, rec.VECS_FILE)))


ss = st.session_state
ss.setdefault("feedback", {"liked": set(), "disliked": set()})
ss.setdefault("stage", "intro")   # intro → basics → quiz → loading → result
ss.setdefault("picks", [])        # 취향 질문마다 고른 쪽 ("a"/"b")
ss.setdefault("quiz", new_quiz(ss.get("b_with", "친구")))  # 이번에 보여 줄 질문 7개 (기본 정보에서 다음으로 누를 때마다 새로)
ss.setdefault("answers", None)


def go(stage):
    ss.stage = stage
    st.rerun()


def mini_header():
    st.markdown('<div class="bhead">MoodMatch</div>', unsafe_allow_html=True)


def build_answers():
    """기본 정보 + 취향 질문 답을 추천 계산이 받는 형식으로 바꾼다.
    weights: 고른 쪽 보기는 +점수, 안 고른 쪽 보기는 -점수의 절반 (안 끌린 쪽과 비슷한 곳은 내려가게).
    activity_rank·mood_rank: 고른 쪽 점수 높은 순 1~3순위 (취향 유형 카드에 보여 줄 것)."""
    score, weights = {}, {}
    for q, side in zip(ss.quiz, ss.picks):
        other = "b" if side == "a" else "a"
        for opt, w in q[side][2].items():
            score[opt] = score.get(opt, 0) + w
            weights[opt] = weights.get(opt, 0) + w
        for opt, w in q[other][2].items():
            weights[opt] = weights.get(opt, 0) - 0.5 * w
    weights[ss.b_with] = weights.get(ss.b_with, 0) + 2  # 누구랑
    rank = lambda opts: [o for o in sorted(opts, key=lambda o: -score.get(o, 0)) if score.get(o, 0) > 0][:3]
    return {"types": ss.b_types, "activity_rank": rank(ACTIVITIES) or ["관람"], "mood_rank": rank(MOODS) or ["트렌디"],
            "with": ss.b_with, "date": ss.b_date.isoformat(), "regions": ss.b_regions or None, "budget": 10**9,
            "weights": weights, "boost": (COMPANION_BOOST[ss.b_with], 0.5)}


# ① 시작 화면 (버튼 없이 몇 초 뒤 저절로 다음 화면으로)
if ss.stage == "intro":
    st.markdown('<div class="hero big splash"><div class="heart">♡</div><div class="eyebrow">MOODMATCH</div>'
                '<h1>오늘, 우리 둘에게<br><em>꼭 맞는</em> 곳</h1>'
                '<p>지금 갈 수 있는 서울의 팝업·전시·공방 중에서<br>둘의 취향에 딱 맞는 곳을 찾아 드려요.</p>'
                + SCENE_SVG +
                '<span class="deco d1">♡</span><span class="deco d2">✦</span><span class="deco d3">✦</span>'
                '<span class="deco d4">♡</span></div>', unsafe_allow_html=True)
    # 첫 화면을 먼저 띄우고, 보여 주는 동안 데이터를 미리 읽는다 (기다리는 시간이 더해지지 않고 겹치게)
    t0 = time.time()
    get_data()
    time.sleep(max(0.0, INTRO_SEC - (time.time() - t0)))
    go("basics")

model, places, place_vecs = get_data()  # 첫 화면에서 이미 읽어 두어 여기서는 바로 끝난다


# ② 기본 정보: 어디 · 누구랑 · 언제 · 지역(선택)
if ss.stage == "basics":
    mini_header()
    _, mid, _ = st.columns([1, 2.2, 1])
    with mid, st.container(border=True, key="basics"):
        st.markdown('<div class="qtitle">먼저 몇 가지만 알려 주세요</div>', unsafe_allow_html=True)
        count = {t: sum(p["type"] == t for p in places) for t in TYPES}
        st.markdown('<div class="flabel">1. 어디 갈까요? <small>(여러 개 고를 수 있어요)</small></div>',
                    unsafe_allow_html=True)
        sel = ss.setdefault("b_types_sel", list(ss.get("b_types", TYPES)))
        with st.container(key="types"):
            for col, t in zip(st.columns(3, gap="small"), TYPES):
                if col.button(t + ("" if count[t] else " (준비 중)"), key=TYPE_KEY[t], use_container_width=True):
                    sel.remove(t) if t in sel else sel.append(t)
        types = [t for t in TYPES if t in sel]
        # 카드 그림(TYPE_CARD_CSS) + 고른 카드만 로즈 테두리·분홍 바탕·오른쪽 위 ✓
        on = ", ".join(f".st-key-{TYPE_KEY[t]} button" for t in types)
        st.markdown(f"<style>{TYPE_CARD_CSS}" + (
            f"{on} {{ border: 2px solid var(--rose) !important; color: var(--ink) !important;"
            " background: linear-gradient(160deg, #F6DDE1, #fff 80%) !important; box-shadow: 0 6px 20px rgba(183,110,121,.18); }"
            + ", ".join(f".st-key-{TYPE_KEY[t]} button::before" for t in types) + " { filter: none; opacity: 1; }"
            + ", ".join(f".st-key-{TYPE_KEY[t]} button::after" for t in types)
            + ' { content: "✓"; position: absolute; top: 9px; right: 11px; width: 21px; height: 21px; border-radius: 50%;'
              " background: var(--rose); color: #fff; font-size: .72rem; line-height: 21px; text-align: center; }"
            if types else "") + "</style>", unsafe_allow_html=True)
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
                ss.picks, ss.quiz = [], new_quiz(with_)  # 할 때마다, 누구랑에 맞춘 새 질문지
                go("quiz")
        if st.button("← 처음으로", key="back_intro"):
            go("intro")

# ③ 취향 알아보기: 위에 질문, 아래 큰 A / B 칸 (칸 전체가 버튼)
elif ss.stage == "quiz":
    mini_header()
    i = len(ss.picks)
    q = ss.quiz[i]
    _, mid, _ = st.columns([1, 2.6, 1])
    with mid, st.container(key="quiz"):
        dots = "".join(f'<i class="{"on" if k <= i else ""}"></i>' for k in range(QUIZ_LEN))
        st.markdown(f'<div class="progress">{dots}<span>{i + 1} / {QUIZ_LEN}</span></div>'
                    f'<div class="qbox">{escape(q["q"])}</div>', unsafe_allow_html=True)
        ca, cb = st.columns(2, gap="medium")
        if ca.button(f'{q["a"][0]}  {q["a"][1]}', key="pick_a", use_container_width=True):
            ss.picks.append("a")
            go("loading" if len(ss.picks) == QUIZ_LEN else "quiz")
        if cb.button(f'{q["b"][0]}  {q["b"][1]}', key="pick_b", use_container_width=True):
            ss.picks.append("b")
            go("loading" if len(ss.picks) == QUIZ_LEN else "quiz")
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
                           liked=ss.get("liked_at_submit", set()), disliked=fb["disliked"], relative=True)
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

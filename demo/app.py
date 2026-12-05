"""MoodMatch 웹 첫 주소(/): 바로 B버전(demo/pages/b.py, 주소 /b)으로 넘긴다.
예전 A버전 화면은 git 태그 'A버전'에 남아 있다.

실행: streamlit run demo/app.py
"""
import streamlit as st

st.switch_page("pages/b.py")

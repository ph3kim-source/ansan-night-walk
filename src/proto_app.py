# -*- coding: utf-8 -*-
"""
3안 담당자 화면 — 안산 밤길 (임의값 인벤토리 데이터 · 실데이터 판은 시연_실데이터.bat)
실행:  python -m streamlit run src/proto_app.py
준비:  python src/synth_inventory.py  →  python src/ingest_inventory.py   (한 번)

시민이 쓰는 화면은 웹 지도 앱(html/app — src/build_app.py, 수정사항 #24)으로 옮겼다. 이 앱은 담당자용이다:
보안등 대조 · 개선 우선 구간, 데이터 출처. 밤길 찾기 · 막차를 보던 '시민 화면 검토'는 #47 에서 시민 앱으로 모으고
../_보관/3안_시민화면검토_20261202 로 옮겼다(실데이터 경로 확인은 real_app — 밤길앱_실데이터.bat).
기존 src/app.py(근거·방법론 대시보드)와 별개다. 계산 코어(params·score·night_core)는 공유한다.
표현 규칙: CLAUDE.md 0절.
"""
import pathlib
import sys

import streamlit as st

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import proto_ui as UI

st.set_page_config(page_title="안산 밤길 · 담당자", page_icon="🌙", layout="wide")

pg = st.navigation({
    "담당자": [st.Page("proto_pages/lights.py", title="보안등 대조", icon="💡", default=True),
               st.Page("proto_pages/priority.py", title="개선 우선 구간", icon="🛠️")],
    "정보": [st.Page("proto_pages/sources.py", title="데이터 출처", icon="🧾")],
}, position="top")

UI.slot_picker()
st.sidebar.caption("시민이 쓰는 화면은 웹 지도 앱으로 따로 있습니다(밤길 · 막차 · 러닝) — "
                   "[ph3kim-source.github.io/ansan-night-walk](https://ph3kim-source.github.io/ansan-night-walk/) · "
                   "이 PC 에서는 html/밤길앱_열기.bat")
pg.run()

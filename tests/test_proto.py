# -*- coding: utf-8 -*-
"""시연 프로토타입 검증 — python -m pytest tests/test_proto.py -q
준비: python src/synth_inventory.py → python src/ingest_inventory.py
"""
import pathlib
import re
import sys

import numpy as np
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

PROTO_FILES = [SRC / "proto_app.py", SRC / "proto_ui.py"] + sorted((SRC / "proto_pages").glob("*.py"))
PAGES = ["proto_pages/lights.py", "proto_pages/priority.py", "proto_pages/sources.py"]   # 밤길 찾기 · 막차는 #47 에서 시민 앱으로(보관)


def test_no_forbidden_words():
    """CLAUDE.md 0절 — 화면 코드에 '안전'·'안심'이 없어야 한다."""
    hits = [(f.name, m) for f in PROTO_FILES for m in re.findall("안전|안심", f.read_text(encoding="utf-8"))]
    assert hits == []


def test_core_params_unchanged():
    import params as PM
    assert len(PM.P) == 15 and PM.summary() == {"A": 2, "B": 8, "C": 1, "X": 4}


def test_slot_night_of():
    import night_core as NC
    assert NC.slot_label(NC.slot_index(4, 1), long=True).startswith("금요일 밤 1시 (달력상 토요일")


@pytest.mark.parametrize("page", PAGES)
def test_pages_render(page):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(SRC / "proto_app.py"), default_timeout=600)
    at.run()                                           # 첫 화면 = 담당자 '보안등 대조'(#24)
    if page != "proto_pages/lights.py":
        at.switch_page(page).run()
    assert len(at.exception) == 0, [e.value for e in at.exception]


def test_slot_changes():
    """요일·시각을 바꿔도 깨지지 않고, 개선 우선 구간의 '돌아갈 길' 확인(경로 계산)이 돈다(#47 — 밤길 찾기 페이지 대신)."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(SRC / "proto_app.py"), default_timeout=600)
    at.run()
    at.switch_page("proto_pages/priority.py").run()
    at.button_group(key="dow").set_value("화").run()
    at.button_group(key="hour").set_value("새벽 1시").run()
    at.toggle(key="avoid").set_value(True).run()
    assert len(at.exception) == 0, [e.value for e in at.exception]


def test_anchor_locations_fusion(tmp_path, monkeypatch):
    """#44 — (블록, 앵커 업종)마다 같은 블록 경계 안 같은 업종 상가정보 가게 자리를 쓰고, 없으면 블록 중심 한 곳('이 구역 어딘가').
    다른 업종 가게 · 다른 블록 가게는 붙이지 않는다. 시간대 비율은 같은 (블록, 업종) 행 번호(at)로 이어진다. 실데이터 없이 도는 장난감 자료."""
    import geopandas as gpd
    import ingest_inventory as II
    from shapely.geometry import box
    x0, y0 = 940000.0, 1940000.0
    shapes = gpd.GeoDataFrame({"blk_cd": [1, 2]}, geometry=[box(x0, y0, x0 + 200, y0 + 200), box(x0 + 200, y0, x0 + 900, y0 + 200)],
                              crs=5179).set_index("blk_cd")
    cen = shapes.geometry.centroid
    ll = gpd.GeoSeries(cen, crs=5179).to_crs(4326)
    blocks = pd.DataFrame({"x": cen.x, "y": cen.y, "lon": ll.x, "lat": ll.y, "dong": ["가동", "나동"]}, index=shapes.index)
    pts = gpd.GeoSeries(gpd.points_from_xy([x0 + 50, x0 + 150, x0 + 850, x0 + 150], [y0 + 50, y0 + 150, y0 + 50, y0 + 400]), crs=5179).to_crs(4326)
    pd.DataFrame({"name": ["가", "나", "다", "라"], "biz": ["편의점", "주유소", "편의점", "편의점"], "dong": ["가동", "가동", "나동", "가동"],
                  "lon": pts.x, "lat": pts.y, "kind": "앵커"}).to_csv(tmp_path / "anchors.csv", index=False, encoding="utf-8-sig")
    monkeypatch.setattr(II, "PROC", tmp_path)
    idx = pd.MultiIndex.from_tuples([(1, "편의점"), (1, "주유소"), (2, "PC방"), (2, "편의점")], names=["blk_cd", "biz"])
    share = pd.DataFrame(np.tile(np.array([[.9], [.2], [.6], [.5]]), (1, 28)), index=idx)
    loc = II.anchor_locations(share, blocks, shapes).set_index(["blk_cd", "biz"])
    assert len(loc) == 4                                                      # '라'(블록 밖)는 어디에도 붙지 않는다
    assert loc.loc[(1, "편의점"), "names"] == "가(편의점)" and loc.loc[(1, "편의점"), "pos"] == "가게"
    assert loc.loc[(1, "주유소"), "names"] == "나(주유소)" and abs(loc.loc[(1, "주유소"), "x"] - (x0 + 150)) < 1e-3
    assert loc.loc[(2, "PC방"), "pos"] == "구역" and loc.loc[(2, "PC방"), "names"] == "PC방(이 구역 어딘가)"
    assert abs(loc.loc[(2, "PC방"), "x"] - cen.loc[2].x) < 1e-6                   # 같은 블록 편의점 '다'를 PC방 자리로 쓰지 않는다
    assert loc.loc[(2, "편의점"), "names"] == "다(편의점)"
    assert list(loc["at"]) == [0, 1, 2, 3]


def test_alpha_grid_matches_bisection():
    """α 격자(night_core) vs 이분탐색(route.plan) — 본체 데이터 30쌍에서 저활성 노출이 비슷해야 한다."""
    import night_core as NC, params as PM, route as RT, score as SC
    P = ROOT / "data" / "processed"
    c = pd.read_csv(P / "cells.csv", encoding="utf-8-sig")
    n = pd.read_csv(P / "nodes.csv", encoding="utf-8-sig")
    e = pd.read_csv(P / "edges.csv")
    act = SC.cell_score(c)[0][n["cell"].to_numpy()]
    ee = SC.edge_score(n, e, act)
    thr = SC.dark_threshold(ee, PM.DARK_Q.value)
    Gx, G = RT.build(n, ee), NC.NightGraph(n, e)
    rng = np.random.default_rng(7)
    D0 = D1 = D2 = 0.0
    k = 0
    while k < 30:
        s, t = (int(x) for x in rng.choice(len(n), 2, replace=False))
        if not 800 < np.hypot(n.x[s] - n.x[t], n.y[s] - n.y[t]) < 4000:
            continue
        r = RT.plan(Gx, s, t, PM.DETOUR.value, thr)
        b = G.choose(G.frontier(s, t, ee["act"].to_numpy(), thr), PM.DETOUR.value)
        assert b["len_m"] <= r["base"]["len_m"] * (1 + PM.DETOUR.value) + 1e-6
        D0, D1, D2, k = D0 + r["base"]["dark_m"], D1 + r["best"]["dark_m"], D2 + b["dark_m"], k + 1
    assert abs((D0 - D2) - (D0 - D1)) <= 0.15 * max(D0 - D1, 1)   # 감소량 차이 15% 이내

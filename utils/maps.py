"""Ortak 3D harita (Pydeck): rota yolları, duraklar, numaralar ve oklar. Afet modülündeki görünümle aynı stil."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st


def hex_rgb(c):
    if isinstance(c, (list, tuple)):
        return [int(v) for v in c][:3]
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def zoom_for(lats, lons, max_zoom=12.5) -> float:
    span = max(max(lats) - min(lats), max(lons) - min(lons), 0.02)
    return float(max(3.0, min(max_zoom, 8.2 - math.log2(span))))


# Pydeck TextLayer varsayılan olarak yalnızca ASCII karakterleri çizer; Türkçe harfler için açıkça verilir.
# Not: pydeck, katman parametrelerindeki düz metinleri JavaScript ifadesi sanıp "@@=" ile sarar. Gerçek bir metin
# vermek için değeri tırnak içine almak gerekir (pydeck tırnakları atar). Bu yüzden kümede ' ve " karakteri bulunmaz.
TR_CHARS = "".join(chr(i) for i in range(32, 127) if chr(i) not in "'\"\\") + "ÇĞİÖŞÜçğıöşüÂâÎîÛû·–—°×"
CHARSET_ARG = "'" + TR_CHARS + "'"


def route_deck(paths=(), points=(), arcs=(), pitch=40, bearing=0):
    """paths : [{coords:[(lat,lon)...], color, name, width}]
    points: [{lat, lon, label, color, name, radius}]   (radius: yaklaşık EKRAN pikseli)
    arcs  : [{src:(lat,lon), dst:(lat,lon), color, name}]"""
    lats, lons = [], []
    for p in paths:
        lats += [c[0] for c in p["coords"]]
        lons += [c[1] for c in p["coords"]]
    for a in arcs:
        lats += [a["src"][0], a["dst"][0]]
        lons += [a["src"][1], a["dst"][1]]
    for q in points:
        lats.append(float(q["lat"]))
        lons.append(float(q["lon"]))
    if not lats:
        lats, lons = [39.0], [35.0]
    zoom = zoom_for(lats, lons)
    lat_c = float(np.mean([min(lats), max(lats)]))
    lon_c = float(np.mean([min(lons), max(lons)]))
    # piksel -> metre dönüşümü (Web Mercator): birim sorunlarından bağımsız, her zoom'da tutarlı boyut
    m_per_px = 156543.03392 * math.cos(math.radians(lat_c)) / (2 ** zoom)

    layers = []
    if paths:
        rows = [{"path": [[float(lo), float(la)] for la, lo in p["coords"]],
                 "color": hex_rgb(p.get("color", "#00C896")) + [230], "name": p.get("name", ""),
                 "width": p.get("width", 4) * m_per_px} for p in paths]
        layers.append(pdk.Layer("PathLayer", data=pd.DataFrame(rows), get_path="path", get_color="color",
                                get_width="width", width_min_pixels=3, width_max_pixels=7, pickable=True))
    if arcs:
        rows = [{"source": [a["src"][1], a["src"][0]], "target": [a["dst"][1], a["dst"][0]],
                 "src": hex_rgb(a.get("src_color", "#00C896")) + [190],
                 "tgt": hex_rgb(a.get("color", "#FF4B4B")) + [230], "name": a.get("name", "")} for a in arcs]
        layers.append(pdk.Layer("ArcLayer", data=pd.DataFrame(rows), get_source_position="source",
                                get_target_position="target", get_source_color="src", get_target_color="tgt",
                                get_width=4, great_circle=True, pickable=True))
    if points:
        rows = [{"lon": float(q["lon"]), "lat": float(q["lat"]), "label": str(q.get("label", "")),
                 "color": hex_rgb(q.get("color", "#FFB020")) + [235], "name": q.get("name", q.get("label", "")),
                 "radius": float(q.get("radius", 9)) * m_per_px} for q in points]
        df = pd.DataFrame(rows)
        layers.append(pdk.Layer("ScatterplotLayer", data=df, get_position="[lon, lat]", get_fill_color="color",
                                get_radius="radius", radius_min_pixels=4, radius_max_pixels=18,
                                stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2,
                                pickable=True))
        lab = df[df["label"] != ""]
        if len(lab):
            layers.append(pdk.Layer("TextLayer", data=lab, get_position="[lon, lat]", get_text="label",
                                    get_size=14, get_color=[255, 255, 255, 255], get_pixel_offset=[0, -22],
                                    character_set=CHARSET_ARG, background=True,
                                    get_background_color=[14, 17, 23, 200]))
    view = pdk.ViewState(latitude=lat_c, longitude=lon_c, zoom=zoom, pitch=pitch, bearing=bearing)
    return pdk.Deck(layers=layers, initial_view_state=view, map_provider="carto", map_style="dark",
                    tooltip={"text": "{name}"})


def show_deck(deck, height=520):
    try:
        st.pydeck_chart(deck, use_container_width=True, height=height)
    except TypeError:  # eski streamlit sürümleri
        st.pydeck_chart(deck, use_container_width=True)

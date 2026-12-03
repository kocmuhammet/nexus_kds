"""Coğrafi yardımcılar: geocoding (Nominatim), mesafe matrisleri ve OSRM karayolu verisi.

Ağ hatalarında uygulama çökmez; Haversine tabanlı yedek hesaba düşer ve bunu kullanıcıya bildirir.
"""
from __future__ import annotations

import re
import time

import numpy as np
import requests
import streamlit as st

from utils.places import lookup, lookup_partial

UA = {"User-Agent": "NexusKDS-Akademik/2.0 (universite ders projesi)"}
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM = "https://router.project-osrm.org"
_COORD_RE = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def parse_places(text: str) -> list[str]:
    """Satır sonu veya ';' varsa onlarla, yoksa virgülle ayırır."""
    if not text:
        return []
    parts = re.split(r"[\n;]", text) if ("\n" in text or ";" in text) else text.split(",")
    return [p.strip() for p in parts if p.strip()]


@st.cache_data(show_spinner=False, ttl=86400)
def _geocode_remote(query: str):
    r = requests.get(NOMINATIM, params={"q": query, "format": "json", "limit": 1}, headers=UA, timeout=10)
    r.raise_for_status()
    data = r.json()
    time.sleep(1.0)  # Nominatim politikası: en fazla 1 istek/sn (yalnızca önbellek ıskalarında çalışır)
    if data:
        return float(data[0]["lat"]), float(data[0]["lon"])
    return None


def geocode(name: str):
    """(lat, lon) döndürür; bulunamazsa None. 'enlem, boylam' girilirse doğrudan kullanılır."""
    m = _COORD_RE.match(name or "")
    if m:
        return float(m.group(1)), float(m.group(2))
    hit = lookup(name)  # hazır veritabanı: hızlı, çevrimdışı çalışır, uyarı gerektirmez
    if hit:
        return hit
    for q in (f"{name}, Türkiye", name):
        try:
            res = _geocode_remote(q)
        except Exception:
            res = None
        if res:
            return res
    fb = lookup_partial(name)
    if fb:  # çevrimdışı yedek: kullanıcıya uyarı gösterilir (utils.ui.geo_notice)
        try:
            st.session_state.setdefault("_geo_fallback", [])
            if name not in st.session_state["_geo_fallback"]:
                st.session_state["_geo_fallback"].append(name)
        except Exception:
            pass
        return fb
    return None


def geocode_many(names: list[str]):
    found, missing = [], []
    for n in names:
        res = geocode(n)
        if res:
            found.append({"isim": n, "lat": res[0], "lon": res[1]})
        else:
            missing.append(n)
    return found, missing


def haversine_matrix(coords) -> np.ndarray:
    """coords: [(lat, lon), ...] -> km cinsinden kuş uçuşu mesafe matrisi."""
    arr = np.radians(np.asarray(coords, dtype=float))
    lat, lon = arr[:, 0][:, None], arr[:, 1][:, None]
    a = np.sin((lat - lat.T) / 2) ** 2 + np.cos(lat) * np.cos(lat.T) * np.sin((lon - lon.T) / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


@st.cache_data(show_spinner=False, ttl=3600)
def _osrm_table(coords: tuple):
    s = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    r = requests.get(f"{OSRM}/table/v1/driving/{s}", params={"annotations": "duration,distance"},
                     headers=UA, timeout=20)
    r.raise_for_status()
    j = r.json()
    if j.get("code") != "Ok":
        raise RuntimeError(j.get("code"))
    return j["durations"], j["distances"]


def route_matrices(coords, fallback_circuity=1.25, fallback_speed=70.0):
    """Karayolu mesafe (km) ve süre (saat) matrisleri. OSRM yoksa Haversine x katsayı ile yedeklenir.

    Dönüş: (dist_km, dur_h, kaynak_açıklaması, gerçek_veri_mi)
    """
    coords = [(float(a), float(b)) for a, b in coords]
    hav = haversine_matrix(coords)
    try:
        dur, dist = _osrm_table(tuple(coords))
        dur = np.array([[np.nan if v is None else v for v in row] for row in dur], float) / 3600.0
        dist = np.array([[np.nan if v is None else v for v in row] for row in dist], float) / 1000.0
        bad = np.isnan(dur) | np.isnan(dist)
        dist = np.where(bad, hav * fallback_circuity, dist)
        dur = np.where(bad, dist / fallback_speed, dur)
        return dist, dur, "OSRM (gerçek karayolu ağı)", True
    except Exception:
        dist = hav * fallback_circuity
        return dist, dist / fallback_speed, "Haversine × yol katsayısı (OSRM'ye ulaşılamadı)", False


@st.cache_data(show_spinner=False, ttl=3600)
def _osrm_route(coords: tuple):
    s = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    r = requests.get(f"{OSRM}/route/v1/driving/{s}", params={"overview": "full", "geometries": "geojson"},
                     headers=UA, timeout=20)
    r.raise_for_status()
    j = r.json()
    if j.get("code") != "Ok":
        raise RuntimeError(j.get("code"))
    rt = j["routes"][0]
    return rt["geometry"], rt["distance"] / 1000.0, rt["duration"] / 3600.0


def osrm_route(coords):
    """Sıralı noktalardan geçen karayolu geometrisi. Başarısızsa None."""
    try:
        g, km, h = _osrm_route(tuple((float(a), float(b)) for a, b in coords))
        return {"geometry": g, "km": km, "h": h}
    except Exception:
        return None

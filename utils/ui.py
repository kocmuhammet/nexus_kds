"""Ortak arayüz bileşenleri: tema, gezinme çubuğu, KPI'lar, AHP paneli, dışa aktarma."""
from __future__ import annotations

import base64
import io
from datetime import datetime
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from utils.mcdm import ahp, matrix_from_values

PRIMARY = "#00C896"
KIND = {"success": "#00C896", "info": "#3498DB", "warn": "#FFB020", "danger": "#FF4B4B"}

_ROOT_DIR = Path(__file__).resolve().parent.parent
_LOGO_PATHS = [
    _ROOT_DIR / "assets" / "nexus_logo.png",
    _ROOT_DIR / "assets" / "icon" / "nexus_logo.png",
    _ROOT_DIR / "assets" / "logo.png",
    _ROOT_DIR / "nexus_logo.png",
    _ROOT_DIR / "logo.png",
    _ROOT_DIR / "static" / "nexus_logo.png",
    _ROOT_DIR / "static" / "logo.png",
]

NAV = [
    ("app.py", "Ana Merkez", "🏠"),
    ("pages/1_Makro_Lojistik.py", "Şehirler Arası", "🚛"),
    ("pages/2_Sehir_Ici.py", "Şehir İçi", "📦"),
    ("pages/3_Afet_Lojistigi.py", "Afet (AFAD)", "🚨"),
    ("pages/4_Soguk_Zincir.py", "Soğuk Zincir", "❄️"),
    ("pages/6_Karsilastirma.py", "Karşılaştırma", "⚖️"),
    ("pages/5_Metodoloji.py", "Metodoloji", "📚"),
]

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family: 'Inter', sans-serif;}
[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarNav"],
[data-testid="stSidebarCollapsedControl"] {display: none !important;}
header[data-testid="stHeader"] {background: transparent !important;}
.block-container {padding-top: 3.2rem !important; max-width: 1280px;}
h1, h2, h3, h4 {color: #E0E6ED !important; letter-spacing: -0.01em;}
.brand-nav-box {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  background: linear-gradient(135deg, #12261f 0%, #161b26 100%);
  border: 1px solid rgba(0, 200, 150, 0.35);
  border-radius: 12px;
  padding: 5px 12px 5px 7px;
}
.brand-nav-box img {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  object-fit: cover;
  display: block;
}
.brand-nav-fallback {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: rgba(0, 200, 150, 0.18);
  color: #00E0AB;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 800;
  font-size: 0.95rem;
}
.brand-nav-title {
  color: #E0E6ED;
  font-weight: 800;
  font-size: 0.92rem;
  line-height: 1.1;
  letter-spacing: 0.02em;
}
.brand-nav-sub {
  color: #00C896;
  font-weight: 600;
  font-size: 0.68rem;
  line-height: 1.1;
}
.page-hero {background: linear-gradient(135deg, #12261f 0%, #10151f 55%, #0E1117 100%);
  border: 1px solid #1f2d2a; border-radius: 16px; padding: 22px 28px; margin: 8px 0 18px 0;}
.page-hero h1 {margin: 0; font-size: 1.9rem; font-weight: 800;}
.page-hero p {margin: 6px 0 12px 0; color: #9AA7B5 !important; max-width: 860px;}
.chip {display: inline-block; background: rgba(0,200,150,.12); color: #00C896; border: 1px solid rgba(0,200,150,.35);
  padding: 2px 10px; border-radius: 999px; font-size: .78rem; margin: 0 6px 4px 0; font-weight: 600;}
[data-testid="stMetric"] {background: #1A1C24; border: 1px solid #262a35; border-left: 4px solid #00C896;
  padding: 12px 14px; border-radius: 12px;}
[data-testid="stMetricValue"] {font-size: 1.3rem;}
[data-testid="stMetricValue"] > div {white-space: normal; overflow-wrap: anywhere; line-height: 1.2;}
.stButton > button, .stDownloadButton > button {border-radius: 10px; font-weight: 700;}
/* Üst navigasyon butonlarını kompaktlaştırıp 7 sekmenin ekrana tam sığmasını sağlar */
div[data-testid="stHorizontalBlock"]:first-of-type .stButton > button {
  padding: 0.42rem 0.35rem !important;
  font-size: 0.84rem !important;
  white-space: nowrap !important;
}
/* Mobil cihazlarda üst logo ve menüyü tam genişlikte düzgün hizalar */
@media (max-width: 768px) {
  .block-container {padding-top: 2.8rem !important; padding-left: 0.8rem !important; padding-right: 0.8rem !important;}
  div[data-testid="stHorizontalBlock"]:first-of-type {
    display: grid !important;
    grid-template-columns: repeat(2, 1fr) !important;
    gap: 6px !important;
  }
  div[data-testid="stHorizontalBlock"]:first-of-type > div[data-testid="stColumn"] {
    width: 100% !important;
    min-width: 0 !important;
  }
  div[data-testid="stHorizontalBlock"]:first-of-type > div[data-testid="stColumn"]:first-child,
  div[data-testid="stHorizontalBlock"]:first-of-type > div[data-testid="stColumn"]:nth-child(2) {
    grid-column: span 2 !important;
  }
  div[data-testid="stHorizontalBlock"]:first-of-type .stButton > button {
    padding: 0.35rem 0.4rem !important;
    font-size: 0.8rem !important;
    min-height: 2.1rem !important;
  }
}
.stTabs [data-baseweb="tab-list"] {gap: 6px;}
.stTabs [data-baseweb="tab"] {background: #161922; border-radius: 10px 10px 0 0; padding: 8px 16px;}
.callout {background: #171a22; padding: 12px 16px; border-radius: 10px; margin: 8px 0; border-left: 4px solid #00C896;}
.callout b {color: #E0E6ED;}
.callout span {color: #AEB9C6;}
.module-title {font-size: 1.25rem; font-weight: 700; margin: 0 0 4px 0; color: #E0E6ED;}
.module-text {color: #9AA7B5; font-size: .93rem; margin: 0 0 8px 0;}
.stat {background: #1A1C24; border: 1px solid #262a35; border-radius: 12px; padding: 14px 16px;}
.stat b {display: block; font-size: 1.5rem; color: #00C896;}
.stat span {color: #9AA7B5; font-size: .85rem;}
/* ---- Seçim kontrolleri: radyo, onay kutusu, etiketler, sekmeler ---- */
div[role="radiogroup"] {gap: .5rem !important; flex-wrap: wrap;}
div[role="radiogroup"] > label {background: #1A1C24; border: 1px solid #333a4b; border-radius: 10px;
  padding: 7px 16px; cursor: pointer; transition: all .15s ease; margin: 0 !important;}
div[role="radiogroup"] > label:hover {border-color: #00C896; background: #1c2a27;}
div[role="radiogroup"] > label:has(input:checked) {background: rgba(0,200,150,.18); border-color: #00C896;
  box-shadow: 0 0 0 1px #00C896 inset;}
div[role="radiogroup"] > label:has(input:checked) p {color: #00E0AB !important; font-weight: 700;}
div[role="radiogroup"] > label p {font-weight: 500;}
label[data-baseweb="checkbox"] {background: #1A1C24; border: 1px solid #333a4b; border-radius: 10px;
  padding: 8px 14px; transition: all .15s ease;}
label[data-baseweb="checkbox"]:hover {border-color: #00C896;}
label[data-baseweb="checkbox"]:has(input:checked) {background: rgba(0,200,150,.15); border-color: #00C896;}
label[data-baseweb="checkbox"]:has(input:checked) p {color: #00E0AB !important; font-weight: 600;}
span[data-baseweb="tag"] {background: rgba(0,200,150,.18) !important; border: 1px solid #00C896; border-radius: 8px;}
span[data-baseweb="tag"] span {color: #E0E6ED !important;}
div[data-baseweb="select"] > div {background: #1A1C24; border-color: #333a4b; border-radius: 10px;}
div[data-baseweb="select"] > div:hover, div[data-baseweb="select"] > div:focus-within {border-color: #00C896;}
.stTabs [data-baseweb="tab"] {color: #9AA7B5; font-weight: 600;}
.stTabs [data-baseweb="tab"][aria-selected="true"] {color: #00E0AB; background: #1c2a27;}
.stTabs [data-baseweb="tab-highlight"] {background-color: #00C896 !important; height: 3px;}
.stButton > button[kind="secondary"], .stDownloadButton > button {border: 1px solid #00C896; color: #00E0AB;
  background: transparent;}
.stButton > button[kind="secondary"]:hover, .stDownloadButton > button:hover {background: rgba(0,200,150,.14);
  border-color: #00E0AB; color: #fff;}
[data-testid="stExpander"] summary {font-weight: 600;}
</style>
"""


@st.cache_data(show_spinner=False)
def _get_logo_info() -> tuple[str | None, str | None]:
    for p in _LOGO_PATHS:
        if p.exists():
            return base64.b64encode(p.read_bytes()).decode("utf-8"), str(p)
    return None, None


def _is_active_nav(label: str, title: str) -> bool:
    t = title.lower()
    l = label.lower()
    if l == t or l in t or t in l:
        return True
    if "afet" in l and "afet" in t:
        return True
    return False


def setup_page(title: str, icon: str = "🧭"):
    """Her sayfanın ilk çağrısı: sayfa ayarı, tema, logo ve gezinme çubuğu."""
    logo_b64, logo_path = _get_logo_info()
    page_icon = logo_path if logo_path else icon

    st.set_page_config(
        page_title=f"Nexus KDS | {title}",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.markdown(CSS, unsafe_allow_html=True)

    secenekler = [f"{ic} {label}" for _, label, ic in NAV]
    yollar = {f"{ic} {label}": path for path, label, ic in NAV}

    aktif_index = 0
    for idx, (_, label, _) in enumerate(NAV):
        if _is_active_nav(label, title):
            aktif_index = idx
            break

    try:
        col_logo, col_nav = st.columns([1.45, 5.55], vertical_alignment="center")
    except TypeError:
        col_logo, col_nav = st.columns([1.45, 5.55])

    with col_logo:
        if logo_b64:
            img_tag = f'<img src="data:image/png;base64,{logo_b64}" alt="Nexus KDS Logo" />'
        else:
            img_tag = '<div class="brand-nav-fallback">NX</div>'
        st.markdown(
            f"""
            <div class="brand-nav-box">
                {img_tag}
                <div>
                    <div class="brand-nav-title">NEXUS KDS</div>
                    <div class="brand-nav-sub">Karar Destek Sistemi</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_nav:
        secilen = st.pills(
            "Gezinme",
            options=secenekler,
            default=secenekler[aktif_index],
            label_visibility="collapsed",
            key=f"nav_pills_{title}",
        )

    if secilen and secilen != secenekler[aktif_index]:
        st.switch_page(yollar[secilen])


def page_header(title: str, subtitle: str, chips=()):
    chip_html = "".join(f'<span class="chip">{c}</span>' for c in chips)
    st.markdown(f'<div class="page-hero"><h1>{title}</h1><p>{subtitle}</p><div>{chip_html}</div></div>',
                unsafe_allow_html=True)


def callout(kind: str, title: str, body: str = ""):
    color = KIND.get(kind, PRIMARY)
    st.markdown(f'<div class="callout" style="border-left-color:{color}"><b>{title}</b><br><span>{body}</span></div>',
                unsafe_allow_html=True)


def _add_extra_place(key: str, multi: bool):
    name = (st.session_state.get(f"{key}__new") or "").strip()
    if not name:
        return
    extras = st.session_state.setdefault(f"{key}__extra", [])
    if name not in extras:
        extras.append(name)
    if multi:
        cur = list(st.session_state.get(key, []))
        if name not in cur:
            st.session_state[key] = cur + [name]
    else:
        st.session_state[key] = name
    st.session_state[f"{key}__new"] = ""


def place_picker(label, options, default, key, multi=True, fmt=None, help=None):
    """Aranabilir liste: kutuya yazdıkça seçenekler süzülür. Listede olmayan yer 'ekle' bölümünden girilir
    (Nominatim ile çözülür). multi=True liste, False tek değer döndürür."""
    extras = st.session_state.setdefault(f"{key}__extra", [])
    opts = list(options) + [e for e in extras if e not in options]
    if key not in st.session_state:
        st.session_state[key] = list(default) if multi else default
    kw = {"format_func": fmt} if fmt else {}
    if multi:
        val = st.multiselect(label, opts, key=key, help=help, placeholder="Yazarak arayın…", **kw)
    else:
        val = st.selectbox(label, opts, key=key, help=help, **kw)
    with st.expander("➕ Listede olmayan yeri ekle"):
        c1, c2 = st.columns([3, 1])
        c1.text_input("Yer adı veya 'enlem, boylam'", key=f"{key}__new", label_visibility="collapsed",
                      placeholder="ör. Fethiye Devlet Hastanesi, Muğla  veya  36.62, 29.11")
        c2.button("Ekle", key=f"{key}__btn", on_click=_add_extra_place, args=(key, multi), use_container_width=True)
    return val


def clean_table(df, name_col, numeric_cols=(), text_cols=()):
    """Düzenlenen tablodan eksik/bozuk satırları ayıklar ve hangilerinin atlandığını söyler.
    Tamamen boş satırlar sessizce atılır."""
    df = df.copy()
    for c in numeric_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    need = [name_col, *numeric_cols, *text_cols]
    empty = df[need].isna().all(axis=1) | (df[name_col].astype(str).str.strip().isin(["", "None", "nan"]) &
                                           df[[*numeric_cols]].isna().all(axis=1))
    df = df[~empty]
    bad = df[need].isna().any(axis=1) | df[name_col].astype(str).str.strip().eq("")
    if bad.any():
        adlar = [str(x) if str(x) not in ("None", "nan", "") else "(adsız satır)" for x in df.loc[bad, name_col]]
        callout("warn", "Eksik alanlı satırlar atlandı",
                "Tüm hücreleri doldurunca şu satırlar hesaba katılır: " + ", ".join(adlar))
    return df[~bad].reset_index(drop=True)


def render_brand_logo(*args, **kwargs) -> None:
    """Eski sayfa çağrılarıyla geriye dönük uyumluluk sağlar (logo artık setup_page içinde çiziliyor)."""
    pass

def export_panel(key: str, basename: str, title: str, subtitle: str, kpis, build, notes=(), deck=None, fmap=None):
    """Excel + Word raporu. build() -> (tables: dict[str, DataFrame], images: [(başlık, png_bytes)]).
    Ağır işlem (grafik çizimi) yalnızca 'Raporu hazırla' tuşuna basılınca yapılır."""
    st.markdown("#### 📦 Raporu dışa aktar")
    st.caption("Excel: özet, tüm tablolar, harita ve grafikler. Word: yazdırılabilir karar raporu "
               "(göstergeler, harita, grafikler, tablolar, varsayımlar).")
    auto = False
    if deck is not None or fmap is not None:
        auto = st.checkbox("🛰️ Canlı haritaları otomatik ekle (3D Pydeck + klasik Folium)", value=False,
                           key=f"{key}_auto",
                           help="Arka planda başsız Chrome/Edge açılıp haritalar görüntülenir (yaklaşık 20 sn). "
                                "Gerekenler: pip install selenium, Chrome veya Edge ve internet.")
    with st.expander("Otomatik yakalama çalışmazsa: ekran görüntüsünü elle yükle"):
        shot = st.file_uploader("Haritanın ekran görüntüsü (Windows: Win+Shift+S)", type=["png", "jpg", "jpeg"],
                                key=f"{key}_shot")
    if st.button("📄 Rapor dosyalarını hazırla", key=f"{key}_rep_btn", use_container_width=True):
        with st.spinner("Harita ve grafikler çiziliyor, dosyalar hazırlanıyor..."):
            try:
                from utils import report
                tables, images = build()
                images = list(images)
                if auto and (deck is not None or fmap is not None):
                    from utils import capture
                    htmls = [capture.deck_html(deck()) if deck is not None else None,
                             capture.folium_html(fmap()) if fmap is not None else None]
                    (png3d, err3d), (pngf, errf) = capture.capture_htmls(htmls)
                    if deck is not None:
                        if png3d:
                            images[0] = ("Canlı 3D harita (Pydeck, uygulama görünümü)", png3d)
                        else:
                            st.warning(f"3D harita yakalanamadı ({err3d}). Raporda statik harita kullanıldı.")
                    if fmap is not None:
                        if pngf:
                            images.insert(1, ("Klasik harita (Folium)", pngf))
                        else:
                            st.warning(f"Folium haritası yakalanamadı ({errf}).")
                if shot is not None:
                    images = [("Uygulamadaki harita (ekran görüntüsü)", shot.getvalue())] + images
                st.session_state[f"{key}_rep"] = {
                    "xlsx": report.build_excel(title, subtitle, kpis, tables, images, notes),
                    "docx": report.build_word(title, subtitle, kpis, tables, images, notes)}
            except ImportError as e:
                st.error(f"Eksik paket / modül hatası: {e}")
            except Exception as e:
                st.error(f"Rapor hazırlanamadı: {e}")
    rep = st.session_state.get(f"{key}_rep")
    if rep:
        c1, c2 = st.columns(2)
        c1.download_button("📥 Excel raporu (.xlsx)", rep["xlsx"], file_name=f"{basename}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True, key=f"{key}_dl_x")
        c2.download_button("📥 Word raporu (.docx)", rep["docx"], file_name=f"{basename}.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                           use_container_width=True, key=f"{key}_dl_w")
        st.caption("Dosyalar son hazırlanan sonuca aittir; girdileri değiştirip yeniden başlattıysanız raporu tekrar hazırlayın.")
        from utils.firebase_sync import render_mobile_publish_box
        render_mobile_publish_box(key, title, subtitle, kpis)


def _apply_scenario(mod: str, scenarios: dict, flag: str):
    name = st.session_state.get(f"{mod}_scn_sel")
    if name not in scenarios:
        return
    for k, v in scenarios[name]["state"].items():
        st.session_state[k] = v
    st.session_state[f"_scn_{mod}"] = name
    st.session_state[f"{mod}_scn_ver"] = st.session_state.get(f"{mod}_scn_ver", 0) + 1
    st.session_state[flag] = True


def scenario_picker(mod: str, scenarios: dict, flag: str):
    """scenarios: {ad: {"aciklama": str, "state": {widget_key: değer}}}. Seçileni girdi alanlarına yükler ve çalıştırır."""
    with st.container(border=True):
        c1, c2 = st.columns([3, 1])
        sel = c1.selectbox("🎬 Hazır senaryo", list(scenarios), key=f"{mod}_scn_sel")
        c1.caption(scenarios[sel]["aciklama"])
        c2.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
        c2.button("Senaryoyu yükle", key=f"{mod}_scn_btn", on_click=_apply_scenario, args=(mod, scenarios, flag),
                  use_container_width=True, type="primary")


def log_decision(modul: str, oneri: str, metrics: dict, girdi: str = ""):
    """Karar günlüğüne kayıt ekler (aynı girdi/sonuç tekrar kaydedilmez). Karşılaştırma sayfası bunu okur."""
    log = st.session_state.setdefault("_log", [])
    anahtar = {"Şehirler Arası": "m1", "Şehir İçi": "m2", "Afet Lojistiği": "m3", "Soğuk Zincir": "m4"}.get(modul, modul)
    senaryo = st.session_state.get(f"_scn_{anahtar}", "Özel girdi")
    sig = (modul, senaryo, oneri, girdi, tuple((k, round(float(v), 4)) for k, v in metrics.items()))
    if any(r["_sig"] == sig for r in log):
        return
    log.append({"_sig": sig, "Zaman": datetime.now().strftime("%H:%M:%S"), "Modül": modul, "Senaryo": senaryo,
                "Öneri": oneri, "Girdi": girdi, "metrics": {k: float(v) for k, v in metrics.items()}})
    del log[:-60]


def geo_notice():
    """Nominatim'e ulaşılamayıp yedek sözlükten konum alındıysa kullanıcıyı uyarır (her çalıştırmada bir kez)."""
    used = st.session_state.pop("_geo_fallback", [])
    if used:
        callout("warn", "Çevrimdışı yedek konum kullanıldı",
                "Şu yerler için Nominatim'e ulaşılamadı, yaklaşık yedek koordinat kullanıldı: " + ", ".join(used))


def kpi_row(items):
    """items: [(etiket, değer), (etiket, değer, delta), ...]"""
    cols = st.columns(len(items))
    for c, it in zip(cols, items):
        c.metric(*it)


def fmt_num(x, d: int = 0) -> str:
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_int(x) -> str:
    return fmt_num(x, 0)


def show_map(m, height: int = 500, key=None):
    from streamlit_folium import st_folium
    try:
        st_folium(m, height=height, use_container_width=True, returned_objects=[], key=key)
    except TypeError:
        st_folium(m, height=height, width=1100, returned_objects=[], key=key)


def download_excel(sheets: dict, filename: str, label: str = "📥 Excel raporunu indir"):
    try:
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            for name, df in sheets.items():
                df.to_excel(w, sheet_name=name[:31], index=False)
        st.download_button(label, buf.getvalue(), file_name=filename,
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True)
    except ImportError:
        first = next(iter(sheets.values()))
        st.download_button("📥 CSV indir", first.to_csv(index=False).encode("utf-8-sig"),
                           file_name=filename.replace(".xlsx", ".csv"), mime="text/csv",
                           use_container_width=True)


def ahp_panel(criteria, defaults, key: str, title: str = "Stratejik öncelikler (AHP ikili karşılaştırma)",
              short=None):
    """Gerçek AHP: her kriter çifti için Saaty ölçeğinde karşılaştırma ister; ağırlık ve CR hesaplar.

    Dönüş: {values, matrix, weights, cr, consistent, ...}
    """
    n = len(criteria)
    short = short or criteria
    st.markdown(f"**{title}**")
    st.caption("Her satırda hangi kriterin kaç kat daha önemli olduğunu seçin (Saaty 1-9 ölçeği).")
    values = []
    for idx, (i, j) in enumerate(combinations(range(n), 2)):
        def fmt(v, i=i, j=j):
            if v == 0:
                return "Eşit önemde"
            return f"{short[i]} {v + 1}× önemli" if v > 0 else f"{short[j]} {abs(v) + 1}× önemli"
        values.append(st.select_slider(f"{criteria[i]}  ⇄  {criteria[j]}", options=list(range(-8, 9)),
                                       value=defaults[idx], format_func=fmt, key=f"{key}_p{idx}"))
    A = matrix_from_values(n, values)
    res = ahp(A)
    cols = st.columns(n)
    for c, name, w in zip(cols, criteria, res["weights"]):
        c.metric(name, f"%{w * 100:.0f}")
    if res["consistent"]:
        callout("success", f"Tutarlılık oranı CR = {res['cr']:.3f}", "0,10'un altında: karşılaştırmalar tutarlı.")
    else:
        callout("warn", f"Tutarlılık oranı CR = {res['cr']:.3f}",
                "0,10 üstünde: yargılarınız birbiriyle çelişiyor, karşılaştırmaları gözden geçirin.")
    return {"values": values, "matrix": A, **res}
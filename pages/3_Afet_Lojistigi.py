import math

import folium
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

from utils import charts
from utils.geo import geocode, haversine_matrix
from utils.maps import CHARSET_ARG

from utils.places import PLACE_OPTIONS
from utils.mcdm import ahp, matrix_from_values, monte_carlo_win_prob, topsis, utility_matrix, weight_sweep
from utils.ui import (ahp_panel, callout, clean_table, export_panel, fmt_int, fmt_num, geo_notice, kpi_row,
                      log_decision, page_header, place_picker, scenario_picker, setup_page, show_map)
from utils.ui import render_brand_logo
render_brand_logo()
setup_page("Afet Lojistiği", "🚨")
page_header(
    "AFAD Kriz Yönetimi ve Afet Lojistiği",
    "Her afet bölgesinin yol durumu ve aciliyeti AHP ağırlıklarını dinamik olarak değiştirir. Kapalı yolda tır elenir, "
    "arazi koşullarında 4x4 yavaşlar, helikopter yola bağlı değildir. Sistem bölge bazlı müdahale planı ve kriz senaryoları üretir.",
    ["Dinamik AHP", "TOPSIS", "Pydeck 3D", "Kriz senaryo simülasyonu"])

if "modul3_hesapla" not in st.session_state:
    st.session_state.modul3_hesapla = False

CRITERIA = ["Hız ve Aciliyet", "Taşıma Kapasitesi", "Operasyon Maliyeti"]
BENEFIT = [False, True, False]  # süre: küçük iyi | kapasite: büyük iyi | maliyet: küçük iyi
YOL = ["Açık", "Kısmi göçük", "Kopuk"]
ACIL = ["Normal", "Yüksek", "Kritik"]
YOL_IDX = {k: i for i, k in enumerate(YOL)}
ACIL_IDX = {k: i for i, k in enumerate(ACIL)}

# Varsayımlar (kaynaklı veri değildir; ders projesi için makul büyüklüklerdir)
VEH = [
    dict(ad="Standart Lojistik Tırı", mod="kara", cap=20.0, hiz=65.0, km_mal=40.0, hazirlik=2.0,
         yol={0: 1.0, 1: 2.5, 2: None}),
    dict(ad="4x4 Taktik Arama Kurtarma", mod="kara", cap=3.0, hiz=45.0, km_mal=30.0, hazirlik=1.0,
         yol={0: 1.0, 1: 1.4, 2: 3.0}),
    dict(ad="CH-47 Kargo Helikopteri", mod="hava", cap=10.0, hiz=230.0, km_mal=1200.0, hazirlik=3.0,
         yol={0: 1.0, 1: 1.0, 2: 1.0}),
]
VEH_AD = [v["ad"] for v in VEH]
VC = ["Araç", "Mod", "Kapasite (ton/sorti)", "Hız (km/s)", "Maliyet (₺/km)", "Hazırlık (sa)", "Yol çarpanı: açık",
      "Yol çarpanı: göçük", "Yol çarpanı: kopuk (0 = kullanılamaz)"]
DEFAULT_VEH_DF = pd.DataFrame([[v["ad"], "Kara" if v["mod"] == "kara" else "Hava", v["cap"], v["hiz"], v["km_mal"],
                                v["hazirlik"], v["yol"][0], v["yol"][1], v["yol"][2] or 0.0] for v in VEH], columns=VC)
RENK_YOL = {0: [0, 200, 150], 1: [255, 176, 32], 2: [255, 75, 75]}


def degerlendir(dist_hava, talep, sev):
    """Bir bölge için üç aracın (süre, kapasite, maliyet) değerleri. Kısıtı sağlamayan araç maske dışı kalır."""
    X = np.full((len(VEH), 3), np.nan)
    mask = np.zeros(len(VEH), bool)
    for i, v in enumerate(VEH):
        carp = v["yol"][sev]
        if carp is None:
            continue
        d = dist_hava * (1.25 if v["mod"] == "kara" else 1.0)
        sure = v["hazirlik"] + d / (v["hiz"] / carp)
        sorti = max(1, math.ceil(talep / v["cap"]))
        X[i] = [sure, v["cap"], sorti * 2 * d * v["km_mal"]]
        mask[i] = True
    return X, mask


def bolge_agirlik(vals, sev, acil):
    """Dinamik AHP: bölgenin yol durumu ve aciliyeti, 'hız' lehine ikili karşılaştırmaları kaydırır.
    Çift sırası: (Hız,Kapasite), (Hız,Maliyet), (Kapasite,Maliyet)."""
    a = ACIL_IDX[acil]
    ek = [a, a, 0]
    if sev == 1:
        ek[1] += 1
    elif sev == 2:
        ek[0] += 2
        ek[1] += 3
    adj = np.clip(np.array(vals) + np.array(ek), -8, 8)
    return ahp(matrix_from_values(3, adj))


# ------------------------------------------------------------------ HAZIR SENARYOLAR
def _r(yol, acil, kisi, talep):
    return {"Yol Durumu": yol, "Aciliyet": acil, "Etkilenen Kişi": kisi, "Talep (ton)": talep}


def _s3(us, bolgeler, reg, ahp):
    return {"m3_us": us, "m3_bol": bolgeler, "m3_regions": reg,
            "m3_ahp_p0": ahp[0], "m3_ahp_p1": ahp[1], "m3_ahp_p2": ahp[2]}


SCENARIOS = {
    "Güneydoğu depremi (varsayılan)": {
        "aciklama": "Ankara üssünden Hatay (yol kopuk), Kahramanmaraş (kısmi göçük) ve Adıyaman (açık). Kopuk yolda tır elenir.",
        "state": _s3("Ankara", ["Hatay", "Kahramanmaraş", "Adıyaman"], {
            "Hatay": _r("Kopuk", "Kritik", 50000, 40.0), "Kahramanmaraş": _r("Kısmi göçük", "Yüksek", 35000, 30.0),
            "Adıyaman": _r("Açık", "Yüksek", 20000, 20.0)}, [-1, 1, 2])},
    "Karadeniz sel felaketi": {
        "aciklama": "Rize'de yollar kopuk, Trabzon'da kısmi göçük, Giresun'da yol açık ve aciliyet normal.",
        "state": _s3("Ankara", ["Rize", "Trabzon", "Giresun"], {
            "Rize": _r("Kopuk", "Kritik", 18000, 15.0), "Trabzon": _r("Kısmi göçük", "Yüksek", 25000, 20.0),
            "Giresun": _r("Açık", "Normal", 10000, 8.0)}, [-1, 1, 2])},
    "Doğu Anadolu çoklu deprem": {
        "aciklama": "Dört bölge, ikisinde yol kopuk; helikopter kapasitesi ve maliyeti dengesi öne çıkar.",
        "state": _s3("Ankara", ["Malatya", "Elazığ", "Bingöl", "Diyarbakır"], {
            "Malatya": _r("Kısmi göçük", "Kritik", 45000, 35.0), "Elazığ": _r("Kopuk", "Yüksek", 30000, 25.0),
            "Bingöl": _r("Kopuk", "Kritik", 15000, 12.0), "Diyarbakır": _r("Açık", "Yüksek", 40000, 30.0)},
            [-1, 1, 2])},
    "Yollar açık (referans senaryo)": {
        "aciklama": "Aynı üç il, tüm yollar açık ve aciliyet normal, maliyet bilinci yüksek: standart tırın kazanması beklenir.",
        "state": _s3("Ankara", ["Hatay", "Kahramanmaraş", "Adıyaman"], {
            "Hatay": _r("Açık", "Normal", 30000, 30.0), "Kahramanmaraş": _r("Açık", "Normal", 20000, 20.0),
            "Adıyaman": _r("Açık", "Normal", 15000, 15.0)}, [1, 2, 2])},
}
scenario_picker("m3", SCENARIOS, "modul3_hesapla")

# ------------------------------------------------------------------ GİRDİLER
with st.expander("⚙️ Kriz senaryosu ve AHP girdileri", expanded=not st.session_state.modul3_hesapla):
    c1, c2 = st.columns(2)
    with c1:
        merkez = place_picker("Çıkış (lojistik üs)", PLACE_OPTIONS, "Ankara", key="m3_us", multi=False)
        bolge_secim = place_picker("Afet bölgeleri (yazarak arayın, birden fazla seçin)", PLACE_OPTIONS,
                                   ["Hatay", "Kahramanmaraş", "Adıyaman"], key="m3_bol")
    with c2:
        ahp_res = ahp_panel(CRITERIA, [-1, 1, 2], key="m3_ahp", title="Temel AHP tercihleri (kriz öncesi)",
                         short=["Hız", "Kapasite", "Maliyet"])

    adlar = [a for a in bolge_secim if a != merkez]
    reg = st.session_state.get("m3_regions", {})

    def _g(n, alan, varsayilan_deger):
        return reg[n][alan] if n in reg else varsayilan_deger

    varsayilan = pd.DataFrame({
        "Bölge": adlar,
        "Yol Durumu": [_g(n, "Yol Durumu", "Kopuk" if i == 0 else ("Kısmi göçük" if i == 1 else "Açık"))
                       for i, n in enumerate(adlar)],
        "Aciliyet": [_g(n, "Aciliyet", "Kritik" if i == 0 else "Yüksek") for i, n in enumerate(adlar)],
        "Etkilenen Kişi": [_g(n, "Etkilenen Kişi", 50000 - 15000 * min(i, 2)) for i, n in enumerate(adlar)],
        "Talep (ton)": [float(_g(n, "Talep (ton)", 40.0 - 10.0 * min(i, 2))) for i, n in enumerate(adlar)]})
    st.markdown("**Bölge durumu** (tabloyu düzenleyin; veriler varsayımsal senaryo girdisidir)")
    bolge_in = st.data_editor(
        varsayilan, hide_index=True, num_rows="fixed", use_container_width=True,
        key="m3_ed_" + "_".join(adlar) + f"_{st.session_state.get('m3_scn_ver', 0)}",
        column_config={
            "Bölge": st.column_config.TextColumn(disabled=True),
            "Yol Durumu": st.column_config.SelectboxColumn(options=YOL, required=True),
            "Aciliyet": st.column_config.SelectboxColumn(options=ACIL, required=True),
            "Etkilenen Kişi": st.column_config.NumberColumn(min_value=0, step=1000),
            "Talep (ton)": st.column_config.NumberColumn(min_value=0.5, step=1.0)})

    st.markdown("**Müdahale araçları** (varsayımdır; düzenleyebilir, yeni araç ekleyebilirsiniz)")
    veh_in = st.data_editor(DEFAULT_VEH_DF, num_rows="dynamic", hide_index=True, use_container_width=True,
                            key="m3_veh", column_config={VC[1]: st.column_config.SelectboxColumn(options=["Kara", "Hava"])})
    st.caption("➕ Yeni araç için tablonun altındaki boş satıra tıklayıp tüm hücreleri doldurun. Yol çarpanı, aracın o yol "
               "durumunda yavaşlama katıdır (1 = etkilenmez); kopuk yol için 0 yazarsanız araç elenir.")

if st.button("Kriz yönetim sistemini başlat", use_container_width=True, type="primary"):
    st.session_state.modul3_hesapla = True

# ------------------------------------------------------------------ HESAP
if st.session_state.modul3_hesapla:
    if not adlar:
        st.error("En az bir afet bölgesi girin.")
        st.stop()
    with st.spinner("Konumlar alınıyor ve dinamik AHP hesaplanıyor..."):
        us = geocode(merkez)
        if not us:
            st.error(f"Lojistik üs bulunamadı: '{merkez}'.")
            st.stop()
        vt = clean_table(veh_in, VC[0], numeric_cols=VC[2:], text_cols=[VC[1]])
        if vt.empty:
            st.error("Araç tablosunda geçerli satır yok.")
            st.stop()
        VEH = [dict(ad=r[VC[0]], mod=str(r[VC[1]]).lower(), cap=max(r[VC[2]], 0.1), hiz=max(r[VC[3]], 1.0),
                    km_mal=max(r[VC[4]], 0.0), hazirlik=max(r[VC[5]], 0.0),
                    yol={0: max(r[VC[6]], 0.1), 1: max(r[VC[7]], 0.1), 2: (None if r[VC[8]] <= 0 else r[VC[8]])})
               for r in vt.to_dict("records")]
        VEH_AD = [v["ad"] for v in VEH]
        bolgeler = []
        eksik = []
        for r in bolge_in.to_dict("records"):
            g = geocode(r["Bölge"])
            if not g:
                eksik.append(r["Bölge"])
                continue
            bolgeler.append({**r, "lat": g[0], "lon": g[1]})
        if eksik:
            st.warning("Bulunamayan bölgeler atlandı: " + ", ".join(eksik))
        if not bolgeler:
            st.error("Hiçbir bölge bulunamadı.")
            st.stop()

        pts = [us] + [(b["lat"], b["lon"]) for b in bolgeler]
        H = haversine_matrix(pts)[0]
        vals = ahp_res["values"]

        plan_rows, detay = [], {}
        for i, b in enumerate(bolgeler):
            sev, acil = YOL_IDX[b["Yol Durumu"]], b["Aciliyet"]
            dist = float(H[i + 1])
            X, mask = degerlendir(dist, float(b["Talep (ton)"]), sev)
            wr = bolge_agirlik(vals, sev, acil)
            tp = topsis(X, wr["weights"], BENEFIT, mask)
            k = int(np.nanargmax(tp["scores"]))
            detay[b["Bölge"]] = {"X": X, "mask": mask, "w": wr["weights"], "cr": wr["cr"], "scores": tp["scores"]}
            plan_rows.append({
                "Bölge": b["Bölge"], "Mesafe (km)": round(dist), "Yol": b["Yol Durumu"], "Aciliyet": acil,
                "Önerilen araç": VEH_AD[k], "Skor": round(float(tp["scores"][k]), 3),
                "İlk varış (sa)": round(float(X[k][0]), 1), "Maliyet (₺)": round(float(X[k][2])),
                "Hız ağırlığı": f"%{wr['weights'][0] * 100:.0f}", "Etkilenen Kişi": int(b["Etkilenen Kişi"])})
        plan = pd.DataFrame(plan_rows)

        # ana filo: etkilenen kişiye göre ağırlıklı ortalama skor
        agirlikli = np.zeros(len(VEH))
        toplam_kisi = max(plan["Etkilenen Kişi"].sum(), 1)
        for b in bolgeler:
            s = np.nan_to_num(detay[b["Bölge"]]["scores"], nan=0.0)
            agirlikli += s * b["Etkilenen Kişi"] / toplam_kisi
        ana_filo = VEH_AD[int(np.argmax(agirlikli))]

        # senaryo simülasyonu: tüm bölgelerde aynı yol durumu varsayımı
        senaryo_rows = []
        for s_i, s_ad in enumerate(YOL):
            sure_agr, secilen = 0.0, []
            for i, b in enumerate(bolgeler):
                X, mask = degerlendir(float(H[i + 1]), float(b["Talep (ton)"]), s_i)
                wr = bolge_agirlik(vals, s_i, b["Aciliyet"])
                sc = topsis(X, wr["weights"], BENEFIT, mask)["scores"]
                k = int(np.nanargmax(sc))
                secilen.append(k)
                sure_agr += X[k][0] * b["Etkilenen Kişi"] / toplam_kisi
            senaryo_rows.append({"Senaryo": f"Tüm yollar: {s_ad}", "Ort. ilk varış (sa)": round(sure_agr, 1),
                                 **{ad: secilen.count(j) for j, ad in enumerate(VEH_AD)}})
        senaryo = pd.DataFrame(senaryo_rows)

    geo_notice()
    log_decision("Afet Lojistiği", ana_filo, {
        "Operasyon yarıçapı (km)": plan["Mesafe (km)"].sum(), "Etkilenen nüfus": plan["Etkilenen Kişi"].sum(),
        "Nüfus ağırlıklı ilk varış (sa)": (plan["İlk varış (sa)"] * plan["Etkilenen Kişi"]).sum() / toplam_kisi,
        "Toplam maliyet (₺)": plan["Maliyet (₺)"].sum(), "Kopuk yollu bölge": (plan["Yol"] == "Kopuk").sum()},
        f"{merkez} → " + ", ".join(plan["Bölge"]))
    callout("success", "Analiz tamamlandı: kriz müdahale planı hazır",
            f"Etkilenen nüfusa göre ağırlıklandırılmış ana filo önerisi: <b>{ana_filo}</b>.")

    def _deck():
        arc = pd.DataFrame([{
            "source": [us[1], us[0]], "target": [b["lon"], b["lat"]],
            "src": [0, 200, 150, 200], "tgt": RENK_YOL[YOL_IDX[b["Yol Durumu"]]] + [220],
            "name": f"{merkez} ➔ {b['Bölge']} ({int(H[i + 1])} km, yol: {b['Yol Durumu']})",
            "isim": b["Bölge"]} for i, b in enumerate(bolgeler)])
        noktalar = pd.DataFrame(
            [{"lon": us[1], "lat": us[0], "isim": merkez, "renk": [0, 200, 150, 220], "yaricap": 14000, "name": "Lojistik üs"}]
            + [{"lon": b["lon"], "lat": b["lat"], "isim": b["Bölge"], "renk": RENK_YOL[YOL_IDX[b["Yol Durumu"]]] + [210],
                "yaricap": 9000 + math.sqrt(max(b["Etkilenen Kişi"], 0)) * 45,
                "name": f"{b['Etkilenen Kişi']:,} kişi etkilendi"} for b in bolgeler])
        lats = [p[0] for p in pts]
        lons = [p[1] for p in pts]
        span = max(max(lats) - min(lats), max(lons) - min(lons))
        zoom = max(3.0, min(9.0, 7.2 - math.log2(max(span, 0.2))))
        view = pdk.ViewState(latitude=float(np.mean(lats)), longitude=float(np.mean(lons)), zoom=zoom, pitch=45, bearing=10)
        deck = pdk.Deck(
            layers=[
                pdk.Layer("ArcLayer", data=arc, get_source_position="source", get_target_position="target",
                          get_source_color="src", get_target_color="tgt", get_width=5, great_circle=True, pickable=True),
                pdk.Layer("ScatterplotLayer", data=noktalar, get_position="[lon, lat]", get_fill_color="renk",
                          get_radius="yaricap", pickable=True),
                pdk.Layer("TextLayer", data=noktalar, get_position="[lon, lat]", get_text="isim", get_size=15,
                          get_color=[255, 255, 255, 255], get_pixel_offset=[0, -18],
                          character_set=CHARSET_ARG),
            ],
            initial_view_state=view, map_provider="carto", map_style="dark",
            tooltip={"text": "{name}\n{isim}"})
        return deck

    def _folium():
        renk = {"Açık": "#00C896", "Kısmi göçük": "#FFB020", "Kopuk": "#FF4B4B"}
        m = folium.Map(location=[float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts]))],
                       zoom_start=6, tiles="CartoDB dark_matter")
        for i, b in enumerate(bolgeler):
            c = renk[b["Yol Durumu"]]
            folium.PolyLine([us, (b["lat"], b["lon"])], color=c, weight=4, opacity=0.85,
                            tooltip=f"{merkez} ➔ {b['Bölge']} ({int(H[i + 1])} km, yol: {b['Yol Durumu']})").add_to(m)
            folium.CircleMarker([b["lat"], b["lon"]], radius=7 + math.sqrt(max(b["Etkilenen Kişi"], 0)) / 40,
                                color="#ffffff", weight=2, fill=True, fill_color=c, fill_opacity=0.9,
                                tooltip=f"{b['Bölge']} · {b['Etkilenen Kişi']:,} kişi".replace(",", ".")).add_to(m)
            folium.Marker([b["lat"], b["lon"]], icon=folium.DivIcon(
                html=f'<div style="color:#fff;font-weight:700;font-size:12px;text-shadow:0 0 4px #000;'
                     f'white-space:nowrap;transform:translate(12px,-22px)">{b["Bölge"]}</div>')).add_to(m)
        folium.CircleMarker([us[0], us[1]], radius=10, color="#ffffff", weight=2, fill=True, fill_color="#00C896",
                            fill_opacity=1, tooltip=f"Lojistik üs: {merkez}").add_to(m)
        folium.Marker([us[0], us[1]], icon=folium.DivIcon(
            html=f'<div style="color:#fff;font-weight:700;font-size:12px;text-shadow:0 0 4px #000;'
                 f'white-space:nowrap;transform:translate(12px,-22px)">{merkez}</div>')).add_to(m)
        m.fit_bounds([[min(p[0] for p in pts), min(p[1] for p in pts)], [max(p[0] for p in pts), max(p[1] for p in pts)]])
        return m

    t_harita, t_plan, t_senaryo, t_detay = st.tabs(["🗺️ Kriz haritası", "📋 Müdahale planı",
                                                     "🧪 Senaryo simülasyonu", "⚖️ Karar detayı"])

    with t_harita:
        kpi_row([("Operasyon yarıçapı (toplam)", f"{fmt_int(plan['Mesafe (km)'].sum())} km", f"{len(bolgeler)} bölge"),
                 ("Etkilenen nüfus", fmt_int(plan["Etkilenen Kişi"].sum())),
                 ("Ana filo", ana_filo),
                 ("Kopuk yollu bölge", f"{int((plan['Yol'] == 'Kopuk').sum())}")])
        mod = st.radio("Harita türü", ["3D (Pydeck)", "Klasik (Folium)"], horizontal=True, key="m3_map_mode")
        if mod.startswith("3D"):
            st.pydeck_chart(_deck(), use_container_width=True)
        else:
            show_map(_folium(), 520, key="m3_map")
        st.caption("Ok rengi hedef bölgedeki yol durumunu gösterir: 🟢 açık · 🟠 kısmi göçük · 🔴 kopuk. "
                   "Daire büyüklüğü etkilenen kişi sayısıyla orantılıdır.")

    with t_plan:
        st.dataframe(plan, use_container_width=True, hide_index=True, column_config={
            "Skor": st.column_config.ProgressColumn("TOPSIS skoru", min_value=0.0, max_value=1.0, format="%.3f")})
        st.markdown("**Dinamik AHP nasıl çalışıyor?** Aciliyet 'Yüksek/Kritik' ise hız lehine karşılaştırmalar "
                    "1-2 basamak kayar. Yol 'Kısmi göçük' ise hızın maliyete karşı önemi artar; 'Kopuk' ise hız her iki "
                    "kritere karşı belirgin biçimde öne çıkar. Bu yüzden aynı üs ve araç seti için her bölgenin "
                    "ağırlıkları ve önerisi farklı olabilir.")
        st.caption("Kara araçları için mesafe = kuş uçuşu × 1,25. Maliyet = sorti sayısı × gidiş-dönüş mesafe × ₺/km. "
                   "Araç değerleri girdi panelindeki tablodan gelir ve ders projesi varsayımıdır.")
        st.markdown("---")

        def _rapor():
            from utils import report as R
            durum_renk = {"Açık": R.TEAL, "Kısmi göçük": R.AMBER, "Kopuk": R.RED}
            arcs = [{"src": us, "dst": (b["lat"], b["lon"]), "color": durum_renk[b["Yol Durumu"]], "lw": 2.4}
                    for b in bolgeler]
            pts = [{"lat": us[0], "lon": us[1], "label": f"Üs · {merkez}", "color": R.BLUE, "size": 150}] + [
                {"lat": b["lat"], "lon": b["lon"], "label": f"{b['Bölge']} ({b['Etkilenen Kişi']:,} kişi)".replace(",", "."),
                 "color": durum_renk[b["Yol Durumu"]], "size": 60 + math.sqrt(max(b["Etkilenen Kişi"], 0)) * 0.6}
                for b in bolgeler]
            bolge_adlari = [b["Bölge"] for b in bolgeler]
            seri_skor = {ad: [detay[r]["scores"][j] for r in bolge_adlari] for j, ad in enumerate(VEH_AD)}
            seri_stack = {ad: senaryo[ad].values for ad in VEH_AD}
            w_tab = pd.DataFrame([{"Bölge": r, "Hız": round(detay[r]["w"][0], 3), "Kapasite": round(detay[r]["w"][1], 3),
                                   "Maliyet": round(detay[r]["w"][2], 3), "CR": round(detay[r]["cr"], 3)}
                                  for r in bolge_adlari])
            tablolar = {"Müdahale Planı": plan, "Senaryo Simülasyonu": senaryo, "Bölge Bazlı AHP": w_tab,
                        "Bölge Girdileri": bolge_in, "Araç Parametreleri": vt}
            gorseller = [
                ("Kriz haritası", R.map_png("Lojistik üsten afet bölgelerine müdahale hatları", points=pts, arcs=arcs,
                                            legend=[(R.TEAL, "Yol açık"), (R.AMBER, "Kısmi göçük"), (R.RED, "Yol kopuk"),
                                                    (R.BLUE, "Lojistik üs")])),
                ("Bölge bazlı araç skorları", R.grouped_bar_png("TOPSIS skoru (elenen araç = 0)", bolge_adlari, seri_skor,
                                                               "skor")),
                ("Senaryo: ortalama ilk varış süresi", R.grouped_bar_png(
                    "Nüfus ağırlıklı ortalama ilk varış (sa)", list(senaryo["Senaryo"]),
                    {"Ort. ilk varış (sa)": senaryo["Ort. ilk varış (sa)"].values}, "saat")),
                ("Senaryo: önerilen araç dağılımı", R.grouped_bar_png("Önerilen araç dağılımı (bölge sayısı)",
                                                                     list(senaryo["Senaryo"]), seri_stack, "bölge",
                                                                     stacked=True))]
            return tablolar, gorseller

        export_panel("m3", "nexus_modul3_rapor", "AFAD Kriz Yönetimi ve Afet Lojistiği Raporu",
                     f"Lojistik üs: {merkez} · {len(bolgeler)} afet bölgesi", [
                         ("Ana filo önerisi", ana_filo),
                         ("Operasyon yarıçapı (toplam)", f"{fmt_int(plan['Mesafe (km)'].sum())} km"),
                         ("Etkilenen nüfus", fmt_int(plan["Etkilenen Kişi"].sum())),
                         ("Kopuk yollu bölge sayısı", str(int((plan["Yol"] == "Kopuk").sum()))),
                         ("Temel AHP tutarlılık oranı (CR)", f"{ahp_res['cr']:.3f}")], _rapor, deck=_deck, fmap=_folium,
                     notes=["Bölge girdileri (yol durumu, aciliyet, etkilenen kişi, talep) varsayımsal senaryo verisidir.",
                            "Araç parametreleri varsayımdır; tabloda düzenlenebilir, yeni araç eklenebilir.",
                            "Dinamik AHP: aciliyet ve yol durumu 'hız' lehine ikili karşılaştırmaları kaydırır.",
                            "Kopuk yolda yola bağımlı araç (çarpan = 0) elenir; skoru hesaplanmaz."])

    with t_senaryo:
        st.markdown("Aynı bölgeler için **tüm yollar açık / kısmi göçük / kopuk** olsaydı sistem ne önerirdi?")
        st.dataframe(senaryo, use_container_width=True, hide_index=True)
        a, b = st.columns(2)
        with a:
            fig = go.Figure(go.Bar(x=senaryo["Senaryo"], y=senaryo["Ort. ilk varış (sa)"],
                                   marker_color=["#00C896", "#FFB020", "#FF4B4B"],
                                   text=senaryo["Ort. ilk varış (sa)"], textposition="outside"))
            fig.update_layout(title="Nüfus ağırlıklı ortalama ilk varış süresi (sa)")
            st.plotly_chart(charts.finish(fig, 340, legend=False), use_container_width=True)
        with b:
            fig2 = go.Figure()
            for j, ad in enumerate(VEH_AD):
                fig2.add_trace(go.Bar(x=senaryo["Senaryo"], y=senaryo[ad], name=ad,
                                      marker_color=charts.PALETTE[j]))
            fig2.update_layout(title="Önerilen araç dağılımı (bölge sayısı)", barmode="stack")
            st.plotly_chart(charts.finish(fig2, 340), use_container_width=True)

    with t_detay:
        sec = st.selectbox("Bölge", [b["Bölge"] for b in bolgeler], key="m3_detay_bolge")
        d = detay[sec]
        X, mask, w, sc = d["X"], d["mask"], d["w"], d["scores"]
        kpi_row([("Hız", f"%{w[0] * 100:.0f}"), ("Kapasite", f"%{w[1] * 100:.0f}"),
                 ("Maliyet", f"%{w[2] * 100:.0f}"), ("CR", f"{d['cr']:.3f}")])
        tablo = pd.DataFrame({"Araç": VEH_AD,
                              "Süre (sa)": np.round(X[:, 0], 1), "Kapasite (ton)": X[:, 1],
                              "Maliyet (₺)": np.round(X[:, 2]), "Skor": np.round(sc, 3),
                              "Durum": ["Uygun" if m else "Elendi (yol kullanılamaz)" for m in mask]})
        a, b = st.columns(2)
        with a:
            st.plotly_chart(charts.score_bar(VEH_AD, sc), use_container_width=True)
            st.dataframe(tablo, use_container_width=True, hide_index=True)
        with b:
            st.plotly_chart(charts.radar(VEH_AD, CRITERIA, utility_matrix(X, BENEFIT, mask)),
                            use_container_width=True)
        kr = st.selectbox("Duyarlılık için kriter", CRITERIA, key="m3_sens")
        ki = CRITERIA.index(kr)
        grid, S = weight_sweep(X, w, BENEFIT, ki, mask)
        st.plotly_chart(charts.sweep_chart(grid, S, VEH_AD, kr, float(w[ki])), use_container_width=True)
        olas = monte_carlo_win_prob(X, w, BENEFIT, mask)
        st.plotly_chart(charts.winprob_bar(VEH_AD, olas), use_container_width=True)
    from utils.firebase_sync import render_mobile_publish_box

    st.markdown("---")
    _yol_renk = {"Açık": "#00C896", "Kısmi göçük": "#FFB020", "Kopuk": "#FF4B4B"}
    render_mobile_publish_box(
        module_key="m3",
        default_title=f"AFAD Kriz Müdahale Planı ({merkez})",
        default_region=f"{merkez} → {', '.join(b['Bölge'] for b in bolgeler)}",
        default_role="afet_ekibi",
        metrics={
            "Ana Filo Önerisi": ana_filo,
            "Operasyon Yarıçapı": f"{fmt_int(plan['Mesafe (km)'].sum())} km",
            "Etkilenen Nüfus": f"{fmt_int(plan['Etkilenen Kişi'].sum())} kişi",
            "Toplam Maliyet": f"{fmt_int(plan['Maliyet (₺)'].sum())} ₺",
            "Kopuk Yollu Bölge": f"{int((plan['Yol'] == 'Kopuk').sum())} bölge",
        },
        map_data={
            "paths": [
                {
                    "name": f"{merkez} → {b['Bölge']}",
                    "color": _yol_renk.get(b["Yol Durumu"], "#FFB020"),
                    "coords": [us, (b["lat"], b["lon"])],
                }
                for b in bolgeler
            ],
            "markers": [{"lat": us[0], "lon": us[1], "label": f"Üs: {merkez}", "color": "#1D4ED8"}]
            + [
                {
                    "lat": b["lat"],
                    "lon": b["lon"],
                    "label": f"{b['Bölge']} ({b['Yol Durumu']})",
                    "color": _yol_renk.get(b["Yol Durumu"], "#FFB020"),
                }
                for b in bolgeler
            ],
        },
    )
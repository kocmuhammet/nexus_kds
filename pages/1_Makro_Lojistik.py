import math

import folium
import numpy as np
import pandas as pd
import streamlit as st

from utils import charts
from utils.geo import geocode_many, osrm_route, route_matrices
from utils.maps import route_deck, show_deck
from utils.places import PLACE_OPTIONS
from utils.mcdm import monte_carlo_win_prob, stability, topsis, utility_matrix, weight_sweep
from utils.routing import solve_tsp

from utils.ui import (ahp_panel, callout, clean_table, export_panel, fmt_int, fmt_num, geo_notice, kpi_row,
                      log_decision, page_header, place_picker, scenario_picker, setup_page, show_map)
from utils.ui import render_brand_logo
render_brand_logo()
setup_page("Şehirler Arası Lojistik", "🚛")
page_header(
    "Şehirler Arası Lojistik ve Filo Optimizasyonu",
    "Çok duraklı karayolu rotasını optimize eder; yükün tonajına göre her filo seçeneği için gereken araç adedini, "
    "şarj/mola sürelerini, maliyeti ve karbon ayak izini hesaplar, sonra AHP + TOPSIS ile en uygun filoyu seçer.",
    ["AHP", "TOPSIS", "TSP (kesin / 2-opt)", "OSRM karayolu"])

if "modul1_hesapla" not in st.session_state:
    st.session_state.modul1_hesapla = False

CRITERIA = ["Finansal Maliyet", "Teslimat Süresi", "Çevresel Etki (CO₂)"]
C_ARAC, C_KAP, C_MAL, C_HIZ, C_CO2, C_MENZIL, C_MOLA = (
    "Araç", "Kapasite (ton)", "Maliyet (₺/km)", "Süre Çarpanı", "CO₂ (g/ton·km)", "Menzil (km)", "Şarj/Mola (sa)")

DEFAULT_FLEET = pd.DataFrame([
    ["Dizel Ağır Yük Tırı", 25.0, 38.0, 1.20, 62.0, 1500.0, 0.25],
    ["Dizel Kamyon (10 t)", 10.0, 26.0, 1.15, 95.0, 1100.0, 0.25],
    ["Elektrikli Lojistik Kamyonu", 15.0, 24.0, 1.25, 18.0, 350.0, 0.75],
    ["Hibrit Panelvan", 1.5, 11.0, 1.00, 160.0, 800.0, 0.25],
], columns=[C_ARAC, C_KAP, C_MAL, C_HIZ, C_CO2, C_MENZIL, C_MOLA])

# ------------------------------------------------------------------ HAZIR SENARYOLAR
def _s1(bas, dur, yuk, donus, amac, ahp):
    return {"m1_bas": bas, "m1_dur": dur, "m1_yuk": yuk, "m1_donus": donus, "m1_amac": amac,
            "m1_ahp_p0": ahp[0], "m1_ahp_p1": ahp[1], "m1_ahp_p2": ahp[2]}


SCENARIOS = {
    "Ege'den İstanbul'a standart sevkiyat": {
        "aciklama": "Muğla çıkışlı 18 tonluk yük; maliyet ve çevre dengeli, süre ikinci planda.",
        "state": _s1("Muğla", ["Balıkesir", "İzmir", "Bursa", "İstanbul"], 18.0, False, "Mesafe (km)", [1, 0, -1])},
    "Yeşil lojistik (karbon öncelikli)": {
        "aciklama": "Ankara çıkışlı 22 ton; karbon ayak izi maliyetten 5 kat önemli. Elektrikli seçenekler öne çıkar.",
        "state": _s1("Ankara", ["Kayseri", "Adana", "Gaziantep"], 22.0, False, "Mesafe (km)", [1, -4, -5])},
    "Acil sevkiyat (hız öncelikli)": {
        "aciklama": "Ankara çıkışlı 8 ton; teslimat süresi maliyet ve çevreden 5 kat önemli, rota süreye göre optimize edilir.",
        "state": _s1("Ankara", ["Eskişehir", "Bursa", "İstanbul"], 8.0, False, "Süre (saat)", [-4, 0, 4])},
    "Ağır yük, çok duraklı (40 ton)": {
        "aciklama": "Adana çıkışlı 40 ton, 5 durak, merkeze dönüş; maliyet öncelikli. Gereken araç adedi öne çıkar.",
        "state": _s1("Adana", ["Mersin", "Antalya", "Konya", "Kayseri", "Gaziantep"], 40.0, True, "Süre (saat)",
                     [3, 2, -1])},
}
scenario_picker("m1", SCENARIOS, "modul1_hesapla")

# ------------------------------------------------------------------ GİRDİLER
with st.expander("⚙️ Rota ve karar girdileri", expanded=not st.session_state.modul1_hesapla):
    c1, c2 = st.columns(2)
    with c1:
        baslangic = place_picker("Çıkış noktası (merkez)", PLACE_OPTIONS, "Muğla", key="m1_bas", multi=False)
        hedef_secim = place_picker("Uğranacak duraklar (yazarak arayın, birden fazla seçin)", PLACE_OPTIONS,
                                   ["Balıkesir", "İzmir", "Bursa", "İstanbul"], key="m1_dur")
        yuk_tonaji = st.number_input("Toplam taşınacak yük (ton)", min_value=1.0, max_value=100.0, value=18.0, key="m1_yuk")
        k1, k2 = st.columns(2)
        donus = k1.checkbox("Merkeze geri dön", value=False, key="m1_donus")
        amac = k2.radio("Rota amacı", ["Mesafe (km)", "Süre (saat)"], horizontal=True, key="m1_amac")
    with c2:
        ahp = ahp_panel(CRITERIA, [1, 0, -1], key="m1_ahp", short=["Maliyet", "Süre", "CO₂"])

    st.markdown("**Filo parametreleri** (varsayımlardır; tabloyu düzenleyerek kendi değerlerinizi girebilirsiniz)")
    fleet_in = st.data_editor(DEFAULT_FLEET, num_rows="dynamic", use_container_width=True, key="m1_fleet",
                              hide_index=True)
    st.caption("➕ Yeni araç eklemek için tablonun altındaki boş satıra tıklayın ve tüm hücreleri doldurun. "
               "Satırı silmek için sol kenardan seçip Delete tuşuna basın.")

if st.button("Rota ve filo optimizasyonunu başlat", use_container_width=True, type="primary"):
    st.session_state.modul1_hesapla = True

# ------------------------------------------------------------------ HESAP
if st.session_state.modul1_hesapla:
    hedef_adlari = [h for h in hedef_secim if h != baslangic]
    if not hedef_adlari:
        st.error("En az bir durak girin.")
        st.stop()
    if len(hedef_adlari) > 12:
        st.warning("Hız için ilk 12 durak kullanıldı.")
        hedef_adlari = hedef_adlari[:12]

    with st.spinner("Konumlar bulunuyor, karayolu matrisi çekiliyor ve rota optimize ediliyor..."):
        orijin, eksik0 = geocode_many([baslangic])
        if not orijin:
            st.error(f"Çıkış noktası bulunamadı: '{baslangic}'. Şehir adını veya 'enlem, boylam' girin.")
            st.stop()
        duraklar, eksik = geocode_many(hedef_adlari)
        if eksik:
            st.warning("Bulunamayan duraklar atlandı: " + ", ".join(eksik))
        if not duraklar:
            st.error("Hiçbir durak bulunamadı.")
            st.stop()

        noktalar = orijin + duraklar
        isimler = [p["isim"] for p in noktalar]
        coords = [(p["lat"], p["lon"]) for p in noktalar]

        dist_km, dur_h, kaynak, gercek = route_matrices(coords)
        D = dist_km if amac.startswith("Mesafe") else dur_h
        tsp = solve_tsp(D.tolist(), start=0, closed=donus)

        sira = tsp["order"] + ([0] if donus else [])
        sira_isim = [isimler[i] for i in sira]
        sira_coord = [coords[i] for i in sira]
        etaplar = pd.DataFrame([{
            "Etap": f"{isimler[a]} ➔ {isimler[b]}", "Mesafe (km)": round(dist_km[a][b], 1),
            "Süre (sa)": round(dur_h[a][b], 2)} for a, b in zip(sira, sira[1:])])

        rota = osrm_route(sira_coord) if gercek else None
        toplam_km = rota["km"] if rota else float(etaplar["Mesafe (km)"].sum())
        toplam_sa = rota["h"] if rota else float(etaplar["Süre (sa)"].sum())

        # ---- filo değerlendirme
        fleet = clean_table(fleet_in, C_ARAC, numeric_cols=[C_KAP, C_MAL, C_HIZ, C_CO2, C_MENZIL, C_MOLA])
        fleet[C_KAP] = fleet[C_KAP].clip(lower=0.1)
        fleet[C_MENZIL] = fleet[C_MENZIL].clip(lower=10)
        if fleet.empty:
            st.error("Filo tablosunda geçerli satır yok.")
            st.stop()

        satirlar = []
        for _, v in fleet.iterrows():
            adet = int(math.ceil(yuk_tonaji / v[C_KAP]))
            mola = max(0, int(math.ceil(toplam_km / v[C_MENZIL])) - 1)
            sure = toplam_sa * v[C_HIZ] + mola * v[C_MOLA]
            maliyet = adet * toplam_km * v[C_MAL]
            co2 = toplam_km * yuk_tonaji * v[C_CO2] / 1000.0
            satirlar.append([v[C_ARAC], adet, mola, maliyet, sure, co2])
        ev = pd.DataFrame(satirlar, columns=["Araç", "Gereken Adet", "Şarj/Mola Sayısı", "Maliyet (₺)",
                                              "Süre (sa)", "CO₂ (kg)"])
        X = ev[["Maliyet (₺)", "Süre (sa)", "CO₂ (kg)"]].values
        BENEFIT = [False, False, False]
        w = ahp["weights"]
        tp = topsis(X, w, BENEFIT)
        ev["TOPSIS Skoru"] = tp["scores"]
        sirali = ev.sort_values("TOPSIS Skoru", ascending=False).reset_index(drop=True)
        sirali.insert(0, "Sıra", range(1, len(sirali) + 1))
        kazanan = sirali.iloc[0]
        ikinci = sirali.iloc[1] if len(sirali) > 1 else None

        stab_rows = []
        for st_ in stability(X, w, BENEFIT):
            esik = "Hiçbir değerde değişmiyor" if st_["esik"] is None else f"%{st_['esik'] * 100:.0f}"
            yeni = "—" if st_["esik"] is None else ev["Araç"].iloc[st_["yeni_kazanan"]]
            stab_rows.append({"Kriter": CRITERIA[st_["kriter"]], "Mevcut ağırlık": f"%{st_['mevcut'] * 100:.0f}",
                              "Birinciyi değiştiren eşik": esik, "Yeni birinci": yeni})
        stab_df = pd.DataFrame(stab_rows)
        olasilik = monte_carlo_win_prob(X, w, BENEFIT)
        yol_koord = [(c[1], c[0]) for c in rota["geometry"]["coordinates"]] if rota else sira_coord

    # ------------------------------------------------------------ SONUÇ
    geo_notice()
    zincir = " ➔ ".join(sira_isim)
    log_decision("Şehirler Arası", f"{int(kazanan['Gereken Adet'])} × {kazanan['Araç']}", {
        "Mesafe (km)": toplam_km, "Süre (sa)": toplam_sa, "Maliyet (₺)": kazanan["Maliyet (₺)"],
        "CO₂ (kg)": kazanan["CO₂ (kg)"], "TOPSIS skoru": kazanan["TOPSIS Skoru"],
        "Araç adedi": kazanan["Gereken Adet"]}, f"{baslangic} → {', '.join(hedef_adlari)} · {yuk_tonaji:g} t")
    callout("success", "Rota optimizasyonu tamamlandı", zincir)
    if not gercek:
        callout("warn", "Yedek hesap kullanıldı", "OSRM'ye ulaşılamadı; mesafeler kuş uçuşu × 1,25 yol katsayısı ile "
                "tahmin edildi. Sonuçlar yaklaşıktır.")

    t_ozet, t_harita, t_karar, t_duyar = st.tabs(["📋 Özet", "🗺️ Rota haritası", "⚖️ Filo karar analizi",
                                                   "🔬 Duyarlılık ve risk"])

    with t_ozet:
        kpi_row([
            ("Toplam karayolu", f"{fmt_int(toplam_km)} km", f"{len(sira) - 1} etap"),
            ("Tahmini süre (en hızlı araç)", f"{fmt_num(toplam_sa, 1)} sa"),
            ("Önerilen filo", f"{int(kazanan['Gereken Adet'])} × {kazanan['Araç']}"),
            ("Maliyet", f"{fmt_int(kazanan['Maliyet (₺)'])} ₺"),
            ("Karbon ayak izi", f"{fmt_int(kazanan['CO₂ (kg)'])} kg"),
        ])
        st.markdown("")
        a, b = st.columns([3, 2])
        with a:
            st.markdown("#### Neden bu filo?")
            neden = (f"**{kazanan['Araç']}** TOPSIS skoru **{kazanan['TOPSIS Skoru']:.3f}** ile birinci. "
                     f"Yük {fmt_num(yuk_tonaji, 1)} ton olduğundan {int(kazanan['Gereken Adet'])} araç gerekiyor; "
                     f"{int(kazanan['Şarj/Mola Sayısı'])} şarj/mola durağı planlandı.")
            if ikinci is not None:
                neden += (f" En yakın rakip **{ikinci['Araç']}** ({ikinci['TOPSIS Skoru']:.3f}); fark "
                          f"{kazanan['TOPSIS Skoru'] - ikinci['TOPSIS Skoru']:.3f}.")
            st.markdown(neden)
            st.markdown(f"**Rota yöntemi:** {tsp['method']}  \n**Veri kaynağı:** {kaynak}")
            if tsp["improvement_pct"] > 0.05:
                st.metric("Greedy (en yakın komşu) rotaya göre kazanç", f"%{tsp['improvement_pct']:.1f}",
                          f"{amac.split(' ')[0].lower()} bazında")
            else:
                st.caption("Greedy rota zaten en iyi çözümle aynı.")
        with b:
            st.markdown("#### Etap detayı")
            st.dataframe(etaplar, use_container_width=True, hide_index=True)
        st.markdown("---")

        def _folium():
            m = folium.Map(location=np.mean(sira_coord, axis=0).tolist(), zoom_start=6, tiles="CartoDB dark_matter")
            if rota:
                folium.GeoJson(rota["geometry"], style_function=lambda x: {"color": "#00C896", "weight": 4}).add_to(m)
            else:
                folium.PolyLine(sira_coord, color="#00C896", weight=3, dash_array="8").add_to(m)
            for k, (lat, lon) in enumerate(sira_coord):
                renk = "#00C896" if k == 0 else ("#FF4B4B" if k == len(sira_coord) - 1 else "#FFB020")
                html = (f'<div style="background:{renk};color:#0E1117;width:26px;height:26px;border-radius:50%;'
                        f'font-weight:800;text-align:center;line-height:26px;border:2px solid #fff;">{k}</div>')
                folium.Marker([lat, lon], tooltip=f"{k}. durak: {sira_isim[k]}",
                              icon=folium.DivIcon(html=html, icon_size=(26, 26), icon_anchor=(13, 13))).add_to(m)
            m.fit_bounds([[min(c[0] for c in sira_coord), min(c[1] for c in sira_coord)],
                          [max(c[0] for c in sira_coord), max(c[1] for c in sira_coord)]])
            return m

        def _deck():
            pts = [{"lat": la, "lon": lo, "label": str(k), "name": f"{k}. durak: {sira_isim[k]}",
                    "color": "#00C896" if k == 0 else ("#FF4B4B" if k == len(sira_coord) - 1 else "#FFB020"),
                    "radius": 11} for k, (la, lo) in enumerate(sira_coord)]
            return route_deck(paths=[{"coords": yol_koord, "color": "#00C896", "name": "Optimize rota"}],
                              points=pts, pitch=40)

        def _rapor():
            from utils import report as R
            adlar_v = ev["Araç"].tolist()
            pts = []
            for k, (la, lo) in enumerate(sira_coord):
                renk = R.TEAL if k == 0 else (R.RED if k == len(sira_coord) - 1 else R.AMBER)
                pts.append({"lat": la, "lon": lo, "label": f"{k} · {sira_isim[k]}", "color": renk, "size": 90})
            tablolar = {
                "Rota Etapları": etaplar, "Filo Karar Matrisi": sirali,
                "AHP Ağırlıkları": pd.DataFrame({"Kriter": CRITERIA, "Ağırlık": np.round(w, 4)}),
                "Karar Kararlılığı": stab_df,
                "Monte Carlo": pd.DataFrame({"Araç": adlar_v, "1. gelme olasılığı (%)": np.round(olasilik * 100, 1)}),
                "Filo Parametreleri": fleet}
            gorseller = [
                ("Optimize edilmiş rota", R.map_png("Optimize edilmiş rota", paths=[{"coords": yol_koord, "color": R.TEAL,
                 "lw": 2.4}], points=pts, legend=[(R.TEAL, "Çıkış"), (R.AMBER, "Ara durak"), (R.RED, "Son durak")])),
                ("Filo TOPSIS skorları", R.bar_png("TOPSIS uygunluk skoru", adlar_v, ev["TOPSIS Skoru"].values)),
                ("Kriter performansı (1 = en iyi)", R.radar_png("Kriter performansı", adlar_v, CRITERIA,
                                                               utility_matrix(X, BENEFIT))),
                ("Ağırlık belirsizliği altında 1. gelme olasılığı",
                 R.bar_png("Monte Carlo: 1. gelme olasılığı (%)", adlar_v, olasilik * 100, fmt="%{:.0f}"))]
            return tablolar, gorseller

        export_panel("m1", "nexus_modul1_rapor", "Şehirler Arası Lojistik ve Filo Optimizasyonu Raporu",
                     f"Rota: {zincir}", [
                         ("Toplam karayolu", f"{fmt_int(toplam_km)} km"), ("Tahmini süre", f"{fmt_num(toplam_sa, 1)} sa"),
                         ("Taşınan yük", f"{fmt_num(yuk_tonaji, 1)} ton"),
                         ("Önerilen filo", f"{int(kazanan['Gereken Adet'])} × {kazanan['Araç']}"),
                         ("TOPSIS skoru", f"{kazanan['TOPSIS Skoru']:.3f}"),
                         ("Maliyet", f"{fmt_int(kazanan['Maliyet (₺)'])} ₺"),
                         ("Karbon ayak izi", f"{fmt_int(kazanan['CO₂ (kg)'])} kg"),
                         ("Rota yöntemi", tsp["method"]), ("Veri kaynağı", kaynak)], _rapor, deck=_deck, fmap=_folium,
                     notes=["Filo parametreleri (maliyet, hız çarpanı, CO₂, menzil) varsayımdır; tabloda düzenlenebilir.",
                            "Kapasite kısıttır: yük, gereken araç adedini belirler.",
                            "AHP ağırlıkları karar vericinin öznel yargısıdır; CR = %.3f." % ahp["cr"],
                            "Mesafe ve süreler OSRM karayolu verisine dayanır; erişilemezse Haversine × 1,25 kullanılır."])

    with t_harita:
        mod = st.radio("Harita türü", ["3D (Pydeck)", "Klasik (Folium)"], horizontal=True, key="m1_map_mode")
        if mod.startswith("3D"):
            show_deck(_deck(), 540)
            st.caption("Haritayı sağ tuşla sürükleyerek eğebilir, tekerlekle yakınlaştırabilirsiniz. "
                       "🟢 çıkış · 🟠 ara durak · 🔴 son durak.")
        else:
            show_map(_folium(), 520, key="m1_map")

    with t_karar:
        a, b = st.columns(2)
        with a:
            st.plotly_chart(charts.score_bar(ev["Araç"].tolist(), ev["TOPSIS Skoru"].values),
                            use_container_width=True)
            st.plotly_chart(charts.donut(CRITERIA, w), use_container_width=True)
        with b:
            U = utility_matrix(X, BENEFIT)
            st.plotly_chart(charts.radar(ev["Araç"].tolist(), CRITERIA, U), use_container_width=True)
        st.markdown("#### Karar matrisi")
        st.dataframe(sirali, use_container_width=True, hide_index=True, column_config={
            "TOPSIS Skoru": st.column_config.ProgressColumn("TOPSIS Skoru", min_value=0.0, max_value=1.0,
                                                           format="%.3f"),
            "Maliyet (₺)": st.column_config.NumberColumn(format="%d"),
            "CO₂ (kg)": st.column_config.NumberColumn(format="%d"),
            "Süre (sa)": st.column_config.NumberColumn(format="%.1f")})
        st.caption("Üç kriter de 'küçük iyi' (maliyet) türündedir. Kapasite bir kriter değil kısıttır: yük, "
                   "gereken araç adedini belirler ve maliyet/CO₂ değerlerine yansır.")

    with t_duyar:
        st.markdown("Ağırlıklar öznel olduğundan karar vericiye şu soru sorulur: **tercihler biraz değişirse sonuç "
                    "değişir mi?**")
        secim = st.selectbox("Ağırlığı değiştirilecek kriter", CRITERIA, key="m1_sens_crit")
        k = CRITERIA.index(secim)
        grid, S = weight_sweep(X, w, BENEFIT, k)
        st.plotly_chart(charts.sweep_chart(grid, S, ev["Araç"].tolist(), secim, float(w[k])),
                        use_container_width=True)

        st.markdown("#### Karar kararlılığı")
        st.dataframe(stab_df, use_container_width=True, hide_index=True)

        st.markdown("#### Monte Carlo: ağırlık belirsizliği")
        st.plotly_chart(charts.winprob_bar(ev["Araç"].tolist(), olasilik), use_container_width=True)
        en_iyi = int(np.argmax(olasilik))
        st.caption(f"1500 rastgele ağırlık setinde **{ev['Araç'].iloc[en_iyi]}** %{olasilik[en_iyi] * 100:.0f} "
                   "olasılıkla birinci geldi. Yüksek oran, kararın tercih belirsizliğine karşı sağlam olduğunu gösterir.")


    from utils.firebase_sync import render_mobile_publish_box

    st.markdown("---")
    render_mobile_publish_box(
        module_key="m1",
        default_title=f"{baslangic} → {', '.join(hedef_adlari)} ({fmt_num(yuk_tonaji, 1)} ton)",
        default_region=zincir,
        default_role="bolge_yoneticisi",
        metrics={
            "Önerilen Filo": f"{int(kazanan['Gereken Adet'])} × {kazanan['Araç']}",
            "Toplam Mesafe": f"{fmt_int(toplam_km)} km",
            "Tahmini Süre": f"{fmt_num(toplam_sa, 1)} sa",
            "Maliyet": f"{fmt_int(kazanan['Maliyet (₺)'])} ₺",
            "CO₂ Emisyonu": f"{fmt_int(kazanan['CO₂ (kg)'])} kg",
        },
        map_data={
            "paths": [{"name": "Optimize Rota", "color": "#00C896", "coords": yol_koord}],
            "markers": [
                {
                    "lat": la,
                    "lon": lo,
                    "label": f"{k}. {sira_isim[k]}",
                    "color": "#00C896" if k == 0 else ("#FF4B4B" if k == len(sira_coord) - 1 else "#FFB020"),
                }
                for k, (la, lo) in enumerate(sira_coord)
            ],
        },
    )
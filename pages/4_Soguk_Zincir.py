import folium
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import charts
from utils.geo import geocode_many, haversine_matrix, osrm_route, route_matrices
from utils.maps import route_deck, show_deck
from utils.places import HOSPITAL_OPTIONS, hospital_label
from utils.mcdm import topsis, utility_matrix
from utils.routing import solve_vrptw

from utils.thermal import simulate, temp_at
from utils.ui import (ahp_panel, callout, clean_table, export_panel, fmt_int, fmt_num, geo_notice, kpi_row,
                      log_decision, page_header, place_picker, scenario_picker, setup_page, show_map)
from utils.ui import render_brand_logo
render_brand_logo()
setup_page("Soğuk Zincir", "❄️")
page_header(
    "Tıbbi Ürün ve Soğuk Zincir (VRPTW) KDS",
    "Hastane zaman pencerelerini sağlayan teslimat sırasını bulur, ürün sıcaklığını zamana bağlı olarak (Newton ısınma "
    "yasası) simüle eder ve her aracı bozulma eşiğine karşı sınar. Eşiği aşan veya pencereyi kaçıran araç elenir, "
    "kalanlar AHP + TOPSIS ile sıralanır.",
    ["VRPTW", "Newton ısınma modeli", "Kısıt kontrolü", "AHP + TOPSIS"])

if "modul4_hesapla" not in st.session_state:
    st.session_state.modul4_hesapla = False

CRITERIA = ["Soğuk Zincir Güvenliği", "Teslimat Hızı", "Maliyet"]
BENEFIT = [True, False, False]  # güvenlik marjı: büyük iyi | süre, maliyet: küçük iyi

# Ürün parametreleri: başlangıç sıcaklığı, bozulma eşiği, paket termal zaman sabiti τ (saat). Varsayımdır.
PRODUCTS = {
    "💉 mRNA Aşısı (-20°C)": dict(t0=-20.0, limit=-15.0, tau=36.0),
    "🩸 Kan Torbaları (+4°C)": dict(t0=4.0, limit=10.0, tau=14.0),
    "🫀 Organ Nakli (+2°C)": dict(t0=2.0, limit=5.0, tau=10.0),
}

V_AD, V_MOD, V_SABIT, V_KM, V_LAM, V_TRAFIK, V_HIZ, V_MENZIL = (
    "Araç", "Mod", "Sabit (₺)", "Maliyet (₺/km)", "Isı sızıntısı λ", "Trafik duyarlılığı", "Hava hızı (km/s)",
    "Menzil (km)")
DEFAULT_VEH = pd.DataFrame([
    ["Standart Frigofirik Kamyonet", "Kara", 150.0, 9.0, 0.60, 1.00, 0.0, 600.0],
    ["VIP Soğutuculu Ambulans", "Kara", 500.0, 22.0, 0.30, 0.35, 0.0, 600.0],
    ["Medikal Drone Kargo", "Hava", 900.0, 15.0, 1.00, 0.00, 65.0, 30.0],
], columns=[V_AD, V_MOD, V_SABIT, V_KM, V_LAM, V_TRAFIK, V_HIZ, V_MENZIL])

# ------------------------------------------------------------------ HAZIR SENARYOLAR
MRNA, KAN, ORGAN = list(PRODUCTS.keys())
SB, ED, EGE, DEU, TEP, KAT = ("İzmir Şehir Hastanesi", "Ege Üniversitesi Hastanesi", "Ege Üniversitesi Hastanesi",
                              "Dokuz Eylül Üniversitesi Hastanesi", "Tepecik Eğitim ve Araştırma Hastanesi",
                              "Katip Çelebi Üniversitesi Atatürk EAH")


def _s4(merkez, hast, urun, trafik, tamb, tw, ahp):
    return {"m4_merkez": merkez, "m4_hast": hast, "m4_urun": urun, "m4_trafik": trafik, "m4_tamb": tamb,
            "m4_tw": tw, "m4_ahp_p0": ahp[0], "m4_ahp_p1": ahp[1], "m4_ahp_p2": ahp[2]}


SCENARIOS = {
    "İzmir mRNA aşı dağıtımı (varsayılan)": {
        "aciklama": "Şehir Hastanesi'nden üç üniversite/eğitim hastanesine; geniş zaman pencereleri, mRNA yalıtımı güçlü.",
        "state": _s4(SB, [EGE, DEU, TEP], MRNA, 1.5, 32, {EGE: (60, 10), DEU: (90, 10), TEP: (120, 10)}, [2, 5, 1])},
    "İzmir organ nakli (kritik)": {
        "aciklama": "Organ dar eşikli (+5°C), dış sıcaklık 33°C, trafik yoğun. Kamyonet ve drone eşiği aşar ve elenir, ambulans geçer.",
        "state": _s4(SB, [EGE, DEU, TEP], ORGAN, 1.8, 33, {EGE: (70, 10), DEU: (100, 10), TEP: (130, 10)}, [4, 6, 1])},
    "Ankara yaz sıcağında kan nakli": {
        "aciklama": "Hacettepe'den iki hastaneye, 38°C dış sıcaklık ve yoğun trafik.",
        "state": _s4("Hacettepe Üniversitesi Hastaneleri", ["Gazi Üniversitesi Hastanesi", "Ankara Bilkent Şehir Hastanesi"],
                     KAN, 2.5, 38, {"Gazi Üniversitesi Hastanesi": (60, 8), "Ankara Bilkent Şehir Hastanesi": (90, 8)},
                     [2, 5, 1])},
    "İstanbul yoğun trafikte kan nakli": {
        "aciklama": "Çapa'dan üç hastaneye; trafik çarpanı 3,0. Kamyonet trafikte ısınır, drone menzile takılır, ambulans yetişir.",
        "state": _s4("İÜ Çapa Tıp Fakültesi Hastanesi", ["Cerrahpaşa Tıp Fakültesi Hastanesi",
                     "Başakşehir Çam ve Sakura Şehir Hastanesi", "Marmara Üniversitesi Pendik EAH"], KAN, 3.0, 30,
                     {"Cerrahpaşa Tıp Fakültesi Hastanesi": (90, 10),
                      "Başakşehir Çam ve Sakura Şehir Hastanesi": (150, 10),
                      "Marmara Üniversitesi Pendik EAH": (240, 10)}, [2, 4, 1])},
}
scenario_picker("m4", SCENARIOS, "modul4_hesapla")

# ------------------------------------------------------------------ GİRDİLER
with st.expander("⚙️ Sevkiyat, zaman penceresi ve termal girdiler", expanded=not st.session_state.modul4_hesapla):
    c1, c2 = st.columns(2)
    with c1:
        merkez = place_picker("Merkez kan/aşı bankası", HOSPITAL_OPTIONS, "İzmir Şehir Hastanesi", key="m4_merkez",
                              multi=False, fmt=hospital_label)
        hast_secim = place_picker("Teslimat yapılacak hastaneler (yazarak arayın)", HOSPITAL_OPTIONS,
                                  ["Ege Üniversitesi Hastanesi", "Dokuz Eylül Üniversitesi Hastanesi",
                                   "Tepecik Eğitim ve Araştırma Hastanesi"], key="m4_hast", fmt=hospital_label)
        urun_tipi = st.selectbox("Taşınacak tıbbi ürün", list(PRODUCTS.keys()), key="m4_urun")
        a1, a2 = st.columns(2)
        trafik = a1.slider("Trafik yoğunluğu çarpanı", 1.0, 3.0, 1.5, 0.1, key="m4_trafik",
                           help="Kara araçlarının seyahat süresini uzatır, dolayısıyla ısınma süresini artırır.")
        t_amb = a2.slider("Dış ortam sıcaklığı (°C)", 15, 45, 32, key="m4_tamb")
    with c2:
        ahp_res = ahp_panel(CRITERIA, [2, 5, 1], key="m4_ahp", short=["Güvenlik", "Hız", "Maliyet"])

    adlar = [h for h in hast_secim if h != merkez]
    tw_map = st.session_state.get("m4_tw", {})
    tw_df = pd.DataFrame({"Hastane": adlar,
                          "Pencere başı (dk)": [0] * len(adlar),
                          "Pencere sonu (dk)": [tw_map[n][0] if n in tw_map else 60 + 30 * i
                                                for i, n in enumerate(adlar)],
                          "Servis (dk)": [tw_map[n][1] if n in tw_map else 10 for n in adlar]})
    st.markdown("**Zaman pencereleri** (dakika; sevkiyatın depodan çıkışından itibaren)")
    tw_in = st.data_editor(tw_df, hide_index=True, num_rows="fixed", use_container_width=True,
                           key="m4_tw_" + "_".join(adlar) + f"_{st.session_state.get('m4_scn_ver', 0)}",
                           column_config={"Hastane": st.column_config.TextColumn(disabled=True),
                                          "Pencere başı (dk)": st.column_config.NumberColumn(min_value=0, step=5),
                                          "Pencere sonu (dk)": st.column_config.NumberColumn(min_value=1, step=5),
                                          "Servis (dk)": st.column_config.NumberColumn(min_value=0, step=1)})
    with st.expander("Gelişmiş: araç ve termal model parametreleri"):
        dwell_mult = st.slider("Teslimat anı ısı sızıntısı çarpanı", 1.0, 6.0, 3.0, 0.5,
                               help="Kapı açıkken ürün, yoldakine göre bu kadar kat hızlı ısınır.")
        tau_default = PRODUCTS[urun_tipi]["tau"]
        tau_pack = st.number_input("Paket termal zaman sabiti τ (saat)", 1.0, 120.0, float(tau_default), 1.0,
                                   key=f"tau_{urun_tipi}",
                                   help="Daha büyük τ = daha iyi yalıtım. Isı sızıntısı λ ile etkin τ = τ / λ olur.")
        veh_in = st.data_editor(DEFAULT_VEH, hide_index=True, num_rows="dynamic", use_container_width=True,
                                key="m4_veh",
                                column_config={V_MOD: st.column_config.SelectboxColumn(options=["Kara", "Hava"])})

if st.button("Termal rota ve araç optimizasyonunu başlat", use_container_width=True, type="primary"):
    st.session_state.modul4_hesapla = True

# ------------------------------------------------------------------ HESAP
if st.session_state.modul4_hesapla:
    if not adlar:
        st.error("En az bir hastane girin.")
        st.stop()
    urun = PRODUCTS[urun_tipi]
    with st.spinner("Konumlar bulunuyor, zaman pencereleri çözülüyor ve termal simülasyon çalıştırılıyor..."):
        dep, _ = geocode_many([merkez])
        if not dep:
            st.error(f"Merkez bulunamadı: '{merkez}'. Hastane adını veya 'enlem, boylam' girin.")
            st.stop()
        tw = tw_in.copy()
        bul, eksik = geocode_many(tw["Hastane"].tolist())
        if eksik:
            st.warning("Bulunamayan hastaneler atlandı: " + ", ".join(eksik) +
                       ". İpucu: hastane adı yerine 'enlem, boylam' girmeyi deneyebilirsiniz.")
        tw = tw[tw["Hastane"].isin([b["isim"] for b in bul])].reset_index(drop=True)
        if tw.empty:
            st.error("Hiçbir hastane bulunamadı.")
            st.stop()
        konum = {b["isim"]: (b["lat"], b["lon"]) for b in bul}
        isimler = [merkez] + tw["Hastane"].tolist()
        coords = [(dep[0]["lat"], dep[0]["lon"])] + [konum[h] for h in tw["Hastane"]]
        n = len(coords) - 1
        tw_s = [0.0] + [float(x) for x in tw["Pencere başı (dk)"]]
        tw_e = [0.0] + [float(x) for x in tw["Pencere sonu (dk)"]]
        svc = [0.0] + [float(x) for x in tw["Servis (dk)"]]

        dist_road, dur_road, kaynak, gercek = route_matrices(coords, fallback_circuity=1.3, fallback_speed=40.0)
        hav = haversine_matrix(coords)

        veh = clean_table(veh_in, V_AD, numeric_cols=[V_SABIT, V_KM, V_LAM, V_TRAFIK, V_HIZ, V_MENZIL],
                          text_cols=[V_MOD])
        if veh.empty:
            st.error("Araç tablosunda geçerli satır yok.")
            st.stop()

        sonuc = {}
        for v in veh.to_dict("records"):
            hava = v[V_MOD] == "Hava"
            if hava:
                dist = hav
                T = dist / max(v[V_HIZ], 1.0) * 60.0
            else:
                dist = dist_road
                T = dur_road * 60.0 * (1.0 + (trafik - 1.0) * v[V_TRAFIK])
            plan = solve_vrptw(T.tolist(), svc, tw_s, tw_e)
            sira = [0] + plan["order"]
            km = float(sum(dist[a][b] for a, b in zip(sira, sira[1:])))
            lam = max(v[V_LAM], 0.05)
            sim = simulate(urun["t0"], float(t_amb), tau_pack / lam, plan["schedule"], dwell_mult)
            tepe = float(sim["sicaklik"].max())
            marj = urun["limit"] - tepe
            menzil_ok = km <= v[V_MENZIL]
            uygun = marj >= 0 and plan["late"] <= 1e-6 and menzil_ok
            neden = []
            if marj < 0:
                neden.append(f"sıcaklık eşiği aşıldı (+{-marj:.1f}°C)")
            if plan["late"] > 1e-6:
                neden.append(f"zaman penceresi ihlali ({plan['late']:.0f} dk)")
            if not menzil_ok:
                neden.append(f"menzil yetersiz ({km:.0f} > {v[V_MENZIL]:.0f} km)")
            sonuc[v[V_AD]] = {"plan": plan, "sira": sira, "km": km, "sim": sim, "tepe": tepe, "marj": marj,
                              "uygun": uygun, "neden": ", ".join(neden) if neden else "Tüm kısıtlar sağlandı",
                              "maliyet": v[V_SABIT] + v[V_KM] * km, "sure": plan["end"], "hava": hava}

        adlar_v = list(sonuc.keys())
        X = np.array([[sonuc[a]["marj"], sonuc[a]["sure"], sonuc[a]["maliyet"]] for a in adlar_v])
        mask = np.array([sonuc[a]["uygun"] for a in adlar_v])
        w = ahp_res["weights"]
        hic_uygun_yok = not mask.any()
        if hic_uygun_yok:
            tp_scores = np.full(len(adlar_v), np.nan)
            sec = int(np.argmax(X[:, 0]))
        else:
            tp_scores = topsis(X, w, BENEFIT, mask)["scores"]
            sec = int(np.nanargmax(tp_scores))
        secilen = adlar_v[sec]
        S = sonuc[secilen]
        sira_coord = [coords[i] for i in S["sira"]]
        geo = None if S["hava"] or not gercek else osrm_route(sira_coord)
        yol_koord = [(c[1], c[0]) for c in geo["geometry"]["coordinates"]] if geo else sira_coord

    # ------------------------------------------------------------ SONUÇ
    geo_notice()
    log_decision("Soğuk Zincir", f"{secilen} ({'güvenli' if S['uygun'] else 'riskli'})", {
        "Tepe sıcaklık (°C)": S["tepe"], "Güvenlik marjı (°C)": S["marj"], "Görev süresi (dk)": S["sure"],
        "Mesafe (km)": S["km"], "Maliyet (₺)": S["maliyet"],
        "Uygun araç sayısı": int(mask.sum())},
        f"{urun_tipi} · {merkez} → " + ", ".join(isimler[1:]) + f" · trafik {trafik:.1f} · {t_amb}°C")
    if hic_uygun_yok:
        callout("danger", "Hiçbir araç tüm kısıtları sağlayamıyor",
                f"Sıcaklık marjı en yüksek olan <b>{secilen}</b> gösteriliyor. Zaman pencerelerini gevşetin, "
                "yalıtımı (τ) artırın veya ürün sayısını azaltın.")
    else:
        callout("success", "Termal rota ve araç optimizasyonu tamamlandı",
                f"Önerilen araç: <b>{secilen}</b> · Rota: " + " ➔ ".join(isimler[i] for i in S["sira"]))
    if not gercek:
        callout("warn", "Yedek hesap kullanıldı", "OSRM'ye ulaşılamadı; kara süreleri kuş uçuşu × 1,3 ve 40 km/s "
                "ile tahmin edildi.")

    t_ozet, t_termal, t_harita, t_karar = st.tabs(["📋 Özet", "🌡️ Termal simülasyon", "🗺️ Rota",
                                                    "⚖️ Araç karar analizi"])

    with t_ozet:
        kpi_row([
            ("Soğuk zincir", "✅ GÜVENLİ" if S["uygun"] else "⚠️ KRİTİK RİSK",
             f"marj {S['marj']:+.1f}°C"),
            ("Tepe sıcaklık", f"{S['tepe']:.1f} °C", f"eşik {urun['limit']:.0f} °C"),
            ("Toplam görev süresi", f"{fmt_num(S['sure'], 0)} dk"),
            ("Mesafe", f"{fmt_num(S['km'], 1)} km"),
            ("Maliyet", f"{fmt_int(S['maliyet'])} ₺"),
        ])
        st.markdown("#### Teslimat çizelgesi (seçilen araç)")
        satir = []
        for e in S["plan"]["schedule"]:
            ad = isimler[e["node"]]
            satir.append({
                "Hastane": ad, "Varış (dk)": round(e["arrival"]), "Bekleme (dk)": round(e["wait"]),
                "Pencere": f"{tw_s[e['node']]:.0f}–{tw_e[e['node']]:.0f}",
                "Ürün sıcaklığı (°C)": round(temp_at(S["sim"], e["arrival"]), 1),
                "Durum": "✅ Zamanında" if e["late"] <= 1e-6 else f"⚠️ {e['late']:.0f} dk gecikme"})
        cizelge = pd.DataFrame(satir)
        st.dataframe(cizelge, use_container_width=True, hide_index=True)
        st.caption(f"Sıralama yöntemi: {S['plan']['method']}. Amaç: önce toplam gecikmeyi sıfırlamak, sonra görev "
                   "süresini en aza indirmek.")
        ozet = pd.DataFrame([{
            "Araç": a, "Uygun": "Evet" if sonuc[a]["uygun"] else "Hayır", "Gerekçe": sonuc[a]["neden"],
            "Tepe °C": round(sonuc[a]["tepe"], 1), "Marj °C": round(sonuc[a]["marj"], 1),
            "Süre (dk)": round(sonuc[a]["sure"]), "Mesafe (km)": round(sonuc[a]["km"], 1),
            "Maliyet (₺)": round(sonuc[a]["maliyet"]), "TOPSIS": None if np.isnan(tp_scores[i]) else round(tp_scores[i], 3)}
            for i, a in enumerate(adlar_v)])
        st.markdown("---")

        def _folium():
            m = folium.Map(location=list(coords[0]), zoom_start=11, tiles="CartoDB dark_matter")
            if geo:
                folium.GeoJson(geo["geometry"], style_function=lambda x: {"color": "#2ED3E6", "weight": 4}).add_to(m)
            else:
                folium.PolyLine(sira_coord, color="#2ED3E6", weight=3, opacity=0.9, dash_array="10").add_to(m)
            folium.Marker(list(coords[0]), tooltip=f"{merkez} (çıkış)",
                          icon=folium.Icon(color="blue", icon="home")).add_to(m)
            for e in S["plan"]["schedule"]:
                T_var = temp_at(S["sim"], e["arrival"])
                ok = T_var <= urun["limit"] and e["late"] <= 1e-6
                html = (f'<div style="background:{"#00C896" if ok else "#FF4B4B"};color:#0E1117;width:26px;height:26px;'
                        f'border-radius:50%;font-weight:800;text-align:center;line-height:26px;border:2px solid #fff;">'
                        f'{S["sira"].index(e["node"])}</div>')
                folium.Marker(list(coords[e["node"]]),
                              tooltip=f"{isimler[e['node']]} · varış {e['arrival']:.0f} dk · {T_var:.1f}°C",
                              icon=folium.DivIcon(html=html, icon_size=(26, 26), icon_anchor=(13, 13))).add_to(m)
            return m

        def _deck():
            pts = [{"lat": coords[0][0], "lon": coords[0][1], "label": "Çıkış", "name": f"{merkez} (çıkış)",
                    "color": "#3498DB", "radius": 12}]
            for e in S["plan"]["schedule"]:
                T_var = temp_at(S["sim"], e["arrival"])
                ok = T_var <= urun["limit"] and e["late"] <= 1e-6
                pts.append({"lat": coords[e["node"]][0], "lon": coords[e["node"]][1],
                            "label": str(S["sira"].index(e["node"])),
                            "name": f"{isimler[e['node']]} · varış {e['arrival']:.0f} dk · {T_var:.1f}°C",
                            "color": "#00C896" if ok else "#FF4B4B", "radius": 11})
            return route_deck(paths=[{"coords": yol_koord, "color": "#2ED3E6", "name": f"Rota ({secilen})"}],
                              points=pts, pitch=45)

        def _rapor():
            from utils import report as R
            pts = [{"lat": coords[0][0], "lon": coords[0][1], "label": f"Çıkış · {merkez}", "color": R.BLUE, "size": 130}]
            for e in S["plan"]["schedule"]:
                ok = temp_at(S["sim"], e["arrival"]) <= urun["limit"] and e["late"] <= 1e-6
                pts.append({"lat": coords[e["node"]][0], "lon": coords[e["node"]][1],
                            "label": f"{S['sira'].index(e['node'])} · {isimler[e['node']]}",
                            "color": R.TEAL if ok else R.RED, "size": 100})
            seri = [{"name": a, "x": sonuc[a]["sim"]["dk"], "y": sonuc[a]["sim"]["sicaklik"],
                     "ls": "-" if sonuc[a]["uygun"] else ":", "lw": 3.2 if a == secilen else 1.8} for a in adlar_v]
            sim_tab = S["sim"].copy()
            sim_tab.columns = ["Süre (dk)", "Sıcaklık (°C)"]
            tablolar = {"Araç Karşılaştırma": ozet, "Teslimat Çizelgesi": cizelge,
                        "Zaman Pencereleri": tw, "Sıcaklık Eğrisi (seçilen)": sim_tab.round(2),
                        "Araç Parametreleri": veh}
            gorseller = [
                ("Teslimat rotası", R.map_png(f"Teslimat rotası ({secilen})", paths=[{"coords": yol_koord, "color": R.CYAN,
                 "lw": 2.4, "ls": "--" if S["hava"] else "-"}], points=pts,
                 legend=[(R.BLUE, "Çıkış"), (R.TEAL, "Güvenli teslimat"), (R.RED, "Risk / gecikme")])),
                ("Ürün sıcaklığının zamana göre değişimi", R.lines_png(
                    "Ürün sıcaklığı (sarı bantlar: teslimat anları, kesik: kısıt ihlali)", seri, "Sevkiyat süresi (dk)",
                    "Sıcaklık (°C)", hline=urun["limit"], hline_label=f"Bozulma eşiği ({urun['limit']:.0f}°C)",
                    spans=[(e["start"], e["depart"]) for e in S["plan"]["schedule"]])),
                ("Araç TOPSIS skorları", R.bar_png("TOPSIS uygunluk skoru (elenen araçlar skor almaz)", adlar_v, tp_scores)),
                ("Kriter performansı (1 = en iyi)", R.radar_png("Kriter performansı", adlar_v, CRITERIA,
                                                               utility_matrix(X, BENEFIT, mask if mask.any() else None)))]
            return tablolar, gorseller

        export_panel("m4", "nexus_modul4_rapor", "Soğuk Zincir (VRPTW) Karar Raporu",
                     f"{urun_tipi} · Rota: " + " ➔ ".join(isimler[i] for i in S["sira"]), [
                         ("Önerilen araç", secilen), ("Soğuk zincir", "Güvenli" if S["uygun"] else "Kritik risk"),
                         ("Tepe sıcaklık", f"{S['tepe']:.1f} °C (eşik {urun['limit']:.0f} °C)"),
                         ("Görev süresi", f"{fmt_num(S['sure'], 0)} dk"), ("Mesafe", f"{fmt_num(S['km'], 1)} km"),
                         ("Maliyet", f"{fmt_int(S['maliyet'])} ₺"), ("Dış sıcaklık", f"{t_amb} °C"),
                         ("Trafik çarpanı", f"{trafik:.1f}")], _rapor, deck=_deck, fmap=_folium,
                     notes=["Termal model: Newton ısınma yasası, τ_etkin = τ / λ; teslimat anında ısı sızıntısı çarpanı uygulanır.",
                            "Ürün eşikleri, τ ve araç parametreleri varsayımdır; tablolardan düzenlenebilir.",
                            "Kısıt ihlali olan araçlar (sıcaklık, zaman penceresi, menzil) TOPSIS dışında bırakılır.",
                            "Tek araçlı, açık rotalı VRPTW indirgemesidir."])

    with t_termal:
        fig = go.Figure()
        for i, a in enumerate(adlar_v):
            fig.add_trace(go.Scatter(x=sonuc[a]["sim"]["dk"], y=sonuc[a]["sim"]["sicaklik"], mode="lines", name=a,
                                     line=dict(color=charts.PALETTE[i % len(charts.PALETTE)],
                                               width=4 if a == secilen else 2,
                                               dash="solid" if sonuc[a]["uygun"] else "dot")))
        fig.add_hline(y=urun["limit"], line_dash="dash", line_color="#FF4B4B",
                      annotation_text=f"Bozulma eşiği ({urun['limit']:.0f}°C)", annotation_position="bottom right")
        for e in S["plan"]["schedule"]:
            fig.add_vrect(x0=e["start"], x1=e["depart"], fillcolor="#FFB020", opacity=0.10, line_width=0)
        fig.update_layout(title="Ürün sıcaklığının zamana göre değişimi (sarı bantlar: teslimat anları)",
                          xaxis_title="Sevkiyat süresi (dk)", yaxis_title="Sıcaklık (°C)")
        st.plotly_chart(charts.finish(fig, 440), use_container_width=True)
        st.markdown("Model: **T(t+Δt) = T_dış − (T_dış − T(t)) · e^(−Δt·k/τ_etkin)**, τ_etkin = τ / λ. Yolda k = 1, "
                    f"teslimat anında k = {dwell_mult:.1f} (kapı açık). Kesik çizgiler kısıt ihlali olan araçlardır.")

    with t_harita:
        mod = st.radio("Harita türü", ["3D (Pydeck)", "Klasik (Folium)"], horizontal=True, key="m4_map_mode")
        if mod.startswith("3D"):
            show_deck(_deck(), 520)
            st.caption("🟢 güvenli ve zamanında teslimat · 🔴 sıcaklık eşiği veya zaman penceresi ihlali. "
                       "Haritayı sağ tuşla sürükleyerek eğebilirsiniz.")
        else:
            show_map(_folium(), 480, key="m4_map")

    with t_karar:
        a, b = st.columns(2)
        with a:
            st.plotly_chart(charts.score_bar(adlar_v, tp_scores), use_container_width=True)
        with b:
            st.plotly_chart(charts.radar(adlar_v, CRITERIA, utility_matrix(X, BENEFIT, mask if mask.any() else None)),
                            use_container_width=True)
        st.dataframe(ozet, use_container_width=True, hide_index=True, column_config={
            "TOPSIS": st.column_config.ProgressColumn("TOPSIS", min_value=0.0, max_value=1.0, format="%.3f")})
        st.caption("Önce kısıt kontrolü (sıcaklık eşiği, zaman penceresi, menzil), sonra uygun araçlar arasında TOPSIS: "
                   "güvenlik marjı fayda, süre ve maliyet maliyet kriteridir. Elenen araçlar skor almaz.")
    from utils.firebase_sync import render_mobile_publish_box

    st.markdown("---")
    _sc_markers = [{"lat": coords[0][0], "lon": coords[0][1], "label": f"Çıkış: {merkez}", "color": "#1D4ED8"}]
    for e in S["plan"]["schedule"]:
        _t_var = temp_at(S["sim"], e["arrival"])
        _ok = _t_var <= urun["limit"] and e["late"] <= 1e-6
        _sc_markers.append({
            "lat": coords[e["node"]][0],
            "lon": coords[e["node"]][1],
            "label": f"{S['sira'].index(e['node'])}. {isimler[e['node']]} ({_t_var:.1f}°C)",
            "color": "#00C896" if _ok else "#FF4B4B",
        })
    render_mobile_publish_box(
        module_key="m4",
        default_title=f"{urun_tipi} Soğuk Zincir Sevkiyatı",
        default_region=" ➔ ".join(isimler[i] for i in S["sira"]),
        default_role="soguk_zincir_soforu",
        metrics={
            "Önerilen Araç": secilen,
            "Termal Durum": "GÜVENLİ" if S["uygun"] else "KRİTİK RİSK",
            "Tepe / Eşik Sıcaklık": f"{S['tepe']:.1f}°C / {urun['limit']:.0f}°C",
            "Görev Süresi": f"{fmt_num(S['sure'], 0)} dk",
            "Maliyet": f"{fmt_int(S['maliyet'])} ₺",
        },
        map_data={
            "paths": [{"name": secilen, "color": "#0E7490", "coords": yol_koord}],
            "markers": _sc_markers,
        },
    )
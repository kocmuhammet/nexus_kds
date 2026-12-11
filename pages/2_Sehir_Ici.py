import math

import folium
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from sklearn.cluster import KMeans

from sklearn.metrics import silhouette_score

from utils import charts
from utils.cluster import evaluate_k, from_km, imbalance_cv, rebalance, variance_decomposition
from utils.geo import geocode, haversine_matrix, osrm_route
from utils.maps import route_deck, show_deck
from utils.places import LOCAL_OPTIONS
from utils.routing import solve_tsp
from utils.ui import (callout, clean_table, export_panel, fmt_int, fmt_num, geo_notice, kpi_row, log_decision,
                      page_header, place_picker, scenario_picker, setup_page, show_map)
from utils.ui import render_brand_logo
render_brand_logo()
setup_page("Şehir İçi Kargo", "📦")
page_header(
    "Şehir İçi Akıllı Kargo Dağıtımı",
    "Kargoları K-Means ile kurye bölgelerine ayırır, her bölge için kapalı turlu rota çıkarır ve kapasite, menzil ve "
    "vardiya kısıtlarını sağlayan en ucuz aracı atar. Küme sayısının doğruluğu silhouette ve varyans analiziyle sınanır.",
    ["K-Means", "Silhouette / Elbow", "Varyans analizi", "Dengeli kümeleme", "Kısıtlı araç ataması"])

if "modul2_hesapla" not in st.session_state:
    st.session_state.modul2_hesapla = False

V_AD, V_KAP, V_HIZ, V_KM, V_SABIT, V_MENZIL = ("Araç", "Kapasite (kargo)", "Hız (km/s)", "Maliyet (₺/km)",
                                                "Sabit (₺/vardiya)", "Menzil (km)")
DEFAULT_VEH = pd.DataFrame([
    ["⚡ Elektrikli Kargo Bisikleti", 25, 14.0, 1.0, 150.0, 35.0],
    ["🛵 Moto-Kurye", 45, 25.0, 3.0, 400.0, 120.0],
    ["🚐 Elektrikli Minivan", 140, 22.0, 7.0, 900.0, 220.0],
], columns=[V_AD, V_KAP, V_HIZ, V_KM, V_SABIT, V_MENZIL])


def arac_sec(veh, n_kargo, km, servis_dk, saat_ucreti, vardiya_sa):
    """Kısıtları sağlayan en düşük maliyetli aracı seçer; gerekçeleri döndürür."""
    adaylar, gerekce = [], {}
    for v in veh.to_dict("records"):
        sure = km / max(v[V_HIZ], 1e-6) + n_kargo * servis_dk / 60.0
        neden = []
        if n_kargo > v[V_KAP]:
            neden.append(f"kapasite ({int(v[V_KAP])}) yetersiz")
        if km > v[V_MENZIL]:
            neden.append(f"menzil ({fmt_int(v[V_MENZIL])} km) yetersiz")
        if sure > vardiya_sa:
            neden.append(f"vardiya aşımı ({fmt_num(sure, 1)} sa)")
        maliyet = v[V_SABIT] + v[V_KM] * km + saat_ucreti * sure
        gerekce[v[V_AD]] = "Uygun" if not neden else ", ".join(neden)
        if not neden:
            adaylar.append((maliyet, v[V_AD], sure))
    if adaylar:
        maliyet, ad, sure = min(adaylar)
        return {"arac": ad, "maliyet": maliyet, "sure": sure, "uygun": True, "gerekce": gerekce}
    # hiçbiri uygun değilse en büyük kapasiteli araç + uyarı
    v = max(veh.to_dict("records"), key=lambda r: r[V_KAP])
    sure = km / max(v[V_HIZ], 1e-6) + n_kargo * servis_dk / 60.0
    return {"arac": v[V_AD], "maliyet": v[V_SABIT] + v[V_KM] * km + saat_ucreti * sure, "sure": sure,
            "uygun": False, "gerekce": gerekce}


# ------------------------------------------------------------------ HAZIR SENARYOLAR
def _s2(merkez, n, k, dag, sigma, deng):
    return {"m2_merkez": merkez, "m2_n": n, "m2_k": k, "m2_dag": dag, "m2_sigma": sigma, "m2_deng": deng,
            "m2_seed": 42, "m2_tol": 10}


TEK, COK = "Tek merkezli (Gauss)", "Çok merkezli (mahalle kümeli)"
SCENARIOS = {
    "Muğla standart dağıtım": {
        "aciklama": "Menteşe merkezli 40 kargo, 3 kurye; tek yoğunluk merkezi.",
        "state": _s2("Menteşe, Muğla", 40, 3, TEK, 3.0, True)},
    "İstanbul yoğun şehir içi (150 kargo)": {
        "aciklama": "Kadıköy merkezli 150 kargo, 3 kurye, mahalle kümeli talep. Bölge başına ~50 kargo bisiklet kapasitesini aşar; moto-kurye ve minivan devreye girer.",
        "state": _s2("Kadıköy, İstanbul", 150, 3, COK, 3.0, True)},
    "Küçük mahalle (bisiklet senaryosu)": {
        "aciklama": "Bornova merkezli 25 kargo, 2 kurye, dar alan; kargo bisikleti ve moto-kurye avantajlı.",
        "state": _s2("Bornova, İzmir", 25, 2, TEK, 1.5, True)},
    "Dengesiz talep, dengeleme kapalı": {
        "aciklama": "Konak merkezli 80 kargo, 4 kurye, yayık talep. Dengeleme kapalıyken iş yükü farkını görün.",
        "state": _s2("Konak, İzmir", 80, 4, COK, 4.0, False)},
}
scenario_picker("m2", SCENARIOS, "modul2_hesapla")

# ------------------------------------------------------------------ GİRDİLER
with st.expander("⚙️ Operasyon ve K-Means girdileri", expanded=not st.session_state.modul2_hesapla):
    c1, c2, c3 = st.columns(3)
    with c1:
        merkez_ilce = place_picker("Dağıtım merkezi (ilçe veya il)", LOCAL_OPTIONS, "Menteşe, Muğla",
                                   key="m2_merkez", multi=False)
        kargo_sayisi = st.slider("Dağıtılacak kargo sayısı (N)", 10, 150, 40, key="m2_n")
        dagilim = st.radio("Sentetik talep dağılımı", ["Tek merkezli (Gauss)", "Çok merkezli (mahalle kümeli)"], key="m2_dag")
    with c2:
        kurye_sayisi = st.slider("Kurye sayısı (K-Means k)", 2, 8, 3, key="m2_k")
        sigma = st.slider("Bölge yayılımı σ (km)", 1.0, 8.0, 3.0, 0.5, key="m2_sigma")
        tohum = st.number_input("Rastgelelik tohumu (seed)", 0, 9999, 42, key="m2_seed")
    with c3:
        dengele = st.checkbox("Yük dengeleme uygula", value=True, key="m2_deng")
        tolerans = st.slider("Denge toleransı (%)", 0, 30, 10, disabled=not dengele, key="m2_tol")
        gercek_yol = st.checkbox("Gerçek yol geometrisi (OSRM)", value=False,
                                 help="Kapalıyken mesafe = kuş uçuşu × dolaşıklık katsayısı.")
        dolasiklik = st.slider("Şehir içi dolaşıklık katsayısı", 1.0, 1.8, 1.3, 0.05)
    d1, d2, d3 = st.columns(3)
    vardiya_sa = d1.number_input("Vardiya süresi (saat)", 4.0, 12.0, 8.0, 0.5)
    servis_dk = d2.number_input("Durak başı servis (dk)", 1.0, 15.0, 3.0, 0.5)
    saat_ucreti = d3.number_input("Personel maliyeti (₺/saat)", 0.0, 1000.0, 150.0, 10.0)
    st.markdown("**Araç parametreleri** (varsayımlardır, düzenlenebilir)")
    veh_in = st.data_editor(DEFAULT_VEH, num_rows="dynamic", hide_index=True, use_container_width=True, key="m2_veh")
    st.caption("➕ Yeni araç eklemek için tablonun altındaki boş satıra tıklayıp tüm hücreleri doldurun.")

if st.button("Kümeleme ve rota optimizasyonunu başlat", use_container_width=True, type="primary"):
    st.session_state.modul2_hesapla = True

# ------------------------------------------------------------------ HESAP
if st.session_state.modul2_hesapla:
    with st.spinner("Konum bulunuyor, kümeleme ve rota optimizasyonu yapılıyor..."):
        merkez = geocode(merkez_ilce)
        if not merkez:
            st.error(f"Merkez bulunamadı: '{merkez_ilce}'. 'İlçe, İl' biçiminde veya 'enlem, boylam' girin.")
            st.stop()
        lat0, lon0 = merkez
        veh = clean_table(veh_in, V_AD, numeric_cols=[V_KAP, V_HIZ, V_KM, V_SABIT, V_MENZIL])
        if veh.empty:
            st.error("Araç tablosunda geçerli satır yok.")
            st.stop()

        # ---- sentetik veri (km cinsinden düzlem koordinatları)
        rng = np.random.default_rng(int(tohum))
        if dagilim.startswith("Tek"):
            X = rng.normal(0, sigma, (kargo_sayisi, 2))
        else:
            hot = rng.normal(0, sigma * 1.4, (4, 2))
            atama = rng.integers(0, 4, kargo_sayisi)
            X = hot[atama] + rng.normal(0, sigma / 2.5, (kargo_sayisi, 2))
        k_lat, k_lon = from_km(X[:, 0], X[:, 1], lat0, lon0)

        # ---- k seçimi analizi
        k_analiz = evaluate_k(X, kmax=min(10, kargo_sayisi - 1), seed=int(tohum))
        onerilen_k = int(k_analiz.loc[k_analiz["Silhouette"].idxmax(), "k"])

        # ---- K-Means (+ dengeleme)
        km = KMeans(n_clusters=kurye_sayisi, random_state=int(tohum), n_init=10).fit(X)
        etiket_ham = km.labels_
        etiket = rebalance(X, etiket_ham, km.cluster_centers_, tolerans / 100) if dengele else etiket_ham
        sil = float(silhouette_score(X, etiket)) if len(set(etiket)) > 1 else 0.0
        vd = variance_decomposition(X, etiket)
        boyut_ham = np.bincount(etiket_ham, minlength=kurye_sayisi)
        boyut = np.bincount(etiket, minlength=kurye_sayisi)

        # ---- her küme için rota + araç
        rotalar, satirlar, gerekceler = [], [], []
        for k in range(kurye_sayisi):
            idx = np.where(etiket == k)[0]
            if len(idx) == 0:
                rotalar.append(None)
                continue
            pts = [(lat0, lon0)] + [(k_lat[i], k_lon[i]) for i in idx]
            D = (haversine_matrix(pts) * dolasiklik).tolist()
            tsp = solve_tsp(D, start=0, closed=True)
            sira = tsp["order"] + [0]
            sira_coord = [pts[i] for i in sira]
            km_rota = tsp["cost"]
            geo = None
            if gercek_yol:
                r = osrm_route(sira_coord)
                if r:
                    geo, km_rota = r["geometry"], r["km"]
            secim = arac_sec(veh, len(idx), km_rota, servis_dk, saat_ucreti, vardiya_sa)
            yayilim = float(np.sqrt(((X[idx] - X[idx].mean(axis=0)) ** 2).sum(axis=1).mean()))
            rotalar.append({"coord": sira_coord, "geo": geo, "n": len(idx), "idx": idx})
            satirlar.append({
                "Bölge": f"Bölge {k + 1}", "Kargo": len(idx), "Rota (km)": round(km_rota, 1),
                "Yayılım RMS (km)": round(yayilim, 2), "Süre (sa)": round(secim["sure"], 2),
                "Atanan araç": secim["arac"], "Maliyet (₺)": round(secim["maliyet"]),
                "Durum": "✅ Uygun" if secim["uygun"] else "⚠️ Kısıt aşımı"})
            for ad, g in secim["gerekce"].items():
                gerekceler.append({"Bölge": f"Bölge {k + 1}", "Araç": ad, "Değerlendirme": g})
        df = pd.DataFrame(satirlar)
        df_gerekce = pd.DataFrame(gerekceler)

    geo_notice()
    log_decision("Şehir İçi", f"k={kurye_sayisi}: " + ", ".join(sorted(set(df["Atanan araç"].str.replace(r"^\S+\s", "", regex=True)))), {
        "Toplam rota (km)": df["Rota (km)"].sum(), "Toplam maliyet (₺)": df["Maliyet (₺)"].sum(),
        "En uzun vardiya (sa)": df["Süre (sa)"].max(), "Silhouette": sil, "Açıklanan varyans R²": vd["R2"],
        "İş yükü dengesizliği (CV)": imbalance_cv(boyut)},
        f"{merkez_ilce} · {kargo_sayisi} kargo · {kurye_sayisi} kurye · {'dengeli' if dengele else 'dengesiz'}")
    callout("success", "K-Means kümeleme ve rota optimizasyonu tamamlandı",
            f"{kargo_sayisi} kargo, {kurye_sayisi} bölgeye ayrıldı. Silhouette = {sil:.2f}, "
            f"açıklanan varyans R² = %{vd['R2'] * 100:.0f}.")
    if (df["Durum"] != "✅ Uygun").any():
        callout("warn", "Bazı bölgelerde kısıt aşımı var",
                "Hiçbir araç kapasite, menzil ve vardiya kısıtlarını birlikte sağlamıyor: kurye sayısını artırın "
                "veya vardiyayı uzatın.")

    t_ozet, t_harita, t_kume, t_arac = st.tabs(["📋 Özet", "🗺️ Harita", "📊 Küme analizi",
                                                 "🚚 Araç atama gerekçeleri"])

    with t_ozet:
        kpi_row([
            ("Toplam rota", f"{fmt_int(df['Rota (km)'].sum())} km"),
            ("Toplam maliyet", f"{fmt_int(df['Maliyet (₺)'].sum())} ₺"),
            ("En uzun vardiya", f"{fmt_num(df['Süre (sa)'].max(), 1)} sa"),
            ("İş yükü dengesizliği (CV)", f"{imbalance_cv(boyut):.2f}",
             f"ham: {imbalance_cv(boyut_ham):.2f}" if dengele else None),
        ])
        st.markdown("")
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.caption("Rotalar depodan çıkıp depoya döner (kapalı tur). Süre = yol süresi + durak başı servis süresi.")
        pts_df = pd.DataFrame({"Kargo No": range(1, kargo_sayisi + 1), "Enlem": k_lat, "Boylam": k_lon,
                               "Bölge": [f"Bölge {e + 1}" for e in etiket]})
        st.markdown("---")
        RENKLER = ["#FF4B4B", "#3498DB", "#00C896", "#A66CFF", "#FFB020", "#2ED3E6", "#FF7AB6", "#B5E61D"]

        def _yol(r):
            return [(c[1], c[0]) for c in r["geo"]["coordinates"]] if r["geo"] else r["coord"]

        def _folium():
            m = folium.Map(location=[lat0, lon0], zoom_start=12, tiles="CartoDB dark_matter")
            folium.Marker([lat0, lon0], tooltip="Ana depo", icon=folium.Icon(color="black", icon="home")).add_to(m)
            for k, r in enumerate(rotalar):
                if r is None:
                    continue
                renk = RENKLER[k % len(RENKLER)]
                if r["geo"]:
                    folium.GeoJson(r["geo"], style_function=lambda x, c=renk: {"color": c, "weight": 3,
                                                                              "opacity": 0.8}).add_to(m)
                else:
                    folium.PolyLine(r["coord"], color=renk, weight=2.5, opacity=0.75).add_to(m)
                for n, (la, lo) in enumerate(r["coord"][1:-1], start=1):
                    folium.CircleMarker([la, lo], radius=5, color=renk, fill=True, fill_color=renk, fill_opacity=0.9,
                                        tooltip=f"Bölge {k + 1} · {n}. durak").add_to(m)
            return m

        def _deck():
            paths = [{"coords": _yol(r), "color": RENKLER[k % len(RENKLER)], "name": f"Bölge {k + 1} rotası",
                      "width": 4} for k, r in enumerate(rotalar) if r is not None]
            pts = [{"lat": float(k_lat[i]), "lon": float(k_lon[i]), "color": RENKLER[int(etiket[i]) % len(RENKLER)],
                    "name": f"Kargo {i + 1} · Bölge {int(etiket[i]) + 1}", "radius": 5} for i in range(kargo_sayisi)]
            pts.append({"lat": lat0, "lon": lon0, "color": "#FFFFFF", "label": "Depo", "name": "Ana depo", "radius": 11})
            return route_deck(paths=paths, points=pts, pitch=45)

        def _rapor():
            from utils import report as R
            hex_pal = ["#D93A3A", "#2F7FC1", "#00A67C", "#7A4FD1", "#E69A00", "#17A2B8", "#D6498F", "#7BA300"]
            paths = [{"coords": _yol(r), "color": hex_pal[k % 8], "lw": 1.8, "alpha": 0.8}
                     for k, r in enumerate(rotalar) if r is not None]
            pts = [{"lat": float(k_lat[i]), "lon": float(k_lon[i]), "color": hex_pal[int(etiket[i]) % 8], "size": 28}
                   for i in range(kargo_sayisi)]
            pts.append({"lat": lat0, "lon": lon0, "color": "#1F2933", "size": 150, "label": "Ana depo"})
            leg = [(hex_pal[k % 8], f"Bölge {k + 1}") for k in range(kurye_sayisi)] + [("#1F2933", "Depo")]
            adlar_b = [f"Bölge {i + 1}" for i in range(kurye_sayisi)]
            seri = {"K-Means (ham)": boyut_ham}
            if dengele:
                seri["Dengelenmiş"] = boyut
            tablolar = {
                "Bölge Özeti": df, "Araç Gerekçeleri": df_gerekce, "k Analizi": k_analiz,
                "Varyans Analizi": pd.DataFrame([{"TSS": vd["TSS"], "WSS": vd["WSS"], "BSS": vd["BSS"],
                                                  "R2": vd["R2"], "Silhouette": sil}]),
                "Araç Parametreleri": veh, "Kargo Noktaları": pts_df}
            gorseller = [
                ("Kurye bölgeleri ve rotalar", R.map_png("Kurye bölgeleri ve kapalı tur rotaları", paths=paths,
                                                          points=pts, legend=leg, label_points=True)),
                ("Optimal küme sayısı", R.dual_line_png("Elbow ve Silhouette", k_analiz["k"], k_analiz["WSS (inertia)"],
                                                         k_analiz["Silhouette"], "WSS (elbow)", "Silhouette", "k",
                                                         vline=kurye_sayisi, vline_label="seçilen k")),
                ("Bölge başına kargo", R.grouped_bar_png("Bölge başına kargo adedi", adlar_b, seri, "kargo"))]
            return tablolar, gorseller

        export_panel("m2", "nexus_modul2_rapor", "Şehir İçi Kargo Dağıtımı Raporu",
                     f"Dağıtım merkezi: {merkez_ilce} · {kargo_sayisi} kargo · {kurye_sayisi} kurye", [
                         ("Toplam rota", f"{fmt_int(df['Rota (km)'].sum())} km"),
                         ("Toplam maliyet", f"{fmt_int(df['Maliyet (₺)'].sum())} ₺"),
                         ("En uzun vardiya", f"{fmt_num(df['Süre (sa)'].max(), 1)} sa"),
                         ("Silhouette", f"{sil:.2f}"), ("Açıklanan varyans R²", f"%{vd['R2'] * 100:.1f}"),
                         ("İş yükü dengesizliği (CV)", f"{imbalance_cv(boyut):.2f}"),
                         ("Silhouette'e göre önerilen k", str(onerilen_k))], _rapor, deck=_deck, fmap=_folium,
                     notes=["Kargo noktaları sentetik olarak üretilmiştir (seed ile tekrarlanabilir).",
                            "Araç parametreleri varsayımdır; tabloda düzenlenebilir.",
                            "Mesafe = kuş uçuşu × dolaşıklık katsayısı (OSRM seçilmediyse).",
                            "Araç seçimi: kapasite, menzil ve vardiya kısıtlarını sağlayan en düşük maliyetli araç."])

    with t_harita:
        mod = st.radio("Harita türü", ["3D (Pydeck)", "Klasik (Folium)"], horizontal=True, key="m2_map_mode")
        if mod.startswith("3D"):
            show_deck(_deck(), 540)
            st.caption("Her renk bir kurye bölgesidir. Haritayı sağ tuşla sürükleyerek eğebilirsiniz.")
        else:
            show_map(_folium(), 520, key="m2_map")

    with t_kume:
        a, b = st.columns(2)
        with a:
            fig = make_subplots(specs=[[{"secondary_y": True}]])
            fig.add_trace(go.Scatter(x=k_analiz["k"], y=k_analiz["WSS (inertia)"], name="WSS (elbow)",
                                     mode="lines+markers", line=dict(color="#3498DB", width=3)), secondary_y=False)
            fig.add_trace(go.Scatter(x=k_analiz["k"], y=k_analiz["Silhouette"], name="Silhouette",
                                     mode="lines+markers", line=dict(color="#00C896", width=3)), secondary_y=True)
            fig.add_vline(x=kurye_sayisi, line_dash="dash", line_color="#FFB020", annotation_text="seçilen k")
            fig.update_layout(title="Optimal küme sayısı: Elbow ve Silhouette", xaxis_title="k")
            st.plotly_chart(charts.finish(fig, 360), use_container_width=True)
            if onerilen_k == kurye_sayisi:
                callout("success", f"Seçilen k = {kurye_sayisi} silhouette açısından en iyi değer.")
            else:
                callout("info", f"Silhouette k = {onerilen_k} öneriyor",
                        f"Seçtiğiniz k = {kurye_sayisi}. Kurye sayısı operasyonel bir kısıt olabilir; ancak veriye "
                        f"en uygun küme sayısı {onerilen_k}.")
        with b:
            fig2 = go.Figure()
            fig2.add_trace(go.Bar(x=[f"Bölge {i + 1}" for i in range(kurye_sayisi)], y=boyut_ham,
                                  name="K-Means (ham)", marker_color="#3b4a5a"))
            if dengele:
                fig2.add_trace(go.Bar(x=[f"Bölge {i + 1}" for i in range(kurye_sayisi)], y=boyut,
                                      name="Dengelenmiş", marker_color="#00C896"))
            fig2.update_layout(title="Bölge başına kargo adedi", barmode="group")
            st.plotly_chart(charts.finish(fig2, 360), use_container_width=True)

        st.markdown("#### Varyans analizi")
        kpi_row([("Toplam kareler (TSS)", fmt_num(vd["TSS"], 1)), ("Küme içi (WSS)", fmt_num(vd["WSS"], 1)),
                 ("Kümeler arası (BSS)", fmt_num(vd["BSS"], 1)), ("Açıklanan varyans R²", f"%{vd['R2'] * 100:.1f}")])
        st.caption("R² = BSS / TSS. Değer yükseldikçe bölgeler birbirinden belirgin biçimde ayrışır. "
                   "Dengeleme açıkken noktalar bazı kümelere taşındığından R² bir miktar düşebilir.")

    with t_arac:
        st.markdown("Her bölge için araçlar maliyet sırasıyla denenir; ilk üç kısıttan birini bozan araç elenir.")
        st.dataframe(df_gerekce, use_container_width=True, hide_index=True)
        st.caption("Maliyet = sabit + (₺/km × rota km) + (personel ücreti × süre). Seçim: kısıtları sağlayan en ucuz araç.")
    from utils.firebase_sync import render_mobile_publish_box

    st.markdown("---")
    _mob_paths = [
        {"name": f"Bölge {k + 1}", "color": RENKLER[k % len(RENKLER)], "coords": _yol(r)}
        for k, r in enumerate(rotalar)
        if r is not None
    ]
    _mob_markers = [{"lat": lat0, "lon": lon0, "label": "Ana Depo", "color": "#0F172A"}] + [
        {
            "lat": float(k_lat[i]),
            "lon": float(k_lon[i]),
            "label": f"Kargo #{i + 1} (Bölge {int(etiket[i]) + 1})",
            "color": RENKLER[int(etiket[i]) % len(RENKLER)],
        }
        for i in range(kargo_sayisi)
    ]
    render_mobile_publish_box(
        module_key="m2",
        default_title=f"{merkez_ilce} Şehir İçi Dağıtım ({kargo_sayisi} Kargo)",
        default_region=f"{merkez_ilce} · {kurye_sayisi} Kurye Bölgesi",
        default_role="sehir_ici_kurye",
        metrics={
            "Toplam Kargo": f"{kargo_sayisi} adet",
            "Toplam Rota": f"{fmt_int(df['Rota (km)'].sum())} km",
            "Toplam Maliyet": f"{fmt_int(df['Maliyet (₺)'].sum())} ₺",
            "En Uzun Vardiya": f"{fmt_num(df['Süre (sa)'].max(), 1)} sa",
            "Silhouette Skoru": f"{sil:.2f}",
        },
        map_data={"paths": _mob_paths, "markers": _mob_markers},
    )
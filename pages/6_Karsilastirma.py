import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import charts
from utils.ui import callout, download_excel, page_header, setup_page

setup_page("Karşılaştırma", "⚖️")
page_header(
    "Karar Günlüğü ve Senaryo Karşılaştırma",
    "Modüllerde çalıştırdığınız her senaryo burada kaydedilir. Aynı modülün farklı çalıştırmalarını yan yana koyup "
    "kararın girdilere göre nasıl değiştiğini görün. Kayıtlar tarayıcı oturumu boyunca saklanır.",
    ["Karar günlüğü", "Senaryo karşılaştırma", "Fark analizi"])

log = st.session_state.get("_log", [])
if not log:
    callout("info", "Henüz kayıtlı karar yok",
            "Bir modülde (ör. Şehirler Arası) 'Hazır senaryo' seçip çalıştırın; sonuç otomatik buraya düşer. "
            "Sonra başka bir senaryo çalıştırıp bu sayfada karşılaştırın.")
    a, b, c, d = st.columns(4)
    a.page_link("pages/1_Makro_Lojistik.py", label="Şehirler Arası", icon="🚛")
    b.page_link("pages/2_Sehir_Ici.py", label="Şehir İçi", icon="📦")
    c.page_link("pages/3_Afet_Lojistigi.py", label="Afet (AFAD)", icon="🚨")
    d.page_link("pages/4_Soguk_Zincir.py", label="Soğuk Zincir", icon="❄️")
    st.stop()

# ------------------------------------------------------------------ SON DURUM PANOSU
st.markdown("### Modüllerin son kararı")
moduller = list(dict.fromkeys(r["Modül"] for r in log))
cols = st.columns(len(moduller))
for col, m in zip(cols, moduller):
    son = [r for r in log if r["Modül"] == m][-1]
    col.metric(m, son["Öneri"], son["Senaryo"])

# ------------------------------------------------------------------ GÜNLÜK
st.markdown("### Karar günlüğü")
df_log = pd.DataFrame([{"No": i + 1, "Zaman": r["Zaman"], "Modül": r["Modül"], "Senaryo": r["Senaryo"],
                        "Öneri": r["Öneri"], "Girdi özeti": r["Girdi"]} for i, r in enumerate(log)])
st.dataframe(df_log, use_container_width=True, hide_index=True)

# ------------------------------------------------------------------ KARŞILAŞTIRMA
st.markdown("### Senaryo karşılaştırma")
modul = st.selectbox("Modül", moduller)
runs = [(i + 1, r) for i, r in enumerate(log) if r["Modül"] == modul]
etiket = {n: f"#{n} · {r['Senaryo']} · {r['Zaman']}" for n, r in runs}
secim = st.multiselect("Karşılaştırılacak çalıştırmalar (en az iki)", list(etiket), format_func=lambda n: etiket[n],
                       default=[n for n, _ in runs[-3:]])

if len(secim) < 2:
    callout("info", "Karşılaştırmak için en az iki çalıştırma seçin",
            f"'{modul}' modülünde şu an {len(runs)} kayıt var. Farklı bir senaryo çalıştırıp buraya dönün.")
else:
    sec = [(n, dict(runs)[n]) for n in secim]
    anahtarlar = list(sec[0][1]["metrics"].keys())
    tablo = pd.DataFrame({"Gösterge": anahtarlar})
    for n, r in sec:
        tablo[f"#{n}"] = [r["metrics"].get(k) for k in anahtarlar]
    st.dataframe(tablo, use_container_width=True, hide_index=True)

    ilk = f"#{sec[0][0]}"
    fark = tablo.copy()
    for n, _ in sec[1:]:
        c = f"#{n}"
        fark[c] = [None if (a in (None, 0) or pd.isna(a) or pd.isna(b)) else (b - a) / abs(a) * 100
                   for a, b in zip(tablo[ilk], tablo[c])]
    fark = fark.drop(columns=[ilk])
    st.markdown(f"**Fark analizi** ({ilk} referans alınarak, % değişim)")
    st.dataframe(fark, use_container_width=True, hide_index=True,
                 column_config={c: st.column_config.NumberColumn(format="%+.1f%%") for c in fark.columns[1:]})

    st.markdown("**Göstergelere göre yan yana grafik**")
    sutun = st.columns(2)
    for j, k in enumerate(anahtarlar):
        vals = [r["metrics"].get(k) for _, r in sec]
        fig = go.Figure(go.Bar(x=[f"#{n}" for n, _ in sec], y=vals,
                               text=[f"{v:,.2f}" if v is not None else "" for v in vals], textposition="outside",
                               marker_color=[charts.PALETTE[i % 6] for i in range(len(sec))]))
        fig.update_layout(title=k)
        sutun[j % 2].plotly_chart(charts.finish(fig, 280, legend=False), use_container_width=True)

    st.markdown("**Öneriler**")
    for n, r in sec:
        st.markdown(f"- **#{n} · {r['Senaryo']}** → {r['Öneri']}  \n  <span style='color:#9AA7B5'>{r['Girdi']}</span>",
                    unsafe_allow_html=True)

st.markdown("---")
c1, c2 = st.columns(2)
with c1:
    tum = pd.DataFrame([{"No": i + 1, "Zaman": r["Zaman"], "Modül": r["Modül"], "Senaryo": r["Senaryo"],
                         "Öneri": r["Öneri"], "Girdi özeti": r["Girdi"], **r["metrics"]} for i, r in enumerate(log)])
    download_excel({"Karar Gunlugu": tum}, "nexus_karar_gunlugu.xlsx", "📥 Karar günlüğünü Excel olarak indir")
with c2:
    st.button("🗑️ Günlüğü temizle", use_container_width=True, on_click=lambda: st.session_state.update(_log=[]))
from utils.firebase_sync import render_mobile_publish_box

render_mobile_publish_box(
    module_key="soguk_zincir",
    default_title="Soğuk Zincir Termal Risk ve Rota Analizi",
    default_role="soguk_zincir_soforu",
    metrics={
        "Hedef Sıcaklık": "2°C - 8°C",
        "Termal Risk": "Düşük (%12)",
        "Tahmini Süre": "2 sa 45 dk",
    },
)
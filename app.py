import streamlit as st

from utils.ui import setup_page
import os


LOGO_PATH = "assets/nexus_logo.png"

# 1. Tarayıcı sekmesi ikonu ve sayfa ayarları (Dosyanın en üstünde olmalı)
st.set_page_config(
    page_title="Nexus KDS | Karar Destek Sistemi",
    page_icon=LOGO_PATH if os.path.exists(LOGO_PATH) else "🚚",
    layout="wide",
)

# 2. Üst sol köşe ve Sidebar (Yan Menü) logosu
if os.path.exists(LOGO_PATH):
    st.logo(LOGO_PATH, size="large")

# 3. Ana ekran üst başlığında logo + başlık görünümü
col_logo, col_title = st.columns([1, 11], vertical_alignment="center")
with col_logo:
    if os.path.exists(LOGO_PATH):
        st.image(LOGO_PATH, width=64)
with col_title:
    st.markdown("## NEXUS KDS — Lojistik Karar Destek Sistemi")
    st.caption("Canlı Operasyon Analitiği ve Saha Yönetim Merkezi")
setup_page("Ana Merkez", "🧭")

# ------------------------------------------------------------------ HERO
st.markdown(
    '<div class="page-hero" style="padding:34px 32px;">'
    '<h1 style="font-size:2.7rem;">NEXUS KDS</h1>'
    '<p style="font-size:1.08rem;">Lojistikte dört farklı karar problemini tek çatıda çözen Karar Destek Sistemi: '
    'yöntemi seç, varsayımı değiştir, kararın <b>neden</b> verildiğini ve ne kadar <b>sağlam</b> olduğunu gör.</p>'
    '<div><span class="chip">AHP + tutarlılık oranı</span><span class="chip">TOPSIS</span>'
    '<span class="chip">TSP / 2-opt</span><span class="chip">K-Means</span><span class="chip">VRPTW</span>'
    '<span class="chip">Duyarlılık &amp; Monte Carlo</span><span class="chip">OSRM karayolu verisi</span></div>'
    '</div>', unsafe_allow_html=True)

s1, s2, s3, s4 = st.columns(4)
for col, (num, text) in zip([s1, s2, s3, s4], [
    ("4", "karar modülü"), ("9", "algoritma ve yöntem"),
    ("3D harita", "Pydeck ile her modülde"), ("Excel + Word", "harita ve grafikli rapor çıktısı")]):
    col.markdown(f'<div class="stat"><b>{num}</b><span>{text}</span></div>', unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ------------------------------------------------------------------ MODÜLLER
MODULES = [
    ("🚛", "Şehirler Arası Lojistik", "pages/1_Makro_Lojistik.py",
     "Ağır tonajlı yükün çok duraklı rotası ve filo seçimi. Yük, gereken araç adedini ve şarj molalarını belirler.",
     ["AHP", "TOPSIS", "TSP (kesin / 2-opt)", "OSRM"]),
    ("📦", "Şehir İçi Kargo Dağıtımı", "pages/2_Sehir_Ici.py",
     "Son-mil dağıtımda kuryelere bölge atama, optimal k seçimi ve kapasite/vardiya kısıtlı araç ataması.",
     ["K-Means", "Silhouette", "Varyans analizi", "Dengeli kümeleme"]),
    ("🚨", "Afet Lojistiği (AFAD)", "pages/3_Afet_Lojistigi.py",
     "Bölge bazlı yol durumu ve aciliyete göre dinamik AHP; kara / hava müdahale planı ve kriz senaryoları.",
     ["Dinamik AHP", "TOPSIS", "Pydeck 3D", "Senaryo simülasyonu"]),
    ("❄️", "Soğuk Zincir (Sağlık)", "pages/4_Soguk_Zincir.py",
     "Aşı, kan ve organ taşımada zaman pencereli rotalama ile sıcaklık bozulmasının zamana bağlı simülasyonu.",
     ["VRPTW", "Newton ısınma modeli", "TOPSIS", "Kısıt kontrolü"]),
]

for row in (MODULES[:2], MODULES[2:]):
    cols = st.columns(2)
    for col, (icon, title, path, desc, tags) in zip(cols, row):
        with col:
            with st.container(border=True):
                st.markdown(f'<div class="module-title">{icon} {title}</div><p class="module-text">{desc}</p>'
                            + "".join(f'<span class="chip">{t}</span>' for t in tags), unsafe_allow_html=True)
                if st.button("Modülü aç", key=f"open_{path}", use_container_width=True, type="primary"):
                    st.switch_page(path)

st.markdown("<br>", unsafe_allow_html=True)

# ------------------------------------------------------------------ NASIL ÇALIŞIR
st.markdown("### Her modülde aynı karar akışı")
a, b, c = st.columns(3)
with a:
    st.markdown("**1. Girdi ve varsayım**  \nHazır senaryo seç ya da kendi girdini gir; kriter önceliklerini (AHP) ve araç/ürün tablolarını düzenle. "
                "Hiçbir sabit gizli değil.")
with b:
    st.markdown("**2. Hesap ve öneri**  \nSistem rotayı optimize eder, kısıtları denetler, alternatifleri TOPSIS ile sıralar "
                "ve gerekçesini yazar.")
with c:
    st.markdown("**3. Sağlamlık kontrolü**  \nAğırlıklar değişirse karar değişir mi? Duyarlılık ve Monte Carlo analizi bunu "
                "gösterir; sonuçlar Excel olarak indirilir.")

st.markdown("<br>", unsafe_allow_html=True)
b1, b2 = st.columns(2)
with b1:
    with st.container(border=True):
        st.markdown("**⚖️ Karar günlüğü ve karşılaştırma**  \nHer modülde 'Hazır senaryo' seçip çalıştırın; sonuçlar kaydedilir, "
                    "senaryoları yan yana karşılaştırın.")
        st.page_link("pages/6_Karsilastirma.py", label="Karşılaştırma sayfasını aç", icon="⚖️")
with b2:
    with st.container(border=True):
        st.markdown("**📚 Metodoloji ve sınırlılıklar**  \nFormüller, KDS mimarisi, kaynakça ve modelin neyi "
                    "varsaydığı tek sayfada.")
        st.page_link("pages/5_Metodoloji.py", label="Metodoloji sayfasını aç", icon="📚")

import streamlit as st

from utils.ui import callout, page_header, setup_page

setup_page("Metodoloji", "📚")
page_header(
    "Metodoloji ve Sınırlılıklar",
    "Sistemin hangi yöntemleri nasıl kullandığı, neyi varsaydığı ve nerede sınırlı kaldığı. "
    "Bir karar destek sisteminin güvenilirliği, varsayımlarının açıkça görünmesine bağlıdır.",
    ["Formüller", "KDS mimarisi", "Varsayımlar", "Kaynakça"])

# ------------------------------------------------------------------ MİMARİ
st.markdown("### KDS mimarisi")
st.graphviz_chart('''
digraph G {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fillcolor="#1A1C24", color="#00C896", fontcolor="#E0E6ED", fontname="Helvetica", margin="0.2,0.12"];
  edge [color="#6B7785", fontcolor="#9AA7B5", fontname="Helvetica"];
  KU [label="Diyalog altsistemi\\nStreamlit arayüzü\\nAHP paneli · parametre tabloları · harita ve grafikler"];
  MT [label="Model tabanı\\nAHP · TOPSIS · TSP / 2-opt · K-Means\\nVRPTW · Newton ısınma modeli · Monte Carlo"];
  VT [label="Veri altsistemi\\nNominatim (geocoding) · OSRM (karayolu)\\nparametre tabloları · sentetik talep verisi"];
  KU -> MT [label="girdi, ağırlık"]; MT -> KU [label="öneri, gerekçe"];
  MT -> VT [label="sorgu"]; VT -> MT [label="mesafe, süre"];
}
''')
st.caption("Sprague ve Carlson'ın (1982) KDS çerçevesi: veri, model ve diyalog altsistemleri.")

# ------------------------------------------------------------------ YÖNTEMLER
st.markdown("### Yöntemler")
t1, t2, t3, t4 = st.tabs(["AHP ve TOPSIS", "Rotalama (TSP, VRPTW)", "Kümeleme", "Termal model"])

with t1:
    st.markdown("**AHP.** Kriter çiftleri Saaty ölçeğiyle karşılaştırılır; ağırlıklar ikili karşılaştırma matrisinin "
                "özvektöründen çıkar.")
    st.latex(r"A\,w=\lambda_{max}\,w,\qquad CI=\frac{\lambda_{max}-n}{n-1},\qquad CR=\frac{CI}{RI}")
    st.markdown("CR < 0,10 ise yargılar tutarlı kabul edilir. Arayüzde CR her zaman gösterilir ve aşılırsa uyarı verir.")
    st.markdown("**TOPSIS.** Vektör normalizasyonu, ağırlıklandırma, fayda/maliyet ayrımıyla ideal ve ideal-olmayan çözüme "
                "uzaklık:")
    st.latex(r"r_{ij}=\frac{x_{ij}}{\sqrt{\sum_i x_{ij}^2}},\quad v_{ij}=w_j r_{ij},\quad "
             r"C_i=\frac{S_i^-}{S_i^+ + S_i^-}")
    st.markdown("Fayda kriterinde ideal = sütun maksimumu, maliyet kriterinde sütun minimumudur. Kısıtı sağlamayan "
                "alternatifler (ör. kopuk yolda tır) hesaba hiç katılmaz; böylece normalizasyonu bozmazlar.")
    st.markdown("**Duyarlılık ve Monte Carlo.** Bir kriterin ağırlığı 0,02-0,98 arasında gezdirilir, diğerleri "
                "orantılı ayarlanır; birinciyi değiştiren en yakın eşik raporlanır. Monte Carlo'da ağırlıklar "
                "Dirichlet dağılımıyla bozulur ve her alternatifin 1. gelme oranı hesaplanır.")

with t2:
    st.markdown("**TSP.** Modül 1'de durak sayısı 8 veya daha azsa tüm sıralamalar denenir (kesin çözüm). Daha fazlasında "
                "En Yakın Komşu başlangıcı 2-opt ile iyileştirilir (Croes, 1958). Rota, karayolu mesafe/süre matrisi "
                "üzerinde çözülür; en yakın komşu çözümüne göre kazanç raporlanır.")
    st.markdown("**VRPTW.** Her hastane için varış zamanı, bekleme ve gecikme hesaplanır:")
    st.latex(r"a_j = d_{i}+t_{ij},\quad s_j=\max(a_j,\,e_j),\quad \text{gecikme}_j=\max(0,\,s_j-l_j),"
             r"\quad d_j=s_j+h_j")
    st.markdown("e_j ve l_j zaman penceresinin başı ve sonu, h_j servis süresidir. Amaç sözlük sırasıyla: önce toplam "
                "gecikme, sonra toplam görev süresi (Solomon, 1987 çerçevesi). Tek araçlı ve açık rotalı bir "
                "indirgemedir; araç filosu ve kapasite kısıtı yoktur.")

with t3:
    st.markdown("**K-Means** (Lloyd, 1982) kurye bölgelerini oluşturur. Kümeler km cinsinden düzlem koordinatlarında "
                "çalışır; derece koordinatlarında boylam uzaklığı enleme göre çarpıtılacağından bu önemlidir.")
    st.markdown("**Optimal k:** elbow (WSS) ve silhouette (Rousseeuw, 1987):")
    st.latex(r"s(i)=\frac{b(i)-a(i)}{\max\{a(i),\,b(i)\}}")
    st.markdown("**Varyans analizi:** toplam kareler toplamı küme içi ve kümeler arası olarak ayrışır.")
    st.latex(r"TSS=WSS+BSS,\qquad R^2=\frac{BSS}{TSS}")
    st.markdown("**Dengeleme:** küme boyutu ⌈N/k·(1+tolerans)⌉ üst sınırını aşarsa, taşan kümeden diğer kümeye geçişi "
                "en az 'pişmanlık' (ek uzaklık) doğuran nokta taşınır.")

with t4:
    st.markdown("Ürün, dış ortama doğru Newton ısınma yasasıyla ısınır. Teslimat sırasında kapı açıktır ve ısı sızıntısı "
                "daha hızlıdır:")
    st.latex(r"T(t+\Delta t)=T_{dış}-\left(T_{dış}-T(t)\right)e^{-\Delta t\,k/\tau_{etkin}},\qquad "
             r"\tau_{etkin}=\tau/\lambda")
    st.markdown("τ paketin yalıtım zaman sabiti, λ aracın ısı sızıntı katsayısıdır (düşük λ = iyi soğutma); k yolda 1, "
                "teslimat anında kullanıcının seçtiği çarpandır. Her araç için ürün sıcaklığı dakika adımlarıyla "
                "simüle edilir ve bozulma eşiğine karşı marj hesaplanır.")

# ------------------------------------------------------------------ SINIRLILIKLAR
st.markdown("### Varsayımlar ve sınırlılıklar")
callout("warn", "Bu bir karar destek aracıdır, operasyonel plan değildir",
        "Sayısal parametrelerin çoğu (araç maliyetleri, hızlar, kapasiteler, termal zaman sabitleri) ders projesi "
        "varsayımıdır; resmi veya ölçülmüş veri değildir. Hepsi arayüzde görünür ve düzenlenebilir tutulmuştur.")
st.markdown("""
- **Sentetik veri:** Modül 2'deki kargo noktaları rastgele üretilir; gerçek sipariş verisi kullanılmaz.
- **Yol ağı:** OSRM'nin araç profili genel sürüş verisidir. Ağır vasıta kısıtları, köprü/tünel yükseklikleri ve anlık trafik yoktur; ağır araç süreleri bir çarpanla tahmin edilir.
- **Modül 2 mesafeleri:** Varsayılan olarak kuş uçuşu × dolaşıklık katsayısıdır. Gerçek yol geometrisi seçeneği açılabilir.
- **Modül 3:** Yol durumu ve aciliyet, kategorik kullanıcı girdisidir; gerçek zamanlı afet verisi bağlı değildir. Helikopter kapasitesi ve maliyeti kabaca tahmindir.
- **Modül 4:** Newton modeli tek sıcaklık düğümlü basit bir yaklaşımdır; aktif soğutma, faz değiştiren malzeme ve ürüne özgü bozulma kinetiği modellenmemiştir. Tek araç, açık rota varsayılır.
- **AHP:** Ağırlıklar karar vericinin öznel yargısına dayanır. Bu yüzden duyarlılık analizi ve CR göstergesi sonuçların yanında sunulur.
- **Yer verisi:** 81 il, seçili ilçeler ve örnek hastaneler hazır listeden gelir ve koordinatları yaklaşıktır (birkaç yüz metre ile ~1,5 km sapabilir). Listede olmayan yerler Nominatim ile çözülür; bulunamayanlar uyarıyla atlanır, 'enlem, boylam' girişi desteklenir.
""")

# ------------------------------------------------------------------ KAYNAKÇA
st.markdown("### Kaynakça")
st.markdown("""
- Saaty, T. L. (1980). *The Analytic Hierarchy Process.* McGraw-Hill.
- Hwang, C. L. ve Yoon, K. (1981). *Multiple Attribute Decision Making: Methods and Applications.* Springer.
- Sprague, R. H. ve Carlson, E. D. (1982). *Building Effective Decision Support Systems.* Prentice-Hall.
- Croes, G. A. (1958). A method for solving traveling-salesman problems. *Operations Research, 6*(6).
- Solomon, M. M. (1987). Algorithms for the vehicle routing and scheduling problems with time window constraints. *Operations Research, 35*(2).
- Lloyd, S. P. (1982). Least squares quantization in PCM. *IEEE Transactions on Information Theory, 28*(2).
- Rousseeuw, P. J. (1987). Silhouettes: a graphical aid to the interpretation and validation of cluster analysis. *Journal of Computational and Applied Mathematics, 20*.
""")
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
import streamlit as st
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timezone

MODULE_META = {
    "m1": ("Makro Lojistik", "bolge_yoneticisi"),
    "m2": ("Şehir İçi Dağıtım", "sehir_ici_kurye"),
    "m3": ("Afet Lojistiği", "afet_ekibi"),
    "m4": ("Soğuk Zincir", "soguk_zincir_soforu"),
}

ROLE_LABELS = {
    "admin": "Tüm Yöneticiler (Admin)",
    "bolge_yoneticisi": "Makro Lojistik Bölge Yöneticisi",
    "sehir_ici_kurye": "Şehir İçi Dağıtım Personeli",
    "afet_ekibi": "Afet Lojistiği Saha Ekibi",
    "soguk_zincir_soforu": "Soğuk Zincir Operatörü",
}

def get_firestore_client():
    if not firebase_admin._apps:
        cred_dict = dict(st.secrets["firebase"])
        raw_key = str(cred_dict.get("private_key", ""))
        cred_dict["private_key"] = (
            raw_key.replace("\\n", "\n")
            .replace("----_BEGIN PRIVATE KEY-----", "-----BEGIN PRIVATE KEY-----")
            .strip()
        )
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
    return firestore.client()

def _kpis_to_dict(kpis) -> dict:
    result = {}
    for item in kpis or []:
        label = str(item[0])
        val = str(item[1])
        if len(item) > 2 and item[2]:
            val = f"{val} ({item[2]})"
        result[label] = val
    return result

def render_mobile_publish_box(mod_key: str, default_title: str, subtitle: str, kpis):
    module_name, default_role = MODULE_META.get(mod_key, ("Karar Destek", "admin"))
    metrics_dict = _kpis_to_dict(kpis)

    st.markdown("#### 📱 Saha Mobil Uygulamasına Canlı Aktar")
    with st.expander("Metrikleri ve saha talimatını mobil personele gönder", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            report_title = st.text_input(
                "Operasyon Başlığı",
                value=default_title,
                key=f"{mod_key}_mob_title",
            )
            target_role = st.selectbox(
                "Hedef Saha Rolü",
                options=list(ROLE_LABELS.keys()),
                index=list(ROLE_LABELS.keys()).index(default_role),
                format_func=lambda r: ROLE_LABELS[r],
                key=f"{mod_key}_mob_role",
            )
        with c2:
            region = st.text_input(
                "Bölge / Rota Özeti",
                value=subtitle,
                key=f"{mod_key}_mob_region",
            )
            field_note = st.text_input(
                "Saha Personeline Not",
                placeholder="Örn: Öncelikli sevkiyat, varışta teslim onayı girin.",
                key=f"{mod_key}_mob_note",
            )

        if st.button("🚀 Sahaya Canlı Yayınla", type="primary", use_container_width=True, key=f"{mod_key}_mob_send"):
            try:
                db = get_firestore_client()
                doc_ref = db.collection("nexus_reports").document()
                doc_ref.set({
                    "module": mod_key,
                    "moduleName": module_name,
                    "title": report_title,
                    "targetRole": target_role,
                    "region": region,
                    "metrics": metrics_dict,
                    "fieldNote": field_note,
                    "status": "yeni",
                    "createdAt": firestore.SERVER_TIMESTAMP,
                    "updatedAt": datetime.now(timezone.utc).isoformat(),
                })
                st.success(f"Canlı aktarım tamamlandı! Mobil ekrana anında düştü (Kayıt: {doc_ref.id})")
            except Exception as e:
                st.error(f"Firebase bağlantı hatası (Secrets ayarını kontrol edin): {e}")
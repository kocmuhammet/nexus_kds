import streamlit as st
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timezone

ROLE_OPTIONS = {
    "admin": "Tüm Yöneticiler (Admin)",
    "bolge_yoneticisi": "Makro Lojistik Bölge Yöneticisi",
    "sehir_ici_kurye": "Şehir İçi Dağıtım Personeli",
    "afet_ekibi": "Afet Lojistiği Saha Ekibi",
    "soguk_zincir_soforu": "Soğuk Zincir Operatörü",
}

def get_firestore_client():
    if not firebase_admin._apps:
        cred_dict = dict(st.secrets["firebase"])
        cred = credentials.Certificate(cred_dict)
        firebase_admin.initialize_app(cred)
    return firestore.client()

def publish_report_to_mobile(
    module_key: str,
    title: str,
    target_role: str,
    region: str,
    metrics: dict,
    field_note: str = "",
    created_by: str = "Nexus KDS Operatörü",
) -> str:
    db = get_firestore_client()
    doc_ref = db.collection("nexus_reports").document()

    payload = {
        "module": module_key,
        "title": title,
        "targetRole": target_role,
        "region": region,
        "metrics": {str(k): str(v) for k, v in metrics.items()},
        "fieldNote": field_note,
        "status": "yeni",
        "createdBy": created_by,
        "createdAt": firestore.SERVER_TIMESTAMP,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
    }
    doc_ref.set(payload)
    return doc_ref.id

def render_mobile_publish_box(
    module_key: str,
    default_title: str,
    default_role: str,
    metrics: dict,
):
    """Herhangi bir Nexus KDS sayfasının sonuç bölümüne canlı mobil aktarım kutusu ekler."""
    st.divider()
    with st.expander("📱 Sonuçları Saha Mobil Uygulamasına Canlı Aktar", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            report_title = st.text_input(
                "Operasyon / Rapor Başlığı",
                value=default_title,
                key=f"mob_title_{module_key}",
            )
            target_role = st.selectbox(
                "Hedef Saha Rolü",
                options=list(ROLE_OPTIONS.keys()),
                index=list(ROLE_OPTIONS.keys()).index(default_role)
                if default_role in ROLE_OPTIONS
                else 0,
                format_func=lambda x: ROLE_OPTIONS[x],
                key=f"mob_role_{module_key}",
            )
        with col2:
            region = st.text_input(
                "Sorumlu Bölge / Hat",
                value="Muğla / Ege",
                key=f"mob_region_{module_key}",
            )
            field_note = st.text_input(
                "Saha Personeline Not (Opsiyonel)",
                placeholder="Örn: Soğutucu 4°C sabit tutulmalı, öncelikli teslimat.",
                key=f"mob_note_{module_key}",
            )

        if st.button("Sahaya Canlı Yayınla", type="primary", key=f"mob_btn_{module_key}"):
            try:
                doc_id = publish_report_to_mobile(
                    module_key=module_key,
                    title=report_title,
                    target_role=target_role,
                    region=region,
                    metrics=metrics,
                    field_note=field_note,
                )
                st.success(f"Veriler mobil uygulamaya anında aktarıldı! (Kayıt ID: {doc_id})")
            except Exception as e:
                st.error(f"Firebase aktarım hatası: {e}")
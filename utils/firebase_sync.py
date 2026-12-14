from __future__ import annotations

import streamlit as st
import firebase_admin
from firebase_admin import credentials, firestore, messaging
from datetime import datetime, timezone

MODULE_META = {
    "m1": ("m1", "Makro Lojistik", "bolge_yoneticisi"),
    "makro_lojistik": ("m1", "Makro Lojistik", "bolge_yoneticisi"),
    "m2": ("m2", "Şehir İçi Dağıtım", "sehir_ici_kurye"),
    "sehir_ici": ("m2", "Şehir İçi Dağıtım", "sehir_ici_kurye"),
    "m3": ("m3", "Afet Lojistiği", "afet_ekibi"),
    "afet_lojistigi": ("m3", "Afet Lojistiği", "afet_ekibi"),
    "m4": ("m4", "Soğuk Zincir", "soguk_zincir_soforu"),
    "soguk_zincir": ("m4", "Soğuk Zincir", "soguk_zincir_soforu"),
}

ROLE_LABELS = {
    "admin": "Tüm Yöneticiler (Admin)",
    "bolge_yoneticisi": "Makro Lojistik Bölge Yöneticisi",
    "sehir_ici_kurye": "Şehir İçi Dağıtım Personeli",
    "afet_ekibi": "Afet Lojistiği Saha Ekibi",
    "soguk_zincir_soforu": "Soğuk Zincir Operatörü",
}

_MODULE_FCM_META = {
    "m1": ("nexus_makro_lojistik_v1", "🚚 MAKRO LOJİSTİK • Yeni Sevkiyat Planı", "#00C896"),
    "m2": ("nexus_sehir_ici_v1", "📦 ŞEHİR İÇİ DAĞITIM • Yeni Rota Görevi", "#D97706"),
    "m3": ("nexus_afet_acil_v1", "🚨 ACİL DURUM • Afet Müdahale Planı", "#DC2626"),
    "m4": ("nexus_saglik_soguk_v1", "❄️ SAĞLIK & SOĞUK ZİNCİR • Yeni Sevkiyat", "#0E7490"),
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
    if not kpis:
        return {}
    if isinstance(kpis, dict):
        return {str(k): str(v) for k, v in kpis.items()}

    result = {}
    for item in kpis:
        label = str(item[0])
        val = str(item[1])
        if len(item) > 2 and item[2]:
            val = f"{val} ({item[2]})"
        result[label] = val
    return result


def _normalize_map_data(map_data: dict | None) -> dict | None:
    if not map_data:
        return None
    paths = []
    for p in map_data.get("paths", []):
        coords = []
        for c in p.get("coords", []):
            if isinstance(c, dict):
                coords.append({"lat": float(c["lat"]), "lon": float(c["lon"])})
            else:
                coords.append({"lat": float(c[0]), "lon": float(c[1])})
        if len(coords) >= 2:
            paths.append({
                "name": str(p.get("name", "Rota")),
                "color": str(p.get("color", "#00C896")),
                "coords": coords,
            })

    markers = []
    for m in map_data.get("markers", []):
        markers.append({
            "lat": float(m["lat"]),
            "lon": float(m["lon"]),
            "label": str(m.get("label", "")),
            "color": str(m.get("color", "#00C896")),
        })

    if not paths and not markers:
        return None
    return {"paths": paths, "markers": markers}


def _send_fcm_push(
    db,
    report_id: str,
    module: str,
    title: str,
    target_role: str,
    region: str = "",
    field_note: str = "",
) -> tuple[int, int, list[str]]:
    """Hem kayıtlı cihaz token'larına (fcmToken) hem de rol konularına FCM bildirimi gönderir."""
    channel_id, notif_title, color_hex = _MODULE_FCM_META.get(
        module, _MODULE_FCM_META["m1"]
    )

    clean_title = str(title or "Yeni Saha Görevi").strip()
    clean_region = str(region or "").strip()
    clean_note = str(field_note or "").strip()

    body_lines = [clean_title]
    if clean_region:
        body_lines.append(f"Bölge: {clean_region}")
    if clean_note:
        body_lines.append(f"Not: {clean_note}")
    body_text = "\n".join(body_lines)

    data_payload = {
        "report_id": str(report_id),
        "module": str(module),
        "title": clean_title,
        "region": clean_region,
        "field_note": clean_note,
    }

    android_cfg = messaging.AndroidConfig(
        priority="high",
        notification=messaging.AndroidNotification(
            channel_id=channel_id,
            color=color_hex,
            sound="default",
            click_action="FLUTTER_NOTIFICATION_CLICK",
        ),
    )

    target_roles = {target_role, "admin"}
    token_sent = 0
    topic_sent = 0
    errors: list[str] = []

    # 1. İlgili rol ve admin kullanıcılarının fcmToken adreslerine doğrudan push gönder
    seen_tokens: set[str] = set()
    for u_doc in db.collection("users").stream():
        u_data = u_doc.to_dict() or {}
        if u_data.get("role") not in target_roles:
            continue
        tok = u_data.get("fcmToken")
        if not isinstance(tok, str) or not tok.strip() or tok.strip() in seen_tokens:
            continue

        clean_tok = tok.strip()
        seen_tokens.add(clean_tok)
        user_label = str(u_data.get("fullName") or u_doc.id)

        try:
            messaging.send(
                messaging.Message(
                    notification=messaging.Notification(
                        title=notif_title,
                        body=body_text,
                    ),
                    data=data_payload,
                    android=android_cfg,
                    token=clean_tok,
                )
            )
            token_sent += 1
        except Exception as exc:
            errors.append(f"Cihaz ({user_label}): {exc}")

    # 2. Yedek olarak rol konularına (topic) da push gönder
    for role_name in target_roles:
        topic = f"role_{role_name}"
        try:
            messaging.send(
                messaging.Message(
                    notification=messaging.Notification(
                        title=notif_title,
                        body=body_text,
                    ),
                    data=data_payload,
                    android=android_cfg,
                    topic=topic,
                )
            )
            topic_sent += 1
        except Exception as exc:
            errors.append(f"Topic ({topic}): {exc}")

    return token_sent, topic_sent, errors


def render_mobile_publish_box(
    mod_key: str | None = None,
    default_title: str = "Operasyon Raporu",
    subtitle: str = "",
    kpis=None,
    *,
    module_key: str | None = None,
    title: str | None = None,
    default_region: str | None = None,
    region: str | None = None,
    default_role: str | None = None,
    metrics=None,
    map_data: dict | None = None,
    **kwargs,
):
    raw_key = (module_key or mod_key or "m1").strip().lower()
    norm_mod, module_name, meta_role = MODULE_META.get(
        raw_key, ("m1", "Karar Destek", "admin")
    )

    resolved_title = title or default_title
    resolved_region = default_region or region or subtitle
    resolved_role = default_role if default_role in ROLE_LABELS else meta_role
    metrics_dict = _kpis_to_dict(metrics if metrics is not None else kpis)
    clean_map = _normalize_map_data(map_data)

    st.markdown("#### 📱 Saha Mobil Uygulamasına Canlı Aktar")
    with st.expander("Metrikleri, haritayı ve saha talimatını mobil personele gönder", expanded=False):
        c1, c2 = st.columns(2)
        with c1:
            report_title = st.text_input(
                "Operasyon Başlığı",
                value=resolved_title,
                key=f"{norm_mod}_mob_title",
            )
            target_role = st.selectbox(
                "Hedef Saha Rolü",
                options=list(ROLE_LABELS.keys()),
                index=list(ROLE_LABELS.keys()).index(resolved_role),
                format_func=lambda r: ROLE_LABELS[r],
                key=f"{norm_mod}_mob_role",
            )
        with c2:
            region_input = st.text_input(
                "Bölge / Rota Özeti",
                value=resolved_region,
                key=f"{norm_mod}_mob_region",
            )
            field_note = st.text_input(
                "Saha Personeline Not",
                placeholder="Örn: Öncelikli sevkiyat, varışta teslim onayı girin.",
                key=f"{norm_mod}_mob_note",
            )

        if clean_map:
            st.caption(
                f"🗺️ Harita verisi hazır: {len(clean_map['paths'])} rota hattı, "
                f"{len(clean_map['markers'])} durak noktası aktarılacak."
            )

        if st.button(
            "🚀 Sahaya Canlı Yayınla",
            type="primary",
            use_container_width=True,
            key=f"{norm_mod}_mob_send",
        ):
            try:
                db = get_firestore_client()
                doc_ref = db.collection("nexus_reports").document()
                payload = {
                    "module": norm_mod,
                    "moduleName": module_name,
                    "title": report_title,
                    "targetRole": target_role,
                    "region": region_input,
                    "metrics": metrics_dict,
                    "fieldNote": field_note,
                    "status": "yeni",
                    "createdAt": firestore.SERVER_TIMESTAMP,
                    "updatedAt": datetime.now(timezone.utc).isoformat(),
                }
                if clean_map:
                    payload["mapData"] = clean_map

                doc_ref.set(payload)

                token_sent, topic_sent, push_errors = _send_fcm_push(
                    db=db,
                    report_id=doc_ref.id,
                    module=norm_mod,
                    title=report_title,
                    target_role=target_role,
                    region=region_input,
                    field_note=field_note,
                )

                st.success(
                    f"Canlı aktarım tamamlandı! (Kayıt: {doc_ref.id} • "
                    f"Doğrudan Cihaz: {token_sent} • Rol Kanalı: {topic_sent})"
                )
                if token_sent == 0:
                    st.info(
                        "Not: Hedef rolde kayıtlı fcmToken bulunamadı; mobil uygulamada güncel APK ile giriş yapıldığında token otomatik kaydedilir."
                    )
                if push_errors:
                    st.warning(f"Bildirim uyarıları: {' | '.join(push_errors)}")
            except Exception as e:
                st.error(f"Firebase aktarım hatası: {e}")


def publish_report_to_mobile(*args, **kwargs):
    """Eski sayfa/rapor çağrılarıyla geriye dönük uyumluluk sağlar."""
    return None
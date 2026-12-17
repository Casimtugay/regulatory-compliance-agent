"""Streamlit visual UI for the Regulatory Compliance Agent (connected to FastAPI)."""

from __future__ import annotations

import csv
import io
import json
import os
from datetime import date
from typing import Any

import httpx
import streamlit as st


API_BASE_URL = os.getenv("COMPLIANCE_API_URL", "http://127.0.0.1:8089")

PRESETS: dict[str, dict[str, Any]] = {
    "400 V Endüstriyel Elektrik Panosu (AB, Üretici — Referans Demo)": {
        "product": {
            "name": "400 V Industrial Electrical Control Panel",
            "intended_use": "Industrial power distribution and control assembly",
            "voltage_min_v": 400.0,
            "voltage_max_v": 400.0,
            "voltage_type": "AC",
            "target_market": "EU",
            "role": "manufacturer",
            "as_of": "2026-12-17",
            "attributes": {"requests_harmonised_standards": True},
        }
    },
    "400 V Elektrik Panosu (AB, İthalatçı Rolü)": {
        "product": {
            "name": "400 V Industrial Distribution Board",
            "intended_use": "Factory power distribution",
            "voltage_min_v": 400.0,
            "voltage_max_v": 400.0,
            "voltage_type": "AC",
            "target_market": "EU",
            "role": "importer",
            "as_of": "2026-12-17",
            "attributes": {"requests_harmonised_standards": True},
        }
    },
    "Eksik Gerilim & Rol (T01 Koşullu Değerlendirme)": {
        "product": {
            "name": "Industrial Control Cabinet",
            "intended_use": "Factory automation",
            "voltage_min_v": None,
            "voltage_max_v": None,
            "voltage_type": None,
            "target_market": "EU",
            "role": None,
            "as_of": "2026-12-17",
        }
    },
    "ABD Pazarı — Kapsam Dışı (T01 Out of Scope)": {
        "product": {
            "name": "480 V Industrial Panel",
            "intended_use": "Industrial power distribution",
            "voltage_min_v": 480.0,
            "voltage_max_v": 480.0,
            "voltage_type": "AC",
            "target_market": "US",
            "role": "manufacturer",
            "as_of": "2026-12-17",
        }
    },
    "Yürürlükten Kalkmış 2006/95/EC Tuzağı (T03)": {
        "question": "Check 2006/95/EC compliance for a 230V AC industrial relay box in EU, manufacturer role, review date 2026-12-17"
    },
    "Makine Tüzüğü 2027 Geçişi (as_of 2027-01-20)": {
        "product": {
            "name": "400 V AC CNC Machinery Control System",
            "intended_use": "Integrated electrical control for CNC machinery",
            "voltage_min_v": 400.0,
            "voltage_max_v": 400.0,
            "voltage_type": "AC",
            "target_market": "EU",
            "role": "manufacturer",
            "as_of": "2027-01-20",
            "attributes": {"is_machinery_related": True},
        }
    },
}


def _check_api_health(base_url: str) -> tuple[bool, dict[str, Any]]:
    try:
        resp = httpx.get(f"{base_url}/healthz", timeout=3.0)
        if resp.status_code == 200:
            return True, resp.json()
        return False, {"error": f"HTTP {resp.status_code}"}
    except Exception as exc:  # noqa: BLE001
        return False, {"error": str(exc)}


def _checklist_to_csv(checklist: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["obligation_id", "status", "evidence_needed"])
    writer.writeheader()
    for item in checklist:
        writer.writerow(
            {
                "obligation_id": item.get("obligation_id", ""),
                "status": item.get("status", ""),
                "evidence_needed": item.get("evidence_needed", ""),
            }
        )
    return buf.getvalue()


st.set_page_config(
    page_title="Regulatory Compliance Agent",
    page_icon="⚡",
    layout="wide",
)

st.title("⚡ Regulatory Compliance Agent")
st.caption(
    "AB Alçak Gerilim Endüstriyel Elektrikli Ekipman Mevzuat Araştırma Sistemi "
    "(LangGraph 5-Agent + MCP Server + FastAPI + LangSmith)"
)

with st.sidebar:
    st.header("Bağlantı & Çalışma Ayarları")
    api_url = st.text_input("FastAPI URL", value=API_BASE_URL)
    healthy, health_info = _check_api_health(api_url)
    if healthy:
        st.success(f"API Aktif ({health_info.get('llm_provider', 'ok')})")
    else:
        st.error(f"API Erişilemiyor: {health_info.get('error', 'bağlantı yok')}")

    mode = st.selectbox(
        "Kaynak Modu",
        options=["offline", "live", "mock"],
        index=0,
        help="offline: doğrulanmış yerel EUR-Lex snapshot; live: canlı EUR-Lex/EC HTTP çekimi + snapshot yedeği.",
    )
    enable_reflection = st.checkbox("Evaluator Reflection Döngüsü Aktif", value=True)
    st.divider()
    st.info(
        "Bu prototip araştırma amaçlıdır; resmî hukuki mütalaa, sertifikasyon veya "
        "otomatik AB Uygunluk Beyanı yerine geçmez."
    )

input_mode = st.radio(
    "Girdi Yöntemi",
    options=["Hazır Senaryo Seç", "Serbest Metin Sorusu", "Yapılandırılmış Ürün Formu"],
    horizontal=True,
)

payload: dict[str, Any] = {"mode": mode, "sync": True, "enable_reflection": enable_reflection}

if input_mode == "Hazır Senaryo Seç":
    preset_name = st.selectbox("Referans Senaryo", options=list(PRESETS.keys()))
    payload.update(PRESETS[preset_name])
    with st.expander("Gönderilecek JSON İsteğini Gör", expanded=False):
        st.json(payload)

elif input_mode == "Serbest Metin Sorusu":
    question = st.text_area(
        "Ürün ve Mevzuat Sorusu",
        value="400 V AC industrial electrical control panel for EU market, manufacturer role, review date 2026-12-17",
        height=100,
    )
    payload["question"] = question

else:
    col1, col2 = st.columns(2)
    with col1:
        p_name = st.text_input("Ürün Adı", value="400 V Industrial Electrical Control Panel")
        p_use = st.text_input("Kullanım Amacı", value="Power distribution and industrial control")
        p_market = st.selectbox("Hedef Pazar", options=["EU", "US", "UK", "TR", "(Belirtilmemiş)"])
        p_role = st.selectbox(
            "Ekonomik Operatör Rolü",
            options=["manufacturer", "importer", "distributor", "authorized_representative", "(Belirtilmemiş)"],
        )
    with col2:
        has_voltage = st.checkbox("Gerilim Bilgisi Var", value=True)
        v_min = st.number_input("Min Gerilim (V)", value=400.0, step=10.0) if has_voltage else None
        v_max = st.number_input("Max Gerilim (V)", value=400.0, step=10.0) if has_voltage else None
        v_type = st.selectbox("Gerilim Tipi", options=["AC", "DC", "AC/DC"]) if has_voltage else None
        as_of_val = st.date_input("İnceleme Tarihi (as_of)", value=date(2026, 12, 17))

    c3, c4, c5 = st.columns(3)
    with c3:
        is_machinery = st.checkbox("Makine ile İlgili (Machinery)", value=False)
    with c4:
        is_lsfi = st.checkbox("Büyük Ölçekli Sabit Kurulum (RoHS İstisnası)", value=False)
    with c5:
        req_stds = st.checkbox("Uyumlaştırılmış Standartları Dahil Et", value=True)

    payload["product"] = {
        "name": p_name.strip() or None,
        "intended_use": p_use.strip() or None,
        "voltage_min_v": v_min,
        "voltage_max_v": v_max,
        "voltage_type": v_type,
        "target_market": None if p_market == "(Belirtilmemiş)" else p_market,
        "role": None if p_role == "(Belirtilmemiş)" else p_role,
        "as_of": as_of_val.isoformat(),
        "attributes": {
            "is_machinery_related": is_machinery,
            "large_scale_fixed_installation": is_lsfi,
            "requests_harmonised_standards": req_stds,
        },
    }

run_clicked = st.button("🚀 Uygunluk Analizini Başlat", type="primary", use_container_width=True)

if run_clicked:
    with st.spinner("5 ajanlı LangGraph + MCP hattı çalışıyor..."):
        try:
            resp = httpx.post(f"{api_url}/research", json=payload, timeout=90.0)
            if resp.status_code != 200:
                st.error(f"API Hatası (HTTP {resp.status_code}): {resp.text}")
            else:
                st.session_state["last_response"] = resp.json()
        except Exception as exc:  # noqa: BLE001
            st.error(f"İstek başarısız: {exc}")

if "last_response" in st.session_state:
    data = st.session_state["last_response"]
    report = data.get("result", {})

    st.divider()
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Rapor Durumu", str(report.get("status", "")).upper())
    m2.metric("Kapsam", str(report.get("scope_assessment", "")))
    m3.metric("Mod", str(report.get("mode", "")))
    m4.metric("Yükümlülük", len(report.get("obligations", [])))
    m5.metric("Kaynak / Referans", len(report.get("sources", [])))

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["📜 Yükümlülükler", "✅ Kanıt Kontrol Listesi", "🔗 Resmî Kaynaklar", "📝 Markdown Rapor", "⚙️ Ajan İzleri (Telemetry)"]
    )

    with tab1:
        obligations = report.get("obligations", [])
        if obligations:
            st.dataframe(obligations, use_container_width=True, hide_index=True)
        else:
            st.warning("Uygulanabilir AB yükümlülüğü bulunmadı (kapsam dışı veya eksik veri).")

        limitations = report.get("limitations", [])
        if limitations:
            st.subheader("Sınırlamalar ve Çekimserlik Kayıtları")
            for lim in limitations:
                st.warning(lim)

    with tab2:
        checklist = report.get("checklist", [])
        if checklist:
            st.dataframe(checklist, use_container_width=True, hide_index=True)
            st.download_button(
                "📥 Kontrol Listesini CSV İndir",
                data=_checklist_to_csv(checklist),
                file_name="compliance_checklist.csv",
                mime="text/csv",
            )
        else:
            st.info("Kontrol listesi boş.")

    with tab3:
        sources = report.get("sources", [])
        if sources:
            st.dataframe(sources, use_container_width=True, hide_index=True)
        else:
            st.info("Kaynak kaydı yok.")

    with tab4:
        md = report.get("markdown_report", "")
        st.markdown(md)
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            st.download_button(
                "📥 Markdown Raporu İndir (.md)",
                data=md,
                file_name="compliance_report.md",
                mime="text/markdown",
            )
        with col_d2:
            st.download_button(
                "📥 Tam JSON Çıktıyı İndir (.json)",
                data=json.dumps(report, indent=2, ensure_ascii=False),
                file_name="compliance_report.json",
                mime="application/json",
            )

    with tab5:
        run_log = report.get("run_log", {})
        st.json(run_log)

"""
Módulo 7: Presentación Ejecutiva Integral de Todo el Aplicativo + Descarga a PDF Horizontal.
Consolida en vivo los datos de:
1. Planta Docente y Resoluciones
2. Tablero de Aportes Docentes (7 categorías)
3. Matrículas 2025 vs 2026
4. Seguimiento de Homologaciones 2026
5. Proyección vs Ejecución de Créditos ECISA 2026 (+ Análisis Oficial del Chat Analítico)

Ofrece:
- Modo Diapositivas interactivo (Anterior / Siguiente + barra de progreso + gráficas Plotly).
- Modo Vista Completa (todas las láminas en secuencia).
- Personalización de láminas a incluir y Observaciones/Compromisos antes de descargar el PDF Horizontal.
"""

import importlib
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from src.services.creditos_svc import limpiar_cache_creditos
from src.services.docentes_svc import limpiar_cache_docentes
from src.services.homologaciones_svc import limpiar_cache_homologaciones
from src.services.matriculas_svc import limpiar_cache_matriculas
import src.services.pdf_svc as _pdf_svc
import src.services.presentacion_svc as _pres_svc
import src.utils.auth as _auth_mod

importlib.reload(_pdf_svc)
importlib.reload(_pres_svc)
importlib.reload(_auth_mod)

SLIDES_DISPONIBLES = _pres_svc.SLIDES_DISPONIBLES
recopilar_datos_presentacion_integral = _pres_svc.recopilar_datos_presentacion_integral
generar_pdf_presentacion_ejecutiva = _pdf_svc.generar_pdf_presentacion_ejecutiva
es_admin = _auth_mod.es_admin
puede_consultar_todo = _auth_mod.puede_consultar_todo
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login

st.set_page_config(
    page_title="Presentación Ejecutiva Integral - ECISA",
    page_icon="📽️",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("7_presentacion"):
    st.stop()

usuario_es_admin = es_admin()
usuario_puede_consultar = puede_consultar_todo()

c_title, c_refresh = st.columns([4, 1])
with c_title:
    st.title("📽️ Presentación Ejecutiva Integral del Aplicativo (ECISA)")
    st.markdown(
        "Resumen gerencial unificado de **Docentes, Aportes, Matrículas 2025-2026, Homologaciones y Proyección de Créditos ECISA**, "
        "listo para presentar en pantalla o **descargar en PDF formato presentación horizontal**."
    )
with c_refresh:
    st.write("")
    if st.button("🔄 Actualizar Todo", use_container_width=True):
        limpiar_cache_docentes()
        limpiar_cache_matriculas()
        limpiar_cache_homologaciones()
        limpiar_cache_creditos()
        st.rerun()

with st.spinner("Consolidando datos en vivo de todos los módulos del aplicativo..."):
    paquete = recopilar_datos_presentacion_integral(modo_docentes="estado_activo")

# =============================================================================
# CONTROLES DE PRESENTACIÓN Y PERSONALIZACIÓN DE PDF
# =============================================================================
with st.container(border=True):
    c_mod, c_slides, c_dl = st.columns([1.15, 2.0, 1.25])
    with c_mod:
        modo_vista = st.radio(
            "🖥️ Modo de visualización",
            options=["📽️ Diapositiva a Diapositiva", "📑 Vista Completa"],
            horizontal=False,
        )
    with c_slides:
        mapa_etq_slides = {k: v for k, v in SLIDES_DISPONIBLES}
        claves_todas = [k for k, _ in SLIDES_DISPONIBLES]
        slides_seleccionadas = st.multiselect(
            "🗂️ Láminas incluidas en la presentación y en el PDF",
            options=claves_todas,
            default=claves_todas,
            format_func=lambda k: mapa_etq_slides.get(k, k),
        )
        if not slides_seleccionadas:
            slides_seleccionadas = claves_todas

    observaciones_sesion = st.session_state.get("pres_observaciones_sesion", "")
    if usuario_es_admin:
        with st.expander("📝 Editar Observaciones / Compromisos de la última lámina antes de descargar PDF", expanded=False):
            observaciones_sesion = st.text_area(
                "Observaciones, acuerdos o compromisos para la lámina de Conclusiones:",
                value=observaciones_sesion or str((paquete.get("chat_ecisa") or {}).get("notas_contexto") or ""),
                height=90,
                key="txt_obs_presentacion",
            )
            st.session_state["pres_observaciones_sesion"] = observaciones_sesion

    with c_dl:
        st.write("")
        pdf_pres_bytes = generar_pdf_presentacion_ejecutiva(
            paquete=paquete,
            slides_activas=slides_seleccionadas,
            observaciones_admin=observaciones_sesion,
        )
        st.download_button(
            label="📥 Descargar Presentación en PDF",
            data=pdf_pres_bytes,
            file_name="Presentacion_Ejecutiva_Integral_ECISA.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )
        st.caption(f"📄 {len(slides_seleccionadas)} lámina(s) en formato Horizontal (A4 Landscape)")


# =============================================================================
# RENDERIZADORES DE CADA LÁMINA
# =============================================================================
def _render_slide(clave: str) -> None:
    st_doc = paquete.get("docentes") or {}
    ap_kpi = paquete.get("aportes_kpis") or {}
    df_apo = paquete.get("aportes_df")
    df_res_doc = paquete.get("aportes_resumen_docentes")
    st_mat = paquete.get("matriculas") or {}
    st_hom = paquete.get("homologaciones") or {}
    cred = paquete.get("creditos") or {}
    chat_cfg = paquete.get("chat_ecisa") or {}
    hallazgos = paquete.get("hallazgos") or []

    with st.container(border=True):
        if clave == "portada":
            st.markdown(
                f"""
                <div style="background: linear-gradient(135deg, #004B87 0%, #0284C7 100%);
                            padding: 36px 32px; border-radius: 12px; color: white; border-bottom: 5px solid #F59E0B;">
                    <div style="font-size: 13px; letter-spacing: 1px; color: #FDE047; font-weight: 700;">
                        UNIVERSIDAD NACIONAL ABIERTA Y A DISTANCIA — UNAD | ECISA (ZCBC)
                    </div>
                    <h1 style="color: white; margin: 10px 0 8px 0;">Presentación Ejecutiva Integral</h1>
                    <h4 style="color: #E0F2FE; font-weight: 400; margin-top: 0;">
                        Sistema de Gestión Académica: Docentes, Aportes, Matrículas 2025-2026, Homologaciones y Proyección de Créditos
                    </h4>
                    <p style="color: #BAE6FD; margin-bottom: 0; font-size: 13px;">
                        📅 Fecha de corte y generación: <b>{paquete.get('fecha_corte')}</b>
                    </p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.write("")
            p1, p2, p3, p4, p5 = st.columns(5)
            p1.metric("👨‍🏫 Planta Activa", int(st_doc.get("total_docentes", 0)))
            p2.metric("🏆 Aportes Únicos", int(ap_kpi.get("total_aportes", 0)))
            p3.metric("📈 Actas Matrícula", f"{int(st_mat.get('total_matriculas', 0)):,}".replace(",", "."))
            p4.metric("🔄 Homologaciones", int(st_hom.get("total_homologaciones", 0)))
            p5.metric("🎯 Meta Créditos", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}%")

        elif clave == "vision_360":
            st.markdown("## 🧭 Visión Ejecutiva 360° del Aplicativo")
            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("👨‍🏫 Docentes Activos", int(st_doc.get("total_docentes", 0)), f"{int(st_doc.get('total_horas_vinculacion', 0)):,} hrs".replace(",", "."))
            k2.metric("🏆 Aportes Únicos", int(ap_kpi.get("total_aportes", 0)), f"{float(ap_kpi.get('pct_participacion', 0.0)):.1f}% participan")
            k3.metric("📈 Actas Matrícula", f"{int(st_mat.get('total_matriculas', 0)):,}".replace(",", "."), f"{int(st_mat.get('estudiantes_unicos', 0)):,} estudiantes".replace(",", "."))
            k4.metric("🔄 Homologaciones", int(st_hom.get("total_homologaciones", 0)), f"Prom. {float(st_hom.get('promedio_tiempo_total', 0.0)):.1f} días")
            k5.metric("🎯 Cumplimiento Créditos", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}%", f"{float(cred.get('diferencia', 0.0)):+,.0f} créd.".replace(",", "."))
            st.divider()
            st.markdown("#### 📌 Síntesis Consolidada de Hallazgos")
            for idx_h, h in enumerate(hallazgos, start=1):
                st.markdown(f"**{idx_h}.** {h}")

        elif clave == "docentes":
            st.markdown("## 👨‍🏫 Planta Docente, Formación, Diplomados/MOOC e Inglés")
            d1, d2, d3, d4, d5 = st.columns(5)
            d1.metric("Docentes Activos ('A')", int(st_doc.get("total_docentes", 0)))
            d2.metric("Horas Vinculación", f"{int(st_doc.get('total_horas_vinculacion', 0)):,}".replace(",", "."))
            d3.metric("Títulos de Posgrado", int(st_doc.get("total_posgrados", 0)))
            d4.metric(
                "Diplomados / MOOC",
                int(st_doc.get("total_diplomados_mooc", 0)),
                f"{int(st_doc.get('docentes_con_diplomados_mooc', 0))} doc. cualificados",
            )
            d5.metric(
                "Con Soporte Inglés Drive",
                int(st_doc.get("docentes_con_soporte_ingles", 0)),
                f"{int(st_doc.get('docentes_sin_soporte_ingles', 0))} pendientes",
                delta_color="off",
            )

            cg1, cg2 = st.columns(2)
            with cg1:
                dist_ing = st_doc.get("distribucion_ingles") or {}
                df_ing = pd.DataFrame(list(dist_ing.items()), columns=["Nivel", "Docentes"])
                df_ing = df_ing[df_ing["Docentes"] > 0]
                if not df_ing.empty:
                    fig = px.bar(df_ing, x="Nivel", y="Docentes", text="Docentes", title="Distribución por Nivel de Inglés (MCER)", color="Nivel")
                    fig.update_layout(showlegend=False, height=340, margin=dict(t=45, b=20, l=20, r=20))
                    st.plotly_chart(fig, use_container_width=True, key="pres_fig_ing")
            with cg2:
                dist_cen = st_doc.get("distribucion_centro") or {}
                if dist_cen:
                    df_cen = pd.DataFrame(sorted(dist_cen.items(), key=lambda x: x[1], reverse=True), columns=["Centro", "Docentes"])
                    fig2 = px.bar(df_cen, x="Docentes", y="Centro", orientation="h", text="Docentes", title="Docentes por Centro (CEAD/CCAV/UDR)", color="Centro")
                    fig2.update_layout(showlegend=False, height=340, margin=dict(t=45, b=20, l=20, r=20))
                    st.plotly_chart(fig2, use_container_width=True, key="pres_fig_cen")

        elif clave == "aportes":
            st.markdown("## 🏆 Aportes Docentes e Impacto Institucional (7 Categorías)")
            a1, a2, a3, a4 = st.columns(4)
            a1.metric("Aportes Únicos", int(ap_kpi.get("total_aportes", 0)))
            a2.metric("% Participación Docente", f"{float(ap_kpi.get('pct_participacion', 0.0)):.1f}%", f"{int(ap_kpi.get('docentes_participantes', 0))}/{int(ap_kpi.get('total_planta', 0))}")
            a3.metric("Beneficiarios Impactados", f"{int(ap_kpi.get('total_beneficiarios', 0)):,}".replace(",", "."))
            a4.metric("% Con Evidencia / Soporte", f"{float(ap_kpi.get('pct_soporte', 0.0)):.1f}%")

            if df_apo is None or df_apo.empty:
                st.info("Aún no hay aportes registrados para graficar en esta lámina.")
            else:
                ca1, ca2 = st.columns(2)
                with ca1:
                    grp_cat = df_apo.groupby("categoria", as_index=False).agg(Aportes=("id", "count"), Beneficiarios=("beneficiarios", "sum"))
                    fig_ac = px.bar(grp_cat.sort_values("Aportes"), x="Aportes", y="categoria", orientation="h", text="Aportes", title="Aportes por Categoría", color="categoria")
                    fig_ac.update_layout(showlegend=False, height=340, margin=dict(t=45, b=20, l=20, r=20))
                    st.plotly_chart(fig_ac, use_container_width=True, key="pres_fig_apo_cat")
                with ca2:
                    if usuario_puede_consultar and df_res_doc is not None and not df_res_doc.empty:
                        top_d = df_res_doc[df_res_doc["total_participaciones"] > 0].head(10).sort_values("total_participaciones")
                        fig_ad = px.bar(top_d, x="total_participaciones", y="nombre_completo", orientation="h", text="total_participaciones", title="Top Docentes por Participación (Titular + Colaborador)")
                        fig_ad.update_layout(height=340, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                        st.plotly_chart(fig_ad, use_container_width=True, key="pres_fig_apo_doc")
                    else:
                        fig_ab = px.bar(grp_cat.sort_values("Beneficiarios"), x="Beneficiarios", y="categoria", orientation="h", text="Beneficiarios", title="Beneficiarios por Categoría")
                        fig_ab.update_layout(height=340, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                        st.plotly_chart(fig_ab, use_container_width=True, key="pres_fig_apo_ben")

        elif clave == "matriculas":
            st.markdown("## 📈 Analítica de Matrículas (Actas 2025 vs 2026)")
            por_anio = st_mat.get("por_anio") or {}
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Actas", f"{int(st_mat.get('total_matriculas', 0)):,}".replace(",", "."))
            m2.metric("Actas 2025 vs 2026", f"{int(por_anio.get('2025', 0)):,} / {int(por_anio.get('2026', 0)):,}".replace(",", "."))
            m3.metric("Estudiantes Únicos", f"{int(st_mat.get('estudiantes_unicos', 0)):,}".replace(",", "."))
            m4.metric("Nuevos / Antiguos", f"{int(st_mat.get('total_nuevos', 0)):,} / {int(st_mat.get('total_antiguos', 0)):,}".replace(",", "."))

            cm1, cm2 = st.columns(2)
            with cm1:
                por_cen = st_mat.get("por_centro") or {}
                if por_cen:
                    df_mc = pd.DataFrame(sorted(por_cen.items(), key=lambda x: x[1], reverse=True)[:10], columns=["Centro", "Actas"])
                    fig_mc = px.bar(df_mc.sort_values("Actas"), x="Actas", y="Centro", orientation="h", text="Actas", title="Top 10 Centros por Actas de Matrícula")
                    fig_mc.update_layout(height=350, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                    st.plotly_chart(fig_mc, use_container_width=True, key="pres_fig_mat_cen")
            with cm2:
                por_prog = st_mat.get("por_programa") or {}
                if por_prog:
                    df_mp = pd.DataFrame(sorted(por_prog.items(), key=lambda x: x[1], reverse=True)[:10], columns=["Programa", "Actas"])
                    fig_mp = px.bar(df_mp.sort_values("Actas"), x="Actas", y="Programa", orientation="h", text="Actas", title="Top 10 Programas por Actas de Matrícula")
                    fig_mp.update_layout(height=350, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                    st.plotly_chart(fig_mp, use_container_width=True, key="pres_fig_mat_prog")

        elif clave == "homologaciones":
            st.markdown("## 🔄 Seguimiento y Tiempos de Homologaciones 2026 (ZCBC)")
            h1, h2, h3, h4 = st.columns(4)
            h1.metric("Estudios Analizados", int(st_hom.get("total_homologaciones", 0)), f"int: {int(st_hom.get('total_int', 0))} | egr: {int(st_hom.get('total_egr', 0))} | ext: {int(st_hom.get('total_ext', 0))}")
            h2.metric("Tiempo Total Promedio", f"{float(st_hom.get('promedio_tiempo_total', 0.0)):.1f} días")
            h3.metric("Días Calendario Prom.", f"{float(st_hom.get('promedio_dias_calendario', 0.0)):.1f} días")
            h4.metric("Tiempo Actores Prom.", f"{float(st_hom.get('promedio_tiempo_actores', 0.0)):.1f} días")

            ch1, ch2 = st.columns(2)
            with ch1:
                df_act = pd.DataFrame(
                    [
                        {"Etapa": "Líder Homologación", "Días": float(st_hom.get("promedio_lider_hom", 0.0))},
                        {"Etapa": "Tutor Encargado", "Días": float(st_hom.get("promedio_tutor", 0.0))},
                        {"Etapa": "Líder Programa", "Días": float(st_hom.get("promedio_lider_prog", 0.0))},
                        {"Etapa": "Administración", "Días": float(st_hom.get("promedio_tiempo_admon", 0.0))},
                        {"Etapa": "Envío", "Días": float(st_hom.get("promedio_tiempo_envio", 0.0))},
                    ]
                )
                fig_ha = px.bar(df_act, x="Etapa", y="Días", text=df_act["Días"].apply(lambda v: f"{v:.1f} d"), title="Tiempos Promedio por Actor / Etapa (Días)", color="Etapa")
                fig_ha.update_layout(showlegend=False, height=340, margin=dict(t=45, b=20, l=20, r=20))
                st.plotly_chart(fig_ha, use_container_width=True, key="pres_fig_hom_act")
            with ch2:
                por_cen_h = st_hom.get("por_centro") or {}
                if por_cen_h:
                    df_hc = pd.DataFrame(sorted(por_cen_h.items(), key=lambda x: x[1], reverse=True), columns=["Centro", "Estudios"])
                    fig_hc = px.bar(df_hc.sort_values("Estudios"), x="Estudios", y="Centro", orientation="h", text="Estudios", title="Estudios de Homologación por Centro Regional")
                    fig_hc.update_layout(height=340, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                    st.plotly_chart(fig_hc, use_container_width=True, key="pres_fig_hom_cen")

        elif clave == "creditos":
            st.markdown("## 🎯 Proyección vs Ejecución de Créditos ECISA 2026")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Proyectados (`proy_zon`)", f"{float(cred.get('total_proyectado', 0.0)):,.0f}".replace(",", "."))
            c2.metric("Realizados (`creditos`)", f"{float(cred.get('total_realizado', 0.0)):,.0f}".replace(",", "."))
            c3.metric("Diferencia Neta", f"{float(cred.get('diferencia', 0.0)):+,.0f}".replace(",", "."))
            c4.metric("% Cumplimiento Meta", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}%")

            u_crit = float(chat_cfg.get("umbral_critico", 80.0))
            u_meta = float(chat_cfg.get("umbral_meta", 100.0))
            df_cead = cred.get("df_por_cead")
            cc_l, cc_r = st.columns([1.25, 1])
            with cc_l:
                if df_cead is not None and not df_cead.empty:
                    sub = df_cead.sort_values("cumplimiento_pct", ascending=True)
                    colores = [
                        "#16A34A" if float(v) >= u_meta else ("#DC2626" if float(v) < u_crit else "#F59E0B")
                        for v in sub["cumplimiento_pct"]
                    ]
                    fig_cr = go.Figure(
                        go.Bar(
                            x=sub["cumplimiento_pct"],
                            y=sub["nombrecead"],
                            orientation="h",
                            marker_color=colores,
                            text=sub["cumplimiento_pct"].apply(lambda v: f"{float(v):.1f}%"),
                            textposition="auto",
                        )
                    )
                    fig_cr.add_vline(x=u_meta, line_dash="dash", line_color="#16A34A", annotation_text=f"Meta {u_meta:.0f}%")
                    fig_cr.update_layout(title="% Cumplimiento de Meta por CEAD (Semáforo)", height=360, margin=dict(t=45, b=20, l=20, r=20), xaxis_title="% Cumplimiento")
                    st.plotly_chart(fig_cr, use_container_width=True, key="pres_fig_cred")
            with cc_r:
                analisis_pub = str(chat_cfg.get("analisis_publicado") or "").strip()
                if analisis_pub:
                    st.markdown("#### 🤖 Análisis Oficial (Chat ECISA)")
                    st.markdown(analisis_pub)
                else:
                    st.markdown("#### 📉 Top Programas con Mayor Brecha")
                    df_prog = cred.get("df_por_programa")
                    if df_prog is not None and not df_prog.empty:
                        st.dataframe(
                            df_prog.sort_values("diferencia", ascending=True).head(8)[
                                ["pro_descripcion", "proy_zon", "creditos", "diferencia", "cumplimiento_pct"]
                            ].rename(
                                columns={
                                    "pro_descripcion": "Programa",
                                    "proy_zon": "Proy.",
                                    "creditos": "Real.",
                                    "diferencia": "Brecha",
                                    "cumplimiento_pct": "% Cumpl.",
                                }
                            ),
                            use_container_width=True,
                            hide_index=True,
                        )
                    st.caption("💡 Tip: El Admin puede fijar un análisis en el Chat del módulo 5 para mostrarlo aquí y en el PDF.")

        elif clave == "conclusiones":
            st.markdown("## ✅ Conclusiones, Alertas y Compromisos de Gestión")
            col_h, col_o = st.columns(2)
            with col_h:
                st.markdown("#### 🔍 Hallazgos Automáticos del Aplicativo")
                for idx_h, h in enumerate(hallazgos, start=1):
                    st.markdown(f"**{idx_h}.** {h}")
            with col_o:
                st.markdown("#### 📝 Observaciones y Compromisos de la Sesión")
                obs_show = observaciones_sesion.strip() or str(chat_cfg.get("notas_contexto") or "").strip() or (
                    "- Priorizar intervención en CEAD y programas por debajo del umbral crítico de créditos.\n"
                    "- Consolidar el registro de aportes docentes con evidencia y soportes de inglés en Drive.\n"
                    "- Dar seguimiento a los tiempos promedio de homologación por actor."
                )
                st.info(obs_show)


# =============================================================================
# NAVEGACIÓN DE DIAPOSITIVAS O VISTA COMPLETA
# =============================================================================
if modo_vista == "📽️ Diapositiva a Diapositiva":
    if "pres_slide_idx" not in st.session_state:
        st.session_state["pres_slide_idx"] = 0
    total_sl = len(slides_seleccionadas)
    idx_cur = min(max(0, int(st.session_state["pres_slide_idx"])), total_sl - 1)
    st.session_state["pres_slide_idx"] = idx_cur

    nav_l, nav_c, nav_r = st.columns([1, 2.6, 1])
    with nav_l:
        if st.button("⬅️ Anterior", disabled=(idx_cur <= 0), use_container_width=True):
            st.session_state["pres_slide_idx"] = max(0, idx_cur - 1)
            st.rerun()
    with nav_c:
        etq_cur = dict(SLIDES_DISPONIBLES).get(slides_seleccionadas[idx_cur], "")
        st.markdown(
            f"<div style='text-align:center; padding-top:6px;'><b>Lámina {idx_cur + 1} de {total_sl}</b> — {etq_cur}</div>",
            unsafe_allow_html=True,
        )
        st.progress((idx_cur + 1) / total_sl)
    with nav_r:
        if st.button("Siguiente ➡️", disabled=(idx_cur >= total_sl - 1), type="primary", use_container_width=True):
            st.session_state["pres_slide_idx"] = min(total_sl - 1, idx_cur + 1)
            st.rerun()

    _render_slide(slides_seleccionadas[idx_cur])
else:
    for sl_key in slides_seleccionadas:
        _render_slide(sl_key)

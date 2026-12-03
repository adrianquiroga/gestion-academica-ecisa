"""
Módulo 6: Tablero de Control de Aportes Docentes (ECISA - UNAD).
Permite monitorear los aportes académicos e institucionales de cada docente:
- KPIs de aportes únicos (evitando doble conteo), cobertura de planta docente,
  beneficiarios impactados, evidencias válidas y participaciones colaborativas.
- Filtros por periodo, rango de fecha de realización, categoría (7 categorías),
  subcategoría, centro, programa, docente (titular o colaborador) y soporte.
- Visualizaciones interactivas Plotly: ranking por docente (titular vs colaborador),
  jerarquía Categoría -> Subcategoría, evolución temporal y cobertura por centro.
- Tablas detalladas por docente, por aporte (con enlace directo al soporte) y
  listado de docentes activos sin aportes registrados para seguimiento directivo.
- Exportación a CSV y PDF gerencial en memoria.
"""

from datetime import date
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
from src.db.client import verificar_configuracion_supabase
import src.services.docentes_svc as _doc_svc
import src.services.excel_svc as _excel_svc
import src.services.pdf_svc as _pdf_svc
import src.utils.auth as _auth_mod

importlib.reload(_doc_svc)
importlib.reload(_excel_svc)
importlib.reload(_pdf_svc)
importlib.reload(_auth_mod)

CATEGORIAS_APORTE = _doc_svc.CATEGORIAS_APORTE
limpiar_cache_docentes = _doc_svc.limpiar_cache_docentes
obtener_tablero_aportes_consolidado = _doc_svc.obtener_tablero_aportes_consolidado
generar_excel_tablero_aportes = _excel_svc.generar_excel_tablero_aportes
generar_pdf_tablero_aportes = _pdf_svc.generar_pdf_tablero_aportes
es_admin = _auth_mod.es_admin
puede_consultar_todo = _auth_mod.puede_consultar_todo
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login

st.set_page_config(
    page_title="Tablero de Control de Aportes Docentes",
    page_icon="🏆",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("6_tablero_aportes"):
    st.stop()

usuario_es_admin = puede_consultar_todo()
doc_sesion = st.session_state.get("docente_autenticado") or {}
doc_sesion_id = str(doc_sesion.get("id") or "")

c_title, c_refresh = st.columns([4, 1])
with c_title:
    st.title("🏆 Tablero de Control de Aportes Docentes")
    st.markdown(
        "Seguimiento integral de aportes académicos por **Docente, Categoría (7 ejes), Subcategoría, "
        "Fecha de Realización, Beneficiarios, Colaboradores y Soportes**."
    )
with c_refresh:
    st.write("")
    if st.button("🔄 Actualizar Datos", use_container_width=True):
        limpiar_cache_docentes()
        st.rerun()

ok_db, msg_db = verificar_configuracion_supabase()
if not ok_db:
    st.error(f"⚠️ Base de datos no configurada: {msg_db}")
    st.stop()

incluir_ret = False
if usuario_es_admin:
    incluir_ret = st.checkbox(
        "Incluir docentes en estado Retirado ('R') en el tablero",
        value=False,
    )

datos = obtener_tablero_aportes_consolidado(incluir_retirados=incluir_ret)
df_aportes_base: pd.DataFrame = datos["df_aportes"]
df_resumen_base: pd.DataFrame = datos["df_resumen_docentes"]
total_planta_base: int = int(datos["total_docentes_planta"])

# =============================================================================
# 1. FILTROS INTERACTIVOS
# =============================================================================
with st.container(border=True):
    st.markdown("#### 🔎 Filtros del Tablero de Aportes")

    periodos_opts = (
        sorted(df_aportes_base["periodo_academico"].dropna().unique().tolist(), reverse=True)
        if not df_aportes_base.empty
        else []
    )
    centros_opts = (
        sorted(df_resumen_base["centro"].dropna().unique().tolist())
        if not df_resumen_base.empty
        else []
    )
    progs_opts = (
        sorted(df_resumen_base["programa"].dropna().unique().tolist())
        if not df_resumen_base.empty
        else []
    )

    f1, f2, f3, f4 = st.columns([1.1, 1.3, 1.3, 1.1])
    with f1:
        sel_periodos = st.multiselect("Periodo Académico", options=periodos_opts, placeholder="Todos")
    with f2:
        sel_categorias = st.multiselect("Categoría del Aporte", options=CATEGORIAS_APORTE, placeholder="Todas (7 categorías)")
    with f3:
        if not df_aportes_base.empty:
            df_sub_tmp = df_aportes_base[df_aportes_base["categoria"].isin(sel_categorias)] if sel_categorias else df_aportes_base
            subcats_opts = sorted(df_sub_tmp["subcategoria"].dropna().unique().tolist())
        else:
            subcats_opts = []
        sel_subcategorias = st.multiselect("Subcategoría", options=subcats_opts, placeholder="Todas")
    with f4:
        sel_soporte = st.selectbox("Estado de Evidencia", options=["Todos", "Con soporte", "Sin soporte"])

    f5, f6, f7, f8 = st.columns([1.2, 1.3, 1.3, 1.0])
    with f5:
        sel_centros = st.multiselect("Centro (CEAD / CCAV / UDR)", options=centros_opts, placeholder="Todos")
    with f6:
        sel_programas = st.multiselect("Programa Académico", options=progs_opts, placeholder="Todos")
    with f7:
        if usuario_es_admin and not df_resumen_base.empty:
            doc_opts = [
                f"{r['nombre_completo']} ({r['documento']})"
                for _, r in df_resumen_base.sort_values("nombre_completo").iterrows()
            ]
            sel_docente_etq = st.selectbox(
                "Docente específico (Titular o Colaborador)",
                options=["Todos los docentes"] + doc_opts,
            )
        else:
            sel_docente_etq = "Todos los docentes"
            st.info("Vista Docente: indicadores globales de ECISA + detalle de tus propios aportes.")
    with f8:
        usar_rango_fecha = st.checkbox("Filtrar por fecha", value=False)
        fecha_desde = None
        fecha_hasta = None
        if usar_rango_fecha:
            rango_f = st.date_input(
                "Rango realización",
                value=(date(date.today().year, 1, 1), date.today()),
                format="DD/MM/YYYY",
                label_visibility="collapsed",
            )
            if isinstance(rango_f, tuple) and len(rango_f) == 2:
                fecha_desde, fecha_hasta = rango_f

# Aplicar filtros sobre df_aportes y recalcular resumen filtrado por docente
df_apo = df_aportes_base.copy()
df_res = df_resumen_base.copy()

if not df_res.empty:
    if sel_centros:
        df_res = df_res[df_res["centro"].isin(sel_centros)]
    if sel_programas:
        df_res = df_res[df_res["programa"].isin(sel_programas)]

if not df_apo.empty:
    if sel_periodos:
        df_apo = df_apo[df_apo["periodo_academico"].isin(sel_periodos)]
    if sel_categorias:
        df_apo = df_apo[df_apo["categoria"].isin(sel_categorias)]
    if sel_subcategorias:
        df_apo = df_apo[df_apo["subcategoria"].isin(sel_subcategorias)]
    if sel_centros:
        df_apo = df_apo[df_apo["centro"].isin(sel_centros)]
    if sel_programas:
        df_apo = df_apo[df_apo["programa"].isin(sel_programas)]
    if sel_soporte == "Con soporte":
        df_apo = df_apo[df_apo["tiene_soporte"] == True]  # noqa: E712
    elif sel_soporte == "Sin soporte":
        df_apo = df_apo[df_apo["tiene_soporte"] == False]  # noqa: E712
    if usar_rango_fecha and fecha_desde and fecha_hasta:
        f_ini_s = fecha_desde.isoformat()
        f_fin_s = fecha_hasta.isoformat()
        df_apo = df_apo[(df_apo["fecha_realizacion"] >= f_ini_s) & (df_apo["fecha_realizacion"] <= f_fin_s)]

    # Filtro por docente específico (Titular o Colaborador)
    if usuario_es_admin and sel_docente_etq != "Todos los docentes":
        doc_id_sel = None
        for _, r in df_resumen_base.iterrows():
            if f"{r['nombre_completo']} ({r['documento']})" == sel_docente_etq:
                doc_id_sel = str(r["docente_id"])
                break
        if doc_id_sel:
            df_apo = df_apo[
                (df_apo["docente_id"] == doc_id_sel)
                | (df_apo["colaboradores_ids"].apply(lambda lst: doc_id_sel in (lst or [])))
            ]
            df_res = df_res[df_res["docente_id"] == doc_id_sel]

# Recalcular tabla resumen de docentes acorde a df_apo filtrado
if not df_res.empty:
    tit_counts = {}
    col_counts = {}
    ben_counts = {}
    sop_counts = {}
    cats_map = {}

    if not df_apo.empty:
        for _, r in df_apo.iterrows():
            did = str(r["docente_id"])
            tit_counts[did] = tit_counts.get(did, 0) + 1
            ben_counts[did] = ben_counts.get(did, 0) + int(r.get("beneficiarios") or 0)
            if r.get("tiene_soporte"):
                sop_counts[did] = sop_counts.get(did, 0) + 1
            cats_map.setdefault(did, set()).add(str(r.get("categoria") or ""))
            for cid in (r.get("colaboradores_ids") or []):
                col_counts[cid] = col_counts.get(cid, 0) + 1
                cats_map.setdefault(cid, set()).add(str(r.get("categoria") or ""))

    df_res = df_res.copy()
    df_res["aportes_titular"] = df_res["docente_id"].map(lambda x: tit_counts.get(str(x), 0))
    df_res["aportes_colaborador"] = df_res["docente_id"].map(lambda x: col_counts.get(str(x), 0))
    df_res["total_participaciones"] = df_res["aportes_titular"] + df_res["aportes_colaborador"]
    df_res["beneficiarios_titular"] = df_res["docente_id"].map(lambda x: ben_counts.get(str(x), 0))
    df_res["con_soporte"] = df_res["docente_id"].map(lambda x: sop_counts.get(str(x), 0))
    df_res["tiene_aportes"] = df_res["total_participaciones"] > 0
    df_res["categorias_str"] = df_res["docente_id"].map(
        lambda x: ", ".join(sorted(cats_map.get(str(x), set()))) if cats_map.get(str(x)) else "-"
    )
    df_res = df_res.sort_values(
        by=["total_participaciones", "aportes_titular", "nombre_completo"],
        ascending=[False, False, True],
    ).reset_index(drop=True)

# =============================================================================
# 2. KPIs PRINCIPALES Y EXPORTACIÓN PDF
# =============================================================================
total_aportes = len(df_apo)
total_planta_filt = len(df_res) if not df_res.empty else total_planta_base
docentes_con_aportes = int(df_res["tiene_aportes"].sum()) if not df_res.empty else 0
pct_participacion = (docentes_con_aportes / total_planta_filt * 100.0) if total_planta_filt > 0 else 0.0
total_beneficiarios = int(df_apo["beneficiarios"].sum()) if total_aportes > 0 else 0
total_con_soporte = int(df_apo["tiene_soporte"].sum()) if total_aportes > 0 else 0
pct_soporte = (total_con_soporte / total_aportes * 100.0) if total_aportes > 0 else 0.0
total_colab_particip = int(df_apo["num_colaboradores"].sum()) if total_aportes > 0 else 0

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("🚀 Aportes Únicos", total_aportes)
k2.metric(
    "👨‍🏫 Docentes con Aportes",
    f"{docentes_con_aportes} / {total_planta_filt}",
    delta=f"{pct_participacion:.1f}% de la planta",
    delta_color="off",
)
k3.metric("👥 Beneficiarios Impactados", f"{total_beneficiarios:,}".replace(",", "."))
k4.metric("📎 Con Soporte / Evidencia", f"{pct_soporte:.1f}%", delta=f"{total_con_soporte} de {total_aportes}", delta_color="off")
k5.metric("🤝 Colaboraciones Registradas", total_colab_particip)

if usuario_es_admin:
    c_info_pdf, c_btn_pdf, c_btn_xlsx_apo = st.columns([2.3, 1.1, 1.1])
    with c_info_pdf:
        st.caption(
            "💡 Los **Aportes Únicos** evitan el doble conteo cuando un producto es compartido; "
            "en el desglose por docente se reconoce tanto al **Titular** como a los **Colaboradores**."
        )
    with c_btn_pdf:
        sub_filt = f"Periodo: {', '.join(sel_periodos) if sel_periodos else 'Todos'} | Categorias: {', '.join(sel_categorias) if sel_categorias else 'Todas'}"
        pdf_bytes = generar_pdf_tablero_aportes(
            df_aportes=df_apo,
            df_resumen_docentes=df_res,
            total_planta=total_planta_filt,
            subtitulo_filtros=sub_filt,
        )
        st.download_button(
            label="📥 Descargar PDF",
            data=pdf_bytes,
            file_name="Tablero_Control_Aportes_Docentes_ECISA.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
        )
    with c_btn_xlsx_apo:
        excel_apo_bytes = generar_excel_tablero_aportes(
            df_aportes=df_apo,
            df_resumen_docentes=df_res,
            kpis={
                "total_aportes": total_aportes,
                "docentes_con_aportes": docentes_con_aportes,
                "total_planta": total_planta_filt,
                "pct_participacion": pct_participacion,
                "total_beneficiarios": total_beneficiarios,
                "total_con_soporte": total_con_soporte,
                "pct_soporte": pct_soporte,
                "total_colaboraciones": total_colab_particip,
            },
        )
        st.download_button(
            label="📊 Exportar Excel (.xlsx)",
            data=excel_apo_bytes,
            file_name="Tablero_Aportes_Docentes_ECISA.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

st.divider()

# =============================================================================
# 3. GRÁFICAS INTERACTIVAS (PLOTLY)
# =============================================================================
if df_apo.empty:
    st.info(
        "ℹ️ Aún no hay aportes registrados que coincidan con los filtros actuales. "
        "Puedes registrar nuevos aportes desde el módulo **1. Registro Docente → Pestaña 4. Aportes**."
    )
else:
    col_g1, col_g2 = st.columns([1.25, 1])

    with col_g1:
        if usuario_es_admin and not df_res.empty:
            df_top_doc = df_res[df_res["total_participaciones"] > 0].head(20).sort_values(
                by="total_participaciones", ascending=True
            )
            fig_doc = go.Figure()
            fig_doc.add_trace(
                go.Bar(
                    name="Como Titular",
                    y=df_top_doc["nombre_completo"],
                    x=df_top_doc["aportes_titular"],
                    orientation="h",
                    marker_color="#004B87",
                    text=df_top_doc["aportes_titular"],
                    textposition="inside",
                )
            )
            fig_doc.add_trace(
                go.Bar(
                    name="Como Colaborador",
                    y=df_top_doc["nombre_completo"],
                    x=df_top_doc["aportes_colaborador"],
                    orientation="h",
                    marker_color="#38BDF8",
                    text=df_top_doc["aportes_colaborador"].apply(lambda v: str(v) if v > 0 else ""),
                    textposition="inside",
                )
            )
            fig_doc.update_layout(
                barmode="stack",
                title="Top Docentes por Aportes (Titular vs Colaborador)",
                xaxis_title="Cantidad de Aportes",
                yaxis_title="",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                height=max(360, len(df_top_doc) * 26 + 80),
                margin=dict(t=60, b=30, l=20, r=20),
            )
            st.plotly_chart(fig_doc, use_container_width=True)
        else:
            grp_cat = df_apo.groupby("categoria", as_index=False).agg(Aportes=("id", "count"))
            fig_cat = px.bar(
                grp_cat.sort_values("Aportes", ascending=True),
                x="Aportes",
                y="categoria",
                orientation="h",
                text="Aportes",
                title="Distribución de Aportes por Categoría (ECISA)",
                color="categoria",
            )
            fig_cat.update_layout(showlegend=False, height=380, margin=dict(t=55, b=30, l=20, r=20))
            st.plotly_chart(fig_cat, use_container_width=True)

    with col_g2:
        df_hier = (
            df_apo.groupby(["categoria", "subcategoria"], as_index=False)
            .agg(Aportes=("id", "count"), Beneficiarios=("beneficiarios", "sum"))
        )
        fig_sun = px.sunburst(
            df_hier,
            path=["categoria", "subcategoria"],
            values="Aportes",
            color="categoria",
            title="Estructura Categoría → Subcategoría de Aportes",
            hover_data={"Beneficiarios": True},
        )
        fig_sun.update_layout(height=390, margin=dict(t=55, b=20, l=10, r=10))
        st.plotly_chart(fig_sun, use_container_width=True)

    col_g3, col_g4 = st.columns(2)
    with col_g3:
        df_time = df_apo.copy()
        df_time["mes"] = df_time["fecha_realizacion"].astype(str).str.slice(0, 7)
        df_time = df_time[df_time["mes"].str.match(r"^\d{4}-\d{2}$", na=False)]
        if not df_time.empty:
            grp_mes = (
                df_time.groupby("mes", as_index=False)
                .agg(Aportes=("id", "count"), Beneficiarios=("beneficiarios", "sum"))
                .sort_values("mes")
            )
            fig_mes = go.Figure()
            fig_mes.add_trace(
                go.Bar(
                    name="Aportes",
                    x=grp_mes["mes"],
                    y=grp_mes["Aportes"],
                    marker_color="#0284C7",
                    text=grp_mes["Aportes"],
                    textposition="outside",
                )
            )
            fig_mes.update_layout(
                title="Evolución Mensual por Fecha de Realización",
                xaxis_title="Mes (YYYY-MM)",
                yaxis_title="Aportes",
                height=340,
                margin=dict(t=55, b=30, l=20, r=20),
            )
            st.plotly_chart(fig_mes, use_container_width=True)
        else:
            st.info("Sin fechas de realización suficientes para serie temporal.")

    with col_g4:
        grp_ben = (
            df_apo.groupby("categoria", as_index=False)
            .agg(Beneficiarios=("beneficiarios", "sum"), Aportes=("id", "count"))
            .sort_values("Beneficiarios", ascending=True)
        )
        fig_ben = px.bar(
            grp_ben,
            x="Beneficiarios",
            y="categoria",
            orientation="h",
            text="Beneficiarios",
            title="Beneficiarios Impactados por Categoría",
            color="Beneficiarios",
            color_continuous_scale="Tealgrn",
        )
        fig_ben.update_layout(coloraxis_showscale=False, height=340, margin=dict(t=55, b=30, l=20, r=20))
        st.plotly_chart(fig_ben, use_container_width=True)

    # Cobertura de participación docente por Centro (Solo Admin)
    if usuario_es_admin and not df_res.empty:
        grp_cob = (
            df_res.groupby("centro", as_index=False)
            .agg(
                Con_Aportes=("tiene_aportes", "sum"),
                Total_Docentes=("docente_id", "count"),
            )
        )
        grp_cob["Sin_Aportes"] = grp_cob["Total_Docentes"] - grp_cob["Con_Aportes"]
        grp_cob = grp_cob.sort_values("Total_Docentes", ascending=False)

        fig_cob = go.Figure()
        fig_cob.add_trace(
            go.Bar(name="Docentes con Aportes", x=grp_cob["centro"], y=grp_cob["Con_Aportes"], marker_color="#16A34A", text=grp_cob["Con_Aportes"], textposition="auto")
        )
        fig_cob.add_trace(
            go.Bar(name="Docentes sin Aportes", x=grp_cob["centro"], y=grp_cob["Sin_Aportes"], marker_color="#CBD5E1", text=grp_cob["Sin_Aportes"], textposition="auto")
        )
        fig_cob.update_layout(
            barmode="stack",
            title="Cobertura de Participación Docente por Centro (Con Aportes vs Sin Aportes)",
            xaxis_title="Centro (CEAD / CCAV / UDR)",
            yaxis_title="Cantidad de Docentes",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            height=340,
            margin=dict(t=55, b=40, l=20, r=20),
        )
        st.plotly_chart(fig_cob, use_container_width=True)

st.divider()

# =============================================================================
# 4. TABLAS DETALLADAS Y SEGUIMIENTO
# =============================================================================
if usuario_es_admin:
    tab_res_doc, tab_det_apo, tab_sin_apo = st.tabs(
        [
            f"👨‍🏫 Aportes por Docente ({len(df_res)})",
            f"📋 Detalle de Aportes Registrados ({len(df_apo)})",
            f"⚠️ Docentes sin Aportes ({int((~df_res['tiene_aportes']).sum()) if not df_res.empty else 0})",
        ]
    )

    with tab_res_doc:
        if df_res.empty:
            st.info("No hay docentes bajo los filtros actuales.")
        else:
            df_show_doc = df_res[
                [
                    "documento",
                    "nombre_completo",
                    "centro",
                    "programa",
                    "aportes_titular",
                    "aportes_colaborador",
                    "total_participaciones",
                    "beneficiarios_titular",
                    "con_soporte",
                    "categorias_str",
                ]
            ].rename(
                columns={
                    "documento": "Documento",
                    "nombre_completo": "Docente",
                    "centro": "Centro",
                    "programa": "Programa",
                    "aportes_titular": "Titular",
                    "aportes_colaborador": "Colaborador",
                    "total_participaciones": "Total Part.",
                    "beneficiarios_titular": "Beneficiarios",
                    "con_soporte": "Con Soporte",
                    "categorias_str": "Categorías",
                }
            )
            st.dataframe(df_show_doc, use_container_width=True, hide_index=True)
            st.download_button(
                "⬇️ Descargar Resumen por Docente (CSV)",
                data=df_show_doc.to_csv(index=False).encode("utf-8-sig"),
                file_name="Resumen_Aportes_Por_Docente_ECISA.csv",
                mime="text/csv",
            )

    with tab_det_apo:
        if df_apo.empty:
            st.info("No hay aportes registrados para mostrar.")
        else:
            df_show_apo = df_apo[
                [
                    "fecha_realizacion",
                    "periodo_academico",
                    "docente",
                    "centro",
                    "categoria",
                    "subcategoria",
                    "titulo_visible",
                    "beneficiarios",
                    "otros_docentes_colaboradores",
                    "soporte_url",
                ]
            ].rename(
                columns={
                    "fecha_realizacion": "Fecha Realización",
                    "periodo_academico": "Periodo",
                    "docente": "Docente Titular",
                    "centro": "Centro",
                    "categoria": "Categoría",
                    "subcategoria": "Subcategoría",
                    "titulo_visible": "Título / Referencia",
                    "beneficiarios": "Beneficiarios",
                    "otros_docentes_colaboradores": "Otros Docentes Colaboradores",
                    "soporte_url": "Soporte",
                }
            )
            st.dataframe(
                df_show_apo,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Soporte": st.column_config.LinkColumn(
                        "Soporte",
                        help="Abrir archivo en Drive o enlace del soporte",
                        display_text="🔗 Abrir soporte",
                    )
                },
            )
            st.download_button(
                "⬇️ Descargar Detalle de Aportes (CSV)",
                data=df_show_apo.to_csv(index=False).encode("utf-8-sig"),
                file_name="Detalle_Aportes_Docentes_ECISA.csv",
                mime="text/csv",
            )

    with tab_sin_apo:
        if df_res.empty:
            st.info("No hay docentes evaluados.")
        else:
            df_sin = df_res[~df_res["tiene_aportes"]][
                ["documento", "nombre_completo", "centro", "programa", "modalidad"]
            ].rename(
                columns={
                    "documento": "Documento",
                    "nombre_completo": "Docente",
                    "centro": "Centro",
                    "programa": "Programa",
                    "modalidad": "Modalidad",
                }
            )
            if df_sin.empty:
                st.success("🎉 ¡Excelente! El 100% de los docentes filtrados tienen al menos un aporte registrado.")
            else:
                st.warning(f"Se identificaron **{len(df_sin)}** docentes sin aportes registrados bajo los filtros seleccionados.")
                st.dataframe(df_sin, use_container_width=True, hide_index=True)
                st.download_button(
                    "⬇️ Descargar Listado de Docentes sin Aportes (CSV)",
                    data=df_sin.to_csv(index=False).encode("utf-8-sig"),
                    file_name="Docentes_Sin_Aportes_ECISA.csv",
                    mime="text/csv",
                )
else:
    st.markdown("### 🧑‍🏫 Mis Aportes (como Titular o Colaborador)")
    if df_apo.empty or not doc_sesion_id:
        st.info("Aún no registras aportes bajo los filtros seleccionados.")
    else:
        df_mios = df_apo[
            (df_apo["docente_id"] == doc_sesion_id)
            | (df_apo["colaboradores_ids"].apply(lambda lst: doc_sesion_id in (lst or [])))
        ]
        if df_mios.empty:
            st.info("No tienes aportes registrados ni participaciones como colaborador bajo los filtros actuales.")
        else:
            df_mios_show = df_mios[
                [
                    "fecha_realizacion",
                    "periodo_academico",
                    "categoria",
                    "subcategoria",
                    "titulo_visible",
                    "beneficiarios",
                    "otros_docentes_colaboradores",
                    "soporte_url",
                ]
            ].rename(
                columns={
                    "fecha_realizacion": "Fecha Realización",
                    "periodo_academico": "Periodo",
                    "categoria": "Categoría",
                    "subcategoria": "Subcategoría",
                    "titulo_visible": "Título / Referencia",
                    "beneficiarios": "Beneficiarios",
                    "otros_docentes_colaboradores": "Colaboradores",
                    "soporte_url": "Soporte",
                }
            )
            st.dataframe(
                df_mios_show,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Soporte": st.column_config.LinkColumn("Soporte", display_text="🔗 Abrir soporte")
                },
            )

"""
Módulo 1 (Fase 1 - MVP): Panel Gerencial de Resoluciones Docentes, Soportes en Drive y Reportes PDF.
Adaptado para aprovechar todas las dimensiones de `Resoluciones Docentes.xlsx`:
- KPIs de Docentes, Horas Contratadas, Valor Total Vinculación, Posgrados, Inglés y Aportes.
- Gráficas interactivas por Nivel de Inglés, Centro (CEAD/CCAV/UDR), Nivel de Formación y Categoría de Aporte.
- Filtros combinados por Nivel de Inglés, Centro, Programa, Modalidad y Categoría de Aporte.
- Descarga en memoria (`BytesIO`) del Informe Consolidado Gerencial y de la Ficha Individual Docente en PDF.
"""

import importlib
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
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

CARPETA_DRIVE_SOPORTES_INGLES_URL = _doc_svc.CARPETA_DRIVE_SOPORTES_INGLES_URL
CATEGORIAS_APORTE = _doc_svc.CATEGORIAS_APORTE
ESTADOS_DOCENTE = _doc_svc.ESTADOS_DOCENTE
NIVELES_INGLES = _doc_svc.NIVELES_INGLES
TIPOS_DIPLOMADO_MOOC = _doc_svc.TIPOS_DIPLOMADO_MOOC
construir_tabla_docentes_pendientes = _doc_svc.construir_tabla_docentes_pendientes
etiqueta_estado_docente = _doc_svc.etiqueta_estado_docente
etiqueta_vigencia_contrato = _doc_svc.etiqueta_vigencia_contrato
limpiar_cache_docentes = _doc_svc.limpiar_cache_docentes
listar_docentes_con_relaciones = _doc_svc.listar_docentes_con_relaciones
obtener_diplomados_mooc_docente = _doc_svc.obtener_diplomados_mooc_docente
obtener_estadisticas_consolidadas = _doc_svc.obtener_estadisticas_consolidadas
obtener_tablero_diplomados_consolidado = _doc_svc.obtener_tablero_diplomados_consolidado
generar_excel_panel_docente = _excel_svc.generar_excel_panel_docente
generar_pdf_ficha_docente = _pdf_svc.generar_pdf_ficha_docente
generar_pdf_informe_consolidado = _pdf_svc.generar_pdf_informe_consolidado
es_admin = _auth_mod.es_admin
puede_consultar_todo = _auth_mod.puede_consultar_todo
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login

st.set_page_config(
    page_title="Panel Gerencial y Reportes PDF",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("2_panel"):
    st.stop()

c_title, c_refresh = st.columns([4, 1])
with c_title:
    st.title("📊 Panel Gerencial de Resoluciones Docentes y Reportes PDF")
    st.markdown(
        "Analiza la planta docente por **Centro, Programa, Modalidad, Formación y Nivel de Inglés**, "
        "consulta los soportes en **Google Drive Institucional** y descarga los informes oficiales en **PDF**."
    )
with c_refresh:
    st.write("")
    if st.button("🔄 Actualizar Datos", use_container_width=True):
        limpiar_cache_docentes()
        st.rerun()

usuario_es_admin = es_admin()
usuario_puede_consultar = puede_consultar_todo()

ok_db, msg_db = verificar_configuracion_supabase()
if not ok_db:
    st.error(f"⚠️ Base de datos no configurada: {msg_db}")
    st.stop()

# =============================================================================
# 0. SELECTOR DE CRITERIO ESTADÍSTICO HÍBRIDO (ESTADO 'A'/'R' + FECHA TERMINA + PERIODO)
# =============================================================================
stats_base = obtener_estadisticas_consolidadas(modo_criterio="estado_activo", filtro_periodo="Todos")

with st.container(border=True):
    c_crit, c_per_stat = st.columns([2.6, 1.2])
    with c_crit:
        opciones_modo_stats = {
            "estado_activo": "🟢 Por Estado Activo ('A') — Recomendado (excluye Retirados 'R', mantiene datos en interperiodos)",
            "vigentes_fecha_termina": "📅 Por Contrato Vigente Hoy (Estado 'A' y FECHA TERMINA >= Hoy — sin cambiar estado manual al cierre)",
            "todos_registrados": "📚 Histórico Completo (Todos los docentes registrados: Activos 'A' y Retirados 'R')",
        }
        modo_criterio_sel = st.radio(
            "📐 Criterio para calcular Estadísticas, Gráficas e Informe PDF:",
            options=list(opciones_modo_stats.keys()),
            format_func=lambda k: opciones_modo_stats[k],
            horizontal=False,
        )
    with c_per_stat:
        periodos_disp = ["Todos"] + (stats_base.get("periodos_disponibles") or [])
        periodo_stats_sel = st.selectbox(
            "🗓️ Periodo Académico en Estadísticas:",
            options=periodos_disp,
            index=0,
            help="Filtra las estadísticas superiores por un periodo académico específico o consúltalas todas.",
        )
        st.caption(
            f"📊 **Resumen planta total:** `{stats_base.get('total_docentes_registrados', 0)}` registrados | "
            f"`{stats_base.get('total_docentes_vigentes_hoy', 0)}` con `FECHA TERMINA` vigente hoy | "
            f"`{stats_base.get('total_docentes_retirados', 0)}` retirados (`R`)."
        )

stats = obtener_estadisticas_consolidadas(
    modo_criterio=modo_criterio_sel,
    filtro_periodo=periodo_stats_sel,
)

# =============================================================================
# 1. MÉTRICAS CLAVE (KPIs) Y ACCESO A CARPETA DE DRIVE
# =============================================================================
k1, k2, k3, k4, k5, k6 = st.columns(6)
retirados_cnt = int(stats.get("total_docentes_retirados", 0))
vencidos_cnt = int(stats.get("total_docentes_fecha_vencida", 0))
if modo_criterio_sel == "vigentes_fecha_termina":
    etiqueta_k1 = "👨‍🏫 Docentes Vigentes Hoy"
    delta_ret = f"{vencidos_cnt} vencido(s) / {retirados_cnt} 'R' excluidos"
elif modo_criterio_sel == "todos_registrados":
    etiqueta_k1 = "👨‍🏫 Total Histórico Docentes"
    delta_ret = "Incluye Activos y Retirados"
else:
    etiqueta_k1 = "👨‍🏫 Docentes Activos ('A')"
    delta_ret = f"{retirados_cnt} retirado(s) 'R' excluidos" if retirados_cnt > 0 else "Solo docentes Activos ('A')"

tot_doc_kpi = max(int(stats.get("total_docentes", 0)), 1)
docs_con_dip_kpi = int(stats.get("docentes_con_diplomados_mooc", 0))
pct_dip_kpi = (docs_con_dip_kpi / tot_doc_kpi * 100.0) if stats.get("total_docentes") else 0.0

k1.metric(etiqueta_k1, stats["total_docentes"], delta=delta_ret, delta_color="off")
k2.metric("⏱️ Total Horas", f"{stats['total_horas_vinculacion']:,}".replace(",", "."))
k3.metric("🎓 Posgrados", stats["total_posgrados"])
k4.metric("🌐 Soporte Inglés Drive", stats["docentes_con_soporte_ingles"], delta=f"{stats.get('docentes_sin_soporte_ingles', 0)} sin soporte", delta_color="off")
k5.metric("📜 Diplomados / MOOC", int(stats.get("total_diplomados_mooc", 0)), delta=f"{docs_con_dip_kpi} doc. ({pct_dip_kpi:.0f}%)", delta_color="off")
k6.metric("🚀 Total Aportes", stats["total_aportes"], delta=f"{stats.get('docentes_sin_aportes', 0)} sin aportes", delta_color="off")

if usuario_puede_consultar:
    c_dr1, c_dr2 = st.columns(2)
    with c_dr1:
        st.link_button(
            "📂 Abrir Carpeta Drive: Certificados de Inglés",
            url=CARPETA_DRIVE_SOPORTES_INGLES_URL,
            use_container_width=True,
        )
    with c_dr2:
        st.link_button(
            "📂 Abrir Carpeta Drive: Repositorio de Aportes Docentes",
            url="https://drive.google.com/drive/folders/1HSLyyW8LzqKmSLvlhpj6-fZHeTgkfBvP?usp=drive_link",
            use_container_width=True,
        )

st.divider()

# =============================================================================
# 2. VISUALIZACIÓN ESTADÍSTICA (PLOTLY)
# =============================================================================
col_chart_ing, col_chart_cen = st.columns(2)

with col_chart_ing:
    df_ing = pd.DataFrame(
        list(stats["distribucion_ingles"].items()),
        columns=["Nivel de Inglés", "Docentes"],
    )
    fig_ing = px.bar(
        df_ing,
        x="Nivel de Inglés",
        y="Docentes",
        text="Docentes",
        title="Distribución de Docentes por Nivel de Inglés (MCER)",
        color="Nivel de Inglés",
        color_discrete_sequence=px.colors.sequential.Blues_r,
    )
    fig_ing.update_layout(showlegend=False, height=330, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_ing, use_container_width=True)

with col_chart_cen:
    dist_centro = stats.get("distribucion_centro") or {}
    if dist_centro:
        df_cen = pd.DataFrame(
            sorted(dist_centro.items(), key=lambda x: x[1], reverse=True),
            columns=["Centro", "Docentes"],
        )
        fig_cen = px.bar(
            df_cen,
            x="Docentes",
            y="Centro",
            orientation="h",
            text="Docentes",
            title="Docentes Vinculados por Centro (CEAD / CCAV / UDR)",
            color="Centro",
            color_discrete_sequence=px.colors.qualitative.Safe,
        )
        fig_cen.update_layout(showlegend=False, height=330, margin=dict(t=45, b=20, l=20, r=20))
        st.plotly_chart(fig_cen, use_container_width=True)
    else:
        df_apo = pd.DataFrame(
            list(stats["distribucion_aportes"].items()),
            columns=["Categoría", "Aportes"],
        )
        fig_apo = px.bar(
            df_apo,
            x="Categoría",
            y="Aportes",
            text="Aportes",
            title="Total de Aportes por Categoría Institucional",
            color="Categoría",
        )
        fig_apo.update_layout(showlegend=False, height=330, margin=dict(t=45, b=20, l=20, r=20))
        st.plotly_chart(fig_apo, use_container_width=True)

st.divider()

# =============================================================================
# 3. SECCIÓN EXCLUSIVA PARA ADMINISTRADOR: DIRECTORIO DE DOCENTES Y RESOLUCIONES (101 RESULTADOS)
# =============================================================================
if not usuario_puede_consultar:
    st.info(
        "🔒 **Acceso Restringido:** La consulta del **Directorio de Docentes y Resoluciones** "
        "está reservada para los perfiles **Administrador (`admin`)** y **Solo Consulta (`consulta`)**. "
        "Como docente, puedes consultar y descargar tu propia Ficha Individual en la pestaña **1. Registro Docente**."
    )
    st.stop()

st.markdown("### 🔎 Filtros de Consulta y Exportación Consolidada")

f0, f1, f2, f3, f4, f5 = st.columns([1.05, 1, 1.15, 1.15, 0.95, 1])

with f0:
    opciones_filtro_estado = {
        "A": "Activos ('A')",
        "VIGENTES": "Vigentes Hoy ('A' + FECHA TERMINA >= Hoy)",
        "VENCIDOS": "Contrato Vencido (FECHA TERMINA < Hoy)",
        "R": "Retirados ('R')",
        "Todos": "Todos ('A' y 'R')",
    }
    idx_def_est = 1 if modo_criterio_sel == "vigentes_fecha_termina" else (4 if modo_criterio_sel == "todos_registrados" else 0)
    filtro_estado = st.selectbox(
        "Estado / Vigencia (`estado` / `FECHA TERMINA`)",
        options=list(opciones_filtro_estado.keys()),
        index=idx_def_est,
        format_func=lambda k: opciones_filtro_estado[k],
    )

with f1:
    filtro_ingles = st.selectbox("Nivel de Inglés", options=["Todos"] + NIVELES_INGLES)

with f2:
    filtro_centro = st.selectbox(
        "Centro (CEAD/CCAV/UDR)",
        options=["Todos"] + stats.get("centros_disponibles", []),
    )

with f3:
    filtro_programa = st.selectbox(
        "Programa Académico",
        options=["Todos"] + stats.get("programas_disponibles", []),
    )

with f4:
    filtro_modalidad = st.selectbox(
        "Modalidad",
        options=["Todas"] + stats.get("modalidades_disponibles", []),
    )

with f5:
    filtro_categoria = st.selectbox(
        "Categoría de Aporte",
        options=["Todas"] + CATEGORIAS_APORTE,
    )

c_busq, c_btn_pdf, c_btn_xlsx = st.columns([2.2, 1.15, 1.15])
with c_busq:
    busqueda_txt = st.text_input(
        "Buscar por Nombre, Documento, Correo o N° de Resolución",
        placeholder="Ej: QUIROGA, 72142321, 164...",
    )

docentes_filtrados = listar_docentes_con_relaciones(
    filtro_nivel_ingles=filtro_ingles,
    filtro_categoria_aporte=filtro_categoria,
    filtro_modalidad=filtro_modalidad,
    filtro_centro=filtro_centro,
    filtro_programa=filtro_programa,
    filtro_estado=filtro_estado,
    filtro_periodo=periodo_stats_sel,
    busqueda_texto=busqueda_txt,
    limite=150,
)

tablero_dip_data = obtener_tablero_diplomados_consolidado(
    modo_criterio=modo_criterio_sel,
    filtro_periodo=periodo_stats_sel,
)
df_dip_consolidado: pd.DataFrame = tablero_dip_data["df_diplomados"]
kpis_dip = tablero_dip_data["kpis"]
df_pendientes_base = construir_tabla_docentes_pendientes(docentes_filtrados)

with c_btn_pdf:
    st.write("")
    pdf_consolidado_bytes = generar_pdf_informe_consolidado(
        stats=stats,
        docentes_resumen=docentes_filtrados,
    )
    st.download_button(
        label="📥 Informe Consolidado (PDF)",
        data=pdf_consolidado_bytes,
        file_name="Informe_Consolidado_Resoluciones_Docentes.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )

with c_btn_xlsx:
    st.write("")
    excel_panel_bytes = generar_excel_panel_docente(
        stats=stats,
        docentes_resumen=docentes_filtrados,
        df_diplomados=df_dip_consolidado,
        df_pendientes=df_pendientes_base[df_pendientes_base["tiene_pendientes"]] if not df_pendientes_base.empty else df_pendientes_base,
    )
    st.download_button(
        label="📊 Exportar Excel (.xlsx)",
        data=excel_panel_bytes,
        file_name="Panel_Gerencial_Docentes_ECISA.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

n_pend_tot = int(df_pendientes_base["tiene_pendientes"].sum()) if not df_pendientes_base.empty else 0
tab_dir, tab_dip_board, tab_pend = st.tabs(
    [
        f"📋 Directorio de Docentes ({len(docentes_filtrados)})",
        f"📜 Tablero Diplomados y MOOC ({kpis_dip['total_registros']})",
        f"⚠️ Docentes Pendientes y Correos ({n_pend_tot})",
    ]
)

with tab_dir:
    # =========================================================================
    # 4. TABLA DE DOCENTES Y RESOLUCIONES CON ENLACES A DRIVE
    # =========================================================================
    st.markdown(f"#### 📋 Directorio de Docentes y Resoluciones ({len(docentes_filtrados)} resultados)")

    if not docentes_filtrados:
        st.info(
            "No se encontraron docentes con los criterios seleccionados. "
            "Si aún no has cargado la base inicial, ve a **1. Registro Docente** y haz clic en **Sincronizar `Resoluciones Docentes.xlsx`**."
        )
    else:
        filas_tabla = []
        for d in docentes_filtrados:
            estudios_d = d.get("docente_estudios") or []
            diplomados_d = d.get("docente_diplomados_mooc") or []
            aportes_d = d.get("docente_aportes") or []
            res_tit = d.get("resumen_titulos") or {}
            prog_d = d.get("progreso_perfil") or {}
            filas_tabla.append(
                {
                    "Documento": d.get("documento", ""),
                    "Nombre Completo": d.get("nombre_completo", ""),
                    "Estado": etiqueta_estado_docente(d.get("estado", "A")),
                    "Vigencia (FECHA TERMINA)": d.get("vigencia_contrato") or etiqueta_vigencia_contrato(d),
                    "Periodo": d.get("periodo_academico") or "-",
                    "Nivel Máx.": d.get("nivel_formacion_maximo") or "-",
                    "Título Pregrado": res_tit.get("Pregrado", "-"),
                    "Especialización": res_tit.get("Especialización", "-"),
                    "Maestría": res_tit.get("Maestría", "-"),
                    "Doctorado": res_tit.get("Doctorado", "-"),
                    "Nivel Inglés": d.get("nivel_ingles", "Sin certificar"),
                    "Certificado Inglés": d.get("soporte_ingles_url") or "",
                    "Centro": d.get("centro_descripcion") or "-",
                    "Programa": d.get("programa_descripcion") or "-",
                    "Modalidad": d.get("modalidad") or "-",
                    "Resolución": d.get("resolucion_numero") or "-",
                    "Horas": d.get("horas_vinculacion") or 0,
                    "Títulos": len(estudios_d),
                    "Diplomados/MOOC": len(diplomados_d),
                    "Aportes": len(aportes_d),
                    "% Perfil": f"{int(prog_d.get('porcentaje', 0))}%",
                }
            )

        df_tabla = pd.DataFrame(filas_tabla)
        st.dataframe(
            df_tabla,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Certificado Inglés": st.column_config.LinkColumn(
                    "Certificado Inglés",
                    help="Haz clic para abrir el soporte de inglés en Google Drive",
                    display_text="📂 Abrir Drive",
                ),
            },
        )

        st.divider()

        # =====================================================================
        # 5. INSPECCIÓN DETALLADA Y DESCARGA DE FICHA INDIVIDUAL PDF
        # =====================================================================
        st.markdown("### 📄 Ficha Individual Docente, Detalle de Resolución y Soportes en Google Drive")

        opciones_docentes = {
            f"[{etiqueta_estado_docente(d.get('estado', 'A'))}] {d.get('nombre_completo')} — Doc: {d.get('documento')} | {d.get('centro_descripcion') or 'Sin centro'} | Inglés: {d.get('nivel_ingles')}": d
            for d in docentes_filtrados
        }

        col_sel, col_btn_ficha = st.columns([3, 1])
        with col_sel:
            etiqueta_sel = st.selectbox(
                "Selecciona un docente para ver su resolución completa, abrir sus soportes en Drive o descargar su Ficha PDF:",
                options=list(opciones_docentes.keys()),
            )

        docente_sel = opciones_docentes[etiqueta_sel]
        estudios_sel = docente_sel.get("docente_estudios") or []
        diplomados_sel = docente_sel.get("docente_diplomados_mooc")
        if diplomados_sel is None:
            diplomados_sel = obtener_diplomados_mooc_docente(str(docente_sel.get("id") or ""))
        aportes_sel = docente_sel.get("docente_aportes") or []

        with col_btn_ficha:
            st.write("")
            pdf_individual_bytes = generar_pdf_ficha_docente(
                docente=docente_sel,
                estudios=estudios_sel,
                aportes=aportes_sel,
                diplomados_mooc=diplomados_sel,
            )
            st.download_button(
                label="📄 Descargar Ficha Individual (PDF)",
                data=pdf_individual_bytes,
                file_name=f"Ficha_Docente_{docente_sel.get('documento')}.pdf",
                mime="application/pdf",
                type="primary",
                use_container_width=True,
            )

        with st.container(border=True):
            c_d1, c_d2, c_d3 = st.columns([1.4, 1.5, 1.1])
            with c_d1:
                st.markdown(f"**👤 Docente:** {docente_sel.get('nombre_completo')}")
                st.markdown(f"**🪪 Documento:** `{docente_sel.get('documento')}` | **Estado:** `{etiqueta_estado_docente(docente_sel.get('estado', 'A'))}`")
                st.markdown(f"**✉️ Correo Inst.:** {docente_sel.get('correo_institucional')}")
                st.markdown(f"**📞 Teléfono / Email Pers.:** {docente_sel.get('telefono') or '-'} | {docente_sel.get('email_personal') or '-'}")
            with c_d2:
                st.markdown(f"**🏛️ Centro / Zona:** {docente_sel.get('centro_descripcion') or '-'} ({docente_sel.get('zona_descripcion') or '-'})")
                st.markdown(f"**📚 Programa:** {docente_sel.get('programa_descripcion') or '-'}")
                st.markdown(
                    f"**📜 Resolución:** N° `{docente_sel.get('resolucion_numero') or '-'}` del `{docente_sel.get('resolucion_fecha') or '-'}` "
                    f"| **Modalidad:** `{docente_sel.get('modalidad') or '-'}` (`{docente_sel.get('horas_vinculacion') or 0}` hrs)"
                )
                st.markdown(
                    f"**🗓️ Vigencia:** `{docente_sel.get('fecha_inicio') or '-'}` al `{docente_sel.get('fecha_termina') or '-'}` "
                    f"| **Periodo:** `{docente_sel.get('periodo_academico') or '-'}`"
                )
            with c_d3:
                st.markdown(f"**🎓 Nivel Formación:** `{docente_sel.get('nivel_formacion_maximo') or '-'}`")
                st.markdown(
                    f"**🌐 Inglés (MCER):** `{docente_sel.get('nivel_ingles')}` "
                    f"({docente_sel.get('detalle_ingles_original') or '-'})"
                )
                if docente_sel.get("soporte_ingles_url"):
                    st.link_button(
                        "📂 Abrir Certificado de Inglés en Drive",
                        url=str(docente_sel["soporte_ingles_url"]),
                        use_container_width=True,
                    )
                else:
                    st.caption("Sin soporte de inglés adjunto en Drive.")

            st.markdown("---")
            col_est_det, col_apo_det = st.columns(2)

            with col_est_det:
                st.markdown(f"##### 🎓 Títulos Académicos Registrados ({len(estudios_sel)})")
                res_tit_sel = docente_sel.get("resumen_titulos") or {}
                st.markdown(
                    f"* **Pregrado / Tecnología:** {res_tit_sel.get('Pregrado', '-')}\n"
                    f"* **Especialización:** {res_tit_sel.get('Especialización', '-')}\n"
                    f"* **Maestría:** {res_tit_sel.get('Maestría', '-')}\n"
                    f"* **Doctorado:** {res_tit_sel.get('Doctorado', '-')}"
                )
                if not estudios_sel:
                    st.caption("Sin títulos desglosados.")
                else:
                    for e in estudios_sel:
                        with st.container(border=True):
                            st.markdown(f"**{e.get('nivel_formacion')}**: {e.get('titulo_obtenido')}")
                            st.caption(f"🏛️ {e.get('universidad')} | Año: {e.get('anio_graduacion') or '-'}")

                st.markdown(f"##### 📜 Diplomados y Cursos MOOC ({len(diplomados_sel)})")
                if not diplomados_sel:
                    st.caption("Sin diplomados ni cursos MOOC registrados.")
                else:
                    for dip in diplomados_sel:
                        with st.container(border=True):
                            st.markdown(f"**[{dip.get('tipo') or 'Diplomado'}]** {dip.get('nombre') or '-'}")
                            st.caption(f"📅 Fecha: `{str(dip.get('fecha_realizacion') or '-')[:10]}`")
                            if dip.get("soporte_url"):
                                st.markdown(f"[🔗 Abrir soporte]({dip['soporte_url']})")

            with col_apo_det:
                st.markdown(f"##### 🚀 Aportes Académicos ({len(aportes_sel)})")
                if not aportes_sel:
                    st.caption("Sin aportes registrados.")
                else:
                    for a in aportes_sel:
                        with st.container(border=True):
                            tit_a = str(a.get("titulo_aporte") or "").strip() or str(a.get("subcategoria") or "(Sin título)")
                            sub_a = a.get("subcategoria") or "-"
                            f_a = str(a.get("fecha_realizacion") or "-")[:10]
                            ben_a = a.get("beneficiarios") if a.get("beneficiarios") is not None else 0
                            st.markdown(
                                f"**[{a.get('categoria')}]** {tit_a} (`{a.get('periodo_academico')}`)"
                            )
                            st.caption(f"🏷️ Subcategoría: `{sub_a}` | 📅 Fecha: `{f_a}` | 👥 Beneficiarios: `{ben_a}`")
                            if a.get("otros_docentes_colaboradores"):
                                st.caption(f"🤝 Colaboradores: {a.get('otros_docentes_colaboradores')}")
                            if a.get("descripcion"):
                                st.caption(a.get("descripcion"))
                            if a.get("soporte_url"):
                                etq_l = "📂 Abrir Evidencia en Google Drive" if "drive.google.com" in str(a["soporte_url"]).lower() else "🔗 Abrir Enlace del Soporte"
                                st.markdown(f"[{etq_l}]({a['soporte_url']})")
                            else:
                                st.caption("Sin evidencia adjunta")

with tab_dip_board:
    st.markdown("#### 📜 Tablero Consolidado de Diplomados y Cursos MOOC (Cualificación Docente)")
    dk1, dk2, dk3, dk4, dk5 = st.columns(5)
    dk1.metric("📜 Total Registros", kpis_dip["total_registros"])
    dk2.metric("🎓 Diplomados", kpis_dip["total_diplomados"])
    dk3.metric("💻 Cursos MOOC", kpis_dip["total_moocs"])
    dk4.metric(
        "👨‍🏫 Cobertura Planta",
        f"{kpis_dip['docentes_con_diplomados']} / {kpis_dip['total_planta']}",
        delta=f"{kpis_dip['pct_cobertura']:.1f}% de docentes",
        delta_color="off",
    )
    dk5.metric(
        "📎 Con Soporte",
        f"{kpis_dip['pct_soporte']:.1f}%",
        delta=f"{kpis_dip['con_soporte']} de {kpis_dip['total_registros']}",
        delta_color="off",
    )

    if df_dip_consolidado.empty:
        st.info(
            "Aún no se han registrado Diplomados ni Cursos MOOC para el criterio seleccionado. "
            "Los docentes pueden registrarlos desde **1. Registro Docente → Pestaña 4. Diplomados y Cursos MOOC**."
        )
    else:
        fd1, fd2, fd3 = st.columns(3)
        with fd1:
            filt_dip_tipo = st.selectbox("Filtrar por Tipo", options=["Todos"] + TIPOS_DIPLOMADO_MOOC, key="filt_dip_tipo")
        with fd2:
            centros_dip_opts = ["Todos"] + sorted(df_dip_consolidado["centro"].dropna().unique().tolist())
            filt_dip_centro = st.selectbox("Filtrar por Centro", options=centros_dip_opts, key="filt_dip_centro")
        with fd3:
            filt_dip_sop = st.selectbox("Estado Soporte", options=["Todos", "Con soporte", "Sin soporte"], key="filt_dip_sop")

        df_dip_view = df_dip_consolidado.copy()
        if filt_dip_tipo != "Todos":
            df_dip_view = df_dip_view[df_dip_view["tipo"] == filt_dip_tipo]
        if filt_dip_centro != "Todos":
            df_dip_view = df_dip_view[df_dip_view["centro"] == filt_dip_centro]
        if filt_dip_sop == "Con soporte":
            df_dip_view = df_dip_view[df_dip_view["tiene_soporte"] == True]  # noqa: E712
        elif filt_dip_sop == "Sin soporte":
            df_dip_view = df_dip_view[df_dip_view["tiene_soporte"] == False]  # noqa: E712

        if not df_dip_view.empty:
            cg_d1, cg_d2 = st.columns([1, 1.3])
            with cg_d1:
                grp_tipo = df_dip_view.groupby("tipo", as_index=False).size().rename(columns={"size": "Cantidad"})
                fig_dt = px.pie(grp_tipo, names="tipo", values="Cantidad", hole=0.45, title="Distribución: Diplomados vs Cursos MOOC")
                fig_dt.update_layout(height=300, margin=dict(t=45, b=20, l=20, r=20))
                st.plotly_chart(fig_dt, use_container_width=True)
            with cg_d2:
                grp_cen_d = df_dip_view.groupby("centro", as_index=False).size().rename(columns={"size": "Registros"}).sort_values("Registros")
                fig_dc = px.bar(grp_cen_d, x="Registros", y="centro", orientation="h", text="Registros", title="Diplomados y MOOC por Centro", color_discrete_sequence=["#004B87"])
                fig_dc.update_layout(height=300, margin=dict(t=45, b=20, l=20, r=20), yaxis_title="")
                st.plotly_chart(fig_dc, use_container_width=True)

        df_dip_show = df_dip_view[["fecha_realizacion", "tipo", "nombre", "docente", "documento", "centro", "programa", "soporte_url"]].rename(
            columns={
                "fecha_realizacion": "Fecha",
                "tipo": "Tipo",
                "nombre": "Nombre del Diplomado / MOOC",
                "docente": "Docente",
                "documento": "Documento",
                "centro": "Centro",
                "programa": "Programa",
                "soporte_url": "Soporte",
            }
        )
        st.dataframe(
            df_dip_show,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Soporte": st.column_config.LinkColumn("Soporte", display_text="🔗 Abrir"),
            },
        )

with tab_pend:
    st.markdown("#### ⚠️ Módulo de Docentes Pendientes y Lista de Correos en 1 Clic")
    st.caption(
        "Filtra rápidamente a los docentes del directorio actual que tienen pendiente actualizar su **soporte de inglés en Drive**, "
        "**aportes académicos** o **diplomados/cursos MOOC**, y copia sus correos institucionales separados por `;` para enviar recordatorios masivos."
    )

    if df_pendientes_base.empty:
        st.info("No hay docentes en el filtro actual para evaluar pendientes.")
    else:
        cnt_sin_ing = int(df_pendientes_base["sin_soporte_ingles"].sum())
        cnt_sin_apo = int(df_pendientes_base["sin_aportes"].sum())
        cnt_sin_dip = int(df_pendientes_base["sin_diplomados_mooc"].sum())
        cnt_al_dia = int((~df_pendientes_base["tiene_pendientes"]).sum())

        pm1, pm2, pm3, pm4 = st.columns(4)
        pm1.metric("🌐 Sin Soporte Inglés Drive", cnt_sin_ing)
        pm2.metric("🚀 Sin Aportes Registrados", cnt_sin_apo)
        pm3.metric("📜 Sin Diplomados / MOOC", cnt_sin_dip)
        pm4.metric("✅ Al Día en los 3 Ejes", cnt_al_dia)

        with st.container(border=True):
            fp1, fp2, fp3, fp4 = st.columns([1.2, 1.1, 1.2, 1.3])
            with fp1:
                chk_p_ing = st.checkbox(f"🌐 Sin soporte inglés ({cnt_sin_ing})", value=True, key="chk_pend_ing")
            with fp2:
                chk_p_apo = st.checkbox(f"🚀 Sin aportes ({cnt_sin_apo})", value=True, key="chk_pend_apo")
            with fp3:
                chk_p_dip = st.checkbox(f"📜 Sin Diplomados/MOOC ({cnt_sin_dip})", value=True, key="chk_pend_dip")
            with fp4:
                modo_comb = st.radio(
                    "Combinación de filtros:",
                    options=["Al menos uno (O)", "Todos los marcados (Y)"],
                    horizontal=True,
                    key="radio_pend_comb",
                )

        condiciones_sel = []
        if chk_p_ing:
            condiciones_sel.append(df_pendientes_base["sin_soporte_ingles"])
        if chk_p_apo:
            condiciones_sel.append(df_pendientes_base["sin_aportes"])
        if chk_p_dip:
            condiciones_sel.append(df_pendientes_base["sin_diplomados_mooc"])

        if not condiciones_sel:
            df_pend_filt = df_pendientes_base.copy()
        else:
            mascara = condiciones_sel[0].copy()
            for cond in condiciones_sel[1:]:
                if modo_comb == "Todos los marcados (Y)":
                    mascara = mascara & cond
                else:
                    mascara = mascara | cond
            df_pend_filt = df_pendientes_base[mascara].copy()

        correos_lista = sorted(
            {
                str(c).strip()
                for c in df_pend_filt["correo_institucional"].tolist()
                if str(c).strip() and "@" in str(c)
            }
        )
        correos_texto = "; ".join(correos_lista)

        st.markdown(f"##### ✉️ Correos Institucionales Listos para Copiar en 1 Clic (`{len(correos_lista)}` destinatarios)")
        if correos_texto:
            st.caption("Usa el ícono de copiar (📋) en la esquina superior derecha del recuadro para pegar directamente en Outlook o Gmail (CCO):")
            st.code(correos_texto, language="text")
        else:
            st.success("🎉 ¡Excelente! No hay docentes pendientes bajo los criterios seleccionados.")

        if not df_pend_filt.empty:
            df_p_show = df_pend_filt[
                [
                    "documento",
                    "nombre_completo",
                    "correo_institucional",
                    "centro",
                    "programa",
                    "progreso_pct",
                    "pendientes_principales",
                ]
            ].rename(
                columns={
                    "documento": "Documento",
                    "nombre_completo": "Docente",
                    "correo_institucional": "Correo Institucional",
                    "centro": "Centro",
                    "programa": "Programa",
                    "progreso_pct": "% Perfil",
                    "pendientes_principales": "Pendientes Detectados",
                }
            )
            st.dataframe(df_p_show, use_container_width=True, hide_index=True)

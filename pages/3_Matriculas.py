"""
Módulo 2 (Fase 2 Activa): Gestión y Analítica de Matrículas por Periodo (ACTAS 2025 y ACTAS 2026).
Diseñado siguiendo estrictamente las reglas de rendimiento para +15.000 registros y límite de 1 GB RAM:
- Lectura en streaming con `openpyxl(..., read_only=True)` saltando las 13 filas de título del reporte UNAD.
- Inserción por lotes (`Batching` de 750 filas por petición) con barra de progreso en vivo.
- Consultas paginadas (máximo 100 filas en pantalla) y agregaciones en caché (`@st.cache_data(ttl=300)`).
- Comparativo 2025 vs 2026, distribución por Centro, Programa, Periodo, Condición (Nuevos vs Antiguos) y Estrato.
- Exportación de Informe Ejecutivo de Matrículas en PDF (`fpdf2` en memoria).
"""

import importlib
import math
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import streamlit as st
from src.db.client import verificar_configuracion_supabase
import src.services.chat_matriculas_svc as _chat_mat_svc
import src.services.excel_svc as _excel_svc
from src.services.matriculas_svc import (
    consultar_matriculas_paginadas,
    detectar_archivos_actas_locales,
    importar_archivo_actas_a_supabase,
    limpiar_cache_matriculas,
    obtener_estadisticas_matriculas,
)
from src.services.pdf_svc import generar_pdf_informe_matriculas
import src.utils.auth as _auth_mod

importlib.reload(_auth_mod)
importlib.reload(_chat_mat_svc)
importlib.reload(_excel_svc)
es_admin = _auth_mod.es_admin
puede_consultar_todo = _auth_mod.puede_consultar_todo
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login
generar_excel_matriculas = _excel_svc.generar_excel_matriculas

PREGUNTAS_RAPIDAS_MATRICULAS = _chat_mat_svc.PREGUNTAS_RAPIDAS_MATRICULAS
fijar_analisis_oficial_matriculas = _chat_mat_svc.fijar_analisis_oficial_matriculas
guardar_config_chat_matriculas = _chat_mat_svc.guardar_config_chat_matriculas
obtener_api_key_gemini = _chat_mat_svc.obtener_api_key_gemini
obtener_config_chat_matriculas = _chat_mat_svc.obtener_config_chat_matriculas
responder_chat_matriculas_ecisa = _chat_mat_svc.responder_chat_matriculas_ecisa

st.set_page_config(
    page_title="Módulo de Matrículas 2025-2026",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("3_matriculas"):
    st.stop()

c_title, c_refresh = st.columns([4, 1])
with c_title:
    st.title("📈 Gestión y Analítica de Matrículas (Actas 2025 y 2026)")
    st.markdown(
        "Módulo de alto rendimiento optimizado para **+15.000 registros de matrícula** (ECISA - Zona Centro Bogotá Cundinamarca), "
        "con carga masiva por lotes (*Batching*), paginación SQL y exportación gerencial en **PDF**."
    )
with c_refresh:
    st.write("")
    if st.button("🔄 Actualizar Datos", use_container_width=True):
        limpiar_cache_matriculas()
        st.rerun()

usuario_es_admin = es_admin()
usuario_puede_consultar = puede_consultar_todo()

ok_db, msg_db = verificar_configuracion_supabase()
if not ok_db:
    st.error(f"⚠️ Base de datos no configurada: {msg_db}")
    st.stop()

# =============================================================================
# 0. PANEL DESPLEGABLE: CARGA MASIVA POR LOTES (BATCHING) — SOLO ADMIN
# =============================================================================
if usuario_es_admin:
    with st.expander("📥 Carga Masiva por Lotes (Batching) — `ACTAS 2025.xlsx` y `ACTAS 2026.xlsx` (Solo Admin)", expanded=False):
        st.markdown(
            """
            Este importador lee automáticamente los reportes oficiales de **Actas de Matrícula UNAD** (detectando los encabezados en la fila 14)
            e inserta los registros en Supabase en **bloques de 750 filas** para proteger el límite de 1 GB de RAM de Streamlit Cloud.
            """
        )

        col_local, col_upload = st.columns(2)

        with col_local:
            archivos_locales = detectar_archivos_actas_locales()
            if archivos_locales:
                nombres_str = ", ".join([f"`{n}` ({a})" for n, a in archivos_locales])
                st.info(f"📂 Archivos detectados en la carpeta del proyecto: {nombres_str}")
                if st.button(
                    "🚀 Sincronizar `ACTAS 2025.xlsx` y `ACTAS 2026.xlsx` por Lotes",
                    type="primary",
                    use_container_width=True,
                ):
                    barra = st.progress(0.0, text="Iniciando lectura optimizada...")
                    resumen_mensajes = []
                    for idx_arch, (nombre_arch, anio_arch) in enumerate(archivos_locales, start=1):
                        def _actualizar_progreso(actual: int, total: int, na: str = nombre_arch) -> None:
                            frac = min(actual / max(total, 1), 1.0)
                            barra.progress(
                                frac,
                                text=f"Sincronizando `{na}`: {actual:,} de {total:,} registros...".replace(",", "."),
                            )

                        ok_imp, n_ins, msg_imp = importar_archivo_actas_a_supabase(
                            fuente_archivo=nombre_arch,
                            anio_forzado=anio_arch,
                            progreso_callback=_actualizar_progreso,
                        )
                        if ok_imp:
                            resumen_mensajes.append(f"✅ **`{nombre_arch}`**: {msg_imp}")
                        else:
                            st.error(f"❌ **`{nombre_arch}`**: {msg_imp}")
                    barra.empty()
                    for m in resumen_mensajes:
                        st.success(m)
            else:
                st.warning("No se encontraron `ACTAS 2025.xlsx` o `ACTAS 2026.xlsx` en la carpeta local.")

        with col_upload:
            archivo_subido = st.file_uploader(
                "O sube un nuevo archivo Excel de Actas de Matrícula (.xlsx):",
                type=["xlsx"],
                key="uploader_actas_matriculas",
            )
            anio_manual = st.selectbox("Año del Acta para el archivo subido:", options=[2026, 2025, 2027], index=0)
            if archivo_subido is not None:
                if st.button("📥 Importar Archivo Subido por Lotes", use_container_width=True):
                    barra_up = st.progress(0.0, text="Procesando archivo subido...")
                    ok_up, n_up, msg_up = importar_archivo_actas_a_supabase(
                        fuente_archivo=archivo_subido,
                        anio_forzado=int(anio_manual),
                        progreso_callback=lambda act, tot: barra_up.progress(
                            min(act / max(tot, 1), 1.0),
                            text=f"Insertando lote: {act:,} / {tot:,} registros...".replace(",", "."),
                        ),
                    )
                    barra_up.empty()
                    if ok_up:
                        st.success(f"✅ {msg_up}")
                    else:
                        st.error(f"❌ {msg_up}")

# =============================================================================
# 1. SELECTOR GLOBAL DE AÑO Y MÉTRICAS CLAVE (KPIs)
# =============================================================================
col_filtro_global, col_pdf_global, col_xlsx_global = st.columns([2.2, 1.15, 1.15])
with col_filtro_global:
    filtro_anio_kpi = st.radio(
        "Seleccionar Vista de Año de Actas:",
        options=["Todos", "2025", "2026"],
        horizontal=True,
    )

stats = obtener_estadisticas_matriculas(filtro_anio=filtro_anio_kpi)
stats_todos = stats if filtro_anio_kpi == "Todos" else obtener_estadisticas_matriculas(filtro_anio="Todos")
config_chat_mat = obtener_config_chat_matriculas()

with col_pdf_global:
    st.write("")
    pdf_matriculas_bytes = generar_pdf_informe_matriculas(
        stats=stats,
        filtro_anio=filtro_anio_kpi,
        analisis_oficial=str(config_chat_mat.get("analisis_publicado") or ""),
    )
    st.download_button(
        label="📥 Informe Matrículas (PDF)",
        data=pdf_matriculas_bytes,
        file_name=f"Informe_Matriculas_{filtro_anio_kpi}.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )

with col_xlsx_global:
    st.write("")
    excel_mat_bytes = generar_excel_matriculas(
        stats=stats,
        filtro_anio=filtro_anio_kpi,
    )
    st.download_button(
        label="📊 Exportar Excel (.xlsx)",
        data=excel_mat_bytes,
        file_name=f"Informe_Matriculas_{filtro_anio_kpi}_ECISA.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("🗂️ Total Actas de Matrícula", f"{stats['total_matriculas']:,}".replace(",", "."))
k2.metric("👨‍🎓 Estudiantes Únicos", f"{stats['estudiantes_unicos']:,}".replace(",", "."))
k3.metric("🔄 Estudiantes Antiguos", f"{stats['total_antiguos']:,}".replace(",", "."))
k4.metric("✨ Estudiantes Nuevos", f"{stats['total_nuevos']:,}".replace(",", "."))
k5.metric("📌 Continuidad / Aplazados", f"{stats['total_continuidad_otros']:,}".replace(",", "."))

if stats["total_matriculas"] == 0:
    st.info(
        "💡 Aún no hay registros en la tabla `matriculas` para el filtro seleccionado. "
        "Abre el panel superior **'📥 Carga Masiva por Lotes'** para sincronizar `ACTAS 2025.xlsx` y `ACTAS 2026.xlsx`."
    )
    st.stop()

st.divider()

# =============================================================================
# 2. GRÁFICAS EJECUTIVAS (PLOTLY)
# =============================================================================
g1, g2 = st.columns(2)

with g1:
    df_centro = pd.DataFrame(
        sorted(stats["por_centro"].items(), key=lambda x: x[1], reverse=True),
        columns=["Centro", "Matrículas"],
    )
    fig_centro = px.bar(
        df_centro,
        x="Matrículas",
        y="Centro",
        orientation="h",
        text="Matrículas",
        title="Matrículas por Centro Regional (CEAD / CCAV / UDR)",
        color="Centro",
        color_discrete_sequence=px.colors.qualitative.Safe,
    )
    fig_centro.update_layout(showlegend=False, height=350, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_centro, use_container_width=True)

with g2:
    df_prog = pd.DataFrame(
        sorted(stats["por_programa"].items(), key=lambda x: x[1], reverse=True),
        columns=["Programa Académico", "Matrículas"],
    )
    fig_prog = px.bar(
        df_prog,
        x="Matrículas",
        y="Programa Académico",
        orientation="h",
        text="Matrículas",
        title="Matrículas por Programa Académico (ECISA)",
        color="Programa Académico",
        color_discrete_sequence=px.colors.sequential.Blues_r,
    )
    fig_prog.update_layout(showlegend=False, height=350, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_prog, use_container_width=True)

g3, g4, g5 = st.columns(3)

with g3:
    df_per = pd.DataFrame(
        sorted(stats["por_periodo"].items(), key=lambda x: x[1], reverse=True)[:10],
        columns=["Periodo", "Matrículas"],
    )
    fig_per = px.bar(
        df_per,
        x="Periodo",
        y="Matrículas",
        text="Matrículas",
        title="Top Periodos Académicos",
        color="Periodo",
    )
    fig_per.update_layout(showlegend=False, height=300, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_per, use_container_width=True)

with g4:
    df_cond = pd.DataFrame(
        list(stats["por_condicion"].items()),
        columns=["Condición", "Matrículas"],
    )
    fig_cond = px.pie(
        df_cond,
        names="Condición",
        values="Matrículas",
        hole=0.45,
        title="Distribución por Condición (Antiguo / Nuevo)",
    )
    fig_cond.update_layout(height=300, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_cond, use_container_width=True)

with g5:
    df_est = pd.DataFrame(
        sorted(stats["por_estrato"].items()),
        columns=["Estrato", "Matrículas"],
    )
    fig_est = px.bar(
        df_est,
        x="Estrato",
        y="Matrículas",
        text="Matrículas",
        title="Distribución por Estrato Socioeconómico",
        color="Estrato",
    )
    fig_est.update_layout(showlegend=False, height=300, margin=dict(t=45, b=20, l=20, r=20))
    st.plotly_chart(fig_est, use_container_width=True)

st.divider()

# =============================================================================
# 2B. CHAT ANALÍTICO DE MATRÍCULAS 2025-2026 (ACTUALIZABLE POR ADMIN)
# =============================================================================
st.markdown("### 🤖 Chat Analítico de Matrículas (2025–2026)")
st.caption(
    "Consulta y analiza en lenguaje natural las cifras exactas y gráficas de **Matrículas 2025 y 2026** "
    "(comparativo interanual, centros regionales, programas, periodos, nuevos vs antiguos, estrato y sexo). "
    "El administrador puede actualizar el contexto e IA del chat o fijar un análisis oficial para el PDF."
)

if "chat_matriculas_historial" not in st.session_state:
    st.session_state["chat_matriculas_historial"] = []
if "chat_gemini_key_sesion" not in st.session_state:
    st.session_state["chat_gemini_key_sesion"] = ""

analisis_mat_oficial = str(config_chat_mat.get("analisis_publicado") or "").strip()
if analisis_mat_oficial:
    with st.expander("📌 Análisis Ejecutivo Oficial de Matrículas Fijado (incluido en el PDF)", expanded=False):
        st.markdown(analisis_mat_oficial)
        if config_chat_mat.get("fecha_actualizacion"):
            st.caption(f"Última actualización: `{config_chat_mat.get('fecha_actualizacion')}`")

if usuario_es_admin:
    with st.expander("⚙️ Configurar Contexto e IA del Chat de Matrículas (Solo Admin)", expanded=False):
        api_key_mat_det = obtener_api_key_gemini(st.session_state.get("chat_gemini_key_sesion"))
        if api_key_mat_det:
            st.success(f"🟢 **Motor IA Activo:** Gemini API (`{config_chat_mat.get('modelo_ia', 'gemini-2.5-flash')}`) + respaldo analítico local.")
        else:
            st.info(
                "🔵 **Modo actual:** Motor Analítico Local ECISA (100% gratuito, cifras exactas de las gráficas). "
                "Opcionalmente agrega `GEMINI_API_KEY` en Secrets de Streamlit Cloud o abajo en esta sesión para activar Gemini IA."
            )

        with st.form("form_config_chat_matriculas"):
            inp_mat_notas = st.text_area(
                "📝 Notas de Contexto / Coyuntura de Matrículas (usadas en los análisis)",
                value=str(config_chat_mat.get("notas_contexto") or ""),
                height=85,
            )
            inp_mat_instr = st.text_area(
                "🧭 Directrices / Instrucciones del Analista",
                value=str(config_chat_mat.get("instrucciones_sistema") or ""),
                height=85,
            )
            cm1, cm2 = st.columns([1.2, 1.8])
            with cm1:
                modelos_mat = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-pro"]
                mod_mat_cur = str(config_chat_mat.get("modelo_ia") or "gemini-2.5-flash")
                if mod_mat_cur not in modelos_mat:
                    modelos_mat = [mod_mat_cur] + modelos_mat
                inp_mat_modelo = st.selectbox("🤖 Modelo Gemini (cuando hay API Key)", options=modelos_mat, index=modelos_mat.index(mod_mat_cur))
            with cm2:
                inp_mat_key = st.text_input(
                    "🔑 GEMINI_API_KEY temporal de sesión (Opcional — no se guarda en BD)",
                    value=st.session_state.get("chat_gemini_key_sesion", ""),
                    type="password",
                    placeholder="Déjalo vacío si ya está en Secrets o si prefieres el Motor Analítico Local",
                )
            btn_save_chat_mat = st.form_submit_button("💾 Guardar Configuración del Chat de Matrículas", type="primary", use_container_width=True)

        if btn_save_chat_mat:
            st.session_state["chat_gemini_key_sesion"] = inp_mat_key.strip()
            ok_cm, msg_cm = guardar_config_chat_matriculas(
                {
                    "notas_contexto": inp_mat_notas.strip(),
                    "instrucciones_sistema": inp_mat_instr.strip(),
                    "modelo_ia": inp_mat_modelo,
                    "actualizado_por": str(st.session_state.get("usuario_login") or "admin"),
                }
            )
            if ok_cm:
                st.success(f"✅ {msg_cm}")
                st.rerun()
            else:
                st.error(f"❌ {msg_cm}")

st.markdown("**⚡ Consultas rápidas sobre Matrículas (2025–2026):**")
cols_qm = st.columns(len(PREGUNTAS_RAPIDAS_MATRICULAS))
pregunta_mat_rapida = None
etiquetas_qm = [
    "📅 2025 vs 2026",
    "🏛️ Analizar Centros",
    "📚 Top Programas",
    "✨ Nuevos vs Antiguos",
    "📊 Resumen Ejecutivo",
]
for idx_qm, txt_qm in enumerate(PREGUNTAS_RAPIDAS_MATRICULAS):
    with cols_qm[idx_qm]:
        if st.button(etiquetas_qm[idx_qm], key=f"btn_quick_mat_{idx_qm}", use_container_width=True):
            pregunta_mat_rapida = txt_qm

for idx_mm, msg_m in enumerate(st.session_state["chat_matriculas_historial"]):
    rol_mm = msg_m.get("role", "assistant")
    with st.chat_message("user" if rol_mm == "user" else "assistant"):
        if rol_mm != "user" and msg_m.get("modo"):
            st.caption(f"⚙️ Generado por: **{msg_m['modo']}**")
        st.markdown(msg_m.get("content", ""))
        if msg_m.get("figura") is not None:
            st.plotly_chart(msg_m["figura"], use_container_width=True, key=f"chat_mat_fig_{idx_mm}")

if st.session_state["chat_matriculas_historial"]:
    c_ma1, c_ma2, c_ma3 = st.columns([1.8, 1.2, 1.5])
    ultimas_mat = [m for m in st.session_state["chat_matriculas_historial"] if m.get("role") == "assistant"]
    if usuario_es_admin and ultimas_mat:
        with c_ma1:
            if st.button("📌 Fijar última respuesta como Análisis Oficial (PDF Matrículas)", type="primary", use_container_width=True):
                ok_fm, msg_fm = fijar_analisis_oficial_matriculas(
                    ultimas_mat[-1].get("content", ""),
                    usuario=str(st.session_state.get("usuario_login") or "admin"),
                )
                if ok_fm:
                    st.success(f"✅ {msg_fm}")
                    st.rerun()
                else:
                    st.error(f"❌ {msg_fm}")
    with c_ma2:
        if st.button("🗑️ Limpiar conversación", key="btn_clear_chat_mat", use_container_width=True):
            st.session_state["chat_matriculas_historial"] = []
            st.rerun()

pregunta_mat_input = st.chat_input(
    "Escribe tu consulta sobre Matrículas 2025-2026 (ej: '¿Cómo va JAG?', 'Compara 2025 vs 2026' o 'Analiza estrato y sexo')...",
    key="chat_input_matriculas",
)
pregunta_mat_final = pregunta_mat_rapida or pregunta_mat_input

if pregunta_mat_final:
    st.session_state["chat_matriculas_historial"].append({"role": "user", "content": pregunta_mat_final})
    with st.spinner("Analizando actas y gráficas de Matrículas 2025-2026..."):
        resp_mat = responder_chat_matriculas_ecisa(
            pregunta=pregunta_mat_final,
            stats=stats,
            filtro_anio=filtro_anio_kpi,
            config=config_chat_mat,
            historial=st.session_state["chat_matriculas_historial"][:-1],
            api_key_override=st.session_state.get("chat_gemini_key_sesion"),
            stats_todos=stats_todos,
        )
    st.session_state["chat_matriculas_historial"].append(
        {
            "role": "assistant",
            "content": resp_mat["texto"],
            "modo": resp_mat["modo"],
            "figura": resp_mat.get("figura"),
        }
    )
    st.rerun()

st.divider()

# =============================================================================
# 3. EXPLORADOR PAGINADO DE ESTUDIANTES — EXCLUSIVO ADMINISTRADOR
# =============================================================================
if not usuario_puede_consultar:
    st.info(
        "🔒 **Acceso Restringido:** El **Explorador Paginado de Actas de Matrícula (Consultas SQL Filtradas)** "
        "con datos individuales de estudiantes está habilitado para los perfiles **Administrador (`admin`)** y **Solo Consulta (`consulta`)**."
    )
    st.stop()

st.markdown("### 🔎 Explorador Paginado de Actas de Matrícula (Consultas SQL Filtradas)")

f1, f2, f3, f4, f5 = st.columns([1, 1.2, 1.4, 1.1, 1.5])

with f1:
    sel_periodo = st.selectbox("Periodo", options=["Todos"] + stats["periodos_disponibles"])
with f2:
    sel_centro = st.selectbox("Centro", options=["Todos"] + stats["centros_disponibles"])
with f3:
    sel_programa = st.selectbox("Programa", options=["Todos"] + stats["programas_disponibles"])
with f4:
    sel_condicion = st.selectbox("Condición", options=["Todas"] + stats["condiciones_disponibles"])
with f5:
    busq_est = st.text_input(
        "Buscar Estudiante (Documento, Nombre o Correo)",
        placeholder="Ej: 1023026660 o RAMIREZ...",
    )

col_pag_info, col_pag_num = st.columns([3.5, 1])
with col_pag_num:
    pagina_actual = st.number_input("Página (100 filas/pág.)", min_value=1, value=1, step=1)

filas_pagina, total_filtrado = consultar_matriculas_paginadas(
    filtro_anio=filtro_anio_kpi,
    filtro_periodo=sel_periodo,
    filtro_centro=sel_centro,
    filtro_programa=sel_programa,
    filtro_condicion=sel_condicion,
    busqueda_estudiante=busq_est,
    pagina=int(pagina_actual),
    filas_por_pagina=100,
)

total_paginas = max(math.ceil(total_filtrado / 100), 1)
with col_pag_info:
    st.markdown(
        f"**Resultados encontrados:** `{total_filtrado:,}` actas | "
        f"Mostrando página **`{pagina_actual}`** de **`{total_paginas}`** (máximo 100 registros en memoria)".replace(",", ".")
    )

if not filas_pagina:
    st.warning("No se encontraron registros para los filtros o número de página seleccionados.")
else:
    df_detalle = pd.DataFrame(filas_pagina)
    df_detalle = df_detalle.rename(
        columns={
            "anio_acta": "Año",
            "periodo": "Periodo",
            "tipo_documento": "Tipo Doc",
            "documento_estudiante": "Documento",
            "nombre_estudiante": "Nombre Estudiante",
            "correo_institucional": "Correo Institucional",
            "programa_academico": "Programa Académico",
            "centro_zona": "Centro",
            "tipo_matricula": "Condición",
            "cursos_matriculados": "Cursos Matr.",
            "cursos_aprobados": "Cursos Aprob.",
            "promedio": "Promedio",
            "resultado": "Resultado",
            "estrato": "Estrato",
            "sexo": "Sexo",
            "ciudad_residencia": "Ciudad",
        }
    )
    st.dataframe(df_detalle, use_container_width=True, hide_index=True)

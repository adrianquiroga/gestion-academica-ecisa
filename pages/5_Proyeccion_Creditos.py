"""
Módulo 5: Comparativo de Créditos Proyectados (`proy_zon`) vs Realizados (`creditos`) en 2026 (`data ECISA.xlsx`).
Enfocado en las columnas:
- `codigo_real_snies`
- `pro_descripcion`
- `nombrecead`
- `proy_zon`
- `creditos`
Incluye gráficas comparativas por Programa Académico y por Nombre del CEAD, porcentaje de cumplimiento,
matriz cruzada y descarga de Informe Ejecutivo en PDF.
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
from src.db.client import verificar_configuracion_supabase
from src.services.creditos_svc import (
    RUTA_DATA_ECISA_DEFECTO,
    calcular_resumenes_creditos,
    limpiar_cache_creditos,
    obtener_datos_creditos_ecisa,
    sincronizar_data_ecisa_a_supabase,
)
import src.services.chat_ecisa_svc as _chat_svc
import src.services.excel_svc as _excel_svc
from src.services.pdf_svc import generar_pdf_informe_creditos_ecisa
import src.utils.auth as _auth_mod

importlib.reload(_chat_svc)
importlib.reload(_excel_svc)
importlib.reload(_auth_mod)
generar_excel_creditos_ecisa = _excel_svc.generar_excel_creditos_ecisa
PREGUNTAS_RAPIDAS_ECISA = _chat_svc.PREGUNTAS_RAPIDAS_ECISA
fijar_analisis_oficial_ecisa = _chat_svc.fijar_analisis_oficial_ecisa
guardar_config_chat_ecisa = _chat_svc.guardar_config_chat_ecisa
obtener_api_key_gemini = _chat_svc.obtener_api_key_gemini
obtener_config_chat_ecisa = _chat_svc.obtener_config_chat_ecisa
responder_chat_creditos_ecisa = _chat_svc.responder_chat_creditos_ecisa
es_admin = _auth_mod.es_admin
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login

st.set_page_config(
    page_title="Créditos Proyectados vs Realizados 2026 - ECISA",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("5_creditos"):
    st.stop()

c_title, c_refresh = st.columns([4, 1])
with c_title:
    st.title("🎯 Comparativo de Créditos Proyectados vs Realizados 2026 (ECISA)")
    st.markdown(
        "Análisis de cumplimiento de metas (`proy_zon` vs `creditos`) desglosado por "
        "**Programa Académico (`pro_descripcion` / `codigo_real_snies`)** y **Centro Regional (`nombrecead`)**."
    )
with c_refresh:
    st.write("")
    if st.button("🔄 Actualizar Datos", use_container_width=True):
        limpiar_cache_creditos()
        st.rerun()

ok_db, msg_db = verificar_configuracion_supabase()
if not ok_db:
    st.error(f"⚠️ Base de datos no configurada: {msg_db}")
    st.stop()

usuario_es_admin = es_admin()

df_base = obtener_datos_creditos_ecisa()

# =============================================================================
# 0. PANEL DE CARGA / SINCRONIZACIÓN DE `data ECISA.xlsx` (SOLO ADMIN)
# =============================================================================
if usuario_es_admin:
    with st.expander(
        "📥 Cargar / Sincronizar Archivo `data ECISA.xlsx` (Solo Admin — Campos: `codigo_real_snies`, `pro_descripcion`, `nombrecead`, `proy_zon`, `creditos`)",
        expanded=df_base.empty,
    ):
        col_loc, col_up = st.columns(2)

        with col_loc:
            if RUTA_DATA_ECISA_DEFECTO.exists():
                st.info(f"📂 Archivo detectado en la carpeta del proyecto: **`{RUTA_DATA_ECISA_DEFECTO}`**")
                if st.button(
                    "🚀 Sincronizar `data ECISA.xlsx` local con Supabase",
                    type="primary",
                    use_container_width=True,
                ):
                    with st.spinner("Sincronizando proyección y ejecución de créditos 2026 en Supabase..."):
                        ok_s, n_s, msg_s = sincronizar_data_ecisa_a_supabase(None)
                    if ok_s:
                        st.success(f"✅ {msg_s}")
                        st.rerun()
                    else:
                        st.error(f"❌ {msg_s}")
            else:
                st.warning(
                    "No se detectó `data ECISA.xlsx` en la carpeta `C:\\PROYECTOS\\U APLICATIVO`. "
                    "Puedes pegarlo en esa carpeta o seleccionarlo directamente en el cuadro de la derecha 👉."
                )

        with col_up:
            excel_subido = st.file_uploader(
                "Selecciona o arrastra aquí tu archivo `data ECISA.xlsx`:",
                type=["xlsx", "xls"],
                key="uploader_data_ecisa",
            )
            if excel_subido is not None:
                if st.button("📥 Procesar y Guardar `data ECISA.xlsx` en Supabase", type="primary", use_container_width=True):
                    with st.spinner("Procesando archivo y guardando en Supabase..."):
                        ok_u, n_u, msg_u = sincronizar_data_ecisa_a_supabase(excel_subido)
                    if ok_u:
                        st.success(f"✅ {msg_u}")
                        st.rerun()
                    else:
                        st.error(f"❌ {msg_u}")

if df_base.empty:
    st.info(
        "👆 Para visualizar las gráficas comparativas, selecciona tu archivo **`data ECISA.xlsx`** en el panel de arriba "
        "o pégalo en `C:\\PROYECTOS\\U APLICATIVO\\data ECISA.xlsx` y haz clic en **Actualizar Datos**."
    )
    st.stop()

# =============================================================================
# 1. FILTROS INTERACTIVOS Y DESCARGA DE PDF
# =============================================================================
st.markdown("### 🔎 Filtros por Centro (`nombrecead`) y Programa (`pro_descripcion`)")

f_cead, f_prog, f_snies, f_pdf, f_xlsx = st.columns([1.25, 1.55, 0.9, 1.0, 1.0])

ceads_unicos = sorted(df_base["nombrecead"].dropna().unique().tolist())
progs_unicos = sorted(df_base["pro_descripcion"].dropna().unique().tolist())
snies_unicos = sorted(df_base["codigo_real_snies"].dropna().unique().tolist())

with f_cead:
    sel_ceads = st.multiselect("Filtrar por CEAD (`nombrecead`)", options=ceads_unicos, placeholder="Todos los CEAD")
with f_prog:
    sel_progs = st.multiselect("Filtrar por Programa (`pro_descripcion`)", options=progs_unicos, placeholder="Todos los programas")
with f_snies:
    sel_snies = st.multiselect("Código SNIES", options=snies_unicos, placeholder="Todos")

usuario_es_admin = es_admin()
config_chat = obtener_config_chat_ecisa()

resumen = calcular_resumenes_creditos(
    df=df_base,
    filtro_cead=sel_ceads if sel_ceads else None,
    filtro_programa=sel_progs if sel_progs else None,
    filtro_snies=sel_snies if sel_snies else None,
)

with f_pdf:
    st.write("")
    pdf_bytes = generar_pdf_informe_creditos_ecisa(
        resumen,
        analisis_oficial=str(config_chat.get("analisis_publicado") or ""),
    )
    st.download_button(
        label="📥 Informe PDF",
        data=pdf_bytes,
        file_name="Informe_Creditos_Proyectados_vs_Realizados_2026_ECISA.pdf",
        mime="application/pdf",
        type="primary",
        use_container_width=True,
    )

with f_xlsx:
    st.write("")
    excel_cred_bytes = generar_excel_creditos_ecisa(resumen)
    st.download_button(
        label="📊 Excel (.xlsx)",
        data=excel_cred_bytes,
        file_name="Proyeccion_Creditos_2026_ECISA.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

# =============================================================================
# 2. INDICADORES CLAVE (KPIs)
# =============================================================================
k1, k2, k3, k4 = st.columns(4)
k1.metric("🎯 Créditos Proyectados (`proy_zon`)", f"{resumen['total_proyectado']:,.0f}".replace(",", "."))
k2.metric("✅ Créditos Realizados (`creditos`)", f"{resumen['total_realizado']:,.0f}".replace(",", "."))
k3.metric(
    "📊 Diferencia Neta (Realizados - Proyectados)",
    f"{resumen['diferencia']:+,.0f}".replace(",", "."),
    delta=f"{resumen['diferencia']:+,.0f} créditos".replace(",", "."),
)
k4.metric(
    "🏆 % Cumplimiento de Meta 2026",
    f"{resumen['cumplimiento_pct']:.1f}%",
    delta=f"{resumen['cumplimiento_pct'] - 100.0:+.1f}% vs meta (100%)",
)

st.divider()

# =============================================================================
# 3. GRÁFICAS COMPARATIVAS POR NOMBRE DEL CEAD (`nombrecead`)
# =============================================================================
st.markdown("### 🏛️ 1. Comparativo por Nombre del CEAD (`nombrecead`)")

df_cead = resumen["df_por_cead"]
if not df_cead.empty:
    col_g_cead1, col_g_cead2 = st.columns([1.45, 1])

    with col_g_cead1:
        fig_cead_bar = go.Figure()
        fig_cead_bar.add_trace(
            go.Bar(
                name="Créditos Proyectados (proy_zon)",
                x=df_cead["nombrecead"],
                y=df_cead["proy_zon"],
                text=df_cead["proy_zon"].apply(lambda v: f"{v:,.0f}".replace(",", ".")),
                textposition="auto",
                marker_color="#94A3B8",
            )
        )
        fig_cead_bar.add_trace(
            go.Bar(
                name="Créditos Realizados (creditos)",
                x=df_cead["nombrecead"],
                y=df_cead["creditos"],
                text=df_cead["creditos"].apply(lambda v: f"{v:,.0f}".replace(",", ".")),
                textposition="auto",
                marker_color="#004B87",
            )
        )
        fig_cead_bar.update_layout(
            barmode="group",
            title="Créditos Proyectados vs Realizados 2026 por CEAD (nombrecead)",
            xaxis_title="Centro (nombrecead)",
            yaxis_title="Cantidad de Créditos",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            height=400,
            margin=dict(t=60, b=40, l=20, r=20),
        )
        st.plotly_chart(fig_cead_bar, use_container_width=True)

    with col_g_cead2:
        df_cead_sorted_cump = df_cead.sort_values(by="cumplimiento_pct", ascending=True)
        fig_cead_cump = px.bar(
            df_cead_sorted_cump,
            x="cumplimiento_pct",
            y="nombrecead",
            orientation="h",
            text=df_cead_sorted_cump["cumplimiento_pct"].apply(lambda v: f"{v:.1f}%"),
            title="% de Cumplimiento de Meta por CEAD",
            color="cumplimiento_pct",
            color_continuous_scale="Tealgrn",
        )
        fig_cead_cump.add_vline(x=100, line_dash="dash", line_color="#DC2626", annotation_text="Meta 100%")
        fig_cead_cump.update_layout(
            xaxis_title="% Cumplimiento",
            yaxis_title="",
            coloraxis_showscale=False,
            height=400,
            margin=dict(t=60, b=40, l=20, r=20),
        )
        st.plotly_chart(fig_cead_cump, use_container_width=True)

st.divider()

# =============================================================================
# 4. GRÁFICAS COMPARATIVAS POR PROGRAMA DESCRIPCIÓN (`pro_descripcion`)
# =============================================================================
st.markdown("### 📚 2. Comparativo por Programa Académico (`pro_descripcion` y `codigo_real_snies`)")

df_prog = resumen["df_por_programa"]
if not df_prog.empty:
    df_prog["etiqueta_programa"] = df_prog.apply(
        lambda r: f"{r['pro_descripcion']} (SNIES {r['codigo_real_snies']})"
        if str(r["codigo_real_snies"]) not in {"S/N", "0"}
        else str(r["pro_descripcion"]),
        axis=1,
    )

    col_g_prog1, col_g_prog2 = st.columns([1.45, 1])

    with col_g_prog1:
        df_prog_plot = df_prog.sort_values(by="creditos", ascending=True)
        fig_prog_bar = go.Figure()
        fig_prog_bar.add_trace(
            go.Bar(
                name="Créditos Proyectados (proy_zon)",
                y=df_prog_plot["pro_descripcion"],
                x=df_prog_plot["proy_zon"],
                orientation="h",
                text=df_prog_plot["proy_zon"].apply(lambda v: f"{v:,.0f}".replace(",", ".")),
                textposition="auto",
                marker_color="#94A3B8",
            )
        )
        fig_prog_bar.add_trace(
            go.Bar(
                name="Créditos Realizados (creditos)",
                y=df_prog_plot["pro_descripcion"],
                x=df_prog_plot["creditos"],
                orientation="h",
                text=df_prog_plot["creditos"].apply(lambda v: f"{v:,.0f}".replace(",", ".")),
                textposition="auto",
                marker_color="#0284C7",
            )
        )
        fig_prog_bar.update_layout(
            barmode="group",
            title="Créditos Proyectados vs Realizados 2026 por Programa (pro_descripcion)",
            xaxis_title="Cantidad de Créditos",
            yaxis_title="",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            height=max(420, len(df_prog_plot) * 42),
            margin=dict(t=60, b=40, l=20, r=20),
        )
        st.plotly_chart(fig_prog_bar, use_container_width=True)

    with col_g_prog2:
        df_prog_cump = df_prog.sort_values(by="cumplimiento_pct", ascending=True)
        fig_prog_cump = px.bar(
            df_prog_cump,
            x="cumplimiento_pct",
            y="pro_descripcion",
            orientation="h",
            text=df_prog_cump["cumplimiento_pct"].apply(lambda v: f"{v:.1f}%"),
            title="% de Cumplimiento por Programa",
            color="cumplimiento_pct",
            color_continuous_scale="Blues",
        )
        fig_prog_cump.add_vline(x=100, line_dash="dash", line_color="#DC2626", annotation_text="Meta 100%")
        fig_prog_cump.update_layout(
            xaxis_title="% Cumplimiento",
            yaxis_title="",
            coloraxis_showscale=False,
            height=max(420, len(df_prog_cump) * 42),
            margin=dict(t=60, b=40, l=20, r=20),
        )
        st.plotly_chart(fig_prog_cump, use_container_width=True)

st.divider()

# =============================================================================
# 5. TABLAS DE RESUMEN Y DETALLE CRUZADO (PROGRAMA x CEAD)
# =============================================================================
tab_t_cead, tab_t_prog, tab_t_cruce = st.tabs(
    [
        "🏛️ Tabla Consolidada por CEAD (`nombrecead`)",
        "📚 Tabla Consolidada por Programa (`pro_descripcion`)",
        "🔍 Detalle Cruzado (SNIES + Programa + CEAD)",
    ]
)

with tab_t_cead:
    df_cead_show = df_cead.rename(
        columns={
            "nombrecead": "Nombre del CEAD (nombrecead)",
            "proy_zon": "Créditos Proyectados (proy_zon)",
            "creditos": "Créditos Realizados (creditos)",
            "diferencia": "Diferencia (Realizados - Proy.)",
            "cumplimiento_pct": "% Cumplimiento",
        }
    )
    st.dataframe(df_cead_show, use_container_width=True, hide_index=True)

with tab_t_prog:
    df_prog_show = df_prog[
        ["codigo_real_snies", "pro_descripcion", "proy_zon", "creditos", "diferencia", "cumplimiento_pct"]
    ].rename(
        columns={
            "codigo_real_snies": "Código SNIES (codigo_real_snies)",
            "pro_descripcion": "Programa Descripción (pro_descripcion)",
            "proy_zon": "Créditos Proyectados (proy_zon)",
            "creditos": "Créditos Realizados (creditos)",
            "diferencia": "Diferencia (Realizados - Proy.)",
            "cumplimiento_pct": "% Cumplimiento",
        }
    )
    st.dataframe(df_prog_show, use_container_width=True, hide_index=True)

with tab_t_cruce:
    df_det_show = resumen["df_detalle"].rename(
        columns={
            "codigo_real_snies": "Código SNIES",
            "pro_descripcion": "Programa (pro_descripcion)",
            "nombrecead": "CEAD (nombrecead)",
            "proy_zon": "Proyectado (proy_zon)",
            "creditos": "Realizado (creditos)",
            "diferencia": "Diferencia",
            "cumplimiento_pct": "% Cumplimiento",
        }
    )
    st.dataframe(df_det_show, use_container_width=True, hide_index=True)


st.divider()

# =============================================================================
# 6. CHAT ANALÍTICO DE PROYECCIÓN DE CRÉDITOS ECISA (ACTUALIZABLE POR ADMIN)
# =============================================================================
st.markdown("### 🤖 3. Chat Analítico de Proyección de Créditos ECISA")
st.caption(
    "Consulta y genera análisis automáticos sobre las gráficas actuales de **Proyección vs Ejecución de Créditos** "
    "(CEADs, programas, códigos SNIES, brechas y planes de acción). "
    "El administrador puede actualizar las notas de contexto, directrices y umbrales del chat en cualquier momento."
)

if "chat_creditos_historial" not in st.session_state:
    st.session_state["chat_creditos_historial"] = []
if "chat_gemini_key_sesion" not in st.session_state:
    st.session_state["chat_gemini_key_sesion"] = ""

analisis_oficial_actual = str(config_chat.get("analisis_publicado") or "").strip()
if analisis_oficial_actual:
    with st.expander("📌 Análisis Ejecutivo Oficial Fijado (incluido en el PDF y la Presentación)", expanded=False):
        st.markdown(analisis_oficial_actual)
        if config_chat.get("fecha_actualizacion"):
            st.caption(f"Última actualización: `{config_chat.get('fecha_actualizacion')}`")

# Panel de actualización exclusivo para Administrador
if usuario_es_admin:
    with st.expander("⚙️ Actualizar Configuración, Contexto e IA del Chat (Solo Admin)", expanded=False):
        api_key_detectada = obtener_api_key_gemini(st.session_state.get("chat_gemini_key_sesion"))
        if api_key_detectada:
            st.success(f"🟢 **Motor IA Activo:** Gemini API (`{config_chat.get('modelo_ia', 'gemini-2.5-flash')}`) + respaldo analítico local.")
        else:
            st.info(
                "🔵 **Modo actual:** Motor Analítico Local ECISA (100% gratuito, cifras exactas de las gráficas). "
                "Opcionalmente agrega `GEMINI_API_KEY` en `.streamlit/secrets.toml` o abajo en esta sesión para activar respuestas con Gemini IA."
            )

        with st.form("form_config_chat_ecisa"):
            inp_notas_ctx = st.text_area(
                "📝 Notas de Contexto / Coyuntura del Periodo (el chat usará esto en todos los análisis)",
                value=str(config_chat.get("notas_contexto") or ""),
                height=90,
            )
            inp_instr_sys = st.text_area(
                "🧭 Directrices / Instrucciones del Analista",
                value=str(config_chat.get("instrucciones_sistema") or ""),
                height=90,
            )
            cc1, cc2, cc3 = st.columns([1, 1, 1.3])
            with cc1:
                inp_u_crit = st.number_input(
                    "🔴 Umbral Crítico (%)",
                    min_value=10.0,
                    max_value=99.0,
                    value=float(config_chat.get("umbral_critico", 80.0)),
                    step=1.0,
                )
            with cc2:
                inp_u_meta = st.number_input(
                    "🟢 Umbral Meta (%)",
                    min_value=50.0,
                    max_value=200.0,
                    value=float(config_chat.get("umbral_meta", 100.0)),
                    step=1.0,
                )
            with cc3:
                modelos_disp = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-pro"]
                mod_cur = str(config_chat.get("modelo_ia") or "gemini-2.5-flash")
                if mod_cur not in modelos_disp:
                    modelos_disp = [mod_cur] + modelos_disp
                inp_modelo = st.selectbox("🤖 Modelo Gemini (cuando hay API Key)", options=modelos_disp, index=modelos_disp.index(mod_cur))

            inp_key_sesion = st.text_input(
                "🔑 GEMINI_API_KEY temporal de sesión (Opcional — no se guarda en BD)",
                value=st.session_state.get("chat_gemini_key_sesion", ""),
                type="password",
                placeholder="Déjalo vacío si ya está en secrets.toml o si prefieres el Motor Analítico Local",
            )
            btn_guardar_cfg = st.form_submit_button("💾 Guardar y Actualizar Chat ECISA", type="primary", use_container_width=True)

        if btn_guardar_cfg:
            st.session_state["chat_gemini_key_sesion"] = inp_key_sesion.strip()
            ok_cfg, msg_cfg = guardar_config_chat_ecisa(
                {
                    "notas_contexto": inp_notas_ctx.strip(),
                    "instrucciones_sistema": inp_instr_sys.strip(),
                    "umbral_critico": float(inp_u_crit),
                    "umbral_meta": float(inp_u_meta),
                    "modelo_ia": inp_modelo,
                    "actualizado_por": str(st.session_state.get("usuario_login") or "admin"),
                }
            )
            if ok_cfg:
                st.success(f"✅ {msg_cfg}")
                st.rerun()
            else:
                st.error(f"❌ {msg_cfg}")

# Botones rápidos de análisis de gráficas
st.markdown("**⚡ Consultas rápidas sobre las gráficas actuales:**")
cols_q = st.columns(len(PREGUNTAS_RAPIDAS_ECISA))
pregunta_disparada = None
for idx_q, txt_q in enumerate(PREGUNTAS_RAPIDAS_ECISA):
    etq_corta = [
        "🏛️ Analizar CEADs",
        "📚 Déficit Programas",
        "🏆 Quiénes superan 100%",
        "📊 Resumen Ejecutivo",
        "🧭 Plan de Acción",
    ][idx_q]
    with cols_q[idx_q]:
        if st.button(etq_corta, key=f"btn_quick_chat_{idx_q}", use_container_width=True):
            pregunta_disparada = txt_q

# Mostrar historial de conversación
for idx_m, msg in enumerate(st.session_state["chat_creditos_historial"]):
    rol_m = msg.get("role", "assistant")
    with st.chat_message("user" if rol_m == "user" else "assistant"):
        if rol_m != "user" and msg.get("modo"):
            st.caption(f"⚙️ Generado por: **{msg['modo']}**")
        st.markdown(msg.get("content", ""))
        if msg.get("figura") is not None:
            st.plotly_chart(msg["figura"], use_container_width=True, key=f"chat_fig_{idx_m}")

# Acciones sobre el historial (Fijar análisis oficial + Limpiar)
if st.session_state["chat_creditos_historial"]:
    c_act1, c_act2, c_act3 = st.columns([1.8, 1.2, 1.5])
    ultimas_resp = [m for m in st.session_state["chat_creditos_historial"] if m.get("role") == "assistant"]
    if usuario_es_admin and ultimas_resp:
        with c_act1:
            if st.button("📌 Fijar última respuesta como Análisis Oficial (PDF y Presentación)", type="primary", use_container_width=True):
                ok_fij, msg_fij = fijar_analisis_oficial_ecisa(
                    ultimas_resp[-1].get("content", ""),
                    usuario=str(st.session_state.get("usuario_login") or "admin"),
                )
                if ok_fij:
                    st.success(f"✅ {msg_fij}")
                    st.rerun()
                else:
                    st.error(f"❌ {msg_fij}")
    with c_act2:
        if st.button("🗑️ Limpiar conversación", use_container_width=True):
            st.session_state["chat_creditos_historial"] = []
            st.rerun()

# Caja de entrada libre del chat
pregunta_usuario = st.chat_input(
    "Escribe tu consulta sobre las gráficas de Proyección de Créditos ECISA (ej: '¿Cómo va JAG?' o 'Analiza la brecha por programa')..."
)
pregunta_final = pregunta_disparada or pregunta_usuario

if pregunta_final:
    st.session_state["chat_creditos_historial"].append({"role": "user", "content": pregunta_final})
    with st.spinner("Analizando gráficas y datos actuales de Proyección de Créditos ECISA..."):
        resp_chat = responder_chat_creditos_ecisa(
            pregunta=pregunta_final,
            resumen=resumen,
            config=config_chat,
            historial=st.session_state["chat_creditos_historial"][:-1],
            api_key_override=st.session_state.get("chat_gemini_key_sesion"),
        )
    st.session_state["chat_creditos_historial"].append(
        {
            "role": "assistant",
            "content": resp_chat["texto"],
            "modo": resp_chat["modo"],
            "figura": resp_chat.get("figura"),
        }
    )
    st.rerun()

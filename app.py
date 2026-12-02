"""
Portal Principal - Sistema de Gestión Académica (Docentes, Matrículas y Homologaciones).
Muestra la bienvenida, verifica la conectividad con Supabase y el puente de Google Drive,
y facilita la navegación hacia los módulos de la aplicación.
"""

import importlib
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from src.db.client import probar_conexion_supabase, verificar_configuracion_supabase
import src.services.docentes_svc as _doc_svc
from src.services.drive_svc import verificar_configuracion_drive
import src.utils.auth as _auth_mod

importlib.reload(_auth_mod)
importlib.reload(_doc_svc)
es_admin = _auth_mod.es_admin
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login
navegar_a_modulo = _auth_mod.navegar_a_modulo

st.set_page_config(
    page_title="Sistema de Gestión Académica",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("inicio"):
    st.stop()

st.title("🎓 Sistema de Gestión Académica")
st.subheader("Plataforma Integral de Docentes, Matrículas y Homologaciones")

st.markdown(
    """
    Bienvenido al portal institucional de gestión académica. Esta plataforma permite el registro y
    actualización de perfiles docentes con carga directa de evidencias y certificados hacia **Google Drive Institucional**,
    así como la generación de reportes ejecutivos y fichas individuales en formato **PDF**.
    """
)

st.divider()

# =============================================================================
# PANEL DE DIAGNÓSTICO DE INFRAESTRUCTURA (SUPABASE + GOOGLE DRIVE BRIDGE)
# =============================================================================
st.markdown("### 🔌 Estado de Conexión e Infraestructura")

col_db, col_drive = st.columns(2)

with col_db:
    st.markdown("#### 🗄️ Base de Datos (Supabase / PostgreSQL)")
    ok_cfg_db, msg_cfg_db = verificar_configuracion_supabase()
    if ok_cfg_db:
        ok_conn_db, msg_conn_db = probar_conexion_supabase()
        if ok_conn_db:
            st.success(f"**Conectado:** {msg_conn_db}")
        else:
            st.warning(f"**Configurado con advertencia:** {msg_conn_db}")
    else:
        st.error(f"**Pendiente de configuración:** {msg_cfg_db}")
        st.caption(
            "Copia `.streamlit/secrets.toml.example` a `.streamlit/secrets.toml` y agrega `SUPABASE_URL` y `SUPABASE_KEY`."
        )

with col_drive:
    st.markdown("#### 📁 Puente de Soportes (Google Drive + Apps Script)")
    ok_drive, msg_drive = verificar_configuracion_drive()
    if ok_drive:
        st.success(f"**Listo para recibir soportes:** {msg_drive}")
    else:
        st.error(f"**Pendiente de configuración:** {msg_drive}")
        st.caption(
            "Publica `scripts/google_apps_script_bridge.gs` como Aplicación Web en tu Google Drive y configura `APPS_SCRIPT_URL` y `DRIVE_API_TOKEN`."
        )

st.divider()

# =============================================================================
# PANEL DE ALERTAS TEMPRANAS (ADMIN) O PROGRESO DE PERFIL (DOCENTE)
# =============================================================================
if ok_cfg_db:
    if es_admin():
        stats_alerta = _doc_svc.obtener_estadisticas_consolidadas(modo_criterio="estado_activo", filtro_periodo="Todos")
        tot_act = int(stats_alerta.get("total_docentes", 0))
        if tot_act > 0:
            with st.container(border=True):
                st.markdown("#### 🚨 Alertas de Seguimiento — Planta Docente Activa (`A`)")
                al1, al2, al3, al4 = st.columns([1.1, 1.1, 1.1, 1.2])
                al1.metric(
                    "🌐 Sin Soporte Inglés Drive",
                    int(stats_alerta.get("docentes_sin_soporte_ingles", 0)),
                    delta=f"de {tot_act} activos",
                    delta_color="off",
                )
                al2.metric(
                    "🚀 Sin Aportes Registrados",
                    int(stats_alerta.get("docentes_sin_aportes", 0)),
                    delta=f"de {tot_act} activos",
                    delta_color="off",
                )
                al3.metric(
                    "📜 Sin Diplomados / MOOC",
                    int(stats_alerta.get("docentes_sin_diplomados_mooc", 0)),
                    delta=f"de {tot_act} activos",
                    delta_color="off",
                )
                with al4:
                    st.write("")
                    if st.button("⚠️ Ver Pendientes y Correos", type="primary", use_container_width=True):
                        navegar_a_modulo("2_panel")
    else:
        doc_ses = st.session_state.get("docente_autenticado")
        if doc_ses and doc_ses.get("id"):
            did_ses = doc_ses["id"]
            est_ses = _doc_svc.consolidar_estudios_docente(doc_ses, _doc_svc.obtener_estudios_docente(did_ses))
            dip_ses = _doc_svc.obtener_diplomados_mooc_docente(did_ses)
            apo_ses = _doc_svc.obtener_aportes_docente(did_ses)
            prog_ses = _doc_svc.calcular_progreso_perfil_docente(doc_ses, est_ses, dip_ses, apo_ses)
            pct_s = int(prog_ses["porcentaje"])
            with st.container(border=True):
                cp1, cp2 = st.columns([2.5, 1.2])
                with cp1:
                    st.markdown(f"#### 🎯 Progreso de tu Perfil Docente: **{pct_s}% completado**")
                    st.progress(pct_s / 100.0)
                    if prog_ses["faltantes"]:
                        st.caption(f"⏳ Pendiente por diligenciar: **{', '.join(prog_ses['faltantes'])}**")
                    else:
                        st.caption("🏆 ¡Tu perfil institucional está 100% completo!")
                with cp2:
                    st.write("")
                    if st.button("📝 Completar mi Perfil", type="primary", use_container_width=True):
                        navegar_a_modulo("1_registro")

# =============================================================================
# TARJETAS DE MÓDULOS Y ACCESO RÁPIDO
# =============================================================================
st.markdown("### 🧭 Módulos del Sistema")

c1, c2, c3, c4 = st.columns(4)

with c1:
    with st.container(border=True):
        st.markdown("#### 👨‍🏫 1. Registro Docente")
        st.caption("Fase 1 (Activo)")
        st.write(
            "Búsqueda de docentes, resoluciones UNAD, actualización de nivel de inglés (MCER), "
            "títulos universitarios, **diplomados y cursos MOOC** y aportes con soporte Drive/enlace."
        )
        if st.button("📝 Ir a Registro Docente", use_container_width=True):
            navegar_a_modulo("1_registro")

with c2:
    with st.container(border=True):
        st.markdown("#### 📊 2. Panel y PDF")
        st.caption("Fase 1 (Activo)")
        st.write(
            "Indicadores gerenciales de docentes, filtros por centro, programa y nivel de inglés, "
            "consulta de soportes en Drive y descarga de PDF."
        )
        if st.button("📄 Ir a Panel Docente", use_container_width=True):
            navegar_a_modulo("2_panel")

with c3:
    with st.container(border=True):
        st.markdown("#### 📈 3. Matrículas + Chat IA")
        st.caption("Fase 2 (Activo - 15.473 actas + Chat)")
        st.write(
            "Analítica comparativa de Actas de Matrícula 2025 y 2026 por periodo, centro, "
            "programa, condición, estrato y **Chat Analítico de Matrículas**."
        )
        if st.button("🗂️ Ir a Matrículas 2025-2026", use_container_width=True):
            navegar_a_modulo("3_matriculas")

with c4:
    with st.container(border=True):
        st.markdown("#### 🔄 4. Homologaciones")
        st.caption("Fase 3 (Activo - 112 estudios ZCBC)")
        st.write(
            "Seguimiento de homologaciones y tiempos de respuesta por actor (Líder, Tutor, Programa), "
            "Centro Regional y Tipo (`int`, `egr`, `ext`)."
        )
        if st.button("⚖️ Ver Homologaciones", use_container_width=True):
            navegar_a_modulo("4_homologaciones")

c5, c6, c7 = st.columns(3)

with c5:
    with st.container(border=True):
        st.markdown("#### 🎯 5. Créditos ECISA + Chat IA")
        st.caption("Actualizado (Proyectado vs 2026 + Chat Analítico)")
        st.write(
            "Comparativo de créditos proyectados (`proy_zon`) vs realizados (`creditos`) en 2026 "
            "con gráficas por programa/CEAD y **Chat Analítico actualizable por el Admin**."
        )
        if st.button("🎯 Ir a Créditos 2026", use_container_width=True):
            navegar_a_modulo("5_creditos")

with c6:
    with st.container(border=True):
        st.markdown("#### 🏆 6. Tablero de Aportes")
        st.caption("Nuevo (Control por Docente)")
        st.write(
            "Tablero de control de aportes de cada docente por categoría, subcategoría, fecha, "
            "beneficiarios, colaboradores, cobertura de planta y descarga PDF/CSV."
        )
        if st.button("🏆 Ir a Tablero de Aportes", use_container_width=True):
            navegar_a_modulo("6_tablero_aportes")

with c7:
    with st.container(border=True):
        st.markdown("#### 📽️ 7. Presentación Ejecutiva")
        st.caption("Nuevo (Resumen Integral + PDF Horizontal)")
        st.write(
            "Presentación interactiva por diapositivas con el resumen de todo el aplicativo "
            "y descarga directa a **PDF formato presentación horizontal**."
        )
        if st.button("📽️ Abrir Presentación Ejecutiva", use_container_width=True):
            navegar_a_modulo("7_presentacion")

st.divider()
st.caption(
    "Arquitectura optimizada para Streamlit Community Cloud (límite 1 GB RAM), "
    "Supabase PostgreSQL y Google Drive Institucional (archivos PDF/PNG/JPG máx. 5 MB)."
)

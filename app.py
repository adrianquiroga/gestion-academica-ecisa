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

import pandas as pd
import streamlit as st
from src.db.client import probar_conexion_supabase, verificar_configuracion_supabase
import src.services.backup_svc as _backup_svc
import src.services.docentes_svc as _doc_svc
from src.services.drive_svc import verificar_configuracion_drive
import src.utils.auth as _auth_mod

importlib.reload(_auth_mod)
importlib.reload(_doc_svc)
importlib.reload(_backup_svc)
es_admin = _auth_mod.es_admin
puede_consultar_todo = _auth_mod.puede_consultar_todo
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
    if puede_consultar_todo():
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
# RESPALDO Y RESTAURACIÓN DE BASE DE DATOS (SOLO ADMINISTRADOR)
# =============================================================================
if ok_cfg_db and es_admin():
    def _formatear_tamano_backup(num_bytes: int) -> str:
        if num_bytes < 1024:
            return f"{num_bytes} B"
        if num_bytes < 1024 * 1024:
            return f"{num_bytes / 1024:.1f} KB"
        return f"{num_bytes / (1024 * 1024):.2f} MB"

    def _ejecutar_generacion_backup(
        formato_sel: str,
        tablas_sel: list,
        incluir_hashes: bool,
        incluir_locales: bool,
    ) -> None:
        barra = st.progress(0.0, text="Iniciando extracción de la base de datos...")
        try:
            def _actualizar_progreso(valor: float, texto: str) -> None:
                barra.progress(min(max(float(valor), 0.0), 1.0), text=texto)

            contenido, nombre_arch, mime_tipo, info_res = _backup_svc.generar_paquete_backup(
                formato=formato_sel,
                tablas_seleccionadas=tablas_sel,
                incluir_hashes_clave=incluir_hashes,
                incluir_respaldos_locales=incluir_locales,
                progress_callback=_actualizar_progreso,
            )
            st.session_state["backup_bd_generado"] = {
                "bytes": contenido,
                "nombre_archivo": nombre_arch,
                "mime": mime_tipo,
                "info": info_res,
            }
            barra.empty()
        except Exception as exc:
            barra.empty()
            st.error(f"❌ No se pudo generar el backup de la base de datos: {exc}")

    with st.container(border=True):
        st.markdown("#### 💾 Respaldo y Restauración de Base de Datos (Solo Administrador)")
        st.caption(
            "Gestiona copias de seguridad completas de las tablas de Supabase (`docentes`, `estudios`, "
            "`diplomados/MOOC`, `aportes`, `matrículas`, `homologaciones`, `créditos ECISA` y `configuración de chats`). "
            "Nunca incluye credenciales ni `secrets.toml`."
        )

        tab_bkp_descargar, tab_bkp_restaurar = st.tabs(
            ["📦 Descargar Backup", "♻️ Restaurar desde Backup"]
        )

        # ---------------------------------------------------------------------
        # PESTAÑA 1: DESCARGAR BACKUP
        # ---------------------------------------------------------------------
        with tab_bkp_descargar:
            cb_info, cb_btn = st.columns([2.4, 1.3])
            with cb_info:
                st.write(
                    "Genera un respaldo descargable en un clic (`.zip` con SQL, JSON, CSV y esquema) "
                    "o personaliza el formato y las tablas desde las opciones avanzadas."
                )
            with cb_btn:
                if st.button(
                    "📦 Generar Backup Completo (.zip)",
                    key="btn_backup_rapido_zip",
                    type="primary",
                    use_container_width=True,
                ):
                    _ejecutar_generacion_backup(
                        formato_sel="zip",
                        tablas_sel=[t["nombre"] for t in _backup_svc.TABLAS_BACKUP],
                        incluir_hashes=True,
                        incluir_locales=True,
                    )

            with st.expander(
                "⚙️ Opciones avanzadas (Formato SQL / JSON / Excel, selección de tablas y conteo previo)",
                expanded=False,
            ):
                c_cnt1, c_cnt2 = st.columns([2.2, 1.2])
                with c_cnt1:
                    st.caption(
                        "Puedes consultar el número actual de registros en cada tabla o personalizar "
                        "el formato y el alcance del backup antes de generarlo."
                    )
                with c_cnt2:
                    if st.button("🔍 Consultar conteo por tabla", key="btn_conteo_tablas_bd", use_container_width=True):
                        with st.spinner("Consultando conteos en Supabase..."):
                            st.session_state["backup_bd_conteos"] = _backup_svc.obtener_conteo_tablas_bd()

                conteos_previos = st.session_state.get("backup_bd_conteos")
                if conteos_previos:
                    df_cnt = pd.DataFrame(
                        [
                            {
                                "Tabla": r["tabla"],
                                "Módulo": r["modulo"],
                                "Registros": int(r["registros"]),
                                "Estado": "✅ OK" if r["estado"] == "ok" else f"⚠️ {r['detalle']}",
                            }
                            for r in conteos_previos
                        ]
                    )
                    total_prev = int(df_cnt["Registros"].sum()) if not df_cnt.empty else 0
                    st.caption(f"Total estimado actual en base de datos: **{total_prev:,} registros**.".replace(",", "."))
                    st.dataframe(df_cnt, use_container_width=True, hide_index=True)

                col_fmt, col_opts = st.columns([1.4, 1.6])
                with col_fmt:
                    formato_custom = st.selectbox(
                        "Formato de descarga:",
                        options=list(_backup_svc.FORMATOS_BACKUP.keys()),
                        format_func=lambda k: _backup_svc.FORMATOS_BACKUP[k]["etiqueta"],
                        key="sel_formato_backup_bd",
                    )
                    incluir_hashes_custom = st.checkbox(
                        "Incluir `password_hash` de docentes (necesario para restauración completa)",
                        value=True,
                        key="chk_backup_hashes",
                    )
                    incluir_locales_custom = st.checkbox(
                        "Incluir cachés JSON locales del aplicativo (sin secretos ni API keys)",
                        value=True,
                        key="chk_backup_locales",
                    )
                with col_opts:
                    todas_tablas = [t["nombre"] for t in _backup_svc.TABLAS_BACKUP]
                    tablas_custom = st.multiselect(
                        "Tablas a respaldar:",
                        options=todas_tablas,
                        default=todas_tablas,
                        format_func=lambda n: f"{n} — {_backup_svc.MAPA_TABLAS_BACKUP[n]['etiqueta']}",
                        key="ms_tablas_backup_bd",
                    )

                if st.button(
                    "🛠️ Generar Backup Personalizado",
                    key="btn_backup_personalizado",
                    use_container_width=True,
                    disabled=not tablas_custom,
                ):
                    _ejecutar_generacion_backup(
                        formato_sel=formato_custom,
                        tablas_sel=tablas_custom,
                        incluir_hashes=incluir_hashes_custom,
                        incluir_locales=incluir_locales_custom,
                    )

            backup_listo = st.session_state.get("backup_bd_generado")
            if backup_listo:
                info_b = backup_listo["info"]
                meta_b = info_b["metadata"]
                resumen_b = info_b["resumen_tablas"]
                tamano_txt = _formatear_tamano_backup(int(info_b.get("tamano_bytes", 0)))

                st.divider()
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("🗂️ Tablas", int(meta_b.get("total_tablas", 0)))
                m2.metric("📄 Registros", f"{int(meta_b.get('total_registros', 0)):,}".replace(",", "."))
                m3.metric("⚖️ Tamaño", tamano_txt)
                m4.metric("🕒 Fecha Corte", str(meta_b.get("generado_en_local", ""))[-8:])

                cd1, cd2 = st.columns([2.4, 1.0])
                with cd1:
                    st.download_button(
                        label=f"⬇️ Descargar {backup_listo['nombre_archivo']} ({tamano_txt})",
                        data=backup_listo["bytes"],
                        file_name=backup_listo["nombre_archivo"],
                        mime=backup_listo["mime"],
                        type="primary",
                        use_container_width=True,
                        key="btn_descargar_backup_bd_final",
                    )
                with cd2:
                    if st.button("🗑️ Limpiar de memoria", key="btn_limpiar_backup_bd", use_container_width=True):
                        st.session_state["backup_bd_generado"] = None
                        st.rerun()

                advertencias_b = [r for r in resumen_b if r.get("estado") != "ok"]
                if advertencias_b:
                    st.warning(
                        "Algunas tablas reportaron advertencias durante la exportación: "
                        + ", ".join(f"`{r['tabla']}` ({r.get('error')})" for r in advertencias_b)
                    )

                with st.expander("📋 Ver detalle de tablas incluidas en este backup", expanded=False):
                    df_res_b = pd.DataFrame(
                        [
                            {
                                "Tabla": r["tabla"],
                                "Descripción": r["etiqueta"],
                                "Registros": int(r["registros"]),
                                "Estado": "✅ Respaldada" if r["estado"] == "ok" else f"⚠️ {r.get('error', 'Advertencia')}",
                            }
                            for r in resumen_b
                        ]
                    )
                    st.dataframe(df_res_b, use_container_width=True, hide_index=True)

        # ---------------------------------------------------------------------
        # PESTAÑA 2: RESTAURAR DESDE BACKUP (.ZIP O .JSON)
        # ---------------------------------------------------------------------
        with tab_bkp_restaurar:
            st.info(
                "💡 **Recomendación previa:** antes de restaurar, descarga un backup actual desde la pestaña "
                "**📦 Descargar Backup** como punto de recuperación. Aquí puedes restaurar archivos **`.zip`** o **`.json`** "
                "generados por esta aplicación *(los archivos `.sql` se ejecutan directamente en Supabase -> SQL Editor)*."
            )

            archivo_restore = st.file_uploader(
                "Sube un archivo de respaldo (`.zip` o `.json`)",
                type=["zip", "json"],
                key="uploader_backup_restaurar",
            )

            if archivo_restore is not None:
                firma_archivo = (archivo_restore.name, archivo_restore.size)
                if st.session_state.get("backup_restore_firma") != firma_archivo:
                    try:
                        datos_prev = _backup_svc.cargar_archivo_backup(
                            archivo_restore.getvalue(),
                            archivo_restore.name,
                        )
                        st.session_state["backup_restore_preview"] = datos_prev
                        st.session_state["backup_restore_firma"] = firma_archivo
                        st.session_state["backup_restore_resultado"] = None
                    except Exception as exc:
                        st.session_state["backup_restore_preview"] = None
                        st.session_state["backup_restore_firma"] = None
                        st.error(f"❌ El archivo no es un backup válido: {exc}")
            else:
                st.session_state["backup_restore_preview"] = None
                st.session_state["backup_restore_firma"] = None

            preview_restore = st.session_state.get("backup_restore_preview")
            if preview_restore:
                meta_r = preview_restore["metadata"]
                resumen_r = preview_restore["resumen_tablas"]
                locales_r = preview_restore.get("respaldos_locales") or {}
                advertencias_r = preview_restore.get("advertencias") or []

                mr1, mr2, mr3, mr4 = st.columns(4)
                mr1.metric("📁 Formato", preview_restore["tipo_archivo"].upper())
                mr2.metric("🗂️ Tablas en Backup", int(meta_r.get("total_tablas", 0)))
                mr3.metric("📄 Registros", f"{int(meta_r.get('total_registros', 0)):,}".replace(",", "."))
                mr4.metric("🕒 Fecha del Backup", str(meta_r.get("generado_en_local", "N/D")))

                for adv in advertencias_r:
                    st.warning(f"⚠️ {adv}")

                df_prev_r = pd.DataFrame(
                    [
                        {
                            "Tabla": r["tabla"],
                            "Descripción": r["etiqueta"],
                            "Módulo": r["modulo"],
                            "Registros en Backup": int(r["registros"]),
                        }
                        for r in resumen_r
                    ]
                )
                st.dataframe(df_prev_r, use_container_width=True, hide_index=True)

                cr_modo, cr_tablas = st.columns([1.4, 1.6])
                with cr_modo:
                    modo_restore_sel = st.radio(
                        "Modo de restauración:",
                        options=list(_backup_svc.MODOS_RESTAURACION.keys()),
                        format_func=lambda k: _backup_svc.MODOS_RESTAURACION[k]["etiqueta"],
                        key="radio_modo_restauracion_bd",
                    )
                    st.caption(_backup_svc.MODOS_RESTAURACION[modo_restore_sel]["descripcion"])

                    restaurar_locales_sel = False
                    if locales_r:
                        restaurar_locales_sel = st.checkbox(
                            f"Restaurar también {len(locales_r)} archivo(s) de caché JSON local (sin credenciales)",
                            value=False,
                            key="chk_restaurar_locales_bd",
                        )

                with cr_tablas:
                    tablas_en_archivo = [r["tabla"] for r in resumen_r]
                    tablas_restore_sel = st.multiselect(
                        "Tablas a restaurar:",
                        options=tablas_en_archivo,
                        default=tablas_en_archivo,
                        format_func=lambda n: f"{n} ({len(preview_restore['tablas'].get(n, []))} reg.)",
                        key="ms_tablas_restauracion_bd",
                    )

                if modo_restore_sel == "reemplazar" and "docentes" in tablas_restore_sel:
                    hijas_faltantes = [
                        h for h in _backup_svc.TABLAS_HIJAS_DOCENTES if h not in tablas_restore_sel
                    ]
                    if hijas_faltantes:
                        st.warning(
                            "⚠️ **Atención de integridad referencial (`ON DELETE CASCADE`):** al vaciar `docentes` "
                            "en modo Reemplazo Total, PostgreSQL eliminará automáticamente los registros dependientes "
                            f"en {', '.join(f'`{h}`' for h in hijas_faltantes)}. Selecciona también esas tablas si deseas restaurarlas."
                        )

                st.divider()
                conf_chk = st.checkbox(
                    "Confirmo que revisé la vista previa y autorizo restaurar las tablas seleccionadas en Supabase.",
                    value=False,
                    key="chk_confirmar_restauracion_bd",
                )
                conf_texto_ok = True
                if modo_restore_sel == "reemplazar":
                    txt_conf = st.text_input(
                        "Para confirmar el **Reemplazo Total** (borrado + carga), escribe exactamente `RESTAURAR`:",
                        value="",
                        key="inp_confirmar_reemplazo_bd",
                    )
                    conf_texto_ok = txt_conf.strip().upper() == "RESTAURAR"

                puede_restaurar = bool(tablas_restore_sel and conf_chk and conf_texto_ok)
                if st.button(
                    "♻️ Ejecutar Restauración en Base de Datos",
                    key="btn_ejecutar_restauracion_bd",
                    type="primary",
                    use_container_width=True,
                    disabled=not puede_restaurar,
                ):
                    barra_r = st.progress(0.0, text="Iniciando restauración en Supabase...")
                    try:
                        def _prog_restore(valor: float, texto: str) -> None:
                            barra_r.progress(min(max(float(valor), 0.0), 1.0), text=texto)

                        res_restore = _backup_svc.restaurar_backup_bd(
                            datos_cargados=preview_restore,
                            tablas_seleccionadas=tablas_restore_sel,
                            modo=modo_restore_sel,
                            restaurar_respaldos_locales=restaurar_locales_sel,
                            progress_callback=_prog_restore,
                        )
                        barra_r.empty()
                        st.session_state["backup_restore_resultado"] = res_restore
                        st.session_state["backup_bd_conteos"] = None
                        st.cache_data.clear()
                    except Exception as exc:
                        barra_r.empty()
                        st.error(f"❌ Error durante la restauración: {exc}")

            res_restore_ult = st.session_state.get("backup_restore_resultado")
            if res_restore_ult:
                st.divider()
                if res_restore_ult.get("ok"):
                    st.success(
                        f"✅ Restauración completada ({res_restore_ult['tablas_ok']} tabla(s), "
                        f"{int(res_restore_ult['total_procesados']):,} registros procesados). Cachés actualizados.".replace(",", ".")
                    )
                else:
                    st.warning(
                        f"⚠️ Restauración finalizada con advertencias: {res_restore_ult['tablas_ok']} tabla(s) OK, "
                        f"{res_restore_ult['tablas_con_error']} con error."
                    )

                df_det_r = pd.DataFrame(
                    [
                        {
                            "Tabla": d["tabla"],
                            "Registros en Backup": int(d["registros_backup"]),
                            "Procesados": int(d["procesados"]),
                            "Estado": "✅ Restaurada" if d["estado"] == "ok" else f"❌ {d.get('error', 'Error')}",
                        }
                        for d in res_restore_ult.get("detalle_tablas", [])
                    ]
                )
                st.dataframe(df_det_r, use_container_width=True, hide_index=True)

                locs_rest = res_restore_ult.get("archivos_locales_restaurados") or []
                if locs_rest:
                    st.caption(f"📁 Cachés JSON locales restaurados: {', '.join(f'`{x}`' for x in locs_rest)}")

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

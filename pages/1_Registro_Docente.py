"""
Módulo 1 (Fase 1 - MVP): Registro, Actualización e Importación de Resoluciones Docentes.
Adaptado para manejar todos los campos de `Resoluciones Docentes.xlsx` (UNAD):
1. Importación con 1 clic desde `Resoluciones Docentes.xlsx` (sincroniza los 101+ docentes y desglosa sus títulos).
2. Búsqueda de docente por documento, correo institucional o nombre.
3. Edición de datos personales, contacto, nivel de inglés (con certificado en Google Drive) y datos de Resolución/Vinculación.
4. Gestión dinámica de títulos académicos (`docente_estudios`) y aportes (`docente_aportes`) con soportes en Drive.
"""

from datetime import date, datetime
import importlib
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from src.db.client import verificar_configuracion_supabase
import src.services.docentes_svc as _doc_svc
import src.services.drive_svc as _drive_svc
from src.services.pdf_svc import generar_pdf_ficha_docente
import src.utils.auth as _auth_mod

importlib.reload(_doc_svc)
importlib.reload(_drive_svc)
importlib.reload(_auth_mod)

FOLDER_ID_SOPORTES_APORTES = _drive_svc.FOLDER_ID_SOPORTES_APORTES
FOLDER_ID_SOPORTES_INGLES = _drive_svc.FOLDER_ID_SOPORTES_INGLES
URL_CARPETA_DRIVE_APORTES = _drive_svc.URL_CARPETA_DRIVE_APORTES
subir_soporte_drive = _drive_svc.subir_soporte_drive
validar_archivo_soporte = _drive_svc.validar_archivo_soporte

CARPETA_DRIVE_SOPORTES_INGLES_URL = _doc_svc.CARPETA_DRIVE_SOPORTES_INGLES_URL
CATEGORIAS_APORTE = _doc_svc.CATEGORIAS_APORTE
SUBCATEGORIAS_APORTE = _doc_svc.SUBCATEGORIAS_APORTE
ESTADOS_DOCENTE = _doc_svc.ESTADOS_DOCENTE
MODALIDADES_VINCULACION = _doc_svc.MODALIDADES_VINCULACION
NIVELES_FORMACION = _doc_svc.NIVELES_FORMACION
NIVELES_FORMACION_MAXIMO = _doc_svc.NIVELES_FORMACION_MAXIMO
NIVELES_INGLES = _doc_svc.NIVELES_INGLES
TIPOS_DIPLOMADO_MOOC = _doc_svc.TIPOS_DIPLOMADO_MOOC
RUTA_EXCEL_INGLES_RESPUESTAS_DEFECTO = _doc_svc.RUTA_EXCEL_INGLES_RESPUESTAS_DEFECTO
RUTA_EXCEL_RESOLUCIONES_DEFECTO = _doc_svc.RUTA_EXCEL_RESOLUCIONES_DEFECTO
actualizar_aporte_docente = _doc_svc.actualizar_aporte_docente
actualizar_diplomado_mooc_docente = _doc_svc.actualizar_diplomado_mooc_docente
agregar_aporte_docente = _doc_svc.agregar_aporte_docente
agregar_diplomado_mooc_docente = _doc_svc.agregar_diplomado_mooc_docente
agregar_estudio_docente = _doc_svc.agregar_estudio_docente
actualizar_estados_por_fecha_termina = _doc_svc.actualizar_estados_por_fecha_termina
buscar_docente = _doc_svc.buscar_docente
calcular_progreso_perfil_docente = _doc_svc.calcular_progreso_perfil_docente
eliminar_aporte_docente = _doc_svc.eliminar_aporte_docente
eliminar_diplomado_mooc_docente = _doc_svc.eliminar_diplomado_mooc_docente
eliminar_estudio_docente = _doc_svc.eliminar_estudio_docente
etiqueta_estado_docente = _doc_svc.etiqueta_estado_docente
etiqueta_titulo_aporte = _doc_svc.etiqueta_titulo_aporte
etiqueta_vigencia_contrato = _doc_svc.etiqueta_vigencia_contrato
formatear_colaboradores = _doc_svc.formatear_colaboradores
guardar_o_actualizar_docente = _doc_svc.guardar_o_actualizar_docente
importar_resoluciones_excel_a_supabase = _doc_svc.importar_resoluciones_excel_a_supabase
importar_respuestas_ingles_a_supabase = _doc_svc.importar_respuestas_ingles_a_supabase
listar_catalogo_docentes_activos = _doc_svc.listar_catalogo_docentes_activos
normalizar_estado_docente = _doc_svc.normalizar_estado_docente
consolidar_estudios_docente = _doc_svc.consolidar_estudios_docente
obtener_aportes_docente = _doc_svc.obtener_aportes_docente
obtener_diplomados_mooc_docente = _doc_svc.obtener_diplomados_mooc_docente
obtener_estado_efectivo_docente = _doc_svc.obtener_estado_efectivo_docente
obtener_estudios_docente = _doc_svc.obtener_estudios_docente
parsear_colaboradores = _doc_svc.parsear_colaboradores
previsualizar_excel_local = _doc_svc.previsualizar_excel_local
validar_url_soporte = _doc_svc.validar_url_soporte

cambiar_clave_docente = _auth_mod.cambiar_clave_docente
es_admin = _auth_mod.es_admin
es_consulta = _auth_mod.es_consulta
renderizar_barra_sesion_y_login = _auth_mod.renderizar_barra_sesion_y_login

st.set_page_config(
    page_title="Registro y Resoluciones Docentes",
    page_icon="👨‍🏫",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not renderizar_barra_sesion_y_login("1_registro"):
    st.stop()

st.title("👨‍🏫 Gestión de Perfil y Resoluciones Docentes")

usuario_es_admin = es_admin()
usuario_es_consulta = es_consulta()

if "busqueda_realizada" not in st.session_state:
    st.session_state["busqueda_realizada"] = False
if "criterio_ultimo" not in st.session_state:
    st.session_state["criterio_ultimo"] = ""

if usuario_es_admin:
    st.markdown(
        "**Modo Administrador (`admin`):** Puedes buscar y editar a cualquier docente por **documento, correo institucional o nombre**, "
        "o sincronizar la base de datos desde **`Resoluciones Docentes.xlsx`**."
    )
elif usuario_es_consulta:
    st.markdown(
        "**👁️ Modo Solo Consulta (`consulta`):** Puedes buscar y consultar la hoja de vida institucional de cualquier docente, "
        "ver sus títulos, diplomados/MOOC y aportes, y **descargar su Ficha PDF** en modo solo lectura (sin modificaciones)."
    )
else:
    st.markdown(
        "Bienvenido(a) a tu portal docente. Aquí puedes actualizar tu **nivel de inglés, adjuntar tus certificados en Google Drive**, "
        "registrar tus **títulos académicos, diplomados o cursos MOOC y aportes**, y **cambiar tu contraseña de acceso**."
    )

ok_db, msg_db = verificar_configuracion_supabase()
if not ok_db:
    st.error(f"⚠️ Base de datos no configurada: {msg_db}")
    st.stop()

# =============================================================================
# MODO SOLO CONSULTA (LECTURA SIN EDICIÓN NI ELIMINACIÓN)
# =============================================================================
if usuario_es_consulta:
    with st.container(border=True):
        st.markdown("#### 🔍 Buscar Perfil Docente (Solo Lectura)")
        col_c_in, col_c_btn, col_c_clr = st.columns([3, 1, 1])
        with col_c_in:
            crit_c = st.text_input(
                "Documento, correo institucional o nombre del docente",
                value=st.session_state.get("criterio_ultimo") or "",
                placeholder="Ej: 72142321, correo@unad.edu.co o nombre del docente",
                label_visibility="collapsed",
                key="inp_busq_doc_consulta",
            )
        with col_c_btn:
            btn_buscar_c = st.button("🔍 Buscar", type="primary", use_container_width=True, key="btn_busq_doc_consulta")
        with col_c_clr:
            btn_limpiar_c = st.button("🧹 Limpiar", use_container_width=True, key="btn_clr_doc_consulta")

        if btn_limpiar_c:
            st.session_state["docente_actual"] = None
            st.session_state["criterio_ultimo"] = ""
            st.rerun()

        if btn_buscar_c:
            st.session_state["criterio_ultimo"] = crit_c.strip()
            doc_enc, msg_enc = buscar_docente(crit_c)
            st.session_state["docente_actual"] = doc_enc
            if doc_enc:
                st.success(f"✅ {msg_enc}")
            else:
                st.info(f"ℹ️ {msg_enc}")

    doc_c = st.session_state.get("docente_actual")
    if not doc_c or not doc_c.get("id"):
        st.info("🔎 Busca un docente arriba por cédula, correo o nombre para consultar su ficha en modo solo lectura.")
        st.stop()

    doc_c_id = doc_c["id"]
    doc_c_num = doc_c.get("documento", "")
    est_c = consolidar_estudios_docente(doc_c, obtener_estudios_docente(doc_c_id))
    dip_c = obtener_diplomados_mooc_docente(doc_c_id)
    apo_c = obtener_aportes_docente(doc_c_id)
    prog_c = calcular_progreso_perfil_docente(doc_c, est_c, dip_c, apo_c)
    pct_c = int(prog_c["porcentaje"])

    with st.container(border=True):
        cp1, cp2 = st.columns([2.2, 1.8])
        with cp1:
            st.markdown(f"🎯 Progreso del perfil de **{doc_c.get('nombre_completo', 'Docente')}**: **{pct_c}% completado**")
            st.progress(pct_c / 100.0)
        with cp2:
            if prog_c["faltantes"]:
                st.warning(f"⏳ **Pendiente:** {', '.join(prog_c['faltantes'])}")
            else:
                st.success("🏆 **Perfil 100% completo**")
        st.caption(" &nbsp;|&nbsp; ".join(f"{'✅' if item['completo'] else '⬜'} {item['etiqueta']}" for item in prog_c["detalle"]))

    cr1, cr2 = st.columns([3.2, 1])
    with cr1:
        est_badge_c = etiqueta_estado_docente(obtener_estado_efectivo_docente(doc_c))
        st.success(
            f"**Docente:** {doc_c.get('nombre_completo')} (`{doc_c_num}`) | "
            f"**Estado:** `{est_badge_c}` | **Centro:** `{doc_c.get('centro_descripcion') or 'N/A'}` | "
            f"**Inglés:** `{doc_c.get('nivel_ingles') or 'Sin certificar'}` | "
            f"**Títulos:** `{len(est_c)}` | **Diplomados/MOOC:** `{len(dip_c)}` | **Aportes:** `{len(apo_c)}`"
        )
    with cr2:
        pdf_c_bytes = generar_pdf_ficha_docente(
            docente=doc_c,
            estudios=est_c,
            aportes=apo_c,
            diplomados_mooc=dip_c,
        )
        st.download_button(
            label="📄 Descargar Ficha en PDF",
            data=pdf_c_bytes,
            file_name=f"Ficha_Docente_{doc_c_num}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
            key="btn_dl_pdf_doc_consulta",
        )

    with st.container(border=True):
        st.markdown("#### 👤 Información General y Vinculación (Solo Lectura)")
        ci1, ci2, ci3 = st.columns(3)
        with ci1:
            st.markdown(f"**Documento:** `{doc_c_num}`")
            st.markdown(f"**Correo Institucional:** `{doc_c.get('correo_institucional') or 'N/D'}`")
            st.markdown(f"**Correo Personal:** `{doc_c.get('email_personal') or 'N/D'}`")
            st.markdown(f"**Teléfono:** `{doc_c.get('telefono') or 'N/D'}`")
            st.markdown(f"**Cumpleaños (MM-DD):** `{doc_c.get('cumpleanos_mes_dia') or 'N/D'}`")
        with ci2:
            st.markdown(f"**Nivel de Inglés:** `{doc_c.get('nivel_ingles') or 'Sin certificar'}`")
            st.markdown(f"**Detalle Inglés:** {doc_c.get('detalle_ingles_original') or 'N/D'}")
            st.markdown(f"**Nivel Formación Máx.:** `{doc_c.get('nivel_formacion_maximo') or 'N/D'}`")
            st.markdown(f"**Modalidad / Horas:** `{doc_c.get('modalidad') or 'N/D'}` ({doc_c.get('horas_vinculacion') or 0} h)")
            if doc_c.get("soporte_ingles_url"):
                st.link_button("🔗 Ver Soporte de Inglés", url=doc_c["soporte_ingles_url"], use_container_width=True)
        with ci3:
            st.markdown(f"**Periodo Académico:** `{doc_c.get('periodo_academico') or 'N/D'}`")
            st.markdown(f"**Centro / Zona:** `{doc_c.get('centro_descripcion') or 'N/D'}` / `{doc_c.get('zona_descripcion') or 'N/D'}`")
            st.markdown(f"**Programa:** {doc_c.get('programa_descripcion') or 'N/D'}")
            st.markdown(f"**Resolución:** `{doc_c.get('resolucion_numero') or 'S/N'}` ({doc_c.get('resolucion_fecha') or 'N/D'})")
            st.markdown(f"**Vigencia:** `{doc_c.get('fecha_inicio') or 'N/D'}` a `{doc_c.get('fecha_termina') or 'N/D'}`")

    t_c_est, t_c_dip, t_c_apo = st.tabs(
        [
            f"🎓 Formación Académica ({len(est_c)})",
            f"📜 Diplomados y Cursos MOOC ({len(dip_c)})",
            f"🚀 Aportes Académicos ({len(apo_c)})",
        ]
    )
    with t_c_est:
        if not est_c:
            st.info("Sin títulos registrados para este docente.")
        else:
            for e in est_c:
                with st.container(border=True):
                    st.markdown(f"**{e.get('nivel_formacion')}** — {e.get('titulo_obtenido')}")
                    st.caption(f"🏛️ {e.get('universidad')} | 📅 Año: {e.get('anio_graduacion') or 'N/A'}")
    with t_c_dip:
        if not dip_c:
            st.info("Sin diplomados ni cursos MOOC registrados para este docente.")
        else:
            for d in dip_c:
                with st.container(border=True):
                    st.markdown(f"**[{d.get('tipo', 'Diplomado')}]** {d.get('nombre')}")
                    st.caption(f"📅 Fecha: {d.get('fecha_realizacion') or 'N/A'}")
                    if d.get("soporte_url"):
                        st.link_button("📎 Ver Soporte", url=d["soporte_url"])
    with t_c_apo:
        if not apo_c:
            st.info("Sin aportes registrados para este docente.")
        else:
            for a in apo_c:
                with st.container(border=True):
                    sub = f" — {a.get('subcategoria')}" if a.get("subcategoria") else ""
                    tit = f": {a.get('titulo_aporte')}" if a.get("titulo_aporte") else ""
                    st.markdown(f"**{a.get('categoria')}{sub}**{tit}")
                    st.caption(
                        f"🗓️ Periodo: {a.get('periodo_academico') or 'N/D'} | "
                        f"📅 Fecha: {a.get('fecha_realizacion') or 'N/D'} | "
                        f"👥 Beneficiarios: {a.get('beneficiarios') if a.get('beneficiarios') is not None else 'N/D'}"
                    )
                    if a.get("descripcion"):
                        st.write(a["descripcion"])
                    if a.get("soporte_url"):
                        st.link_button("📎 Ver Evidencia / Soporte", url=a["soporte_url"])

    st.stop()

# Si el usuario autenticado es un docente, cargamos su propio perfil automáticamente
if not usuario_es_admin:
    doc_sesion = st.session_state.get("docente_autenticado")
    if doc_sesion:
        st.session_state["docente_actual"] = doc_sesion

    # Panel directo para que el docente cambie su contraseña en su propia pantalla
    with st.expander(
        "🔑 Cambiar mi Contraseña de Acceso (Inicialmente es tu número de cédula)",
        expanded=bool(st.session_state.get("forzar_cambio_clave")),
    ):
        c_pw1, c_pw2, c_pw3, c_pw_btn = st.columns([1.2, 1.2, 1.2, 1])
        with c_pw1:
            inp_pw_act = st.text_input("Contraseña Actual", type="password", key="pw_act_main")
        with c_pw2:
            inp_pw_nue = st.text_input("Nueva Contraseña", type="password", key="pw_nue_main")
        with c_pw3:
            inp_pw_con = st.text_input("Confirmar Nueva Contraseña", type="password", key="pw_con_main")
        with c_pw_btn:
            st.write("")
            if st.button("💾 Guardar Nueva Clave", type="primary", use_container_width=True):
                ok_pw, msg_pw = cambiar_clave_docente(
                    documento=str(st.session_state.get("usuario_login")),
                    clave_actual=inp_pw_act,
                    clave_nueva=inp_pw_nue,
                    clave_confirmacion=inp_pw_con,
                )
                if ok_pw:
                    st.success(msg_pw)
                else:
                    st.error(msg_pw)

# =============================================================================
# 0. PANEL DESPLEGABLE: IMPORTACIÓN / SINCRONIZACIÓN DE `Resoluciones Docentes.xlsx` (SOLO ADMIN)
# =============================================================================
if usuario_es_admin:
    with st.expander("📥 Importar / Sincronizar Base de Datos desde `Resoluciones Docentes.xlsx` (Solo Admin)", expanded=False):
        st.markdown(
            """
            Esta herramienta es compatible tanto con el **formato estándar de 24 columnas de nuevos periodos**:
            `#`, `PERIODO ACADEMICO`, `ESTADO ACEPTACION`, `DOCUMENTO`, `NOMBRES`, `MODALIDAD`, `NIVEL FORMACION`, `HORAS`,
            `ESCUELA CODIGO`, `ESCUELA DESCRIPCION`, `CENTRO DESCRIPCION`, `ZONA DESCRIPCION`, `FECHA INICIO`, `FECHA TERMINA`,
            `RESOLUCION NUMERO`, `RESOLUCION FECHA`, `SALARIO MENSUAL`, `TOTAL VINCULACION`, `PROGRAMA CODIGO`,
            `PROGRAMA DESCRIPCION`, `DOFE`, `NUEVO`, `ULTIMA VINCULACION`, `EMAIL PERSONAL`
            como con el formato extendido de 32 columnas:
            * **Preservación inteligente de perfil:** Si el archivo del nuevo periodo trae las **24 columnas de resolución**, el sistema actualiza todos los datos de contratación del nuevo periodo y **conserva intactos** el Correo Institucional, Teléfono, Cumpleaños, Nivel/Certificado de Inglés en Drive, Títulos Académicos y Aportes que el docente ya tenía registrados.
            * **Gestión inteligente de Estado (`A` / `R`) y `FECHA TERMINA`:** Los docentes incluidos en el nuevo Excel quedan o vuelven automáticamente a **Activo (`A`)**, y opcionalmente los de periodos anteriores con `FECHA TERMINA` vencida que no estén en el archivo pasan automáticamente a **Retirado (`R`)**.
            """
        )

        chk_retirar_vencidos = st.checkbox(
            "🔄 Marcar automáticamente como Retirado ('R') a docentes de periodos anteriores con `FECHA TERMINA` vencida que no aparezcan en el nuevo Excel",
            value=True,
        )

        col_imp_local, col_imp_upload = st.columns(2)

        with col_imp_local:
            df_local = previsualizar_excel_local()
            if df_local is not None:
                st.info(
                    f"📄 Archivo detectado en el proyecto: **`{RUTA_EXCEL_RESOLUCIONES_DEFECTO}`** "
                    f"({len(df_local)} docentes válidos encontrados)."
                )
                if st.button(
                    f"🚀 Sincronizar `{RUTA_EXCEL_RESOLUCIONES_DEFECTO}` con Supabase ({len(df_local)} docentes)",
                    type="primary",
                    use_container_width=True,
                ):
                    with st.spinner("Sincronizando docentes y desglosando títulos académicos en Supabase..."):
                        ok_imp, n_doc, n_est, msg_imp = importar_resoluciones_excel_a_supabase(
                            fuente_excel=None,
                            sincronizar_estudios=True,
                            retirar_no_incluidos_vencidos=chk_retirar_vencidos,
                        )
                    if ok_imp:
                        st.success(f"✅ {msg_imp}")
                    else:
                        st.error(f"❌ {msg_imp}")
            else:
                st.warning("No se encontró `Resoluciones Docentes.xlsx` en la carpeta local.")

        with col_imp_upload:
            excel_subido = st.file_uploader(
                "O sube una versión actualizada de `Resoluciones Docentes.xlsx`:",
                type=["xlsx"],
                key="uploader_excel_resoluciones",
            )
            if excel_subido is not None:
                if st.button("📥 Importar Archivo Excel Subido", use_container_width=True):
                    with st.spinner("Procesando archivo Excel subido y sincronizando con Supabase..."):
                        ok_imp, n_doc, n_est, msg_imp = importar_resoluciones_excel_a_supabase(
                            fuente_excel=excel_subido,
                            sincronizar_estudios=True,
                            retirar_no_incluidos_vencidos=chk_retirar_vencidos,
                        )
                    if ok_imp:
                        st.success(f"✅ {msg_imp}")
                    else:
                        st.error(f"❌ {msg_imp}")

        st.divider()
        st.markdown("##### 📅 Cierre Rápido de Periodo según `FECHA TERMINA` (Sin editar uno por uno)")
        c_f_info, c_f_btn = st.columns([2.4, 1.2])
        with c_f_info:
            st.caption(
                "Si terminó el periodo académico y deseas actualizar con un solo clic el campo `estado` a **Retirado (`R`)** "
                "para todos los docentes cuya **`FECHA TERMINA`** ya venció al día de hoy (sin cambiar uno por uno), usa este botón. "
                "Cuando subas las resoluciones del siguiente periodo, los recontratados volverán automáticamente a **Activo (`A`)**."
            )
        with c_f_btn:
            if st.button("🗓️ Actualizar Estados por `FECHA TERMINA` Hoy", use_container_width=True):
                with st.spinner("Verificando FECHA TERMINA de todos los docentes..."):
                    ok_ft, n_ret, n_act, msg_ft = actualizar_estados_por_fecha_termina()
                if ok_ft:
                    st.success(f"✅ {msg_ft}")
                else:
                    st.error(f"❌ {msg_ft}")

        st.divider()
        st.markdown("##### 🌐 Sincronizar Encuesta `Evaluacion de Nivel de Ingles para Docentes (respuestas).xlsx`")
        col_ing_loc, col_ing_up = st.columns(2)
        with col_ing_loc:
            if RUTA_EXCEL_INGLES_RESPUESTAS_DEFECTO.exists():
                st.info(f"📄 Archivo detectado: **`{RUTA_EXCEL_INGLES_RESPUESTAS_DEFECTO}`**")
                if st.button(
                    "🚀 Cruzar y Actualizar Niveles y Soportes de Inglés en Drive",
                    use_container_width=True,
                ):
                    with st.spinner("Actualizando niveles de inglés y enlaces a certificados en Drive..."):
                        ok_i, n_act, n_no, msg_i = importar_respuestas_ingles_a_supabase(None)
                    if ok_i:
                        st.success(f"✅ {msg_i}")
                    else:
                        st.error(f"❌ {msg_i}")
            st.link_button(
                "📂 Abrir Carpeta de Certificados de Inglés en Google Drive",
                url=CARPETA_DRIVE_SOPORTES_INGLES_URL,
                use_container_width=True,
            )
        with col_ing_up:
            excel_ing_subido = st.file_uploader(
                "O sube una versión actualizada de `Evaluacion de Nivel de Ingles (respuestas).xlsx`:",
                type=["xlsx"],
                key="uploader_excel_ingles_respuestas",
            )
            if excel_ing_subido is not None:
                if st.button("📥 Importar Respuestas de Inglés Subidas", use_container_width=True):
                    with st.spinner("Cruzando respuestas de inglés con Supabase..."):
                        ok_i, n_act, n_no, msg_i = importar_respuestas_ingles_a_supabase(excel_ing_subido)
                    if ok_i:
                        st.success(f"✅ {msg_i}")
                    else:
                        st.error(f"❌ {msg_i}")

    # =============================================================================
    # 1. BARRA DE BÚSQUEDA DE DOCENTE (SOLO ADMIN)
    # =============================================================================
    with st.container(border=True):
        st.markdown("#### 🔍 1. Buscar o Inicializar Perfil Docente (Modo Administrador)")
        col_input, col_btn_buscar, col_btn_limpiar = st.columns([3, 1, 1])

        with col_input:
            criterio = st.text_input(
                "Documento, correo institucional o nombre del docente",
                value=st.session_state.get("criterio_ultimo") or "",
                placeholder="Ej: 72142321, adrian.quiroga@unad.edu.co o ADRIAN QUIROGA",
                label_visibility="collapsed",
            )

        with col_btn_buscar:
            btn_buscar = st.button("🔍 Buscar / Cargar", type="primary", use_container_width=True)

        with col_btn_limpiar:
            btn_nuevo = st.button("➕ Nuevo / Limpiar", use_container_width=True)

        if btn_nuevo:
            st.session_state["docente_actual"] = None
            st.session_state["busqueda_realizada"] = True
            st.session_state["criterio_ultimo"] = ""
            st.rerun()

        if btn_buscar:
            st.session_state["criterio_ultimo"] = criterio.strip()
            st.session_state["busqueda_realizada"] = True
            docente_encontrado, mensaje_busqueda = buscar_docente(criterio)
            st.session_state["docente_actual"] = docente_encontrado
            if docente_encontrado:
                st.success(f"✅ {mensaje_busqueda}")
            else:
                st.info(f"ℹ️ {mensaje_busqueda}")

docente_actual = st.session_state.get("docente_actual")

# Inicializar valores del formulario con los datos actuales o por defecto
docente_id_actual = docente_actual.get("id") if docente_actual else None

# Barra visual de progreso de diligenciamiento del perfil docente (cuando hay docente cargado)
estudios_actuales_pre = []
diplomados_actuales_pre = []
aportes_actuales_pre = []
if docente_actual and docente_id_actual:
    estudios_actuales_pre = consolidar_estudios_docente(docente_actual, obtener_estudios_docente(docente_id_actual))
    diplomados_actuales_pre = obtener_diplomados_mooc_docente(docente_id_actual)
    aportes_actuales_pre = obtener_aportes_docente(docente_id_actual)
    progreso_doc = calcular_progreso_perfil_docente(
        docente=docente_actual,
        estudios=estudios_actuales_pre,
        diplomados=diplomados_actuales_pre,
        aportes=aportes_actuales_pre,
    )
    pct_perfil = int(progreso_doc["porcentaje"])
    with st.container(border=True):
        c_pr1, c_pr2 = st.columns([2.2, 1.8])
        with c_pr1:
            titulo_prog = (
                f"🎯 Progreso de tu perfil docente: **{pct_perfil}% completado**"
                if not usuario_es_admin
                else f"🎯 Progreso del perfil de {docente_actual.get('nombre_completo', 'Docente')}: **{pct_perfil}% completado**"
            )
            st.markdown(titulo_prog)
            st.progress(pct_perfil / 100.0)
        with c_pr2:
            if progreso_doc["faltantes"]:
                st.warning(f"⏳ **Pendiente por registrar:** {', '.join(progreso_doc['faltantes'])}")
            else:
                st.success("🏆 **¡Perfil 100% completo!** Todos los ítems institucionales están al día.")
        badges_html = " &nbsp;|&nbsp; ".join(
            f"{'✅' if c['completo'] else '⬜'} {c['etiqueta']}"
            for c in progreso_doc["detalle"]
        )
        st.caption(badges_html)
val_doc = docente_actual.get("documento", "") if docente_actual else ""
val_nombre = docente_actual.get("nombre_completo", "") if docente_actual else ""
val_correo = docente_actual.get("correo_institucional", "") if docente_actual else ""
val_email_personal = (docente_actual.get("email_personal") or "") if docente_actual else ""
val_telefono = (docente_actual.get("telefono") or "") if docente_actual else ""
val_cumple = (docente_actual.get("cumpleanos_mes_dia") or "") if docente_actual else ""
val_ingles = docente_actual.get("nivel_ingles", "Sin certificar") if docente_actual else "Sin certificar"
val_detalle_ingles = (docente_actual.get("detalle_ingles_original") or "") if docente_actual else ""
val_soporte_ingles = docente_actual.get("soporte_ingles_url") if docente_actual else None

# Valores de Resolución / Vinculación
val_nivel_max = (docente_actual.get("nivel_formacion_maximo") or "MAGISTER") if docente_actual else "MAGISTER"
val_modalidad = (docente_actual.get("modalidad") or "TIEMPO COMPLETO") if docente_actual else "TIEMPO COMPLETO"
val_periodo = (docente_actual.get("periodo_academico") or "2201") if docente_actual else "2201"
val_estado_acep = (docente_actual.get("estado_aceptacion") or "ACEPTO") if docente_actual else "ACEPTO"
val_horas = int(docente_actual.get("horas_vinculacion") or 0) if docente_actual else 0
val_res_num = (docente_actual.get("resolucion_numero") or "") if docente_actual else ""
val_res_fecha = (docente_actual.get("resolucion_fecha") or "") if docente_actual else ""
val_f_inicio = (docente_actual.get("fecha_inicio") or "") if docente_actual else ""
val_f_termina = (docente_actual.get("fecha_termina") or "") if docente_actual else ""
val_escuela = (docente_actual.get("escuela_descripcion") or "ESCUELA DE CIENCIAS DE LA SALUD") if docente_actual else "ESCUELA DE CIENCIAS DE LA SALUD"
val_centro = (docente_actual.get("centro_descripcion") or "") if docente_actual else ""
val_zona = (docente_actual.get("zona_descripcion") or "") if docente_actual else ""
val_programa = (docente_actual.get("programa_descripcion") or "") if docente_actual else ""
val_salario = float(docente_actual.get("salario_mensual") or 0.0) if docente_actual else 0.0
val_total_vinc = float(docente_actual.get("total_vinculacion") or 0.0) if docente_actual else 0.0
val_estado = obtener_estado_efectivo_docente(docente_actual) if docente_actual else "A"

if not docente_actual and st.session_state.get("criterio_ultimo"):
    crit = st.session_state["criterio_ultimo"]
    if "@" in crit:
        val_correo = crit
    elif crit.isdigit():
        val_doc = crit
    else:
        val_nombre = crit.upper()

# =============================================================================
# 2. FORMULARIO DE DATOS PERSONALES, INGLÉS Y RESOLUCIÓN DE VINCULACIÓN
# =============================================================================
with st.container(border=True):
    encabezado_perfil = (
        f"📝 2. Perfil Docente y Resolución — Editando a: {val_nombre} (Doc: {val_doc})"
        if docente_id_actual
        else "📝 2. Perfil Docente y Resolución (Nuevo Registro)"
    )
    st.markdown(f"#### {encabezado_perfil}")

    with st.form("form_datos_basicos_docente", clear_on_submit=False):
        st.markdown("##### 👤 Identificación, Estado y Contacto")
        c_doc, c_nom, c_cor, c_est = st.columns([0.9, 1.5, 1.3, 0.9])
        with c_doc:
            input_documento = st.text_input("Número de Documento *", value=val_doc)
        with c_nom:
            input_nombre = st.text_input("Nombre Completo *", value=val_nombre)
        with c_cor:
            input_correo = st.text_input("Correo Institucional *", value=val_correo)
        with c_est:
            codigos_estado = list(ESTADOS_DOCENTE.keys())  # ['A', 'R']
            idx_estado = codigos_estado.index(val_estado) if val_estado in codigos_estado else 0
            input_estado = st.selectbox(
                "Estado (`estado`) *",
                options=codigos_estado,
                index=idx_estado,
                format_func=lambda k: ESTADOS_DOCENTE.get(k, k),
                disabled=not usuario_es_admin,
                help=(
                    "Solo el Administrador (`admin`) puede modificar este campo. "
                    "Los docentes en estado Retirado ('R') no se incluyen en las estadísticas y pueden volver a Activo ('A') al recontratarse en nuevos periodos."
                ),
            )

        c_tel, c_em_per, c_cum, c_niv_max = st.columns([1, 1.4, 0.8, 1.2])
        with c_tel:
            input_telefono = st.text_input("Teléfono Celular", value=val_telefono)
        with c_em_per:
            input_email_personal = st.text_input("Email Personal", value=val_email_personal)
        with c_cum:
            input_cumple = st.text_input("Cumpleaños (MM-DD)", value=val_cumple, placeholder="Ej: 07-17")
        with c_niv_max:
            opciones_niv_max = NIVELES_FORMACION_MAXIMO
            if val_nivel_max and val_nivel_max not in opciones_niv_max:
                opciones_niv_max = [val_nivel_max] + opciones_niv_max
            input_nivel_max = st.selectbox(
                "Nivel Formación en Resolución",
                options=opciones_niv_max,
                index=opciones_niv_max.index(val_nivel_max) if val_nivel_max in opciones_niv_max else 0,
            )

        st.markdown("##### 🌐 Competencia en Inglés y Soporte en Google Drive")
        c_ing, c_det_ing, c_file = st.columns([1, 1.1, 1.9])
        with c_ing:
            idx_ingles = NIVELES_INGLES.index(val_ingles) if val_ingles in NIVELES_INGLES else 0
            input_nivel_ingles = st.selectbox(
                "Nivel de Inglés (MCER) *",
                options=NIVELES_INGLES,
                index=idx_ingles,
            )
            if val_soporte_ingles:
                st.markdown(f"📎 **Certificado en Drive:** [Abrir soporte]({val_soporte_ingles})")
        with c_det_ing:
            input_detalle_ingles = st.text_input(
                "Detalle / Examen de Inglés",
                value=val_detalle_ingles,
                placeholder="Ej: B2 - ADVANCED o STEP UNAD",
            )
        with c_file:
            archivo_ingles = st.file_uploader(
                "Certificado de Inglés (Opcional - PDF, PNG o JPG máx. 5 MB)",
                type=["pdf", "png", "jpg", "jpeg"],
                key="uploader_ingles",
            )

        with st.expander("📋 Datos de Resolución y Vinculación Académica (UNAD)", expanded=bool(val_res_num)):
            r1, r2, r3, r4, r5 = st.columns(5)
            with r1:
                input_periodo = st.text_input("Periodo Académico", value=val_periodo)
            with r2:
                input_res_num = st.text_input("N° Resolución", value=val_res_num)
            with r3:
                input_res_fecha = st.text_input("Fecha Resolución (YYYY-MM-DD)", value=str(val_res_fecha)[:10])
            with r4:
                opciones_mod = MODALIDADES_VINCULACION
                if val_modalidad and val_modalidad not in opciones_mod:
                    opciones_mod = [val_modalidad] + opciones_mod
                input_modalidad = st.selectbox(
                    "Modalidad",
                    options=opciones_mod,
                    index=opciones_mod.index(val_modalidad) if val_modalidad in opciones_mod else 0,
                )
            with r5:
                input_horas = st.number_input("Horas Vinculación", min_value=0, max_value=3000, value=val_horas, step=1)

            r6, r7, r8, r9 = st.columns([1.3, 1.3, 1.4, 1])
            with r6:
                input_escuela = st.text_input("Escuela", value=val_escuela)
            with r7:
                input_centro = st.text_input("Centro (CEAD/CCAV/UDR)", value=val_centro)
            with r8:
                input_programa = st.text_input("Programa Académico", value=val_programa)
            with r9:
                input_zona = st.text_input("Zona", value=val_zona)

            r10, r11, r12, r13, r14 = st.columns(5)
            with r10:
                input_f_inicio = st.text_input("Fecha Inicio (YYYY-MM-DD)", value=str(val_f_inicio)[:10])
            with r11:
                input_f_termina = st.text_input("Fecha Termina (YYYY-MM-DD)", value=str(val_f_termina)[:10])
            with r12:
                input_estado_acep = st.text_input("Estado Aceptación", value=val_estado_acep)
            with r13:
                input_salario = st.number_input("Salario Mensual ($)", min_value=0.0, value=val_salario, step=100000.0)
            with r14:
                input_total_vinc = st.number_input("Total Vinculación ($)", min_value=0.0, value=val_total_vinc, step=500000.0)

        btn_guardar_perfil = st.form_submit_button(
            "💾 Guardar Perfil Docente, Nivel de Inglés y Datos de Resolución",
            type="primary",
            use_container_width=True,
        )

    if btn_guardar_perfil:
        if not input_documento.strip() or not input_nombre.strip() or not input_correo.strip():
            st.error("Por favor completa los campos obligatorios: Documento, Nombre Completo y Correo Institucional.")
        else:
            nueva_url_ingles = val_soporte_ingles
            error_subida = False

            if archivo_ingles is not None:
                es_val, msg_val = validar_archivo_soporte(archivo_ingles)
                if not es_val:
                    st.error(f"❌ Archivo de inglés inválido: {msg_val}")
                    error_subida = True
                else:
                    with st.spinner("Subiendo certificado de inglés a Google Drive Institucional..."):
                        ok_up, url_drive, msg_up = subir_soporte_drive(
                            uploaded_file=archivo_ingles,
                            documento=input_documento.strip(),
                            carpeta_categoria="Docentes/Ingles",
                            etiqueta_archivo=f"Ingles_{input_nivel_ingles}",
                        )
                    if ok_up and url_drive:
                        nueva_url_ingles = url_drive
                        st.toast(msg_up, icon="✅")
                    else:
                        st.error(f"❌ {msg_up}")
                        error_subida = True

            if not error_subida:
                estado_final = normalizar_estado_docente(input_estado) if usuario_es_admin else val_estado
                datos_extra = {
                    "telefono": input_telefono.strip() or None,
                    "email_personal": input_email_personal.strip() or None,
                    "cumpleanos_mes_dia": input_cumple.strip() or None,
                    "nivel_formacion_maximo": input_nivel_max,
                    "detalle_ingles_original": input_detalle_ingles.strip() or input_nivel_ingles,
                    "periodo_academico": input_periodo.strip() or None,
                    "resolucion_numero": input_res_num.strip() or None,
                    "resolucion_fecha": input_res_fecha.strip() or None,
                    "modalidad": input_modalidad,
                    "horas_vinculacion": int(input_horas),
                    "escuela_descripcion": input_escuela.strip() or None,
                    "centro_descripcion": input_centro.strip() or None,
                    "programa_descripcion": input_programa.strip() or None,
                    "zona_descripcion": input_zona.strip() or None,
                    "fecha_inicio": input_f_inicio.strip() or None,
                    "fecha_termina": input_f_termina.strip() or None,
                    "estado_aceptacion": input_estado_acep.strip() or None,
                    "salario_mensual": float(input_salario) if input_salario else None,
                    "total_vinculacion": float(input_total_vinc) if input_total_vinc else None,
                }
                if usuario_es_admin:
                    datos_extra["estado"] = estado_final

                ok_save, doc_guardado, msg_save = guardar_o_actualizar_docente(
                    documento=input_documento,
                    nombre_completo=input_nombre,
                    correo_institucional=input_correo,
                    nivel_ingles=input_nivel_ingles,
                    soporte_ingles_url=nueva_url_ingles,
                    docente_id=docente_id_actual,
                    datos_adicionales=datos_extra,
                )
                if ok_save and doc_guardado:
                    st.session_state["docente_actual"] = doc_guardado
                    if not usuario_es_admin:
                        st.session_state["docente_autenticado"] = doc_guardado
                    st.session_state["criterio_ultimo"] = doc_guardado.get("documento", "")
                    st.success(f"✅ {msg_save}")
                    st.rerun()
                else:
                    st.error(f"❌ {msg_save}")

# =============================================================================
# 3. SECCIONES DINÁMICAS: ESTUDIOS Y APORTES
# =============================================================================
docente_actual = st.session_state.get("docente_actual")

if not docente_actual or not docente_actual.get("id"):
    st.info(
        "💡 **Paso siguiente:** Busca un docente arriba (o importa `Resoluciones Docentes.xlsx`) "
        "para gestionar sus **Títulos Académicos** y **Aportes Institucionales**."
    )
    st.stop()

docente_id = docente_actual["id"]
documento_docente = docente_actual["documento"]
estudios_actuales = estudios_actuales_pre if docente_id == docente_id_actual else consolidar_estudios_docente(docente_actual, obtener_estudios_docente(docente_id))
diplomados_actuales = diplomados_actuales_pre if docente_id == docente_id_actual else obtener_diplomados_mooc_docente(docente_id)
aportes_actuales = aportes_actuales_pre if docente_id == docente_id_actual else obtener_aportes_docente(docente_id)

col_resumen, col_pdf_rapido = st.columns([3.2, 1])
with col_resumen:
    est_badge = etiqueta_estado_docente(obtener_estado_efectivo_docente(docente_actual))
    st.success(
        f"**Docente:** {docente_actual['nombre_completo']} (`{documento_docente}`) | "
        f"**Estado:** `{est_badge}` | "
        f"**Centro:** `{docente_actual.get('centro_descripcion') or 'N/A'}` | "
        f"**Resolución:** `{docente_actual.get('resolucion_numero') or 'S/N'}` | "
        f"**Inglés:** `{docente_actual.get('nivel_ingles')}` | "
        f"**Títulos:** `{len(estudios_actuales)}` | **Diplomados/MOOC:** `{len(diplomados_actuales)}` | **Aportes:** `{len(aportes_actuales)}`"
    )
with col_pdf_rapido:
    pdf_bytes_individual = generar_pdf_ficha_docente(
        docente=docente_actual,
        estudios=estudios_actuales,
        aportes=aportes_actuales,
        diplomados_mooc=diplomados_actuales,
    )
    st.download_button(
        label="📄 Descargar Ficha en PDF",
        data=pdf_bytes_individual,
        file_name=f"Ficha_Docente_{documento_docente}.pdf",
        mime="application/pdf",
        use_container_width=True,
    )

tab_estudios, tab_diplomados, tab_aportes = st.tabs(
    [
        f"🎓 3. Formación Académica / Títulos ({len(estudios_actuales)})",
        f"📜 4. Diplomados y Cursos MOOC ({len(diplomados_actuales)})",
        f"🚀 5. Aportes Académicos e Institucionales ({len(aportes_actuales)})",
    ]
)

# -----------------------------------------------------------------------------
# PESTAÑA 3: FORMACIÓN ACADÉMICA (SIN CARGA DE SOPORTE DIPLOMA/ACTA)
# -----------------------------------------------------------------------------
with tab_estudios:
    col_form_est, col_list_est = st.columns([1.15, 1.85])

    with col_form_est:
        with st.container(border=True):
            st.markdown("##### ➕ Agregar Nuevo Título Académico")
            with st.form("form_nuevo_estudio", clear_on_submit=True):
                est_nivel = st.selectbox("Nivel de Formación *", options=NIVELES_FORMACION, index=1)
                est_titulo = st.text_input("Título Obtenido *", placeholder="Ej: Magíster en Administración de Salud")
                est_universidad = st.text_input("Universidad / Institución *", placeholder="Ej: Universidad Nacional de Colombia")
                anio_actual = datetime.now().year
                est_anio = st.number_input(
                    "Año de Graduación",
                    min_value=1960,
                    max_value=anio_actual + 2,
                    value=min(2022, anio_actual),
                    step=1,
                )
                btn_add_estudio = st.form_submit_button("➕ Registrar Título", type="primary", use_container_width=True)

            if btn_add_estudio:
                if not est_titulo.strip() or not est_universidad.strip():
                    st.error("El título obtenido y la universidad son obligatorios.")
                else:
                    ok_ins, msg_ins = agregar_estudio_docente(
                        docente_id=docente_id,
                        nivel_formacion=est_nivel,
                        titulo_obtenido=est_titulo,
                        universidad=est_universidad,
                        anio_graduacion=int(est_anio),
                        soporte_url=None,
                    )
                    if ok_ins:
                        st.toast(msg_ins, icon="🎓")
                        st.rerun()
                    else:
                        st.error(f"❌ {msg_ins}")

    with col_list_est:
        st.markdown("##### 📚 Títulos Registrados del Docente")
        if not estudios_actuales:
            st.info("Aún no hay títulos registrados para este docente.")
        else:
            for est in estudios_actuales:
                with st.container(border=True):
                    c_info, c_del = st.columns([4.5, 0.7])
                    with c_info:
                        st.markdown(f"**{est.get('nivel_formacion')}** — {est.get('titulo_obtenido')}")
                        st.caption(f"🏛️ {est.get('universidad')} | 📅 Año: {est.get('anio_graduacion') or 'N/A'}")
                    with c_del:
                        if st.button("🗑️", key=f"del_est_{est['id']}", help="Eliminar este título", use_container_width=True):
                            ok_del, msg_del = eliminar_estudio_docente(est["id"])
                            if ok_del:
                                st.toast(msg_del, icon="🗑️")
                                st.rerun()
                            else:
                                st.error(msg_del)

# -----------------------------------------------------------------------------
# PESTAÑA 4: DIPLOMADOS Y CURSOS MOOC REALIZADOS (SOPORTE EN DRIVE O ENLACE OPCIONAL)
# -----------------------------------------------------------------------------
with tab_diplomados:
    nombre_subcarpeta_dip = f"{documento_docente} - {docente_actual.get('nombre_completo', 'Docente').strip()}"
    col_form_dip, col_list_dip = st.columns([1.15, 1.85])

    with col_form_dip:
        with st.container(border=True):
            st.markdown("##### ➕ Registrar Diplomado o Curso MOOC")
            st.caption(
                f"📁 Opcionalmente puedes **subir el certificado a Google Drive** (en `{nombre_subcarpeta_dip}/Diplomados_MOOC`) "
                "o pegar directamente el enlace del soporte."
            )
            with st.form("form_nuevo_diplomado_mooc", clear_on_submit=True):
                dip_tipo = st.radio(
                    "Tipo de Formación *",
                    options=TIPOS_DIPLOMADO_MOOC,
                    horizontal=True,
                )
                dip_nombre = st.text_input(
                    "Nombre del Diplomado o Curso MOOC *",
                    placeholder="Ej: Diplomado en e-Mediador en AVA / MOOC Inteligencia Artificial en Salud",
                )
                dip_fecha = st.date_input(
                    "Fecha de realización *",
                    value=date.today(),
                    format="DD/MM/YYYY",
                )
                st.markdown("**Certificado o Soporte (Opcional — Archivo a Drive o Enlace)**")
                dip_archivo = st.file_uploader(
                    "Subir Certificado a Google Drive (Opcional - PDF/PNG/JPG máx. 5 MB)",
                    type=["pdf", "png", "jpg", "jpeg"],
                    key="uploader_diplomado_mooc",
                )
                dip_enlace = st.text_input(
                    "O enlace del soporte (Opcional)",
                    value="",
                    placeholder="https://drive.google.com/... o enlace del certificado",
                    help="Opcional. Pega una URL válida que inicie con https:// o http://.",
                )
                btn_add_dip = st.form_submit_button(
                    "➕ Registrar Diplomado / MOOC",
                    type="primary",
                    use_container_width=True,
                )

            if btn_add_dip:
                if not dip_nombre.strip():
                    st.error("El nombre del diplomado o curso MOOC es obligatorio.")
                else:
                    url_dip_final = None
                    fallo_sop_dip = False

                    if dip_archivo is not None:
                        es_val_d, msg_val_d = validar_archivo_soporte(dip_archivo)
                        if not es_val_d:
                            st.error(f"❌ {msg_val_d}")
                            fallo_sop_dip = True
                        else:
                            with st.spinner(
                                f"Subiendo certificado a Google Drive en `{nombre_subcarpeta_dip}/Diplomados_MOOC`..."
                            ):
                                ok_up_d, url_up_d, msg_up_d = subir_soporte_drive(
                                    uploaded_file=dip_archivo,
                                    documento=documento_docente,
                                    carpeta_categoria=f"{nombre_subcarpeta_dip}/Diplomados_MOOC",
                                    etiqueta_archivo=f"{dip_tipo.replace(' ', '_')}",
                                    root_folder_id=FOLDER_ID_SOPORTES_APORTES,
                                )
                            if ok_up_d and url_up_d:
                                url_dip_final = url_up_d
                            else:
                                st.error(f"❌ {msg_up_d}")
                                fallo_sop_dip = True
                    elif dip_enlace and dip_enlace.strip():
                        ok_url_d, res_url_d = validar_url_soporte(dip_enlace)
                        if not ok_url_d:
                            st.error(f"❌ {res_url_d}")
                            fallo_sop_dip = True
                        else:
                            url_dip_final = res_url_d

                    if not fallo_sop_dip:
                        ok_dip, msg_dip = agregar_diplomado_mooc_docente(
                            docente_id=docente_id,
                            nombre=dip_nombre,
                            fecha_realizacion=dip_fecha.isoformat() if dip_fecha else date.today().isoformat(),
                            soporte_url=url_dip_final,
                            tipo=dip_tipo,
                        )
                        if ok_dip:
                            st.toast(msg_dip, icon="📜")
                            st.rerun()
                        else:
                            st.error(f"❌ {msg_dip}")

    with col_list_dip:
        st.markdown("##### 📜 Diplomados y Cursos MOOC Registrados")
        if not diplomados_actuales:
            st.info("Aún no hay diplomados ni cursos MOOC registrados para este docente.")
        else:
            id_dip_editando = st.session_state.get("diplomado_editando_id")
            for dip in diplomados_actuales:
                dip_id = str(dip.get("id") or "")
                tipo_d = dip.get("tipo") or "Diplomado"
                nom_d = dip.get("nombre") or "-"
                fecha_d = str(dip.get("fecha_realizacion") or "-")[:10]
                url_d = str(dip.get("soporte_url") or "").strip()

                with st.container(border=True):
                    c_dinfo, c_dlink, c_dedit, c_ddel = st.columns([3.0, 1.2, 0.55, 0.55])
                    with c_dinfo:
                        st.markdown(f"**[{tipo_d}]** {nom_d}")
                        st.caption(f"📅 Fecha: `{fecha_d}`")
                    with c_dlink:
                        if url_d:
                            etq_d = "📂 Ver Soporte Drive" if "drive.google.com" in url_d.lower() else "🔗 Abrir Soporte"
                            st.link_button(etq_d, url=url_d, use_container_width=True)
                        else:
                            st.caption("Sin soporte")
                    with c_dedit:
                        if st.button("✏️", key=f"edit_dip_{dip_id}", help="Editar este diplomado / MOOC", use_container_width=True):
                            st.session_state["diplomado_editando_id"] = None if id_dip_editando == dip_id else dip_id
                            st.rerun()
                    with c_ddel:
                        if st.button("🗑️", key=f"del_dip_{dip_id}", help="Eliminar este diplomado / MOOC", use_container_width=True):
                            ok_del_d, msg_del_d = eliminar_diplomado_mooc_docente(dip_id, docente_id)
                            if ok_del_d:
                                if st.session_state.get("diplomado_editando_id") == dip_id:
                                    st.session_state["diplomado_editando_id"] = None
                                st.toast(msg_del_d, icon="🗑️")
                                st.rerun()
                            else:
                                st.error(msg_del_d)

                    if id_dip_editando == dip_id:
                        st.divider()
                        st.markdown("###### ✏️ Editando Diplomado / Curso MOOC")
                        try:
                            f_dip_init = date.fromisoformat(fecha_d) if fecha_d and fecha_d != "-" else date.today()
                        except Exception:
                            f_dip_init = date.today()
                        idx_tipo_ed = TIPOS_DIPLOMADO_MOOC.index(tipo_d) if tipo_d in TIPOS_DIPLOMADO_MOOC else 0
                        with st.form(f"form_editar_dip_{dip_id}"):
                            ed_dip_tipo = st.radio(
                                "Tipo de Formación *",
                                options=TIPOS_DIPLOMADO_MOOC,
                                index=idx_tipo_ed,
                                horizontal=True,
                            )
                            ed_dip_nom = st.text_input("Nombre del Diplomado o Curso MOOC *", value=nom_d)
                            ed_dip_fecha = st.date_input("Fecha de realización *", value=f_dip_init, format="DD/MM/YYYY")
                            ed_dip_url = st.text_input("Enlace del soporte (Opcional)", value=url_d, placeholder="https://...")
                            ed_dip_archivo = st.file_uploader(
                                "O reemplazar subiendo nuevo certificado a Google Drive (PDF/PNG/JPG máx. 5 MB)",
                                type=["pdf", "png", "jpg", "jpeg"],
                                key=f"ed_dip_file_{dip_id}",
                            )
                            bd_save, bd_cancel = st.columns(2)
                            with bd_save:
                                btn_save_dip = st.form_submit_button("💾 Guardar Cambios", type="primary", use_container_width=True)
                            with bd_cancel:
                                btn_cancel_dip = st.form_submit_button("Cancelar", use_container_width=True)

                        if btn_cancel_dip:
                            st.session_state["diplomado_editando_id"] = None
                            st.rerun()
                        if btn_save_dip:
                            nueva_url_dip = ed_dip_url.strip() or None
                            err_ed_dip = False
                            if ed_dip_archivo is not None:
                                es_val_ed, msg_val_ed = validar_archivo_soporte(ed_dip_archivo)
                                if not es_val_ed:
                                    st.error(f"❌ {msg_val_ed}")
                                    err_ed_dip = True
                                else:
                                    with st.spinner("Subiendo nuevo certificado a Google Drive..."):
                                        ok_u_ed, url_u_ed, msg_u_ed = subir_soporte_drive(
                                            uploaded_file=ed_dip_archivo,
                                            documento=documento_docente,
                                            carpeta_categoria=f"{nombre_subcarpeta_dip}/Diplomados_MOOC",
                                            etiqueta_archivo=f"{ed_dip_tipo.replace(' ', '_')}",
                                            root_folder_id=FOLDER_ID_SOPORTES_APORTES,
                                        )
                                    if ok_u_ed and url_u_ed:
                                        nueva_url_dip = url_u_ed
                                    else:
                                        st.error(f"❌ {msg_u_ed}")
                                        err_ed_dip = True
                            elif nueva_url_dip:
                                ok_ud, msg_ud = validar_url_soporte(nueva_url_dip)
                                if not ok_ud:
                                    st.error(f"❌ {msg_ud}")
                                    err_ed_dip = True
                                else:
                                    nueva_url_dip = msg_ud

                            if not err_ed_dip:
                                ok_up_d, msg_up_d = actualizar_diplomado_mooc_docente(
                                    registro_id=dip_id,
                                    docente_id=docente_id,
                                    nombre=ed_dip_nom,
                                    fecha_realizacion=ed_dip_fecha.isoformat() if ed_dip_fecha else date.today().isoformat(),
                                    soporte_url=nueva_url_dip,
                                    tipo=ed_dip_tipo,
                                )
                                if ok_up_d:
                                    st.session_state["diplomado_editando_id"] = None
                                    st.toast(msg_up_d, icon="✅")
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg_up_d}")

# -----------------------------------------------------------------------------
# PESTAÑA 5: APORTES ACADÉMICOS E INSTITUCIONALES (SUBCARPETA POR DOCENTE EN DRIVE O ENLACE)
# -----------------------------------------------------------------------------
with tab_aportes:
    nombre_subcarpeta_docente = f"{documento_docente} - {docente_actual.get('nombre_completo', 'Docente').strip()}"
    catalogo_docentes = listar_catalogo_docentes_activos()
    opciones_colabs = [
        item["etiqueta"]
        for item in catalogo_docentes
        if item.get("id") != docente_id and item.get("documento") != str(documento_docente).strip()
    ]

    col_form_apo, col_list_apo = st.columns([1.25, 1.75])

    with col_form_apo:
        with st.container(border=True):
            st.markdown("##### ➕ Registrar Nuevo Aporte")
            st.caption(
                f"📁 Si adjuntas archivo, se guardará en Google Drive en **`{nombre_subcarpeta_docente}`**. "
                "También puedes pegar directamente el enlace del soporte."
            )
            st.info(
                "ℹ️ Si este aporte se comparte con más de un docente, regístralo una sola vez e incluye abajo "
                "a los **otros docentes colaboradores** para evitar doble conteo en el tablero.",
            )

            # Categoría y Subcategoría reactivas (fuera de st.form para actualización inmediata)
            apo_categoria = st.selectbox(
                "Categoría del Aporte *",
                options=CATEGORIAS_APORTE,
                key="sel_nueva_cat_aporte",
            )
            subcats_disp = SUBCATEGORIAS_APORTE.get(apo_categoria, ["Otro"])
            apo_subcat_sel = st.selectbox(
                "Subcategoría del Aporte *",
                options=subcats_disp,
                key=f"sel_nueva_subcat_{apo_categoria}",
            )
            apo_subcat_otra = ""
            if apo_subcat_sel == "Otro":
                apo_subcat_otra = st.text_input(
                    "Especificar otra subcategoría",
                    value="",
                    key="txt_otra_subcat_aporte",
                )

            with st.form("form_nuevo_aporte", clear_on_submit=True):
                c_f1, c_f2 = st.columns(2)
                with c_f1:
                    apo_fecha_real = st.date_input(
                        "Fecha de realización *",
                        value=date.today(),
                        format="DD/MM/YYYY",
                    )
                with c_f2:
                    apo_periodo = st.text_input(
                        "Periodo Académico *",
                        value=str(docente_actual.get("periodo_academico") or "2026-2201"),
                    )

                apo_titulo = st.text_input("Título del Aporte", value="", placeholder="")
                apo_beneficiarios = st.number_input(
                    "Beneficiarios (cantidad)",
                    min_value=0,
                    value=0,
                    step=1,
                    help="Número total de beneficiarios directos impactados por el aporte.",
                )

                apo_colabs_sel = st.multiselect(
                    "Otros docentes colaboradores (planta ECISA)",
                    options=opciones_colabs,
                    placeholder="Selecciona docentes colaboradores (opcional)",
                )
                apo_colabs_ext = st.text_input(
                    "Otros colaboradores externos / no listados (opcional, separados por ;)",
                    value="",
                    placeholder="",
                )

                apo_descripcion = st.text_area("Descripción y Resultados", height=85)

                st.markdown("**Evidencia o Certificado (Archivo o Enlace)**")
                apo_archivo = st.file_uploader(
                    "Evidencia o Certificado (Opcional - PDF/PNG/JPG máx. 5 MB)",
                    type=["pdf", "png", "jpg", "jpeg"],
                    key="uploader_aporte",
                )
                apo_enlace = st.text_input(
                    "O enlace del soporte (Opcional - Google Drive, OneDrive, DOI, Web)",
                    value="",
                    placeholder="https://drive.google.com/...",
                    help="Si pegas un enlace de Google Drive, asegúrate de compartirlo con permiso de lectura o 'Cualquier persona con el enlace'.",
                )
                btn_add_aporte = st.form_submit_button("➕ Registrar Aporte", type="primary", use_container_width=True)

            if btn_add_aporte:
                subcat_final = (apo_subcat_otra.strip() if apo_subcat_sel == "Otro" and apo_subcat_otra.strip() else apo_subcat_sel)
                lista_colabs = list(apo_colabs_sel) + parsear_colaboradores(apo_colabs_ext)
                colabs_final = formatear_colaboradores(lista_colabs)

                if not apo_periodo.strip():
                    st.error("El periodo académico es obligatorio.")
                else:
                    url_soporte_apo = None
                    tipo_soporte_apo = None
                    fallo_soporte_apo = False

                    if apo_archivo is not None:
                        es_val, msg_val = validar_archivo_soporte(apo_archivo)
                        if not es_val:
                            st.error(f"❌ {msg_val}")
                            fallo_soporte_apo = True
                        else:
                            with st.spinner(
                                f"Subiendo evidencia a Google Drive en la subcarpeta `{nombre_subcarpeta_docente}`..."
                            ):
                                ok_up, url_up, msg_up = subir_soporte_drive(
                                    uploaded_file=apo_archivo,
                                    documento=documento_docente,
                                    carpeta_categoria=f"{nombre_subcarpeta_docente}/{apo_categoria}",
                                    etiqueta_archivo=f"Aporte_{apo_categoria}",
                                    root_folder_id=FOLDER_ID_SOPORTES_APORTES,
                                )
                            if ok_up and url_up:
                                url_soporte_apo = url_up
                                tipo_soporte_apo = "drive"
                            else:
                                st.error(f"❌ {msg_up}")
                                fallo_soporte_apo = True
                    elif apo_enlace and apo_enlace.strip():
                        ok_url, res_url = validar_url_soporte(apo_enlace)
                        if not ok_url:
                            st.error(f"❌ {res_url}")
                            fallo_soporte_apo = True
                        else:
                            url_soporte_apo = res_url
                            tipo_soporte_apo = "drive" if "drive.google.com" in res_url.lower() else "enlace"

                    if not fallo_soporte_apo:
                        ok_ins, msg_ins = agregar_aporte_docente(
                            docente_id=docente_id,
                            categoria=apo_categoria,
                            subcategoria=subcat_final,
                            titulo_aporte=apo_titulo,
                            descripcion=apo_descripcion,
                            periodo_academico=apo_periodo,
                            fecha_realizacion=apo_fecha_real.isoformat() if apo_fecha_real else None,
                            beneficiarios=int(apo_beneficiarios),
                            otros_docentes_colaboradores=colabs_final,
                            soporte_url=url_soporte_apo,
                            tipo_soporte=tipo_soporte_apo,
                        )
                        if ok_ins:
                            st.toast(msg_ins, icon="🚀")
                            st.rerun()
                        else:
                            st.error(f"❌ {msg_ins}")

    with col_list_apo:
        c_tit_apo, c_btn_repo_apo = st.columns([2, 1.3])
        with c_tit_apo:
            st.markdown("##### 🏆 Aportes Registrados del Docente")
        with c_btn_repo_apo:
            st.link_button(
                "📂 Abrir Repositorio Drive de Aportes",
                url=URL_CARPETA_DRIVE_APORTES,
                use_container_width=True,
            )
        if not aportes_actuales:
            st.info("Aún no hay aportes registrados para este docente.")
        else:
            id_editando = st.session_state.get("aporte_editando_id")
            for ap in aportes_actuales:
                ap_id = str(ap["id"])
                with st.container(border=True):
                    c_info, c_link, c_edit, c_del = st.columns([3.0, 1.25, 0.55, 0.55])
                    tit_mostrar = etiqueta_titulo_aporte(ap)
                    sub_txt = ap.get("subcategoria") or "-"
                    f_real_txt = str(ap.get("fecha_realizacion") or "-")[:10]
                    ben_txt = ap.get("beneficiarios") if ap.get("beneficiarios") is not None else 0
                    colabs_txt = ap.get("otros_docentes_colaboradores") or ""
                    with c_info:
                        st.markdown(f"**[{ap.get('categoria')}]** {tit_mostrar}")
                        st.caption(
                            f"🏷️ Subcategoría: `{sub_txt}` | 📅 Realización: `{f_real_txt}` | "
                            f"🗓️ Periodo: `{ap.get('periodo_academico')}` | 👥 Beneficiarios: `{ben_txt}`"
                        )
                        if colabs_txt:
                            st.caption(f"🤝 Colaboradores: {colabs_txt}")
                        if ap.get("descripcion"):
                            st.write(ap.get("descripcion"))
                    with c_link:
                        if ap.get("soporte_url"):
                            es_drive = "drive.google.com" in str(ap["soporte_url"]).lower()
                            etq_btn = "📂 Ver Evidencia Drive" if es_drive else "🔗 Abrir Enlace"
                            st.link_button(etq_btn, url=str(ap["soporte_url"]), use_container_width=True)
                        else:
                            st.caption("Sin evidencia adjunta")
                    with c_edit:
                        if st.button("✏️", key=f"edit_apo_{ap_id}", help="Editar este aporte", use_container_width=True):
                            st.session_state["aporte_editando_id"] = None if id_editando == ap_id else ap_id
                            st.rerun()
                    with c_del:
                        if st.button("🗑️", key=f"del_apo_{ap_id}", help="Eliminar este aporte", use_container_width=True):
                            ok_del, msg_del = eliminar_aporte_docente(ap["id"])
                            if ok_del:
                                if st.session_state.get("aporte_editando_id") == ap_id:
                                    st.session_state["aporte_editando_id"] = None
                                st.toast(msg_del, icon="🗑️")
                                st.rerun()
                            else:
                                st.error(msg_del)

                    # Panel de edición en línea si el usuario hizo clic en ✏️
                    if id_editando == ap_id:
                        st.divider()
                        st.markdown("###### ✏️ Editando Aporte")
                        cat_cur = ap.get("categoria") if ap.get("categoria") in CATEGORIAS_APORTE else CATEGORIAS_APORTE[0]
                        ed_cat = st.selectbox(
                            "Categoría *",
                            options=CATEGORIAS_APORTE,
                            index=CATEGORIAS_APORTE.index(cat_cur),
                            key=f"ed_cat_{ap_id}",
                        )
                        sub_opts = list(SUBCATEGORIAS_APORTE.get(ed_cat, ["Otro"]))
                        sub_cur = str(ap.get("subcategoria") or "").strip()
                        if sub_cur and sub_cur not in sub_opts:
                            sub_opts = [sub_cur] + sub_opts
                        idx_sub = sub_opts.index(sub_cur) if sub_cur in sub_opts else 0
                        ed_sub = st.selectbox(
                            "Subcategoría *",
                            options=sub_opts,
                            index=idx_sub,
                            key=f"ed_sub_{ap_id}_{ed_cat}",
                        )

                        colabs_cur_list = parsear_colaboradores(ap.get("otros_docentes_colaboradores"))
                        colabs_sel_init = [c for c in colabs_cur_list if c in opciones_colabs]
                        colabs_ext_init = "; ".join([c for c in colabs_cur_list if c not in opciones_colabs])

                        try:
                            f_init = date.fromisoformat(str(ap.get("fecha_realizacion"))[:10]) if ap.get("fecha_realizacion") else date.today()
                        except Exception:
                            f_init = date.today()

                        with st.form(f"form_editar_aporte_{ap_id}"):
                            ec1, ec2, ec3 = st.columns([1, 1, 0.8])
                            with ec1:
                                ed_fecha = st.date_input("Fecha de realización *", value=f_init, format="DD/MM/YYYY")
                            with ec2:
                                ed_periodo = st.text_input("Periodo Académico *", value=str(ap.get("periodo_academico") or ""))
                            with ec3:
                                ed_ben = st.number_input("Beneficiarios", min_value=0, value=int(ap.get("beneficiarios") or 0), step=1)

                            ed_tit = st.text_input("Título del Aporte", value=str(ap.get("titulo_aporte") or ""), placeholder="")
                            ed_colabs_sel = st.multiselect("Otros docentes colaboradores", options=opciones_colabs, default=colabs_sel_init)
                            ed_colabs_ext = st.text_input("Otros colaboradores externos (separados por ;)", value=colabs_ext_init)
                            ed_desc = st.text_area("Descripción y Resultados", value=str(ap.get("descripcion") or ""), height=75)
                            ed_enlace = st.text_input("Enlace del soporte", value=str(ap.get("soporte_url") or ""), placeholder="https://...")
                            ed_archivo = st.file_uploader(
                                "O reemplazar con nuevo archivo (PDF/PNG/JPG máx. 5 MB)",
                                type=["pdf", "png", "jpg", "jpeg"],
                                key=f"ed_file_{ap_id}",
                            )
                            b_save, b_cancel = st.columns(2)
                            with b_save:
                                btn_save_ed = st.form_submit_button("💾 Guardar Cambios", type="primary", use_container_width=True)
                            with b_cancel:
                                btn_cancel_ed = st.form_submit_button("Cancelar", use_container_width=True)

                        if btn_cancel_ed:
                            st.session_state["aporte_editando_id"] = None
                            st.rerun()

                        if btn_save_ed:
                            nueva_url_ed = ed_enlace.strip() or None
                            nuevo_tipo_ed = (
                                "drive" if (nueva_url_ed and "drive.google.com" in nueva_url_ed.lower()) else ("enlace" if nueva_url_ed else None)
                            )
                            error_ed = False
                            if ed_archivo is not None:
                                es_val, msg_val = validar_archivo_soporte(ed_archivo)
                                if not es_val:
                                    st.error(f"❌ {msg_val}")
                                    error_ed = True
                                else:
                                    with st.spinner("Subiendo nuevo soporte a Google Drive..."):
                                        ok_up, url_up, msg_up = subir_soporte_drive(
                                            uploaded_file=ed_archivo,
                                            documento=documento_docente,
                                            carpeta_categoria=f"{nombre_subcarpeta_docente}/{ed_cat}",
                                            etiqueta_archivo=f"Aporte_{ed_cat}",
                                            root_folder_id=FOLDER_ID_SOPORTES_APORTES,
                                        )
                                    if ok_up and url_up:
                                        nueva_url_ed = url_up
                                        nuevo_tipo_ed = "drive"
                                    else:
                                        st.error(f"❌ {msg_up}")
                                        error_ed = True
                            elif nueva_url_ed:
                                ok_u, msg_u = validar_url_soporte(nueva_url_ed)
                                if not ok_u:
                                    st.error(f"❌ {msg_u}")
                                    error_ed = True
                                else:
                                    nueva_url_ed = msg_u

                            if not error_ed:
                                colabs_ed_final = formatear_colaboradores(list(ed_colabs_sel) + parsear_colaboradores(ed_colabs_ext))
                                ok_upd, msg_upd = actualizar_aporte_docente(
                                    aporte_id=ap_id,
                                    categoria=ed_cat,
                                    subcategoria=ed_sub,
                                    titulo_aporte=ed_tit,
                                    descripcion=ed_desc,
                                    periodo_academico=ed_periodo,
                                    fecha_realizacion=ed_fecha.isoformat() if ed_fecha else None,
                                    beneficiarios=int(ed_ben),
                                    otros_docentes_colaboradores=colabs_ed_final,
                                    soporte_url=nueva_url_ed,
                                    tipo_soporte=nuevo_tipo_ed,
                                )
                                if ok_upd:
                                    st.session_state["aporte_editando_id"] = None
                                    st.toast(msg_upd, icon="✅")
                                    st.rerun()
                                else:
                                    st.error(f"❌ {msg_upd}")

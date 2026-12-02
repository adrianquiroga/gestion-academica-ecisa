"""
Servicio integrador para el Módulo 7: Presentación Ejecutiva de Todo el Aplicativo (ECISA - UNAD).
Consolida en vivo (aprovechando las cachés ligeras de cada servicio) los indicadores clave de:
1. Planta Docente y Resoluciones (`docentes_svc`)
2. Tablero de Aportes Docentes (`docentes_svc`)
3. Matrículas 2025-2026 (`matriculas_svc`)
4. Seguimiento y Tiempos de Homologaciones 2026 (`homologaciones_svc`)
5. Proyección vs Ejecución de Créditos ECISA 2026 (`creditos_svc` + `chat_ecisa_svc`)
"""

from datetime import datetime
from typing import Any, Dict, List
import pandas as pd

from src.services.chat_ecisa_svc import obtener_config_chat_ecisa
from src.services.creditos_svc import calcular_resumenes_creditos, obtener_datos_creditos_ecisa
from src.services.docentes_svc import (
    obtener_estadisticas_consolidadas,
    obtener_tablero_aportes_consolidado,
)
from src.services.homologaciones_svc import (
    calcular_estadisticas_homologaciones,
    obtener_datos_homologaciones_2026,
)
from src.services.matriculas_svc import obtener_estadisticas_matriculas

SLIDES_DISPONIBLES = [
    ("portada", "1. Portada Institucional"),
    ("vision_360", "2. Visión Ejecutiva 360°"),
    ("docentes", "3. Planta Docente y Resoluciones"),
    ("aportes", "4. Aportes Docentes e Impacto"),
    ("matriculas", "5. Matrículas 2025 vs 2026"),
    ("homologaciones", "6. Seguimiento de Homologaciones 2026"),
    ("creditos", "7. Proyección de Créditos ECISA 2026"),
    ("conclusiones", "8. Conclusiones, Alertas y Plan de Acción"),
]


def _generar_hallazgos_automaticos(paquete: Dict[str, Any]) -> List[str]:
    """Construye hallazgos ejecutivos y alertas automáticas cruzando todos los módulos del sistema."""
    hallazgos: List[str] = []

    st_doc = paquete.get("docentes") or {}
    tot_doc = int(st_doc.get("total_docentes", 0))
    con_ing = int(st_doc.get("docentes_con_soporte_ingles", 0))
    tot_pos = int(st_doc.get("total_posgrados", 0))
    tot_dip = int(st_doc.get("total_diplomados_mooc", 0))
    docs_dip = int(st_doc.get("docentes_con_diplomados_mooc", 0))
    if tot_doc > 0:
        pct_ing = con_ing / tot_doc * 100.0
        pct_dip = docs_dip / tot_doc * 100.0
        hallazgos.append(
            f"Planta Docente: {tot_doc} docentes activos con {tot_pos} títulos de posgrado y {tot_dip} diplomados/cursos MOOC "
            f"({pct_dip:.1f}% cobertura); el {pct_ing:.1f}% ({con_ing}) cuenta con soporte de inglés en Google Drive."
        )

    ap = paquete.get("aportes_kpis") or {}
    tot_ap = int(ap.get("total_aportes", 0))
    part_pct = float(ap.get("pct_participacion", 0.0))
    tot_ben = int(ap.get("total_beneficiarios", 0))
    if tot_ap > 0:
        hallazgos.append(
            f"Aportes Docentes: {tot_ap} aportes únicos registrados ({part_pct:.1f}% de participación docente), "
            f"impactando a {tot_ben:,} beneficiarios.".replace(",", ".")
        )
    else:
        hallazgos.append(
            "Aportes Docentes: Aún no se registran aportes suficientes en el periodo; se recomienda activar jornada de cargue en el módulo de Registro Docente."
        )

    st_mat = paquete.get("matriculas") or {}
    tot_mat = int(st_mat.get("total_matriculas", 0))
    por_anio = st_mat.get("por_anio") or {}
    m25 = int(por_anio.get("2025", 0))
    m26 = int(por_anio.get("2026", 0))
    if tot_mat > 0:
        if m25 > 0 and m26 > 0:
            var_pct = (m26 - m25) / m25 * 100.0
            hallazgos.append(
                f"Matrículas 2025-2026: {tot_mat:,} actas consolidadas ({m25:,} en 2025 vs {m26:,} en 2026; variación de {var_pct:+.1f}%).".replace(",", ".")
            )
        else:
            hallazgos.append(
                f"Matrículas: {tot_mat:,} actas consolidadas correspondientes a {int(st_mat.get('estudiantes_unicos', 0)):,} estudiantes únicos.".replace(",", ".")
            )

    st_hom = paquete.get("homologaciones") or {}
    tot_hom = int(st_hom.get("total_homologaciones", 0))
    if tot_hom > 0:
        prom_tot = float(st_hom.get("promedio_tiempo_total", 0.0))
        prom_tut = float(st_hom.get("promedio_tutor", 0.0))
        hallazgos.append(
            f"Homologaciones 2026: {tot_hom} estudios analizados en ZCBC con tiempo total promedio de {prom_tot:.1f} días "
            f"(Tutor: {prom_tut:.1f} d | Líder Homologación: {float(st_hom.get('promedio_lider_hom', 0.0)):.1f} d | Líder Programa: {float(st_hom.get('promedio_lider_prog', 0.0)):.1f} d)."
        )

    cred = paquete.get("creditos") or {}
    proy = float(cred.get("total_proyectado", 0.0))
    real = float(cred.get("total_realizado", 0.0))
    cump = float(cred.get("cumplimiento_pct", 0.0))
    dif = float(cred.get("diferencia", 0.0))
    if proy > 0 or real > 0:
        df_cead = cred.get("df_por_cead")
        extra_cead = ""
        if df_cead is not None and not df_cead.empty:
            peor = df_cead.sort_values("cumplimiento_pct", ascending=True).iloc[0]
            mejor = df_cead.sort_values("cumplimiento_pct", ascending=False).iloc[0]
            extra_cead = f" Mayor cumplimiento en {mejor['nombrecead']} ({float(mejor['cumplimiento_pct']):.1f}%) y foco prioritario en {peor['nombrecead']} ({float(peor['cumplimiento_pct']):.1f}%)."
        hallazgos.append(
            f"Créditos ECISA 2026: {real:,.0f} realizados vs {proy:,.0f} proyectados ({cump:.1f}% de meta, brecha {dif:+,.0f} créditos).{extra_cead}".replace(",", ".")
        )

    return hallazgos


def recopilar_datos_presentacion_integral(modo_docentes: str = "estado_activo") -> Dict[str, Any]:
    """Recopila de manera segura el resumen consolidado de los 5 frentes del aplicativo."""
    # 1. Docentes
    try:
        stats_doc = obtener_estadisticas_consolidadas(modo_criterio=modo_docentes, filtro_periodo="Todos")
    except Exception:
        stats_doc = {}

    # 2. Aportes Docentes
    try:
        tab_apo = obtener_tablero_aportes_consolidado(incluir_retirados=False)
        df_apo = tab_apo.get("df_aportes", pd.DataFrame())
        df_res_doc = tab_apo.get("df_resumen_docentes", pd.DataFrame())
        tot_planta = int(tab_apo.get("total_docentes_planta", 0))
    except Exception:
        df_apo = pd.DataFrame()
        df_res_doc = pd.DataFrame()
        tot_planta = int(stats_doc.get("total_docentes", 0))

    tot_apo = int(len(df_apo)) if not df_apo.empty else 0
    tot_ben = int(df_apo["beneficiarios"].sum()) if tot_apo > 0 and "beneficiarios" in df_apo.columns else 0
    con_sop = int(df_apo["tiene_soporte"].sum()) if tot_apo > 0 and "tiene_soporte" in df_apo.columns else 0
    doc_part = int(df_res_doc["tiene_aportes"].sum()) if not df_res_doc.empty and "tiene_aportes" in df_res_doc.columns else 0
    pct_part = (doc_part / tot_planta * 100.0) if tot_planta > 0 else 0.0
    pct_sop = (con_sop / tot_apo * 100.0) if tot_apo > 0 else 0.0

    aportes_kpis = {
        "total_aportes": tot_apo,
        "total_beneficiarios": tot_ben,
        "con_soporte": con_sop,
        "pct_soporte": pct_sop,
        "docentes_participantes": doc_part,
        "total_planta": tot_planta,
        "pct_participacion": pct_part,
    }

    # 3. Matrículas
    try:
        stats_mat = obtener_estadisticas_matriculas(filtro_anio="Todos")
    except Exception:
        stats_mat = {}

    # 4. Homologaciones
    try:
        df_hom, meta_hom = obtener_datos_homologaciones_2026()
        stats_hom = calcular_estadisticas_homologaciones(df_hom)
    except Exception:
        meta_hom = {}
        stats_hom = {}

    # 5. Proyección de Créditos ECISA + Chat config
    try:
        df_cred = obtener_datos_creditos_ecisa()
        resumen_cred = calcular_resumenes_creditos(df_cred)
    except Exception:
        resumen_cred = {
            "total_proyectado": 0.0,
            "total_realizado": 0.0,
            "diferencia": 0.0,
            "cumplimiento_pct": 0.0,
            "df_por_cead": pd.DataFrame(),
            "df_por_programa": pd.DataFrame(),
            "df_detalle": pd.DataFrame(),
        }

    try:
        chat_cfg = obtener_config_chat_ecisa()
    except Exception:
        chat_cfg = {}

    paquete: Dict[str, Any] = {
        "fecha_corte": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "modo_docentes": modo_docentes,
        "docentes": stats_doc,
        "aportes_df": df_apo,
        "aportes_resumen_docentes": df_res_doc,
        "aportes_kpis": aportes_kpis,
        "matriculas": stats_mat,
        "homologaciones": stats_hom,
        "homologaciones_meta": meta_hom,
        "creditos": resumen_cred,
        "chat_ecisa": chat_cfg,
    }
    paquete["hallazgos"] = _generar_hallazgos_automaticos(paquete)
    return paquete

"""
Servicio de exportación institucional a Excel (`.xlsx`) con múltiples hojas en memoria (`BytesIO`)
usando `openpyxl` con estilos corporativos UNAD / ECISA:
- Encabezado institucional con fecha de corte
- Cabeceras azul UNAD (#004B87) con texto blanco en negrita y paneles inmovilizados
- Filas alternas suaves (#F8FAFC), bordes finos y ajuste automático de ancho de columnas

Reportes soportados:
1. `generar_excel_panel_docente` (Panel Docente + Diplomados/MOOC + Pendientes)
2. `generar_excel_tablero_aportes` (Tablero de Control de Aportes Docentes)
3. `generar_excel_matriculas` (Analítica de Matrículas 2025-2026)
4. `generar_excel_creditos_ecisa` (Proyección vs Ejecución de Créditos ECISA 2026)
"""

from datetime import datetime
from io import BytesIO
from typing import Any, Dict, List, Optional, Sequence
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd

COLOR_AZUL_UNAD = "004B87"
COLOR_AZUL_CLARO = "E0F2FE"
COLOR_ZEBRA = "F8FAFC"
COLOR_BORDE = "CBD5E1"
COLOR_TEXTO = "1E293B"
COLOR_AMBAR = "FEF3C7"

_FILL_HEADER = PatternFill(start_color=COLOR_AZUL_UNAD, end_color=COLOR_AZUL_UNAD, fill_type="solid")
_FILL_TITULO = PatternFill(start_color=COLOR_AZUL_CLARO, end_color=COLOR_AZUL_CLARO, fill_type="solid")
_FILL_ZEBRA = PatternFill(start_color=COLOR_ZEBRA, end_color=COLOR_ZEBRA, fill_type="solid")
_FILL_ALERTA = PatternFill(start_color=COLOR_AMBAR, end_color=COLOR_AMBAR, fill_type="solid")

_FONT_TITULO = Font(name="Calibri", size=13, bold=True, color=COLOR_AZUL_UNAD)
_FONT_SUBTITULO = Font(name="Calibri", size=9.5, italic=True, color="475569")
_FONT_HEADER = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_FONT_DATA = Font(name="Calibri", size=9.5, color=COLOR_TEXTO)
_FONT_BOLD = Font(name="Calibri", size=9.5, bold=True, color=COLOR_TEXTO)

_THIN_SIDE = Side(border_style="thin", color=COLOR_BORDE)
_BORDER_CELL = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)


def _limpiar_valor_excel(val: Any) -> Any:
    if val is None:
        return ""
    if isinstance(val, float) and pd.isna(val):
        return ""
    if isinstance(val, (list, set, tuple)):
        return "; ".join(str(x) for x in val)
    return val


def _escribir_hoja_tabla(
    wb: openpyxl.Workbook,
    nombre_hoja: str,
    titulo: str,
    subtitulo: str,
    columnas: Sequence[str],
    filas: Sequence[Sequence[Any]],
    primera_hoja: bool = False,
) -> Any:
    """Crea o reutiliza una hoja con encabezado institucional, tabla formateada y autoajuste de columnas."""
    ws = wb.active if primera_hoja else wb.create_sheet()
    ws.title = nombre_hoja[:31]
    ws.views.sheetView[0].showGridLines = True

    num_cols = max(len(columnas), 2)
    ultima_col_letra = get_column_letter(num_cols)

    # Fila 1: Título institucional
    ws.merge_cells(f"A1:{ultima_col_letra}1")
    ws["A1"] = f"UNAD - ECISA | {titulo}"
    ws["A1"].font = _FONT_TITULO
    ws["A1"].fill = _FILL_TITULO
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 24

    # Fila 2: Subtítulo y fecha de corte
    ws.merge_cells(f"A2:{ultima_col_letra}2")
    fecha_gen = datetime.now().strftime("%Y-%m-%d %H:%M")
    ws["A2"] = f"{subtitulo}  |  Generado: {fecha_gen}"
    ws["A2"].font = _FONT_SUBTITULO
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 18

    # Fila 4: Encabezados de tabla
    fila_hdr = 4
    ws.row_dimensions[fila_hdr].height = 22
    for idx_c, col_nom in enumerate(columnas, start=1):
        celda = ws.cell(row=fila_hdr, column=idx_c, value=str(col_nom))
        celda.font = _FONT_HEADER
        celda.fill = _FILL_HEADER
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        celda.border = _BORDER_CELL

    # Filas de datos
    if not filas:
        ws.merge_cells(f"A5:{ultima_col_letra}5")
        c_empty = ws["A5"]
        c_empty.value = "Sin registros disponibles bajo los filtros actuales."
        c_empty.font = _FONT_SUBTITULO
        c_empty.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    else:
        for idx_r, fila in enumerate(filas, start=fila_hdr + 1):
            es_zebra = (idx_r % 2 == 1)
            for idx_c, raw_val in enumerate(fila, start=1):
                val = _limpiar_valor_excel(raw_val)
                celda = ws.cell(row=idx_r, column=idx_c, value=val)
                celda.font = _FONT_DATA
                celda.border = _BORDER_CELL
                if es_zebra:
                    celda.fill = _FILL_ZEBRA
                if isinstance(val, int) and not isinstance(val, bool):
                    celda.alignment = Alignment(horizontal="right", vertical="center")
                    celda.number_format = "#,##0"
                elif isinstance(val, float):
                    celda.alignment = Alignment(horizontal="right", vertical="center")
                    celda.number_format = "#,##0.0"
                else:
                    celda.alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)

    # Inmovilizar encabezado y activar autofiltro
    ws.freeze_panes = f"A{fila_hdr + 1}"
    if filas:
        ws.auto_filter.ref = f"A{fila_hdr}:{ultima_col_letra}{fila_hdr + len(filas)}"

    # Autoajuste de ancho de columnas
    for idx_c in range(1, len(columnas) + 1):
        letra = get_column_letter(idx_c)
        max_len = len(str(columnas[idx_c - 1]))
        for idx_r in range(fila_hdr + 1, min(fila_hdr + 1 + len(filas), fila_hdr + 201)):
            val = ws.cell(row=idx_r, column=idx_c).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[letra].width = min(max(max_len + 4, 12), 46)

    return ws


def _workbook_a_bytes(wb: openpyxl.Workbook) -> bytes:
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


# =============================================================================
# 1. EXCEL INSTITUCIONAL: PANEL DOCENTE + DIPLOMADOS/MOOC + PENDIENTES
# =============================================================================

def generar_excel_panel_docente(
    stats: Dict[str, Any],
    docentes_resumen: List[Dict[str, Any]],
    df_diplomados: Optional[pd.DataFrame] = None,
    df_pendientes: Optional[pd.DataFrame] = None,
) -> bytes:
    """Genera libro Excel multi-hoja del Panel Gerencial Docente (ECISA)."""
    wb = openpyxl.Workbook()

    tot_doc = int(stats.get("total_docentes", 0))
    con_ing = int(stats.get("docentes_con_soporte_ingles", 0))
    con_dip = int(stats.get("docentes_con_diplomados_mooc", 0))

    # Hoja 1: Resumen Gerencial
    filas_kpi = [
        ("Criterio Estadístico", str(stats.get("modo_criterio", "estado_activo"))),
        ("Periodo Consultado", str(stats.get("filtro_periodo", "Todos"))),
        ("Docentes Contabilizados", tot_doc),
        ("Total Horas de Vinculación", int(stats.get("total_horas_vinculacion", 0))),
        ("Total Títulos Académicos", int(stats.get("total_estudios", 0))),
        ("Total Títulos de Posgrado", int(stats.get("total_posgrados", 0))),
        ("Docentes con Soporte de Inglés en Drive", con_ing),
        ("Docentes SIN Soporte de Inglés en Drive", int(stats.get("docentes_sin_soporte_ingles", max(tot_doc - con_ing, 0)))),
        ("Total Aportes Académicos", int(stats.get("total_aportes", 0))),
        ("Docentes SIN Aportes Registrados", int(stats.get("docentes_sin_aportes", 0))),
        ("Total Diplomados y Cursos MOOC", int(stats.get("total_diplomados_mooc", 0))),
        ("  - Diplomados", int(stats.get("total_diplomados", 0))),
        ("  - Cursos MOOC", int(stats.get("total_moocs", 0))),
        ("Docentes con Diplomados/MOOC", con_dip),
        ("Docentes SIN Diplomados/MOOC", int(stats.get("docentes_sin_diplomados_mooc", max(tot_doc - con_dip, 0)))),
    ]
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Resumen Gerencial",
        titulo="Panel Gerencial de Planta Docente, Cualificación y Soportes",
        subtitulo="Indicadores consolidados para Consejo de Escuela y Vicerrectoría",
        columnas=["Indicador", "Valor"],
        filas=filas_kpi,
        primera_hoja=True,
    )

    # Hoja 2: Planta Docente filtrada
    cols_doc = [
        "Documento",
        "Nombre Completo",
        "Correo Institucional",
        "Teléfono",
        "Estado",
        "Vigencia Contrato",
        "Periodo",
        "Centro",
        "Programa",
        "Modalidad",
        "Horas",
        "Nivel Formación Máx.",
        "Nivel Inglés",
        "Soporte Inglés (Drive)",
        "Títulos",
        "Diplomados/MOOC",
        "Aportes",
        "% Perfil Completo",
    ]
    filas_doc = []
    for d in docentes_resumen:
        prog = d.get("progreso_perfil") or {}
        filas_doc.append(
            [
                d.get("documento", ""),
                d.get("nombre_completo", ""),
                d.get("correo_institucional", ""),
                d.get("telefono") or "",
                d.get("estado", "A"),
                d.get("vigencia_contrato") or "",
                d.get("periodo_academico") or "",
                d.get("centro_descripcion") or "",
                d.get("programa_descripcion") or "",
                d.get("modalidad") or "",
                int(d.get("horas_vinculacion") or 0),
                d.get("nivel_formacion_maximo") or "",
                d.get("nivel_ingles") or "Sin certificar",
                d.get("soporte_ingles_url") or "",
                len(d.get("docente_estudios") or []),
                len(d.get("docente_diplomados_mooc") or []),
                len(d.get("docente_aportes") or []),
                int(prog.get("porcentaje", 0)),
            ]
        )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Planta Docente",
        titulo="Directorio Detallado de Docentes y Resoluciones",
        subtitulo=f"Total registros exportados: {len(filas_doc)}",
        columnas=cols_doc,
        filas=filas_doc,
    )

    # Hoja 3: Diplomados y Cursos MOOC
    cols_dip = ["Documento", "Docente", "Correo Institucional", "Centro", "Programa", "Tipo", "Nombre Diplomado / MOOC", "Fecha", "Enlace Soporte"]
    filas_dip = []
    if df_diplomados is not None and not df_diplomados.empty:
        for _, r in df_diplomados.iterrows():
            filas_dip.append(
                [
                    r.get("documento", ""),
                    r.get("docente", ""),
                    r.get("correo_institucional", ""),
                    r.get("centro", ""),
                    r.get("programa", ""),
                    r.get("tipo", ""),
                    r.get("nombre", ""),
                    r.get("fecha_realizacion", ""),
                    r.get("soporte_url", ""),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Diplomados y MOOC",
        titulo="Consolidado de Diplomados y Cursos MOOC Realizados",
        subtitulo=f"Total registros de cualificación: {len(filas_dip)}",
        columnas=cols_dip,
        filas=filas_dip,
    )

    # Hoja 4: Docentes Pendientes
    cols_pend = [
        "Documento",
        "Docente",
        "Correo Institucional",
        "Centro",
        "Programa",
        "Nivel Inglés",
        "Sin Soporte Inglés Drive",
        "Sin Aportes",
        "Sin Diplomados/MOOC",
        "% Perfil",
        "Pendientes Principales",
    ]
    filas_pend = []
    if df_pendientes is not None and not df_pendientes.empty:
        for _, r in df_pendientes.iterrows():
            filas_pend.append(
                [
                    r.get("documento", ""),
                    r.get("nombre_completo", ""),
                    r.get("correo_institucional", ""),
                    r.get("centro", ""),
                    r.get("programa", ""),
                    r.get("nivel_ingles", ""),
                    "SI" if r.get("sin_soporte_ingles") else "NO",
                    "SI" if r.get("sin_aportes") else "NO",
                    "SI" if r.get("sin_diplomados_mooc") else "NO",
                    int(r.get("progreso_pct", 0)),
                    r.get("pendientes_principales", ""),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Docentes Pendientes",
        titulo="Seguimiento de Docentes con Actualizaciones Pendientes",
        subtitulo=f"Total docentes en lista: {len(filas_pend)}",
        columnas=cols_pend,
        filas=filas_pend,
    )

    return _workbook_a_bytes(wb)


# =============================================================================
# 2. EXCEL INSTITUCIONAL: TABLERO DE APORTES DOCENTES
# =============================================================================

def generar_excel_tablero_aportes(
    df_aportes: pd.DataFrame,
    df_resumen_docentes: pd.DataFrame,
    kpis: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Genera libro Excel multi-hoja del Tablero de Control de Aportes Docentes."""
    wb = openpyxl.Workbook()
    kp = kpis or {}

    tot_apo = int(kp.get("total_aportes", len(df_aportes) if df_aportes is not None else 0))
    filas_res = [
        ("Aportes Únicos (sin doble conteo)", tot_apo),
        ("Docentes con Aportes", int(kp.get("docentes_con_aportes", 0))),
        ("Total Planta Docente (filtro)", int(kp.get("total_planta", 0))),
        ("% Participación Docente", round(float(kp.get("pct_participacion", 0.0)), 1)),
        ("Beneficiarios Impactados", int(kp.get("total_beneficiarios", 0))),
        ("Aportes con Soporte / Evidencia", int(kp.get("total_con_soporte", 0))),
        ("% Con Soporte", round(float(kp.get("pct_soporte", 0.0)), 1)),
        ("Colaboraciones Registradas", int(kp.get("total_colaboraciones", 0))),
    ]
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Resumen Aportes",
        titulo="Tablero de Control de Aportes Docentes — Resumen Ejecutivo",
        subtitulo="Consolidado institucional en 7 categorías ECISA",
        columnas=["Indicador", "Valor"],
        filas=filas_res,
        primera_hoja=True,
    )

    # Hoja 2: Resumen por Categoría
    filas_cat = []
    if df_aportes is not None and not df_aportes.empty and "categoria" in df_aportes.columns:
        grp = (
            df_aportes.groupby("categoria", as_index=False)
            .agg(Aportes=("id", "count"), Beneficiarios=("beneficiarios", "sum"), Con_Soporte=("tiene_soporte", "sum"))
            .sort_values("Aportes", ascending=False)
        )
        for _, r in grp.iterrows():
            pct_c = round((int(r["Aportes"]) / tot_apo * 100.0), 1) if tot_apo else 0.0
            filas_cat.append([r["categoria"], int(r["Aportes"]), pct_c, int(r["Beneficiarios"]), int(r["Con_Soporte"])])
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Por Categoria",
        titulo="Distribución de Aportes por Categoría Institucional",
        subtitulo="Participación y beneficiarios por eje misional",
        columnas=["Categoría", "Aportes Únicos", "% Participación", "Beneficiarios", "Con Soporte"],
        filas=filas_cat,
    )

    # Hoja 3: Detalle de Aportes
    cols_det = [
        "Fecha Realización",
        "Periodo",
        "Categoría",
        "Subcategoría",
        "Título",
        "Docente Titular",
        "Documento",
        "Centro",
        "Programa",
        "Beneficiarios",
        "Colaboradores",
        "Enlace Soporte",
    ]
    filas_det = []
    if df_aportes is not None and not df_aportes.empty:
        for _, r in df_aportes.iterrows():
            filas_det.append(
                [
                    r.get("fecha_realizacion", ""),
                    r.get("periodo_academico", ""),
                    r.get("categoria", ""),
                    r.get("subcategoria", ""),
                    r.get("titulo_visible") or r.get("titulo_aporte", ""),
                    r.get("docente", ""),
                    r.get("documento", ""),
                    r.get("centro", ""),
                    r.get("programa", ""),
                    int(r.get("beneficiarios") or 0),
                    r.get("otros_docentes_colaboradores", ""),
                    r.get("soporte_url", ""),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Detalle Aportes",
        titulo="Detalle Completo de Aportes Únicos Registrados",
        subtitulo=f"Total aportes exportados: {len(filas_det)}",
        columnas=cols_det,
        filas=filas_det,
    )

    # Hoja 4: Control por Docente
    cols_cd = [
        "Documento",
        "Docente",
        "Centro",
        "Programa",
        "Como Titular",
        "Como Colaborador",
        "Total Participaciones",
        "Beneficiarios (Titular)",
        "Con Soporte",
        "Categorías Cubiertas",
    ]
    filas_cd = []
    if df_resumen_docentes is not None and not df_resumen_docentes.empty:
        for _, r in df_resumen_docentes.iterrows():
            filas_cd.append(
                [
                    r.get("documento", ""),
                    r.get("nombre_completo", ""),
                    r.get("centro", ""),
                    r.get("programa", ""),
                    int(r.get("aportes_titular") or 0),
                    int(r.get("aportes_colaborador") or 0),
                    int(r.get("total_participaciones") or 0),
                    int(r.get("beneficiarios_titular") or 0),
                    int(r.get("con_soporte") or 0),
                    r.get("categorias_str", "-"),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Control por Docente",
        titulo="Seguimiento de Participación por Docente (Titular y Colaborador)",
        subtitulo=f"Total docentes en tabla: {len(filas_cd)}",
        columnas=cols_cd,
        filas=filas_cd,
    )

    return _workbook_a_bytes(wb)


# =============================================================================
# 3. EXCEL INSTITUCIONAL: MATRÍCULAS 2025-2026
# =============================================================================

def generar_excel_matriculas(
    stats: Dict[str, Any],
    filtro_anio: str = "Todos",
) -> bytes:
    """Genera libro Excel multi-hoja de Analítica de Matrículas (2025-2026)."""
    wb = openpyxl.Workbook()
    tot = int(stats.get("total_matriculas", 0))
    ant = int(stats.get("total_antiguos", 0))
    nue = int(stats.get("total_nuevos", 0))
    otr = int(stats.get("total_continuidad_otros", 0))

    # Hoja 1: Resumen Ejecutivo
    filas_kpi = [
        ("Filtro de Año Aplicado", str(filtro_anio)),
        ("Total Actas de Matrícula", tot),
        ("Estudiantes Únicos (por Documento)", int(stats.get("estudiantes_unicos", 0))),
        ("Estudiantes Antiguos", ant),
        ("% Antiguos", round((ant / tot * 100.0), 1) if tot else 0.0),
        ("Estudiantes Nuevos", nue),
        ("% Nuevos", round((nue / tot * 100.0), 1) if tot else 0.0),
        ("Continuidad / Aplazados / Otros", otr),
    ]
    for anio_k, cant_k in sorted((stats.get("por_anio") or {}).items()):
        filas_kpi.append((f"Actas Año {anio_k}", int(cant_k)))

    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Resumen Ejecutivo",
        titulo=f"Analítica de Matrículas ECISA (Vista: {filtro_anio})",
        subtitulo="Consolidado gerencial de actas 2025 y 2026",
        columnas=["Indicador", "Valor"],
        filas=filas_kpi,
        primera_hoja=True,
    )

    def _tabla_dic(nombre_hoja: str, titulo_h: str, col_etq: str, dic: Dict[str, int]) -> None:
        filas = []
        for k, v in sorted((dic or {}).items(), key=lambda x: x[1], reverse=True):
            pct = round((int(v) / tot * 100.0), 1) if tot else 0.0
            filas.append([k, int(v), pct])
        _escribir_hoja_tabla(
            wb,
            nombre_hoja=nombre_hoja,
            titulo=titulo_h,
            subtitulo=f"Filtro año: {filtro_anio} | Total actas: {tot}",
            columnas=[col_etq, "Matrículas", "% Participación"],
            filas=filas,
        )

    _tabla_dic("Por Centro", "Matrículas por Centro Regional (CEAD / CCAV / UDR)", "Centro Regional", stats.get("por_centro") or {})
    _tabla_dic("Por Programa", "Matrículas por Programa Académico (ECISA)", "Programa Académico", stats.get("por_programa") or {})
    _tabla_dic("Por Periodo", "Matrículas por Periodo Académico", "Periodo", stats.get("por_periodo") or {})

    # Hoja 5: Condición, Estrato y Sexo
    filas_soc = []
    for dim, clave in [("Condición", "por_condicion"), ("Estrato", "por_estrato"), ("Sexo", "por_sexo")]:
        for k, v in sorted((stats.get(clave) or {}).items(), key=lambda x: x[1], reverse=True):
            pct = round((int(v) / tot * 100.0), 1) if tot else 0.0
            filas_soc.append([dim, k, int(v), pct])
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Condicion Estrato Sexo",
        titulo="Distribución por Condición, Estrato Socioeconómico y Sexo",
        subtitulo=f"Filtro año: {filtro_anio}",
        columnas=["Dimensión", "Categoría", "Matrículas", "% Participación"],
        filas=filas_soc,
    )

    return _workbook_a_bytes(wb)


# =============================================================================
# 4. EXCEL INSTITUCIONAL: PROYECCIÓN VS EJECUCIÓN DE CRÉDITOS ECISA 2026
# =============================================================================

def generar_excel_creditos_ecisa(resumen: Dict[str, Any]) -> bytes:
    """Genera libro Excel multi-hoja de Proyección vs Ejecución de Créditos ECISA 2026."""
    wb = openpyxl.Workbook()

    filas_res = [
        ("Créditos Proyectados (proy_zon)", round(float(resumen.get("total_proyectado", 0.0)), 1)),
        ("Créditos Realizados (creditos)", round(float(resumen.get("total_realizado", 0.0)), 1)),
        ("Diferencia Neta (Realizados - Proyectados)", round(float(resumen.get("diferencia", 0.0)), 1)),
        ("% Cumplimiento Global", round(float(resumen.get("cumplimiento_pct", 0.0)), 1)),
    ]
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Resumen Global",
        titulo="Proyección vs Ejecución de Créditos ECISA 2026",
        subtitulo="Balance consolidado por CEAD y Programa SNIES",
        columnas=["Indicador", "Valor"],
        filas=filas_res,
        primera_hoja=True,
    )

    df_cead = resumen.get("df_por_cead")
    filas_cead = []
    if df_cead is not None and not df_cead.empty:
        for _, r in df_cead.iterrows():
            filas_cead.append(
                [
                    r.get("nombrecead", ""),
                    round(float(r.get("proy_zon", 0.0)), 1),
                    round(float(r.get("creditos", 0.0)), 1),
                    round(float(r.get("diferencia", 0.0)), 1),
                    round(float(r.get("cumplimiento_pct", 0.0)), 1),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Por CEAD",
        titulo="Comparativo de Créditos por Centro Regional (CEAD)",
        subtitulo="Proyectado (proy_zon) vs Realizado (creditos)",
        columnas=["CEAD", "Proyectado", "Realizado", "Diferencia", "% Cumplimiento"],
        filas=filas_cead,
    )

    df_prog = resumen.get("df_por_programa")
    filas_prog = []
    if df_prog is not None and not df_prog.empty:
        for _, r in df_prog.iterrows():
            filas_prog.append(
                [
                    r.get("codigo_real_snies", ""),
                    r.get("pro_descripcion", ""),
                    round(float(r.get("proy_zon", 0.0)), 1),
                    round(float(r.get("creditos", 0.0)), 1),
                    round(float(r.get("diferencia", 0.0)), 1),
                    round(float(r.get("cumplimiento_pct", 0.0)), 1),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Por Programa SNIES",
        titulo="Comparativo de Créditos por Programa Académico (SNIES)",
        subtitulo="Proyectado (proy_zon) vs Realizado (creditos)",
        columnas=["Código SNIES", "Programa Académico", "Proyectado", "Realizado", "Diferencia", "% Cumplimiento"],
        filas=filas_prog,
    )

    df_det = resumen.get("df_detalle")
    filas_det = []
    if df_det is not None and not df_det.empty:
        for _, r in df_det.iterrows():
            filas_det.append(
                [
                    r.get("codigo_real_snies", ""),
                    r.get("pro_descripcion", ""),
                    r.get("nombrecead", ""),
                    round(float(r.get("proy_zon", 0.0)), 1),
                    round(float(r.get("creditos", 0.0)), 1),
                    round(float(r.get("diferencia", 0.0)), 1),
                    round(float(r.get("cumplimiento_pct", 0.0)), 1),
                ]
            )
    _escribir_hoja_tabla(
        wb,
        nombre_hoja="Cruce Programa x CEAD",
        titulo="Detalle Completo: Programa Académico × Centro Regional",
        subtitulo=f"Total cruces exportados: {len(filas_det)}",
        columnas=["Código SNIES", "Programa Académico", "CEAD", "Proyectado", "Realizado", "Diferencia", "% Cumplimiento"],
        filas=filas_det,
    )

    return _workbook_a_bytes(wb)

"""
Servicio de generación de informes PDF en memoria usando `fpdf2` y `BytesIO`.
Adaptado para incluir toda la información de Resoluciones Docentes (UNAD):
  a) Ficha individual de un docente (`generar_pdf_ficha_docente`): Datos personales, resolución de vinculación,
     programa/centro/escuela, nivel de inglés, estudios y aportes con enlaces a Drive.
  b) Informe consolidado gerencial (`generar_pdf_informe_consolidado`): KPIs de contratación,
     distribución por nivel de inglés, modalidad, centro, formación y aportes.
"""

from datetime import datetime
from io import BytesIO
from typing import Any, Dict, List, Optional
from fpdf import FPDF


def _texto_latin1(texto: Any) -> str:
    """Normaliza cadenas Unicode a Latin-1 de manera segura para las fuentes core (Helvetica) de fpdf2."""
    if texto is None:
        return "-"
    cadena = str(texto)
    reemplazos = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2026": "...",
    }
    for orig, dest in reemplazos.items():
        cadena = cadena.replace(orig, dest)
    return cadena.encode("latin-1", errors="replace").decode("latin-1")


def _formatear_moneda(valor: Any) -> str:
    if valor is None:
        return "-"
    try:
        num = float(valor)
        return f"$ {num:,.0f}".replace(",", ".")
    except Exception:
        return str(valor)


class ReporteAcademicoPDF(FPDF):
    """Clase base FPDF con encabezado y pie de página institucional."""

    def __init__(self, titulo_reporte: str, subtitulo_reporte: str = "") -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.titulo_reporte = _texto_latin1(titulo_reporte)
        self.subtitulo_reporte = _texto_latin1(subtitulo_reporte)
        self.fecha_generacion = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.set_auto_page_break(auto=True, margin=18)

    def header(self) -> None:
        self.set_fill_color(0, 75, 135)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.cell(
            0,
            10,
            _texto_latin1("SISTEMA DE GESTION ACADEMICA Y RESOLUCIONES DOCENTES"),
            border=0,
            new_x="LMARGIN",
            new_y="NEXT",
            align="C",
            fill=True,
        )

        self.set_text_color(30, 41, 59)
        self.set_font("Helvetica", "B", 11)
        self.ln(2)
        self.cell(
            0,
            6,
            self.titulo_reporte,
            border=0,
            new_x="LMARGIN",
            new_y="NEXT",
            align="C",
        )

        if self.subtitulo_reporte:
            self.set_font("Helvetica", "I", 9)
            self.set_text_color(100, 116, 139)
            self.cell(
                0,
                5,
                self.subtitulo_reporte,
                border=0,
                new_x="LMARGIN",
                new_y="NEXT",
                align="C",
            )

        self.set_font("Helvetica", "", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            5,
            _texto_latin1(f"Fecha de generacion: {self.fecha_generacion}"),
            border=0,
            new_x="LMARGIN",
            new_y="NEXT",
            align="R",
        )
        self.set_draw_color(203, 213, 225)
        self.line(10, self.get_y() + 1, 200, self.get_y() + 1)
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_draw_color(203, 213, 225)
        self.line(10, self.get_y(), 200, self.get_y())
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            8,
            _texto_latin1(f"Sistema de Gestion Academica | Pagina {self.page_no()}/{{nb}}"),
            align="C",
        )

    def seccion_titulo(self, texto: str) -> None:
        self.set_fill_color(241, 245, 249)
        self.set_text_color(0, 75, 135)
        self.set_font("Helvetica", "B", 10)
        self.cell(
            0,
            7,
            _texto_latin1(f"  {texto}"),
            border=1,
            new_x="LMARGIN",
            new_y="NEXT",
            align="L",
            fill=True,
        )
        self.ln(2)


def generar_pdf_ficha_docente(
    docente: Dict[str, Any],
    estudios: List[Dict[str, Any]],
    aportes: List[Dict[str, Any]],
    diplomados_mooc: Optional[List[Dict[str, Any]]] = None,
) -> bytes:
    """
    Genera en memoria (`bytes`) la Ficha Individual / Hoja de Vida y Resolución de Vinculación de un docente.
    """
    from src.services.docentes_svc import consolidar_estudios_docente, resumir_titulos_por_nivel

    estudios = consolidar_estudios_docente(docente, estudios)
    resumen_niveles = resumir_titulos_por_nivel(docente, estudios)
    diplomados_lista = list(diplomados_mooc or [])

    nombre = docente.get("nombre_completo", "Docente")
    documento = docente.get("documento", "N/A")
    res_num = docente.get("resolucion_numero") or "S/N"

    pdf = ReporteAcademicoPDF(
        titulo_reporte=f"FICHA INDIVIDUAL DOCENTE: {nombre}",
        subtitulo_reporte=f"Documento: {documento} | Resolucion Nro: {res_num} | Periodo: {docente.get('periodo_academico') or '-'}",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    # 1. Datos Personales y Competencia en Inglés
    pdf.seccion_titulo("1. Identificacion, Contacto y Competencia en Ingles")
    pdf.set_text_color(30, 41, 59)

    detalle_ing = docente.get("detalle_ingles_original")
    nivel_ing_mostrar = docente.get("nivel_ingles", "Sin certificar")
    if detalle_ing and detalle_ing != nivel_ing_mostrar:
        nivel_ing_mostrar = f"{nivel_ing_mostrar} ({detalle_ing})"

    estado_cod = str(docente.get("estado") or "A").strip().upper()
    estado_txt = "Retirado (R)" if estado_cod.startswith("R") else "Activo (A)"

    campos_personales = [
        ("Nombre Completo:", docente.get("nombre_completo", "-")),
        ("Documento / Estado:", f"{docente.get('documento', '-')}  |  Estado: {estado_txt}"),
        ("Correo Institucional:", docente.get("correo_institucional", "-")),
        ("Correo Personal / Telefono:", f"{docente.get('email_personal') or '-'}  |  Tel: {docente.get('telefono') or '-'}"),
        ("Nivel Maximo de Formacion:", docente.get("nivel_formacion_maximo") or "-"),
        ("Titulo(s) de Pregrado:", resumen_niveles.get("Pregrado", "-")),
        ("Especializacion(es):", resumen_niveles.get("Especialización", "-")),
        ("Maestria(s):", resumen_niveles.get("Maestría", "-")),
        ("Doctorado(s):", resumen_niveles.get("Doctorado", "-")),
        ("Nivel de Ingles (MCER):", nivel_ing_mostrar),
        (
            "Soporte Certificado Ingles:",
            "Registrado en Google Drive" if docente.get("soporte_ingles_url") else "Sin soporte adjunto",
        ),
    ]

    for etiqueta, valor in campos_personales:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(52, 5.5, _texto_latin1(etiqueta), border=0)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.multi_cell(0, 5.5, _texto_latin1(valor), border=0, new_x="LMARGIN", new_y="NEXT")

    if docente.get("soporte_ingles_url"):
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(0, 75, 135)
        pdf.cell(
            0,
            5,
            _texto_latin1(f"Enlace Drive Ingles: {docente['soporte_ingles_url']}"),
            border=0,
            new_x="LMARGIN",
            new_y="NEXT",
            link=str(docente["soporte_ingles_url"]),
        )
        pdf.set_text_color(30, 41, 59)

    pdf.ln(3)

    # 2. Datos de Resolución y Vinculación Académica
    pdf.seccion_titulo("2. Datos de Resolucion y Vinculacion Academica")
    campos_vinculacion = [
        (
            "Resolucion / Fecha / Estado:",
            f"Res. {docente.get('resolucion_numero') or '-'} del {docente.get('resolucion_fecha') or '-'} "
            f"(Estado: {docente.get('estado_aceptacion') or '-'})",
        ),
        (
            "Periodo / Modalidad / Horas:",
            f"Periodo {docente.get('periodo_academico') or '-'} | {docente.get('modalidad') or '-'} | "
            f"{docente.get('horas_vinculacion') or 0} horas",
        ),
        (
            "Vigencia Vinculacion:",
            f"Inicio: {docente.get('fecha_inicio') or '-'}  ->  Termina: {docente.get('fecha_termina') or '-'} "
            f"(Ultima vinc.: {docente.get('ultima_vinculacion') or '-'})",
        ),
        ("Escuela:", f"{docente.get('escuela_descripcion') or '-'} (Cod. {docente.get('escuela_codigo') or '-'})"),
        ("Centro / Zona:", f"{docente.get('centro_descripcion') or '-'} | {docente.get('zona_descripcion') or '-'}"),
        ("Programa Academico:", f"{docente.get('programa_descripcion') or '-'} (Cod. {docente.get('programa_codigo') or '-'})"),
        (
            "Salario Mensual / Total:",
            f"Mensual: {_formatear_moneda(docente.get('salario_mensual'))}  |  "
            f"Total Vinculacion: {_formatear_moneda(docente.get('total_vinculacion'))}",
        ),
        ("DOFE / Docente Nuevo:", f"DOFE: {docente.get('dofe') or '-'}  |  Nuevo: {docente.get('es_nuevo') or '-'}"),
    ]

    for etiqueta, valor in campos_vinculacion:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(52, 5.5, _texto_latin1(etiqueta), border=0)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(0, 5.5, _texto_latin1(valor)[:95], border=0, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 3. Formación Académica (Estudios)
    pdf.seccion_titulo(f"3. Formacion Academica ({len(estudios)} titulos registrados)")
    if not estudios:
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.cell(
            0,
            6,
            _texto_latin1("No se han registrado estudios detallados para este docente."),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    else:
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(28, 6.5, _texto_latin1("Nivel"), border=1, fill=True)
        pdf.cell(72, 6.5, _texto_latin1("Titulo Obtenido"), border=1, fill=True)
        pdf.cell(52, 6.5, _texto_latin1("Universidad"), border=1, fill=True)
        pdf.cell(14, 6.5, _texto_latin1("Anio"), border=1, align="C", fill=True)
        pdf.cell(24, 6.5, _texto_latin1("Soporte"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for est in estudios:
            nivel = _texto_latin1(est.get("nivel_formacion", "-"))[:16]
            titulo = _texto_latin1(est.get("titulo_obtenido", "-"))[:44]
            univ = _texto_latin1(est.get("universidad", "-"))[:31]
            anio = _texto_latin1(est.get("anio_graduacion") or "-")
            url_sop = est.get("soporte_url")

            pdf.cell(28, 6.5, nivel, border=1)
            pdf.cell(72, 6.5, titulo, border=1)
            pdf.cell(52, 6.5, univ, border=1)
            pdf.cell(14, 6.5, anio, border=1, align="C")
            if url_sop:
                pdf.set_text_color(0, 75, 135)
                pdf.cell(
                    24,
                    6.5,
                    _texto_latin1("Abrir Drive"),
                    border=1,
                    align="C",
                    new_x="LMARGIN",
                    new_y="NEXT",
                    link=str(url_sop),
                )
                pdf.set_text_color(30, 41, 59)
            else:
                pdf.cell(24, 6.5, _texto_latin1("No adjunto"), border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)

    # 4. Diplomados y Cursos MOOC
    if diplomados_lista:
        pdf.seccion_titulo(f"4. Diplomados y Cursos MOOC ({len(diplomados_lista)} registrados)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(28, 6.5, _texto_latin1("Tipo"), border=1, fill=True)
        pdf.cell(106, 6.5, _texto_latin1("Nombre del Diplomado o Curso MOOC"), border=1, fill=True)
        pdf.cell(26, 6.5, _texto_latin1("Fecha"), border=1, align="C", fill=True)
        pdf.cell(30, 6.5, _texto_latin1("Soporte"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for dip in diplomados_lista:
            t_dip = _texto_latin1(dip.get("tipo") or "Diplomado")[:16]
            n_dip = _texto_latin1(dip.get("nombre") or "-")[:62]
            f_dip = _texto_latin1(str(dip.get("fecha_realizacion") or "-")[:10])
            u_dip = str(dip.get("soporte_url") or "").strip()

            pdf.cell(28, 6.2, t_dip, border=1)
            pdf.cell(106, 6.2, n_dip, border=1)
            pdf.cell(26, 6.2, f_dip, border=1, align="C")
            if u_dip:
                pdf.set_text_color(0, 75, 135)
                pdf.cell(30, 6.2, _texto_latin1("Abrir Enlace"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", link=u_dip)
                pdf.set_text_color(30, 41, 59)
            else:
                pdf.cell(30, 6.2, _texto_latin1("No adjunto"), border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    # 5. Aportes Académicos
    num_sec_apo = "5" if diplomados_lista else "4"
    pdf.seccion_titulo(f"{num_sec_apo}. Aportes Academicos e Institucionales ({len(aportes)} registrados)")
    if not aportes:
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.cell(
            0,
            6,
            _texto_latin1("No se han registrado aportes para este docente."),
            new_x="LMARGIN",
            new_y="NEXT",
        )
    else:
        for idx, ap in enumerate(aportes, start=1):
            cat = _texto_latin1(ap.get("categoria", "-"))
            sub = _texto_latin1(ap.get("subcategoria") or "-")
            tit_raw = str(ap.get("titulo_aporte") or "").strip()
            tit = _texto_latin1(tit_raw if tit_raw else (ap.get("subcategoria") or "Sin titulo"))
            per = _texto_latin1(ap.get("periodo_academico", "-"))
            f_real = _texto_latin1(str(ap.get("fecha_realizacion") or "-")[:10])
            ben = ap.get("beneficiarios") if ap.get("beneficiarios") is not None else 0
            colabs = _texto_latin1(ap.get("otros_docentes_colaboradores") or "")
            desc = _texto_latin1(ap.get("descripcion") or "Sin descripcion adicional.")
            url_ap = ap.get("soporte_url")

            pdf.set_font("Helvetica", "B", 8.5)
            pdf.cell(
                0,
                5.5,
                _texto_latin1(f"{idx}. [{cat} - {sub} | Periodo {per}] {tit}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_font("Helvetica", "", 8)
            pdf.cell(
                0,
                4.8,
                _texto_latin1(f"   Fecha realizacion: {f_real} | Beneficiarios: {ben}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            if colabs and colabs != "-":
                pdf.multi_cell(0, 4.8, _texto_latin1(f"   Otros docentes colaboradores: {colabs}"), new_x="LMARGIN", new_y="NEXT")
            pdf.multi_cell(0, 5, _texto_latin1(f"   Descripcion: {desc}"), new_x="LMARGIN", new_y="NEXT")
            if url_ap:
                pdf.set_font("Helvetica", "I", 8)
                pdf.set_text_color(0, 75, 135)
                etq_sop = "Soporte Drive" if "drive.google.com" in str(url_ap).lower() else "Enlace soporte"
                pdf.cell(
                    0,
                    5,
                    _texto_latin1(f"   {etq_sop}: {url_ap}"),
                    new_x="LMARGIN",
                    new_y="NEXT",
                    link=str(url_ap),
                )
                pdf.set_text_color(30, 41, 59)
            pdf.ln(1.5)

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()


def generar_pdf_informe_consolidado(
    stats: Dict[str, Any],
    docentes_resumen: List[Dict[str, Any]],
) -> bytes:
    """
    Genera en memoria (`bytes`) el Informe Consolidado Gerencial con estadísticas de resoluciones,
    niveles de inglés, centros, formación y aportes.
    """
    pdf = ReporteAcademicoPDF(
        titulo_reporte="INFORME CONSOLIDADO GERENCIAL - RESOLUCIONES Y GESTION DOCENTE",
        subtitulo_reporte="Resumen Estadistico de Vinculacion, Ingles (MCER), Formacion de Posgrado y Aportes",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    total_docentes = max(int(stats.get("total_docentes", 0)), 0)
    total_retirados = int(stats.get("total_docentes_retirados", 0))
    total_vencidos = int(stats.get("total_docentes_fecha_vencida", 0))
    modo_crit = stats.get("modo_criterio", "estado_activo")
    filtro_per = stats.get("filtro_periodo", "Todos")
    total_estudios = int(stats.get("total_estudios", 0))
    total_posgrados = int(stats.get("total_posgrados", 0))
    total_aportes = int(stats.get("total_aportes", 0))
    total_dip_mooc = int(stats.get("total_diplomados_mooc", 0))
    total_dip = int(stats.get("total_diplomados", 0))
    total_mooc = int(stats.get("total_moocs", 0))
    docs_con_dip = int(stats.get("docentes_con_diplomados_mooc", 0))
    con_soporte_ing = int(stats.get("docentes_con_soporte_ingles", 0))
    sin_soporte_ing = int(stats.get("docentes_sin_soporte_ingles", max(total_docentes - con_soporte_ing, 0)))
    sin_aportes = int(stats.get("docentes_sin_aportes", 0))
    sin_dip_mooc = int(stats.get("docentes_sin_diplomados_mooc", max(total_docentes - docs_con_dip, 0)))
    total_horas = int(stats.get("total_horas_vinculacion", 0))
    suma_vinculacion = float(stats.get("suma_total_vinculacion", 0.0))

    if modo_crit == "vigentes_fecha_termina":
        desc_criterio = f"Vigentes Hoy (Estado 'A' y FECHA TERMINA >= Hoy | Periodo: {filtro_per})"
    elif modo_crit == "todos_registrados":
        desc_criterio = f"Historico Completo (Activos 'A' y Retirados 'R' | Periodo: {filtro_per})"
    else:
        desc_criterio = f"Estado Activo ('A') - Excluye Retirados 'R' (Periodo: {filtro_per})"

    # 1. Indicadores Clave
    pdf.seccion_titulo("1. Indicadores Clave del Cuerpo Docente (Criterio Hibrido Estado / Vigencia)")
    pdf.set_text_color(30, 41, 59)

    kpis = [
        ("Criterio Estadistico Aplicado:", desc_criterio),
        (
            "Docentes Contabilizados en Informe:",
            f"{total_docentes} (Retirados 'R': {total_retirados} | Con FECHA TERMINA vencida: {total_vencidos})",
        ),
        ("Total Horas Contratadas en Resoluciones:", f"{total_horas:,}".replace(",", ".")),
        ("Valor Total Consolidado de Vinculacion:", _formatear_moneda(suma_vinculacion)),
        ("Docentes con Certificado de Ingles en Drive:", f"{con_soporte_ing} de {total_docentes} (Pendientes: {sin_soporte_ing})"),
        ("Total de Titulos Academicos Desglosados:", f"{total_estudios} ({total_posgrados} de Posgrado)"),
        ("Diplomados y Cursos MOOC Registrados:", f"{total_dip_mooc} ({total_dip} Diplomados / {total_mooc} MOOC | {docs_con_dip} docentes; Pendientes: {sin_dip_mooc})"),
        ("Total de Aportes Academicos Registrados:", f"{total_aportes} (Docentes sin aportes: {sin_aportes})"),
    ]
    for k, v in kpis:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(90, 5.5, _texto_latin1(k))
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(0, 5.5, _texto_latin1(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 2. Tabla de Distribución por Nivel de Inglés
    pdf.seccion_titulo("2. Distribucion de Docentes por Nivel de Ingles (MCER)")
    pdf.set_fill_color(0, 75, 135)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(90, 6.5, _texto_latin1("Nivel de Ingles"), border=1, fill=True)
    pdf.cell(50, 6.5, _texto_latin1("Cantidad de Docentes"), border=1, align="C", fill=True)
    pdf.cell(50, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 8.5)
    dist_ingles: Dict[str, int] = stats.get("distribucion_ingles", {})
    for nivel, cant in dist_ingles.items():
        porcentaje = (cant / total_docentes * 100.0) if total_docentes > 0 else 0.0
        pdf.cell(90, 6, _texto_latin1(nivel), border=1)
        pdf.cell(50, 6, str(cant), border=1, align="C")
        pdf.cell(50, 6, f"{porcentaje:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 3. Tabla de Distribución por Centro y Modalidad
    dist_centro: Dict[str, int] = stats.get("distribucion_centro", {})
    if dist_centro:
        pdf.seccion_titulo("3. Distribucion de Docentes por Centro (CEAD / CCAV / UDR)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(110, 6.5, _texto_latin1("Centro"), border=1, fill=True)
        pdf.cell(40, 6.5, _texto_latin1("Docentes"), border=1, align="C", fill=True)
        pdf.cell(40, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8.5)
        for cen, cant in sorted(dist_centro.items(), key=lambda x: x[1], reverse=True):
            porcentaje = (cant / total_docentes * 100.0) if total_docentes > 0 else 0.0
            pdf.cell(110, 6, _texto_latin1(cen)[:60], border=1)
            pdf.cell(40, 6, str(cant), border=1, align="C")
            pdf.cell(40, 6, f"{porcentaje:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 4. Tabla de Aportes por Categoría
    pdf.seccion_titulo("4. Consolidado de Aportes por Categoria Institucional")
    pdf.set_fill_color(0, 75, 135)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.cell(90, 6.5, _texto_latin1("Categoria de Aporte"), border=1, fill=True)
    pdf.cell(50, 6.5, _texto_latin1("Total Aportes"), border=1, align="C", fill=True)
    pdf.cell(50, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "", 8.5)
    dist_aportes: Dict[str, int] = stats.get("distribucion_aportes", {})
    for cat, cant in dist_aportes.items():
        porcentaje = (cant / total_aportes * 100.0) if total_aportes > 0 else 0.0
        pdf.cell(90, 6, _texto_latin1(cat), border=1)
        pdf.cell(50, 6, str(cant), border=1, align="C")
        pdf.cell(50, 6, f"{porcentaje:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)

    # 5. Listado Resumido de Docentes en la Consulta (Incluyendo Títulos de Pregrado y Posgrado)
    if docentes_resumen:
        from src.services.docentes_svc import resumir_titulos_por_nivel

        pdf.seccion_titulo(
            f"5. Listado de Docentes y Titulos Academicos (Pregrado y Posgrados) ({len(docentes_resumen)} registros)"
        )
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7)
        pdf.cell(20, 6.5, _texto_latin1("Documento"), border=1, fill=True)
        pdf.cell(44, 6.5, _texto_latin1("Nombre Completo"), border=1, fill=True)
        pdf.cell(20, 6.5, _texto_latin1("Nivel Max."), border=1, align="C", fill=True)
        pdf.cell(38, 6.5, _texto_latin1("Titulo Pregrado"), border=1, fill=True)
        pdf.cell(52, 6.5, _texto_latin1("Titulos Posgrado (Esp / Maestria / Doc)"), border=1, fill=True)
        pdf.cell(16, 6.5, _texto_latin1("Ingles"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 6.5)
        for d in docentes_resumen[:120]:
            res_tit = d.get("resumen_titulos") or resumir_titulos_por_nivel(d, d.get("docente_estudios"))
            pre_txt = res_tit.get("Pregrado", "-")
            pos_partes = []
            if res_tit.get("Doctorado") and res_tit["Doctorado"] != "-":
                pos_partes.append(f"Doc: {res_tit['Doctorado']}")
            if res_tit.get("Maestría") and res_tit["Maestría"] != "-":
                pos_partes.append(f"Mag: {res_tit['Maestría']}")
            if res_tit.get("Especialización") and res_tit["Especialización"] != "-":
                pos_partes.append(f"Esp: {res_tit['Especialización']}")
            pos_txt = " | ".join(pos_partes) if pos_partes else "-"

            doc_num = _texto_latin1(d.get("documento", "-"))[:13]
            nom = _texto_latin1(d.get("nombre_completo", "-"))[:27]
            form = _texto_latin1(d.get("nivel_formacion_maximo") or "-")[:12]
            pre_cell = _texto_latin1(pre_txt)[:25]
            pos_cell = _texto_latin1(pos_txt)[:35]
            niv = _texto_latin1(d.get("nivel_ingles", "-"))[:10]

            pdf.cell(20, 6, doc_num, border=1)
            pdf.cell(44, 6, nom, border=1)
            pdf.cell(20, 6, form, border=1, align="C")
            pdf.cell(38, 6, pre_cell, border=1)
            pdf.cell(52, 6, pos_cell, border=1)
            pdf.cell(16, 6, niv, border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()


def generar_pdf_informe_matriculas(
    stats: Dict[str, Any],
    filtro_anio: str = "Todos",
    analisis_oficial: str = "",
) -> bytes:
    """
    Genera en memoria (`bytes`) el Informe Ejecutivo Consolidado de Matrículas (Actas 2025 y 2026)
    con desglose por Año, Periodo, Centro (CEAD/CCAV/UDR), Programa Académico y Condición (Nuevos vs Antiguos).
    """
    subtitulo = (
        f"Consolidado General de Actas de Matricula (Filtro Anio: {filtro_anio})"
        if filtro_anio != "Todos"
        else "Comparativo Consolidado de Actas de Matricula 2025 y 2026 (ECISA - ZCBC)"
    )
    pdf = ReporteAcademicoPDF(
        titulo_reporte="INFORME EJECUTIVO DE MATRICULAS POR PERIODO, CENTRO Y PROGRAMA",
        subtitulo_reporte=subtitulo,
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    total_mat = max(int(stats.get("total_matriculas", 0)), 0)
    est_unicos = int(stats.get("estudiantes_unicos", 0))
    nuevos = int(stats.get("total_nuevos", 0))
    antiguos = int(stats.get("total_antiguos", 0))
    otros = int(stats.get("total_continuidad_otros", 0))

    # 1. KPIs Globales
    pdf.seccion_titulo("1. Resumen Ejecutivo de Matricula")
    pdf.set_text_color(30, 41, 59)
    kpis = [
        ("Total Actas de Matricula Registradas:", f"{total_mat:,}".replace(",", ".")),
        ("Total Estudiantes Unicos (por Documento):", f"{est_unicos:,}".replace(",", ".")),
        (
            "Estudiantes Antiguos:",
            f"{antiguos:,} ({(antiguos / total_mat * 100):.1f}%)".replace(",", ".") if total_mat else "0",
        ),
        (
            "Estudiantes Nuevos:",
            f"{nuevos:,} ({(nuevos / total_mat * 100):.1f}%)".replace(",", ".") if total_mat else "0",
        ),
        ("Continuidad / Aplazados / Otros:", f"{otros:,}".replace(",", ".")),
    ]
    for k, v in kpis:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(85, 5.5, _texto_latin1(k))
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(0, 5.5, _texto_latin1(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 2. Comparativo por Año y Condición
    por_anio: Dict[str, int] = stats.get("por_anio", {})
    if por_anio:
        pdf.seccion_titulo("2. Evolucion de Matriculas por Anio de Acta")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(70, 6.5, _texto_latin1("Anio del Acta"), border=1, fill=True)
        pdf.cell(60, 6.5, _texto_latin1("Total Matriculas"), border=1, align="C", fill=True)
        pdf.cell(60, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8.5)
        for anio, cant in sorted(por_anio.items()):
            pct = (cant / total_mat * 100.0) if total_mat else 0.0
            pdf.cell(70, 6, _texto_latin1(f"Actas {anio}"), border=1)
            pdf.cell(60, 6, f"{cant:,}".replace(",", "."), border=1, align="C")
            pdf.cell(60, 6, f"{pct:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 3. Distribución por Centro (CEAD / CCAV / UDR)
    por_centro: Dict[str, int] = stats.get("por_centro", {})
    if por_centro:
        pdf.seccion_titulo("3. Distribucion de Matriculas por Centro (CEAD / CCAV / UDR)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(100, 6.5, _texto_latin1("Centro Regional"), border=1, fill=True)
        pdf.cell(45, 6.5, _texto_latin1("Matriculas"), border=1, align="C", fill=True)
        pdf.cell(45, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8.5)
        for cen, cant in sorted(por_centro.items(), key=lambda x: x[1], reverse=True):
            pct = (cant / total_mat * 100.0) if total_mat else 0.0
            pdf.cell(100, 6, _texto_latin1(cen)[:55], border=1)
            pdf.cell(45, 6, f"{cant:,}".replace(",", "."), border=1, align="C")
            pdf.cell(45, 6, f"{pct:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 4. Distribución por Programa Académico
    por_programa: Dict[str, int] = stats.get("por_programa", {})
    if por_programa:
        pdf.seccion_titulo("4. Matriculas por Programa Academico")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(120, 6.5, _texto_latin1("Programa Academico"), border=1, fill=True)
        pdf.cell(35, 6.5, _texto_latin1("Matriculas"), border=1, align="C", fill=True)
        pdf.cell(35, 6.5, _texto_latin1("Participacion"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8)
        for prog, cant in sorted(por_programa.items(), key=lambda x: x[1], reverse=True):
            pct = (cant / total_mat * 100.0) if total_mat else 0.0
            pdf.cell(120, 6, _texto_latin1(prog)[:68], border=1)
            pdf.cell(35, 6, f"{cant:,}".replace(",", "."), border=1, align="C")
            pdf.cell(35, 6, f"{pct:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 5. Distribución por Periodo Académico (Top 15)
    por_periodo: Dict[str, int] = stats.get("por_periodo", {})
    if por_periodo:
        pdf.seccion_titulo("5. Concentracion por Periodo Academico")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(70, 6.5, _texto_latin1("Codigo de Periodo"), border=1, fill=True)
        pdf.cell(60, 6.5, _texto_latin1("Total Matriculas"), border=1, align="C", fill=True)
        pdf.cell(60, 6.5, _texto_latin1("Participacion (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8)
        for per, cant in sorted(por_periodo.items(), key=lambda x: x[1], reverse=True)[:15]:
            pct = (cant / total_mat * 100.0) if total_mat else 0.0
            pdf.cell(70, 5.8, _texto_latin1(per), border=1)
            pdf.cell(60, 5.8, f"{cant:,}".replace(",", "."), border=1, align="C")
            pdf.cell(60, 5.8, f"{pct:.1f}%", border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    if analisis_oficial and str(analisis_oficial).strip():
        pdf.ln(4)
        pdf.seccion_titulo("6. Analisis Ejecutivo Oficial (Chat Analitico ECISA)")
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8.5)
        for linea in str(analisis_oficial).strip().splitlines():
            limpia = linea.strip().replace("**", "").replace("`", "")
            if limpia:
                pdf.multi_cell(0, 4.8, _texto_latin1(limpia), new_x="LMARGIN", new_y="NEXT")
                pdf.ln(0.5)

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()


def generar_pdf_informe_creditos_ecisa(
    resumen: Dict[str, Any],
    analisis_oficial: str = "",
) -> bytes:
    """
    Genera en memoria (`bytes`) el Informe Ejecutivo de Créditos Proyectados (`proy_zon`)
    vs Realizados (`creditos`) en 2026 por Programa (`pro_descripcion`) y Centro (`nombrecead`),
    incluyendo opcionalmente el Análisis Oficial fijado desde el Chat Analítico ECISA.
    """
    pdf = ReporteAcademicoPDF(
        titulo_reporte="INFORME COMPARATIVO: CREDITOS PROYECTADOS VS REALIZADOS 2026 (ECISA)",
        subtitulo_reporte="Cumplimiento de Metas por Programa Academico (SNIES) y Centro Regional (CEAD / CCAV / UDR)",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    tot_proy = float(resumen.get("total_proyectado", 0.0))
    tot_real = float(resumen.get("total_realizado", 0.0))
    dif = float(resumen.get("diferencia", 0.0))
    cump = float(resumen.get("cumplimiento_pct", 0.0))

    # 1. KPIs Globales
    pdf.seccion_titulo("1. Balance General de Cumplimiento de Creditos 2026")
    pdf.set_text_color(30, 41, 59)
    kpis = [
        ("Creditos Proyectados en Zona (proy_zon):", f"{tot_proy:,.0f}".replace(",", ".")),
        ("Creditos Realizados / Matriculados (creditos):", f"{tot_real:,.0f}".replace(",", ".")),
        ("Variacion / Diferencia Neta (Realizados - Proyectados):", f"{dif:+,.0f}".replace(",", ".")),
        ("Porcentaje de Cumplimiento de Meta Global:", f"{cump:.1f}%"),
    ]
    for k, v in kpis:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(95, 6, _texto_latin1(k))
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, _texto_latin1(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 2. Tabla por Centro (nombrecead)
    df_cead = resumen.get("df_por_cead")
    if df_cead is not None and not df_cead.empty:
        pdf.seccion_titulo("2. Comparativo Proyectado vs Realizado por Centro (nombrecead)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(72, 6.5, _texto_latin1("Nombre del CEAD / Centro"), border=1, fill=True)
        pdf.cell(30, 6.5, _texto_latin1("Proyectado"), border=1, align="R", fill=True)
        pdf.cell(30, 6.5, _texto_latin1("Realizado"), border=1, align="R", fill=True)
        pdf.cell(30, 6.5, _texto_latin1("Diferencia"), border=1, align="R", fill=True)
        pdf.cell(28, 6.5, _texto_latin1("Cumplim. (%)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8)
        for _, r in df_cead.iterrows():
            cead = _texto_latin1(r["nombrecead"])[:38]
            proy = f"{float(r['proy_zon']):,.0f}".replace(",", ".")
            cred = f"{float(r['creditos']):,.0f}".replace(",", ".")
            d_val = f"{float(r['diferencia']):+,.0f}".replace(",", ".")
            c_pct = f"{float(r['cumplimiento_pct']):.1f}%"

            pdf.cell(72, 6, cead, border=1)
            pdf.cell(30, 6, proy, border=1, align="R")
            pdf.cell(30, 6, cred, border=1, align="R")
            pdf.cell(30, 6, d_val, border=1, align="R")
            pdf.cell(28, 6, c_pct, border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    # 3. Tabla por Programa (codigo_real_snies + pro_descripcion)
    df_prog = resumen.get("df_por_programa")
    if df_prog is not None and not df_prog.empty:
        pdf.seccion_titulo("3. Comparativo Proyectado vs Realizado por Programa (pro_descripcion)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(22, 6.5, _texto_latin1("SNIES"), border=1, align="C", fill=True)
        pdf.cell(74, 6.5, _texto_latin1("Programa Academico"), border=1, fill=True)
        pdf.cell(24, 6.5, _texto_latin1("Proyectado"), border=1, align="R", fill=True)
        pdf.cell(24, 6.5, _texto_latin1("Realizado"), border=1, align="R", fill=True)
        pdf.cell(24, 6.5, _texto_latin1("Diferencia"), border=1, align="R", fill=True)
        pdf.cell(22, 6.5, _texto_latin1("Cumpl. %"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for _, r in df_prog.iterrows():
            snies = _texto_latin1(r["codigo_real_snies"])[:12]
            prog = _texto_latin1(r["pro_descripcion"])[:42]
            proy = f"{float(r['proy_zon']):,.0f}".replace(",", ".")
            cred = f"{float(r['creditos']):,.0f}".replace(",", ".")
            d_val = f"{float(r['diferencia']):+,.0f}".replace(",", ".")
            c_pct = f"{float(r['cumplimiento_pct']):.1f}%"

            pdf.cell(22, 6, snies, border=1, align="C")
            pdf.cell(74, 6, prog, border=1)
            pdf.cell(24, 6, proy, border=1, align="R")
            pdf.cell(24, 6, cred, border=1, align="R")
            pdf.cell(24, 6, d_val, border=1, align="R")
            pdf.cell(22, 6, c_pct, border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    if analisis_oficial and str(analisis_oficial).strip():
        pdf.ln(4)
        pdf.seccion_titulo("4. Analisis Ejecutivo Oficial (Chat Analitico ECISA)")
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8.5)
        limpio = str(analisis_oficial).replace("**", "").replace("### ", "").replace("## ", "").replace("`", "")
        pdf.multi_cell(0, 5, _texto_latin1(limpio), new_x="LMARGIN", new_y="NEXT")

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()


def generar_pdf_informe_homologaciones(
    stats: Dict[str, Any],
    homologaciones_muestra: List[Dict[str, Any]],
) -> bytes:
    """
    Genera en memoria (`bytes`) el Informe Ejecutivo de Seguimiento y Tiempos de Homologación 2026
    (ECISA - Zona Centro Bogotá Cundinamarca, 01/01/2026 al 23/11/2026), con desglose de tiempos por actor
    (Líder Nacional de Homologación, Tutor Encargado, Líder Nacional de Programa), Programa, Centro y Tipo.
    """
    pdf = ReporteAcademicoPDF(
        titulo_reporte="INFORME DE SEGUIMIENTO Y TIEMPOS DE HOMOLOGACION 2026 (ECISA - ZCBC)",
        subtitulo_reporte="Corte: 01/01/2026 al 23/11/2026 | Tiempos por Actor, Programa, Centro Regional y Tipo (int / egr / ext)",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    total_hom = max(int(stats.get("total_homologaciones", 0)), 0)
    est_unicos = int(stats.get("estudiantes_unicos", 0))
    tot_int = int(stats.get("total_int", 0))
    tot_egr = int(stats.get("total_egr", 0))
    tot_ext = int(stats.get("total_ext", 0))
    t_tot = float(stats.get("promedio_tiempo_total", 0.0))
    t_dias = float(stats.get("promedio_dias_calendario", 0.0))
    t_act = float(stats.get("promedio_tiempo_actores", 0.0))
    t_adm = float(stats.get("promedio_tiempo_admon", 0.0))
    t_env = float(stats.get("promedio_tiempo_envio", 0.0))
    t_lh = float(stats.get("promedio_lider_hom", 0.0))
    t_tut = float(stats.get("promedio_tutor", 0.0))
    t_lp = float(stats.get("promedio_lider_prog", 0.0))

    # 1. KPIs Globales de Volumen y Tiempos
    pdf.seccion_titulo("1. Indicadores Clave de Volumen y Tiempos Promedio (01/01/2026 - 23/11/2026)")
    pdf.set_text_color(30, 41, 59)
    kpis = [
        ("Total Estudios de Homologacion (ZCBC - ECISA):", f"{total_hom:,} ({est_unicos:,} estudiantes unicos)".replace(",", ".")),
        (
            "Distribucion por Tipo de Homologacion:",
            f"Internas (int): {tot_int} | Egresados/Convenio (egr): {tot_egr} | Externas (ext): {tot_ext}",
        ),
        ("Tiempo Total Promedio del Estudio:", f"{t_tot:.1f} dias habiles ({t_dias:.1f} dias calendario)"),
        ("Desglose Promedio Etapa vs Administracion:", f"Actores: {t_act:.1f} dias | Administracion: {t_adm:.1f} dias | Envio: {t_env:.1f} dias"),
        ("Tiempos Promedio por Rol / Actor:", f"Lider Homolog.: {t_lh:.1f} d | Tutor Encargado: {t_tut:.1f} d | Lider Programa: {t_lp:.1f} d"),
    ]
    for k, v in kpis:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.cell(82, 5.5, _texto_latin1(k))
        pdf.set_font("Helvetica", "", 8.5)
        pdf.cell(0, 5.5, _texto_latin1(v), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)

    # 2. Tabla por Programa Académico y Tiempos Promedio
    df_prog_t = stats.get("df_programas_tiempos")
    if df_prog_t is not None and not df_prog_t.empty:
        pdf.seccion_titulo("2. Homologaciones y Tiempos Promedio por Programa Academico (ECISA)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.cell(92, 6.5, _texto_latin1("Programa Academico"), border=1, fill=True)
        pdf.cell(18, 6.5, _texto_latin1("Total"), border=1, align="C", fill=True)
        pdf.cell(26, 6.5, _texto_latin1("int / egr / ext"), border=1, align="C", fill=True)
        pdf.cell(27, 6.5, _texto_latin1("T. Actores (d)"), border=1, align="C", fill=True)
        pdf.cell(27, 6.5, _texto_latin1("T. Total (d)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for _, r in df_prog_t.iterrows():
            prog = _texto_latin1(r["programa_destino"])[:52]
            tot_p = str(int(r["Homologaciones"]))
            desg = f"{int(r['Internas_int'])} / {int(r['Egresados_egr'])} / {int(r['Externas_ext'])}"
            pa = f"{float(r['Prom_Actores']):.1f} d"
            pt = f"{float(r['Prom_Total']):.1f} d"

            pdf.cell(92, 6, prog, border=1)
            pdf.cell(18, 6, tot_p, border=1, align="C")
            pdf.cell(26, 6, desg, border=1, align="C")
            pdf.cell(27, 6, pa, border=1, align="C")
            pdf.cell(27, 6, pt, border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 3. Tabla por Centro Regional (ZCBC)
    df_cen_t = stats.get("df_centros_tiempos")
    if df_cen_t is not None and not df_cen_t.empty:
        pdf.seccion_titulo("3. Homologaciones y Tiempos por Centro Regional (ZCBC)")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.cell(92, 6.5, _texto_latin1("Centro Regional"), border=1, fill=True)
        pdf.cell(18, 6.5, _texto_latin1("Total"), border=1, align="C", fill=True)
        pdf.cell(26, 6.5, _texto_latin1("int / egr / ext"), border=1, align="C", fill=True)
        pdf.cell(27, 6.5, _texto_latin1("T. Actores (d)"), border=1, align="C", fill=True)
        pdf.cell(27, 6.5, _texto_latin1("T. Total (d)"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for _, r in df_cen_t.iterrows():
            cen = _texto_latin1(r["centro"])[:52]
            tot_c = str(int(r["Homologaciones"]))
            desg = f"{int(r['Internas_int'])} / {int(r['Egresados_egr'])} / {int(r['Externas_ext'])}"
            pa = f"{float(r['Prom_Actores']):.1f} d"
            pt = f"{float(r['Prom_Total']):.1f} d"

            pdf.cell(92, 6, cen, border=1)
            pdf.cell(18, 6, tot_c, border=1, align="C")
            pdf.cell(26, 6, desg, border=1, align="C")
            pdf.cell(27, 6, pa, border=1, align="C")
            pdf.cell(27, 6, pt, border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 4. Desempeño de Tutores Encargados y Líderes de Programa
    df_tut = stats.get("df_tutores")
    if df_tut is not None and not df_tut.empty:
        pdf.seccion_titulo("4. Gestion y Tiempos de Respuesta por Tutor Encargado")
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.cell(92, 6.5, _texto_latin1("Nombre del Tutor Encargado"), border=1, fill=True)
        pdf.cell(32, 6.5, _texto_latin1("Estudios Asignados"), border=1, align="C", fill=True)
        pdf.cell(33, 6.5, _texto_latin1("Prom. Dias Tutor"), border=1, align="C", fill=True)
        pdf.cell(33, 6.5, _texto_latin1("Prom. Tiempo Total"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 7.5)
        for _, r in df_tut.iterrows():
            tnom = _texto_latin1(r["tutor_nombre"])[:52]
            tcant = str(int(r["Homologaciones"]))
            tprom = f"{float(r['Promedio_Dias_Tutor']):.1f} dias"
            ttot = f"{float(r['Promedio_Tiempo_Total']):.1f} dias"

            pdf.cell(92, 5.8, tnom, border=1)
            pdf.cell(32, 5.8, tcant, border=1, align="C")
            pdf.cell(33, 5.8, tprom, border=1, align="C")
            pdf.cell(33, 5.8, ttot, border=1, align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    # 5. Listado Detallado de Estudios de Homologación
    if homologaciones_muestra:
        pdf.add_page()
        pdf.seccion_titulo(
            f"5. Detalle de Estudios de Homologacion ({len(homologaciones_muestra)} registros)"
        )
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 6.8)
        pdf.cell(14, 6.5, _texto_latin1("ID Hom."), border=1, align="C", fill=True)
        pdf.cell(20, 6.5, _texto_latin1("Documento"), border=1, fill=True)
        pdf.cell(42, 6.5, _texto_latin1("Estudiante"), border=1, fill=True)
        pdf.cell(44, 6.5, _texto_latin1("Programa"), border=1, fill=True)
        pdf.cell(38, 6.5, _texto_latin1("Tutor Encargado"), border=1, fill=True)
        pdf.cell(12, 6.5, _texto_latin1("Tipo"), border=1, align="C", fill=True)
        pdf.cell(20, 6.5, _texto_latin1("T.Total/Dias"), border=1, align="C", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 6.3)
        for h in homologaciones_muestra[:115]:
            id_h = _texto_latin1(h.get("id_homologacion", "-"))[:9]
            doc_num = _texto_latin1(h.get("documento_estudiante", "-"))[:13]
            nom = _texto_latin1(h.get("nombre_estudiante", "-"))[:26]
            prog_d = _texto_latin1(h.get("programa_destino", "-"))[:27]
            tut = _texto_latin1(h.get("tutor_nombre", "-"))[:24]
            tip = _texto_latin1(h.get("tipo_codigo", "-")).upper()[:6]
            tiempos = _texto_latin1(f"{h.get('tiempo_total', 0)}d / {h.get('dias_calendario', 0)}d")

            pdf.cell(14, 5.6, id_h, border=1, align="C")
            pdf.cell(20, 5.6, doc_num, border=1)
            pdf.cell(42, 5.6, nom, border=1)
            pdf.cell(44, 5.6, prog_d, border=1)
            pdf.cell(38, 5.6, tut, border=1)
            pdf.cell(12, 5.6, tip, border=1, align="C")
            pdf.cell(20, 5.6, tiempos, border=1, align="C", new_x="LMARGIN", new_y="NEXT")

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()





def generar_pdf_tablero_aportes(
    df_aportes: Any,
    df_resumen_docentes: Any,
    total_planta: int = 0,
    subtitulo_filtros: str = "",
) -> bytes:
    """
    Genera en memoria (`bytes`) el Reporte Gerencial del Tablero de Control de Aportes por Docente.
    """
    pdf = ReporteAcademicoPDF(
        titulo_reporte="TABLERO DE CONTROL - APORTES ACADEMICOS POR DOCENTE (ECISA)",
        subtitulo_reporte=subtitulo_filtros or "Consolidado por Categoria, Subcategoria, Beneficiarios y Participacion Docente",
    )
    pdf.alias_nb_pages()
    pdf.add_page()

    total_aportes = int(len(df_aportes)) if df_aportes is not None and not df_aportes.empty else 0
    total_ben = int(df_aportes["beneficiarios"].sum()) if total_aportes > 0 and "beneficiarios" in df_aportes.columns else 0
    con_sop = int(df_aportes["tiene_soporte"].sum()) if total_aportes > 0 and "tiene_soporte" in df_aportes.columns else 0
    pct_sop = (con_sop / total_aportes * 100.0) if total_aportes > 0 else 0.0
    doc_con_apo = (
        int(df_resumen_docentes["tiene_aportes"].sum())
        if df_resumen_docentes is not None and not df_resumen_docentes.empty and "tiene_aportes" in df_resumen_docentes.columns
        else 0
    )
    pct_part = (doc_con_apo / total_planta * 100.0) if total_planta > 0 else 0.0

    # 1. KPIs
    pdf.seccion_titulo("1. Indicadores Generales del Tablero de Aportes")
    pdf.set_text_color(30, 41, 59)
    kpis = [
        ("Total Aportes Unicos Registrados:", str(total_aportes)),
        ("Docentes con Aportes / Planta Evaluada:", f"{doc_con_apo} / {total_planta} ({pct_part:.1f}%)"),
        ("Total Beneficiarios Impactados:", f"{total_ben:,}".replace(",", ".")),
        ("Aportes con Evidencia / Soporte Valido:", f"{con_sop} ({pct_sop:.1f}%)"),
    ]
    for k, v in kpis:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(90, 6, _texto_latin1(k))
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, _texto_latin1(v), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # 2. Distribución por Categoría
    if total_aportes > 0 and "categoria" in df_aportes.columns:
        pdf.seccion_titulo("2. Distribucion de Aportes y Beneficiarios por Categoria")
        grp_cat = (
            df_aportes.groupby("categoria", as_index=False)
            .agg(aportes=("id", "count"), beneficiarios=("beneficiarios", "sum"))
            .sort_values(by="aportes", ascending=False)
        )
        pdf.set_fill_color(0, 75, 135)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        pdf.cell(90, 6.5, _texto_latin1("Categoria del Aporte"), border=1, fill=True)
        pdf.cell(35, 6.5, _texto_latin1("Aportes"), border=1, align="C", fill=True)
        pdf.cell(35, 6.5, _texto_latin1("Participacion"), border=1, align="C", fill=True)
        pdf.cell(30, 6.5, _texto_latin1("Beneficiarios"), border=1, align="R", new_x="LMARGIN", new_y="NEXT", fill=True)

        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 8)
        for _, r in grp_cat.iterrows():
            cnt = int(r["aportes"])
            pct = (cnt / total_aportes * 100.0) if total_aportes else 0.0
            pdf.cell(90, 6, _texto_latin1(r["categoria"])[:45], border=1)
            pdf.cell(35, 6, str(cnt), border=1, align="C")
            pdf.cell(35, 6, f"{pct:.1f}%", border=1, align="C")
            pdf.cell(30, 6, f"{int(r['beneficiarios']):,}".replace(",", "."), border=1, align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)

    # 3. Resumen por Docente (solo quienes tienen al menos 1 participación, máx 80 filas)
    if df_resumen_docentes is not None and not df_resumen_docentes.empty:
        df_act = df_resumen_docentes[df_resumen_docentes["total_participaciones"] > 0]
        pdf.seccion_titulo(f"3. Consolidado de Aportes por Docente ({len(df_act)} docentes con participacion)")
        if df_act.empty:
            pdf.set_font("Helvetica", "I", 8.5)
            pdf.cell(0, 6, _texto_latin1("No se registran docentes con aportes bajo los filtros seleccionados."), new_x="LMARGIN", new_y="NEXT")
        else:
            pdf.set_fill_color(0, 75, 135)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 7.5)
            pdf.cell(56, 6.5, _texto_latin1("Docente"), border=1, fill=True)
            pdf.cell(38, 6.5, _texto_latin1("Centro"), border=1, fill=True)
            pdf.cell(16, 6.5, _texto_latin1("Titular"), border=1, align="C", fill=True)
            pdf.cell(16, 6.5, _texto_latin1("Colab."), border=1, align="C", fill=True)
            pdf.cell(16, 6.5, _texto_latin1("Total"), border=1, align="C", fill=True)
            pdf.cell(20, 6.5, _texto_latin1("Benefic."), border=1, align="R", fill=True)
            pdf.cell(28, 6.5, _texto_latin1("Categorias"), border=1, new_x="LMARGIN", new_y="NEXT", fill=True)

            pdf.set_text_color(30, 41, 59)
            pdf.set_font("Helvetica", "", 7)
            for _, r in df_act.head(80).iterrows():
                pdf.cell(56, 5.8, _texto_latin1(r["nombre_completo"])[:32], border=1)
                pdf.cell(38, 5.8, _texto_latin1(r["centro"])[:21], border=1)
                pdf.cell(16, 5.8, str(int(r["aportes_titular"])), border=1, align="C")
                pdf.cell(16, 5.8, str(int(r["aportes_colaborador"])), border=1, align="C")
                pdf.cell(16, 5.8, str(int(r["total_participaciones"])), border=1, align="C")
                pdf.cell(20, 5.8, f"{int(r['beneficiarios_titular']):,}".replace(",", "."), border=1, align="R")
                pdf.cell(28, 5.8, _texto_latin1(r["categorias_str"])[:18], border=1, new_x="LMARGIN", new_y="NEXT")

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()


class PresentacionEjecutivaPDF(FPDF):
    """Clase FPDF en formato Horizontal (A4 Landscape 297x210 mm) con estética de diapositivas UNAD/ECISA."""

    def __init__(self, fecha_corte: str = "") -> None:
        super().__init__(orientation="L", unit="mm", format="A4")
        self.fecha_corte = fecha_corte or datetime.now().strftime("%Y-%m-%d %H:%M")
        self.es_portada = False
        self.titulo_lamina = ""
        self.subtitulo_lamina = ""
        self.set_auto_page_break(auto=False)

    def header(self) -> None:
        if self.es_portada:
            return
        # Banda superior azul institucional
        self.set_fill_color(0, 75, 135)
        self.rect(0, 0, 297, 20, style="F")
        # Línea dorada de acento
        self.set_fill_color(245, 158, 11)
        self.rect(0, 20, 297, 1.5, style="F")

        self.set_xy(12, 3.5)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 13)
        self.cell(210, 7, _texto_latin1(self.titulo_lamina), align="L")

        self.set_xy(12, 11.2)
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(219, 234, 254)
        self.cell(210, 5, _texto_latin1(self.subtitulo_lamina), align="L")

        self.set_xy(225, 6)
        self.set_font("Helvetica", "B", 8.5)
        self.set_text_color(255, 255, 255)
        self.cell(60, 5, _texto_latin1("ECISA - UNAD (ZCBC)"), align="R")
        self.set_xy(225, 11.5)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(219, 234, 254)
        self.cell(60, 4.5, _texto_latin1(f"Corte: {self.fecha_corte}"), align="R")

    def footer(self) -> None:
        if self.es_portada:
            return
        self.set_draw_color(226, 232, 240)
        self.line(12, 198, 285, 198)
        self.set_xy(12, 199.5)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(100, 116, 139)
        self.cell(180, 5, _texto_latin1("Sistema de Gestion Academica ECISA - Presentacion Ejecutiva Integral"), align="L")
        self.set_xy(230, 199.5)
        self.cell(55, 5, _texto_latin1(f"Lamina {self.page_no()} / {{nb}}"), align="R")

    def nueva_lamina(self, titulo: str, subtitulo: str = "") -> None:
        self.es_portada = False
        self.titulo_lamina = titulo
        self.subtitulo_lamina = subtitulo
        self.add_page()

    def tarjeta_kpi(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        etiqueta: str,
        valor: str,
        detalle: str = "",
        color_borde: tuple = (0, 75, 135),
    ) -> None:
        self.set_fill_color(248, 250, 252)
        self.set_draw_color(203, 213, 225)
        self.rect(x, y, w, h, style="DF")
        # Barra de acento izquierda
        self.set_fill_color(*color_borde)
        self.rect(x, y, 2.5, h, style="F")

        self.set_xy(x + 4.5, y + 2.5)
        self.set_font("Helvetica", "B", 7.5)
        self.set_text_color(100, 116, 139)
        self.cell(w - 6, 4.5, _texto_latin1(etiqueta)[:36])

        self.set_xy(x + 4.5, y + 8)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(15, 23, 42)
        self.cell(w - 6, 8, _texto_latin1(valor)[:22])

        if detalle:
            self.set_xy(x + 4.5, y + h - 6.5)
            self.set_font("Helvetica", "", 7)
            self.set_text_color(71, 85, 105)
            self.cell(w - 6, 4.5, _texto_latin1(detalle)[:40])

    def grafico_barras_horizontal(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        titulo: str,
        items: List[tuple],
        sufijo: str = "",
        color_barra: tuple = (2, 132, 199),
        linea_meta: float = 0.0,
        colores_semaforo: bool = False,
        umbral_crit: float = 80.0,
        umbral_meta: float = 100.0,
    ) -> None:
        """Dibuja un gráfico vectorial limpio de barras horizontales dentro de un recuadro."""
        self.set_fill_color(255, 255, 255)
        self.set_draw_color(226, 232, 240)
        self.rect(x, y, w, h, style="DF")

        self.set_xy(x + 3, y + 2.5)
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(0, 75, 135)
        self.cell(w - 6, 5.5, _texto_latin1(titulo)[:65])

        if not items:
            self.set_xy(x + 4, y + h / 2 - 3)
            self.set_font("Helvetica", "I", 8.5)
            self.set_text_color(148, 163, 184)
            self.cell(w - 8, 6, _texto_latin1("Sin datos disponibles para graficar."), align="C")
            return

        top_items = items[:9]
        max_val = max([float(v) for _, v in top_items] + ([linea_meta] if linea_meta > 0 else [1.0]))
        if max_val <= 0:
            max_val = 1.0

        y_ini = y + 10.5
        h_disp = h - 14.0
        n = len(top_items)
        paso = min(h_disp / max(n, 1), 13.0)
        bar_h = max(4.2, paso * 0.62)

        lbl_w = min(w * 0.42, 56.0)
        val_w = 18.0
        bar_x = x + 3 + lbl_w + 2
        bar_max_w = max(20.0, w - lbl_w - val_w - 10)

        for idx, (etq, val) in enumerate(top_items):
            v_num = float(val)
            cy = y_ini + idx * paso
            self.set_xy(x + 3, cy)
            self.set_font("Helvetica", "", 7.3)
            self.set_text_color(30, 41, 59)
            self.cell(lbl_w, bar_h, _texto_latin1(etq)[:30], align="R")

            # Fondo pista
            self.set_fill_color(241, 245, 249)
            self.rect(bar_x, cy, bar_max_w, bar_h, style="F")

            bw = max(0.8, (max(0.0, v_num) / max_val) * bar_max_w)
            if colores_semaforo:
                if v_num >= umbral_meta:
                    c_fill = (22, 163, 74)
                elif v_num < umbral_crit:
                    c_fill = (220, 38, 38)
                else:
                    c_fill = (245, 158, 11)
            else:
                c_fill = color_barra
            self.set_fill_color(*c_fill)
            self.rect(bar_x, cy, min(bw, bar_max_w), bar_h, style="F")

            self.set_xy(bar_x + bar_max_w + 1.5, cy)
            self.set_font("Helvetica", "B", 7.3)
            self.set_text_color(15, 23, 42)
            v_txt = f"{v_num:,.1f}{sufijo}".replace(",", ".") if sufijo == "%" else f"{v_num:,.0f}{sufijo}".replace(",", ".")
            self.cell(val_w, bar_h, _texto_latin1(v_txt), align="L")

        if linea_meta > 0 and linea_meta <= max_val:
            mx = bar_x + (linea_meta / max_val) * bar_max_w
            self.set_draw_color(220, 38, 38)
            self.line(mx, y_ini - 1, mx, y_ini + n * paso)


def generar_pdf_presentacion_ejecutiva(
    paquete: Dict[str, Any],
    slides_activas: List[str] = None,
    observaciones_admin: str = "",
) -> bytes:
    """
    Genera en memoria (`bytes`) la Presentación Ejecutiva Integral de todo el aplicativo en
    formato PDF Horizontal (A4 Landscape), con tarjetas KPI, tablas compactas y gráficas vectoriales.
    """
    activas = set(
        slides_activas
        or [
            "portada",
            "vision_360",
            "docentes",
            "aportes",
            "matriculas",
            "homologaciones",
            "creditos",
            "conclusiones",
        ]
    )

    fecha_corte = str(paquete.get("fecha_corte") or datetime.now().strftime("%Y-%m-%d %H:%M"))
    pdf = PresentacionEjecutivaPDF(fecha_corte=fecha_corte)
    pdf.alias_nb_pages()

    st_doc = paquete.get("docentes") or {}
    ap_kpi = paquete.get("aportes_kpis") or {}
    df_apo = paquete.get("aportes_df")
    df_res_doc = paquete.get("aportes_resumen_docentes")
    st_mat = paquete.get("matriculas") or {}
    st_hom = paquete.get("homologaciones") or {}
    cred = paquete.get("creditos") or {}
    chat_cfg = paquete.get("chat_ecisa") or {}
    hallazgos = paquete.get("hallazgos") or []

    # -------------------------------------------------------------------------
    # LÁMINA 1: PORTADA INSTITUCIONAL
    # -------------------------------------------------------------------------
    if "portada" in activas:
        pdf.es_portada = True
        pdf.add_page()
        # Fondo azul lateral + encabezado
        pdf.set_fill_color(0, 75, 135)
        pdf.rect(0, 0, 297, 118, style="F")
        pdf.set_fill_color(245, 158, 11)
        pdf.rect(0, 118, 297, 3.5, style="F")

        pdf.set_xy(20, 24)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(253, 224, 71)
        pdf.cell(257, 7, _texto_latin1("UNIVERSIDAD NACIONAL ABIERTA Y A DISTANCIA - UNAD | ECISA (ZCBC)"))

        pdf.set_xy(20, 40)
        pdf.set_font("Helvetica", "B", 26)
        pdf.set_text_color(255, 255, 255)
        pdf.multi_cell(257, 13, _texto_latin1("PRESENTACION EJECUTIVA INTEGRAL\nSISTEMA DE GESTION ACADEMICA ECISA"))

        pdf.set_xy(20, 86)
        pdf.set_font("Helvetica", "", 12)
        pdf.set_text_color(219, 234, 254)
        pdf.cell(257, 7, _texto_latin1("Resumen Consolidado: Planta Docente, Aportes, Matriculas 2025-2026, Homologaciones y Creditos ECISA"))

        pdf.set_xy(20, 102)
        pdf.set_font("Helvetica", "I", 10)
        pdf.cell(257, 6, _texto_latin1(f"Fecha de generacion y corte de datos: {fecha_corte}"))

        # 5 cajas de cobertura de módulos en la franja blanca inferior
        modulos_portada = [
            ("1. Planta Docente", f"{int(st_doc.get('total_docentes', 0))} activos", "Resoluciones, Posgrados e Ingles"),
            ("2. Aportes Docentes", f"{int(ap_kpi.get('total_aportes', 0))} aportes", f"{int(ap_kpi.get('total_beneficiarios', 0)):,} beneficiarios".replace(",", ".")),
            ("3. Matriculas", f"{int(st_mat.get('total_matriculas', 0)):,} actas".replace(",", "."), "Comparativo 2025 vs 2026"),
            ("4. Homologaciones", f"{int(st_hom.get('total_homologaciones', 0))} estudios", f"Prom. {float(st_hom.get('promedio_tiempo_total', 0.0)):.1f} dias"),
            ("5. Creditos ECISA", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}% meta", f"{float(cred.get('total_realizado', 0.0)):,.0f} realizados".replace(",", ".")),
        ]
        for idx, (tit_m, val_m, sub_m) in enumerate(modulos_portada):
            pdf.tarjeta_kpi(16 + idx * 54, 138, 50, 36, tit_m, val_m, sub_m)

    # -------------------------------------------------------------------------
    # LÁMINA 2: VISIÓN EJECUTIVA 360°
    # -------------------------------------------------------------------------
    if "vision_360" in activas:
        pdf.nueva_lamina(
            "VISION EJECUTIVA 360 - RESUMEN GENERAL DEL APLICATIVO",
            "Indicadores consolidados de todos los modulos activos de la Escuela de Ciencias de la Salud (ECISA)",
        )
        tarjetas_360 = [
            ("DOCENTES ACTIVOS", str(int(st_doc.get("total_docentes", 0))), f"{int(st_doc.get('total_horas_vinculacion', 0)):,} hrs vinculacion".replace(",", "."), (0, 75, 135)),
            ("APORTES UNICOS", str(int(ap_kpi.get("total_aportes", 0))), f"{float(ap_kpi.get('pct_participacion', 0.0)):.1f}% docentes participan", (2, 132, 199)),
            ("ACTAS MATRICULA", f"{int(st_mat.get('total_matriculas', 0)):,}".replace(",", "."), f"{int(st_mat.get('estudiantes_unicos', 0)):,} estudiantes unicos".replace(",", "."), (14, 116, 144)),
            ("HOMOLOGACIONES", str(int(st_hom.get("total_homologaciones", 0))), f"Tiempo prom: {float(st_hom.get('promedio_tiempo_total', 0.0)):.1f} dias", (124, 58, 237)),
            ("META CREDITOS 2026", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}%", f"Brecha: {float(cred.get('diferencia', 0.0)):+,.0f} cred.".replace(",", "."), (22, 163, 74) if float(cred.get("cumplimiento_pct", 0.0)) >= 100 else (220, 38, 38)),
        ]
        for idx, (e, v, d, col) in enumerate(tarjetas_360):
            pdf.tarjeta_kpi(12 + idx * 55.5, 28, 52.5, 32, e, v, d, color_borde=col)

        # Panel de síntesis ejecutiva
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(12, 68, 273, 122, style="DF")
        pdf.set_xy(18, 73)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(0, 75, 135)
        pdf.cell(260, 7, _texto_latin1("Sintesis Estrategica Consolidada por Frente de Gestion"))

        pdf.set_xy(18, 84)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(30, 41, 59)
        for idx_h, h in enumerate(hallazgos[:6], start=1):
            pdf.set_x(18)
            pdf.multi_cell(260, 6.2, _texto_latin1(f"{idx_h}. {h}"))
            pdf.ln(2.5)

    # -------------------------------------------------------------------------
    # LÁMINA 3: PLANTA DOCENTE Y RESOLUCIONES
    # -------------------------------------------------------------------------
    if "docentes" in activas:
        pdf.nueva_lamina(
            "PLANTA DOCENTE, FORMACION, DIPLOMADOS/MOOC E INGLES (MCER)",
            "Distribucion de vinculacion, posgrados, cualificacion en diplomados/MOOC, certificacion de ingles y centros",
        )
        tot_dip_p = int(st_doc.get("total_diplomados_mooc", 0))
        docs_dip_p = int(st_doc.get("docentes_con_diplomados_mooc", 0))
        tarjetas_doc = [
            ("DOCENTES ACTIVOS", str(int(st_doc.get("total_docentes", 0))), f"{int(st_doc.get('total_docentes_vigentes_hoy', 0))} vigentes hoy", (0, 75, 135)),
            ("HORAS VINCULACION", f"{int(st_doc.get('total_horas_vinculacion', 0)):,}".replace(",", "."), "Total horas contratadas", (2, 132, 199)),
            ("TITULOS POSGRADO", str(int(st_doc.get("total_posgrados", 0))), f"Total estudios: {int(st_doc.get('total_estudios', 0))}", (14, 116, 144)),
            ("DIPLOMADOS / MOOC", str(tot_dip_p), f"{docs_dip_p} docentes cualificados", (124, 58, 237)),
            ("SOPORTE INGLES DRIVE", str(int(st_doc.get("docentes_con_soporte_ingles", 0))), f"Pendientes: {int(st_doc.get('docentes_sin_soporte_ingles', 0))}", (22, 163, 74)),
        ]
        for idx, (e, v, d, col) in enumerate(tarjetas_doc):
            pdf.tarjeta_kpi(12 + idx * 55.5, 27, 52.5, 28, e, v, d, color_borde=col)

        dist_ing = [(k, v) for k, v in (st_doc.get("distribucion_ingles") or {}).items() if v > 0]
        dist_ing.sort(key=lambda x: x[1], reverse=True)
        dist_cen = sorted((st_doc.get("distribucion_centro") or {}).items(), key=lambda x: x[1], reverse=True)

        pdf.grafico_barras_horizontal(12, 62, 134, 128, "Docentes por Nivel de Ingles (MCER)", dist_ing, color_barra=(0, 75, 135))
        pdf.grafico_barras_horizontal(151, 62, 134, 128, "Docentes por Centro (CEAD / CCAV / UDR)", dist_cen, color_barra=(2, 132, 199))

    # -------------------------------------------------------------------------
    # LÁMINA 4: APORTES DOCENTES E IMPACTO
    # -------------------------------------------------------------------------
    if "aportes" in activas:
        pdf.nueva_lamina(
            "TABLERO DE APORTES DOCENTES E IMPACTO INSTITUCIONAL",
            "Consolidado de aportes unicos en 7 categorias, cobertura de planta y beneficiarios impactados",
        )
        pdf.tarjeta_kpi(12, 27, 65, 28, "APORTES UNICOS", str(int(ap_kpi.get("total_aportes", 0))), "Sin doble conteo por colaboracion")
        pdf.tarjeta_kpi(81, 27, 65, 28, "PARTICIPACION DOCENTE", f"{float(ap_kpi.get('pct_participacion', 0.0)):.1f}%", f"{int(ap_kpi.get('docentes_participantes', 0))} de {int(ap_kpi.get('total_planta', 0))} docentes", (22, 163, 74))
        pdf.tarjeta_kpi(150, 27, 65, 28, "BENEFICIARIOS", f"{int(ap_kpi.get('total_beneficiarios', 0)):,}".replace(",", "."), "Beneficiarios directos acumulados", (2, 132, 199))
        pdf.tarjeta_kpi(219, 27, 66, 28, "CON SOPORTE VALIDO", f"{float(ap_kpi.get('pct_soporte', 0.0)):.1f}%", f"{int(ap_kpi.get('con_soporte', 0))} aportes con archivo/enlace", (245, 158, 11))

        items_cat = []
        if df_apo is not None and not df_apo.empty and "categoria" in df_apo.columns:
            vc = df_apo["categoria"].value_counts()
            items_cat = [(str(k), int(v)) for k, v in vc.items()]
        pdf.grafico_barras_horizontal(12, 62, 132, 128, "Aportes por Categoria Institucional (7 Ejes)", items_cat, color_barra=(0, 75, 135))

        items_doc = []
        if df_res_doc is not None and not df_res_doc.empty:
            top_d = df_res_doc[df_res_doc["total_participaciones"] > 0].head(9)
            items_doc = [(str(r["nombre_completo"]), int(r["total_participaciones"])) for _, r in top_d.iterrows()]
        pdf.grafico_barras_horizontal(149, 62, 136, 128, "Top Docentes por Participacion (Titular + Colaborador)", items_doc, color_barra=(14, 116, 144))

    # -------------------------------------------------------------------------
    # LÁMINA 5: MATRÍCULAS 2025 VS 2026
    # -------------------------------------------------------------------------
    if "matriculas" in activas:
        pdf.nueva_lamina(
            "ANALITICA DE MATRICULAS (ACTAS 2025 VS 2026)",
            "Volumen de actas, estudiantes unicos, condicion de matricula y distribucion por centro y programa",
        )
        por_anio = st_mat.get("por_anio") or {}
        pdf.tarjeta_kpi(12, 27, 65, 28, "TOTAL ACTAS", f"{int(st_mat.get('total_matriculas', 0)):,}".replace(",", "."), f"2025: {int(por_anio.get('2025', 0)):,} | 2026: {int(por_anio.get('2026', 0)):,}".replace(",", "."))
        pdf.tarjeta_kpi(81, 27, 65, 28, "ESTUDIANTES UNICOS", f"{int(st_mat.get('estudiantes_unicos', 0)):,}".replace(",", "."), "Documentos unicos identificados", (2, 132, 199))
        pdf.tarjeta_kpi(150, 27, 65, 28, "ESTUDIANTES NUEVOS", f"{int(st_mat.get('total_nuevos', 0)):,}".replace(",", "."), "Condicion Nuevo", (22, 163, 74))
        pdf.tarjeta_kpi(219, 27, 66, 28, "ANTIGUOS / CONT.", f"{int(st_mat.get('total_antiguos', 0)):,}".replace(",", "."), f"Continuidad/Otros: {int(st_mat.get('total_continuidad_otros', 0)):,}".replace(",", "."), (245, 158, 11))

        top_cen_m = sorted((st_mat.get("por_centro") or {}).items(), key=lambda x: x[1], reverse=True)
        top_prog_m = sorted((st_mat.get("por_programa") or {}).items(), key=lambda x: x[1], reverse=True)
        pdf.grafico_barras_horizontal(12, 62, 132, 128, "Top Centros por Actas de Matricula", top_cen_m, color_barra=(0, 75, 135))
        pdf.grafico_barras_horizontal(149, 62, 136, 128, "Top Programas Academicos por Matriculas", top_prog_m, color_barra=(2, 132, 199))

    # -------------------------------------------------------------------------
    # LÁMINA 6: HOMOLOGACIONES 2026
    # -------------------------------------------------------------------------
    if "homologaciones" in activas:
        pdf.nueva_lamina(
            "SEGUIMIENTO Y TIEMPOS DE HOMOLOGACIONES 2026 (ZCBC)",
            "Volumen de estudios por tipo (int, egr, ext) y tiempos promedio de respuesta por actor del flujo",
        )
        pdf.tarjeta_kpi(12, 27, 65, 28, "TOTAL ESTUDIOS", str(int(st_hom.get("total_homologaciones", 0))), f"Int: {int(st_hom.get('total_int', 0))} | Egr: {int(st_hom.get('total_egr', 0))} | Ext: {int(st_hom.get('total_ext', 0))}")
        pdf.tarjeta_kpi(81, 27, 65, 28, "TIEMPO TOTAL PROM.", f"{float(st_hom.get('promedio_tiempo_total', 0.0)):.1f} d", f"Dias calendario: {float(st_hom.get('promedio_dias_calendario', 0.0)):.1f} d", (124, 58, 237))
        pdf.tarjeta_kpi(150, 27, 65, 28, "TIEMPO ACTORES", f"{float(st_hom.get('promedio_tiempo_actores', 0.0)):.1f} d", f"Tutor prom: {float(st_hom.get('promedio_tutor', 0.0)):.1f} d", (2, 132, 199))
        pdf.tarjeta_kpi(219, 27, 66, 28, "ADMON / ENVIO", f"{float(st_hom.get('promedio_tiempo_admon', 0.0)):.1f} d", f"Envio prom: {float(st_hom.get('promedio_tiempo_envio', 0.0)):.1f} d", (245, 158, 11))

        items_actores = [
            ("Lider Homologacion", float(st_hom.get("promedio_lider_hom", 0.0))),
            ("Tutor Encargado", float(st_hom.get("promedio_tutor", 0.0))),
            ("Lider de Programa", float(st_hom.get("promedio_lider_prog", 0.0))),
            ("Tiempo Administracion", float(st_hom.get("promedio_tiempo_admon", 0.0))),
            ("Tiempo de Envio", float(st_hom.get("promedio_tiempo_envio", 0.0))),
            ("Tiempo Total Tramite", float(st_hom.get("promedio_tiempo_total", 0.0))),
        ]
        top_cen_h = sorted((st_hom.get("por_centro") or {}).items(), key=lambda x: x[1], reverse=True)
        pdf.grafico_barras_horizontal(12, 62, 134, 128, "Tiempos Promedio por Etapa / Actor (Dias)", items_actores, sufijo=" d", color_barra=(124, 58, 237))
        pdf.grafico_barras_horizontal(151, 62, 134, 128, "Estudios de Homologacion por Centro Regional", top_cen_h, color_barra=(0, 75, 135))

    # -------------------------------------------------------------------------
    # LÁMINA 7: PROYECCIÓN VS EJECUCIÓN DE CRÉDITOS ECISA 2026
    # -------------------------------------------------------------------------
    if "creditos" in activas:
        pdf.nueva_lamina(
            "PROYECCION VS EJECUCION DE CREDITOS ECISA 2026",
            "Cumplimiento de metas por CEAD y analisis ejecutivo oficial del Chat Analitico ECISA",
        )
        u_crit = float(chat_cfg.get("umbral_critico", 80.0))
        u_meta = float(chat_cfg.get("umbral_meta", 100.0))

        pdf.tarjeta_kpi(12, 27, 65, 28, "PROYECTADOS (proy_zon)", f"{float(cred.get('total_proyectado', 0.0)):,.0f}".replace(",", "."), "Meta zonal ECISA 2026")
        pdf.tarjeta_kpi(81, 27, 65, 28, "REALIZADOS (creditos)", f"{float(cred.get('total_realizado', 0.0)):,.0f}".replace(",", "."), "Creditos ejecutados", (2, 132, 199))
        pdf.tarjeta_kpi(150, 27, 65, 28, "DIFERENCIA NETA", f"{float(cred.get('diferencia', 0.0)):+,.0f}".replace(",", "."), "Realizados - Proyectados", (22, 163, 74) if float(cred.get("diferencia", 0.0)) >= 0 else (220, 38, 38))
        pdf.tarjeta_kpi(219, 27, 66, 28, "% CUMPLIMIENTO", f"{float(cred.get('cumplimiento_pct', 0.0)):.1f}%", f"Meta {u_meta:.0f}% | Critico <{u_crit:.0f}%", (22, 163, 74) if float(cred.get("cumplimiento_pct", 0.0)) >= u_meta else (245, 158, 11))

        df_cead = cred.get("df_por_cead")
        items_cead = []
        if df_cead is not None and not df_cead.empty:
            for _, r in df_cead.sort_values("cumplimiento_pct", ascending=False).iterrows():
                items_cead.append((str(r["nombrecead"]), float(r["cumplimiento_pct"])))

        pdf.grafico_barras_horizontal(
            12,
            62,
            138,
            128,
            "% Cumplimiento de Meta por CEAD (Semaforo)",
            items_cead,
            sufijo="%",
            linea_meta=u_meta,
            colores_semaforo=True,
            umbral_crit=u_crit,
            umbral_meta=u_meta,
        )

        # Panel derecho: Análisis Oficial del Chat ECISA o Top Programas
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(155, 62, 130, 128, style="DF")
        pdf.set_xy(159, 65)
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(0, 75, 135)
        analisis_pub = str(chat_cfg.get("analisis_publicado") or "").strip()
        if analisis_pub:
            pdf.cell(122, 5.5, _texto_latin1("Analisis Oficial (Chat Analitico ECISA)"))
            pdf.set_xy(159, 73)
            pdf.set_font("Helvetica", "", 7.8)
            pdf.set_text_color(30, 41, 59)
            limpio = analisis_pub.replace("**", "").replace("### ", "").replace("## ", "").replace("`", "")
            pdf.multi_cell(122, 4.5, _texto_latin1(limpio[:1350]))
        else:
            pdf.cell(122, 5.5, _texto_latin1("Top Programas por Brecha de Creditos"))
            df_prog = cred.get("df_por_programa")
            if df_prog is not None and not df_prog.empty:
                pdf.set_xy(159, 73)
                pdf.set_font("Helvetica", "", 7.6)
                pdf.set_text_color(30, 41, 59)
                for _, rp in df_prog.sort_values("diferencia", ascending=True).head(10).iterrows():
                    pdf.set_x(159)
                    linea_p = f"- {str(rp['pro_descripcion'])[:34]}: {float(rp['cumplimiento_pct']):.1f}% ({float(rp['diferencia']):+,.0f})".replace(",", ".")
                    pdf.multi_cell(122, 4.6, _texto_latin1(linea_p))
                    pdf.ln(1.2)

    # -------------------------------------------------------------------------
    # LÁMINA 8: CONCLUSIONES, ALERTAS Y PLAN DE ACCIÓN
    # -------------------------------------------------------------------------
    if "conclusiones" in activas:
        pdf.nueva_lamina(
            "CONCLUSIONES, ALERTAS Y COMPROMISOS DE GESTION",
            "Hallazgos priorizados automaticamente y observaciones registradas por la administracion",
        )
        # Columna izquierda: Hallazgos automáticos
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(12, 28, 136, 162, style="DF")
        pdf.set_xy(17, 33)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(0, 75, 135)
        pdf.cell(126, 6, _texto_latin1("Hallazgos Clave del Aplicativo"))
        pdf.set_xy(17, 42)
        pdf.set_font("Helvetica", "", 8.6)
        pdf.set_text_color(30, 41, 59)
        for idx_h, h in enumerate(hallazgos, start=1):
            pdf.set_x(17)
            pdf.multi_cell(126, 5.4, _texto_latin1(f"{idx_h}. {h}"))
            pdf.ln(2.2)

        # Columna derecha: Observaciones / Compromisos editables
        pdf.set_fill_color(255, 251, 235)
        pdf.set_draw_color(245, 158, 11)
        pdf.rect(153, 28, 132, 162, style="DF")
        pdf.set_xy(158, 33)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(146, 64, 14)
        pdf.cell(122, 6, _texto_latin1("Observaciones y Compromisos de la Sesion"))
        pdf.set_xy(158, 42)
        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_text_color(30, 41, 59)
        obs_txt = str(observaciones_admin or "").strip() or str(chat_cfg.get("notas_contexto") or "").strip() or (
            "1. Dar seguimiento a centros con cumplimiento de creditos inferior al umbral critico.\n"
            "2. Promover el registro completo de aportes docentes y certificaciones de ingles en Drive.\n"
            "3. Monitorear tiempos de respuesta por actor en homologaciones ZCBC."
        )
        pdf.multi_cell(122, 5.6, _texto_latin1(obs_txt[:1500]))

    buffer = BytesIO()
    pdf.output(buffer)
    return buffer.getvalue()

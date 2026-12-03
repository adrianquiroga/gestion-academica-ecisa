"""
Servicio de Respaldo (Backup) de la Base de Datos en Supabase (PostgreSQL).

Permite al Administrador generar y descargar en memoria (`BytesIO`) respaldos
completos o selectivos de las tablas del sistema en múltiples formatos:
- Paquete completo ZIP (`.zip`): `manifest.json`, `README_RESTAURACION.txt`,
  `schema.sql`, `backup_datos.sql`, archivos `json/<tabla>.json`,
  archivos `csv/<tabla>.csv` y respaldos locales opcionales (sin credenciales).
- Script SQL PostgreSQL (`.sql`): esquema + sentencias `INSERT` por lotes
  compatibles con Supabase SQL Editor y sincronización de secuencias `BIGSERIAL`.
- Archivo JSON unificado (`.json`): metadatos y registros exactos por tabla.
- Libro Excel multi-hoja (`.xlsx`): modo streaming `write_only=True` para
  operar dentro del límite de 1 GB de RAM de Streamlit Community Cloud.

Seguridad:
- Diseñado para ejecutarse únicamente en sesiones con rol `admin`.
- Nunca incluye `.streamlit/secrets.toml` ni archivos de credenciales/claves API.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import zipfile

import openpyxl
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill

from src.db.client import get_supabase_client

ROOT_PROJECT_DIR = Path(__file__).resolve().parent.parent.parent
RUTA_SCHEMA_SQL = ROOT_PROJECT_DIR / "src" / "db" / "schema.sql"

# Catálogo ordenado respetando dependencias de llaves foráneas (padre -> hijos)
TABLAS_BACKUP: List[Dict[str, Any]] = [
    {
        "nombre": "docentes",
        "etiqueta": "Docentes (Perfil Maestro y Resoluciones)",
        "modulo": "1. Registro Docente",
        "pk": "id",
        "bigserial": False,
        "columnas_generadas": (),
        "columnas_sensibles": ("password_hash",),
    },
    {
        "nombre": "docente_estudios",
        "etiqueta": "Estudios y Títulos Docentes",
        "modulo": "1. Registro Docente",
        "pk": "id",
        "bigserial": False,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
    {
        "nombre": "docente_diplomados_mooc",
        "etiqueta": "Diplomados y Cursos MOOC",
        "modulo": "1. Registro Docente",
        "pk": "id",
        "bigserial": False,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
    {
        "nombre": "docente_aportes",
        "etiqueta": "Aportes Académicos Docentes",
        "modulo": "6. Tablero Aportes",
        "pk": "id",
        "bigserial": False,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
    {
        "nombre": "matriculas",
        "etiqueta": "Actas de Matrícula (2025-2026)",
        "modulo": "3. Matrículas",
        "pk": "id",
        "bigserial": True,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
    {
        "nombre": "homologaciones",
        "etiqueta": "Estudios de Homologación",
        "modulo": "4. Homologaciones",
        "pk": "id",
        "bigserial": True,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
    {
        "nombre": "proyeccion_creditos_ecisa",
        "etiqueta": "Proyección vs Ejecución Créditos ECISA",
        "modulo": "5. Créditos ECISA",
        "pk": "id",
        "bigserial": True,
        "columnas_generadas": ("diferencia_creditos", "porcentaje_cumplimiento"),
        "columnas_sensibles": (),
    },
    {
        "nombre": "chat_ecisa_config",
        "etiqueta": "Configuración de Chats IA y Metadatos",
        "modulo": "Chats IA / Config",
        "pk": "clave",
        "bigserial": False,
        "columnas_generadas": (),
        "columnas_sensibles": (),
    },
]

MAPA_TABLAS_BACKUP: Dict[str, Dict[str, Any]] = {t["nombre"]: t for t in TABLAS_BACKUP}

# Whitelist estricta de respaldos JSON locales (nunca incluir secrets.toml ni claves privadas)
ARCHIVOS_RESPALDO_LOCAL: List[Dict[str, Any]] = [
    {"ruta": Path(".streamlit/estados_docentes.json"), "sensible": False},
    {"ruta": Path(".streamlit/aportes_ext.json"), "sensible": False},
    {"ruta": Path(".streamlit/diplomados_mooc.json"), "sensible": False},
    {"ruta": Path(".streamlit/chat_ecisa_config.json"), "sensible": False},
    {"ruta": Path(".streamlit/chat_matriculas_config.json"), "sensible": False},
    {"ruta": Path(".streamlit/claves_docentes.json"), "sensible": True},
    {"ruta": Path("src/data/homologaciones_2026_cache.json"), "sensible": False},
]

FORMATOS_BACKUP: Dict[str, Dict[str, str]] = {
    "zip": {
        "etiqueta": "📦 Paquete Completo (.zip) — SQL + JSON + CSV + Esquema (Recomendado)",
        "extension": "zip",
        "mime": "application/zip",
    },
    "sql": {
        "etiqueta": "🗄️ Script SQL PostgreSQL (.sql) — Listo para restaurar en Supabase",
        "extension": "sql",
        "mime": "application/sql",
    },
    "json": {
        "etiqueta": "📄 JSON Unificado (.json) — Respaldo estructurado completo",
        "extension": "json",
        "mime": "application/json",
    },
    "xlsx": {
        "etiqueta": "📊 Libro Excel Multi-Hoja (.xlsx) — Una hoja por tabla para auditoría",
        "extension": "xlsx",
        "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    },
}

_RE_ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")


def _normalizar_lista_tablas(tablas_seleccionadas: Optional[Sequence[str]]) -> List[Dict[str, Any]]:
    """Retorna la lista de definiciones de tablas respetando el orden seguro de dependencias FK."""
    if not tablas_seleccionadas:
        return list(TABLAS_BACKUP)
    sel_set = {str(t).strip() for t in tablas_seleccionadas}
    return [t for t in TABLAS_BACKUP if t["nombre"] in sel_set]


def obtener_conteo_tablas_bd(tablas: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
    """
    Consulta de forma ligera (`COUNT` sin traer filas) el número de registros
    actuales en cada tabla de Supabase.
    """
    client = get_supabase_client()
    definiciones = _normalizar_lista_tablas(tablas)
    resultados: List[Dict[str, Any]] = []

    for meta in definiciones:
        nombre = meta["nombre"]
        pk = meta["pk"]
        item = {
            "tabla": nombre,
            "etiqueta": meta["etiqueta"],
            "modulo": meta["modulo"],
            "registros": 0,
            "estado": "sin_conexion",
            "detalle": "Cliente de Supabase no disponible.",
        }
        if client is not None:
            try:
                res = client.table(nombre).select(pk, count="exact").limit(1).execute()
                conteo = getattr(res, "count", None)
                if conteo is None:
                    conteo = len(res.data or [])
                item["registros"] = int(conteo)
                item["estado"] = "ok"
                item["detalle"] = "Disponible"
            except Exception as exc:
                item["estado"] = "advertencia"
                item["detalle"] = str(exc)
        resultados.append(item)

    return resultados


def exportar_tabla_supabase(
    client: Any,
    nombre_tabla: str,
    pk: str = "id",
    page_size: int = 1000,
    on_page: Optional[Callable[[int], None]] = None,
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Descarga todos los registros de una tabla de Supabase usando paginación por rangos
    ordenada por clave primaria para superar el límite por defecto de 1.000 filas.
    """
    filas_totales: List[Dict[str, Any]] = []
    offset = 0
    usar_orden = bool(pk)

    try:
        while True:
            query = client.table(nombre_tabla).select("*")
            if usar_orden:
                query = query.order(pk, desc=False)
            try:
                res = query.range(offset, offset + page_size - 1).execute()
            except Exception:
                if usar_orden and offset == 0:
                    usar_orden = False
                    res = (
                        client.table(nombre_tabla)
                        .select("*")
                        .range(offset, offset + page_size - 1)
                        .execute()
                    )
                else:
                    raise

            lote = res.data or []
            if not lote:
                break

            filas_totales.extend(lote)
            if on_page is not None:
                on_page(len(filas_totales))

            if len(lote) < page_size:
                break
            offset += page_size

        return filas_totales, None
    except Exception as exc:
        return filas_totales, str(exc)


def _sanear_filas_tabla(
    filas: List[Dict[str, Any]],
    columnas_sensibles: Sequence[str],
    incluir_hashes_clave: bool,
) -> List[Dict[str, Any]]:
    """Elimina columnas sensibles (ej. `password_hash`) cuando el usuario opta por excluirlas."""
    if incluir_hashes_clave or not columnas_sensibles:
        return filas
    sensibles_set = set(columnas_sensibles)
    return [{k: v for k, v in fila.items() if k not in sensibles_set} for fila in filas]


def _recolectar_respaldos_locales(incluir_hashes_clave: bool) -> Dict[str, Any]:
    """Lee únicamente archivos JSON locales permitidos explícitamente en la whitelist."""
    respaldos: Dict[str, Any] = {}
    for item in ARCHIVOS_RESPALDO_LOCAL:
        if item["sensible"] and not incluir_hashes_clave:
            continue
        ruta_rel: Path = item["ruta"]
        ruta_abs = ROOT_PROJECT_DIR / ruta_rel
        if not ruta_abs.exists() or not ruta_abs.is_file():
            continue
        try:
            contenido = json.loads(ruta_abs.read_text(encoding="utf-8"))
            respaldos[ruta_rel.as_posix()] = contenido
        except Exception:
            continue
    return respaldos


def extraer_respaldo_completo(
    tablas_seleccionadas: Optional[Sequence[str]] = None,
    incluir_hashes_clave: bool = True,
    incluir_respaldos_locales: bool = True,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Extrae las tablas solicitadas desde Supabase y construye el objeto de respaldo en memoria.
    """
    client = get_supabase_client()
    if client is None:
        raise RuntimeError(
            "No hay conexión configurada con Supabase. Verifica `.streamlit/secrets.toml`."
        )

    definiciones = _normalizar_lista_tablas(tablas_seleccionadas)
    if not definiciones:
        raise ValueError("Debes seleccionar al menos una tabla para generar el backup.")

    ahora_local = datetime.now()
    ahora_utc = datetime.now(timezone.utc)

    tablas_datos: Dict[str, List[Dict[str, Any]]] = {}
    resumen_tablas: List[Dict[str, Any]] = []
    total_pasos = len(definiciones) + 1
    total_registros = 0

    for idx, meta in enumerate(definiciones):
        nombre = meta["nombre"]
        if progress_callback is not None:
            progress_callback(
                idx / total_pasos,
                f"Exportando tabla `{nombre}` ({idx + 1}/{len(definiciones)})...",
            )

        def _on_page(acumulado: int, _n: str = nombre, _i: int = idx) -> None:
            if progress_callback is not None:
                progress_callback(
                    (_i + 0.5) / total_pasos,
                    f"Exportando tabla `{_n}` ({acumulado:,} registros leídos)...".replace(",", "."),
                )

        filas, err = exportar_tabla_supabase(
            client=client,
            nombre_tabla=nombre,
            pk=meta["pk"],
            page_size=1000,
            on_page=_on_page,
        )
        filas_limpias = _sanear_filas_tabla(
            filas=filas,
            columnas_sensibles=meta.get("columnas_sensibles", ()),
            incluir_hashes_clave=incluir_hashes_clave,
        )
        tablas_datos[nombre] = filas_limpias
        total_registros += len(filas_limpias)

        resumen_tablas.append(
            {
                "tabla": nombre,
                "etiqueta": meta["etiqueta"],
                "modulo": meta["modulo"],
                "registros": len(filas_limpias),
                "estado": "ok" if err is None else "advertencia",
                "error": err,
            }
        )

    respaldos_locales: Dict[str, Any] = {}
    if incluir_respaldos_locales:
        if progress_callback is not None:
            progress_callback(
                len(definiciones) / total_pasos,
                "Recopilando respaldos JSON locales (sin credenciales)...",
            )
        respaldos_locales = _recolectar_respaldos_locales(incluir_hashes_clave=incluir_hashes_clave)

    if progress_callback is not None:
        progress_callback(0.95, "Empaquetando archivo de respaldo...")

    metadata = {
        "aplicacion": "Sistema de Gestión Académica - UNAD (ECISA / ZCBC)",
        "formato_version": "1.0",
        "generado_en_local": ahora_local.strftime("%Y-%m-%d %H:%M:%S"),
        "generado_en_utc": ahora_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timestamp_archivo": ahora_local.strftime("%Y%m%d_%H%M%S"),
        "tablas_incluidas": [m["nombre"] for m in definiciones],
        "total_tablas": len(definiciones),
        "total_registros": total_registros,
        "incluye_hashes_clave": bool(incluir_hashes_clave),
        "incluye_respaldos_locales": bool(incluir_respaldos_locales),
        "archivos_locales_incluidos": sorted(respaldos_locales.keys()),
    }

    return {
        "metadata": metadata,
        "resumen_tablas": resumen_tablas,
        "tablas": tablas_datos,
        "respaldos_locales": respaldos_locales,
    }


def _sql_ident(nombre: str) -> str:
    """Escapa un identificador SQL PostgreSQL con comillas dobles."""
    return '"' + str(nombre).replace('"', '""') + '"'


def _sql_literal(valor: Any) -> str:
    """Convierte un valor Python en un literal SQL seguro para PostgreSQL."""
    if valor is None:
        return "NULL"
    if isinstance(valor, bool):
        return "TRUE" if valor else "FALSE"
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, float):
        if math.isnan(valor) or math.isinf(valor):
            return "NULL"
        return repr(valor)
    if isinstance(valor, (dict, list)):
        texto_json = json.dumps(valor, ensure_ascii=False).replace("\x00", "")
        return "'" + texto_json.replace("'", "''") + "'"
    texto = str(valor).replace("\x00", "")
    return "'" + texto.replace("'", "''") + "'"


def generar_sql_restauracion(datos_backup: Dict[str, Any], incluir_schema: bool = True) -> str:
    """
    Genera un script SQL compatible con PostgreSQL / Supabase SQL Editor.
    - Excluye columnas generadas (`GENERATED ALWAYS AS ... STORED`).
    - Usa inserciones agrupadas por lotes con `ON CONFLICT DO NOTHING`.
    - Sincroniza secuencias `BIGSERIAL` con `setval(...)`.
    """
    meta = datos_backup.get("metadata", {})
    tablas_datos: Dict[str, List[Dict[str, Any]]] = datos_backup.get("tablas", {})
    resumen = datos_backup.get("resumen_tablas", [])

    lineas: List[str] = [
        "-- =============================================================================",
        "-- RESPALDO DE BASE DE DATOS (BACKUP) - SISTEMA DE GESTIÓN ACADÉMICA UNAD ECISA",
        f"-- Generado (local): {meta.get('generado_en_local', '')}",
        f"-- Generado (UTC):   {meta.get('generado_en_utc', '')}",
        f"-- Total tablas:     {meta.get('total_tablas', 0)}",
        f"-- Total registros:  {meta.get('total_registros', 0)}",
        "-- =============================================================================",
        "-- Resumen por tabla:",
    ]
    for item in resumen:
        lineas.append(
            f"--   * public.{item['tabla']}: {item['registros']} registro(s) [{item['estado']}]"
        )
    lineas.append("")

    if incluir_schema and RUTA_SCHEMA_SQL.exists():
        lineas.append("-- =============================================================================")
        lineas.append("-- 1. ESQUEMA DE BASE DE DATOS (src/db/schema.sql)")
        lineas.append("-- =============================================================================")
        lineas.append(RUTA_SCHEMA_SQL.read_text(encoding="utf-8").strip())
        lineas.append("")

    lineas.append("-- =============================================================================")
    lineas.append("-- 2. DATOS DE TABLAS (ORDENADOS POR DEPENDENCIAS DE LLAVES FORÁNEAS)")
    lineas.append("-- =============================================================================")
    lineas.append("BEGIN;")
    lineas.append("")

    batch_size = 200
    for def_tabla in TABLAS_BACKUP:
        nombre = def_tabla["nombre"]
        if nombre not in tablas_datos:
            continue

        filas = tablas_datos.get(nombre) or []
        lineas.append(f"-- Tabla: public.{nombre} ({len(filas)} registros)")
        if not filas:
            lineas.append("-- (Sin registros)")
            lineas.append("")
            continue

        cols_generadas = set(def_tabla.get("columnas_generadas") or ())
        columnas_ordenadas: List[str] = []
        cols_vistas = set()
        for fila in filas:
            for col in fila.keys():
                if col not in cols_vistas and col not in cols_generadas:
                    cols_vistas.add(col)
                    columnas_ordenadas.append(col)

        if not columnas_ordenadas:
            lineas.append("")
            continue

        cols_sql = ", ".join(_sql_ident(c) for c in columnas_ordenadas)
        tabla_sql = f"public.{_sql_ident(nombre)}"

        for inicio in range(0, len(filas), batch_size):
            lote = filas[inicio : inicio + batch_size]
            valores_lote: List[str] = []
            for fila in lote:
                vals = ", ".join(_sql_literal(fila.get(c)) for c in columnas_ordenadas)
                valores_lote.append(f"    ({vals})")
            lineas.append(f"INSERT INTO {tabla_sql} ({cols_sql}) VALUES")
            lineas.append(",\n".join(valores_lote))
            lineas.append("ON CONFLICT DO NOTHING;")
            lineas.append("")

        if def_tabla.get("bigserial"):
            pk = def_tabla["pk"]
            lineas.append(
                f"SELECT setval(pg_get_serial_sequence('public.{nombre}', '{pk}'), "
                f"COALESCE((SELECT MAX({_sql_ident(pk)}) FROM {tabla_sql}), 1), "
                f"(SELECT COUNT(*) > 0 FROM {tabla_sql}));"
            )
            lineas.append("")

    lineas.append("COMMIT;")
    lineas.append("")
    return "\n".join(lineas)


def _tabla_a_csv_bytes(filas: List[Dict[str, Any]]) -> bytes:
    """Serializa una lista de diccionarios a CSV UTF-8 con BOM (amigable para Microsoft Excel)."""
    buffer = StringIO()
    if not filas:
        buffer.write("")
        return buffer.getvalue().encode("utf-8-sig")

    columnas: List[str] = []
    vistas = set()
    for fila in filas:
        for k in fila.keys():
            if k not in vistas:
                vistas.add(k)
                columnas.append(k)

    writer = csv.DictWriter(buffer, fieldnames=columnas, extrasaction="ignore")
    writer.writeheader()
    for fila in filas:
        fila_serializada = {}
        for c in columnas:
            v = fila.get(c)
            if isinstance(v, (dict, list)):
                fila_serializada[c] = json.dumps(v, ensure_ascii=False)
            elif v is None:
                fila_serializada[c] = ""
            else:
                fila_serializada[c] = v
        writer.writerow(fila_serializada)

    return buffer.getvalue().encode("utf-8-sig")


def _construir_readme_restauracion(datos_backup: Dict[str, Any]) -> str:
    """Genera una guía breve en texto plano incluida dentro del paquete ZIP."""
    meta = datos_backup.get("metadata", {})
    resumen = datos_backup.get("resumen_tablas", [])
    lineas = [
        "======================================================================",
        "RESPALDO DE BASE DE DATOS - SISTEMA DE GESTIÓN ACADÉMICA (UNAD ECISA)",
        "======================================================================",
        f"Fecha generación (local): {meta.get('generado_en_local', '')}",
        f"Fecha generación (UTC):   {meta.get('generado_en_utc', '')}",
        f"Total tablas respaldadas: {meta.get('total_tablas', 0)}",
        f"Total registros totales:  {meta.get('total_registros', 0)}",
        f"Incluye password_hash:    {'Sí' if meta.get('incluye_hashes_clave') else 'No'}",
        "",
        "CONTENIDO DEL PAQUETE ZIP",
        "-------------------------",
        "1. manifest.json          -> Metadatos del respaldo y conteo exacto por tabla.",
        "2. schema.sql             -> Esquema PostgreSQL completo (tablas, índices, triggers, RLS).",
        "3. backup_datos.sql       -> Sentencias INSERT ordenadas por llaves foráneas + setval().",
        "4. json/<tabla>.json      -> Datos exactos en JSON UTF-8 por cada tabla.",
        "5. csv/<tabla>.csv        -> Datos en CSV UTF-8 con BOM para abrir en Excel.",
        "6. respaldos_locales/     -> Cachés JSON locales del aplicativo (sin secretos).",
        "",
        "RESUMEN POR TABLA",
        "-----------------",
    ]
    for item in resumen:
        nota_err = f" | Advertencia: {item['error']}" if item.get("error") else ""
        lineas.append(f"- {item['tabla']}: {item['registros']} registros ({item['estado']}){nota_err}")

    lineas.extend(
        [
            "",
            "CÓMO RESTAURAR EN SUPABASE (POSTGRESQL)",
            "---------------------------------------",
            "1. Si la base de datos de destino es nueva, ejecuta primero `schema.sql`",
            "   en Supabase -> SQL Editor.",
            "2. Luego ejecuta `backup_datos.sql` en Supabase -> SQL Editor (o mediante psql).",
            "   El script usa `ON CONFLICT DO NOTHING` para evitar duplicados y actualiza",
            "   automáticamente las secuencias BIGSERIAL.",
            "3. Nota de seguridad: este respaldo NO incluye `.streamlit/secrets.toml` ni",
            "   claves de API; configúralas manualmente en el entorno de destino.",
            "",
        ]
    )
    return "\n".join(lineas)


def generar_backup_zip(datos_backup: Dict[str, Any]) -> bytes:
    """Construye un archivo ZIP completo en memoria con SQL, JSON, CSV y metadatos."""
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        manifest = {
            "metadata": datos_backup.get("metadata", {}),
            "resumen_tablas": datos_backup.get("resumen_tablas", []),
        }
        zf.writestr(
            "manifest.json",
            json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
        )
        zf.writestr(
            "README_RESTAURACION.txt",
            _construir_readme_restauracion(datos_backup).encode("utf-8"),
        )

        if RUTA_SCHEMA_SQL.exists():
            zf.writestr("schema.sql", RUTA_SCHEMA_SQL.read_bytes())

        sql_datos = generar_sql_restauracion(datos_backup, incluir_schema=False)
        zf.writestr("backup_datos.sql", sql_datos.encode("utf-8"))

        for nombre_tabla, filas in (datos_backup.get("tablas") or {}).items():
            zf.writestr(
                f"json/{nombre_tabla}.json",
                json.dumps(filas, ensure_ascii=False, indent=2).encode("utf-8"),
            )
            zf.writestr(
                f"csv/{nombre_tabla}.csv",
                _tabla_a_csv_bytes(filas),
            )

        for ruta_rel, contenido in (datos_backup.get("respaldos_locales") or {}).items():
            nombre_seguro = ruta_rel.replace("\\", "/").lstrip("/")
            zf.writestr(
                f"respaldos_locales/{nombre_seguro}",
                json.dumps(contenido, ensure_ascii=False, indent=2).encode("utf-8"),
            )

    return buffer.getvalue()


def generar_backup_json(datos_backup: Dict[str, Any]) -> bytes:
    """Serializa el respaldo completo en un único archivo JSON UTF-8."""
    return json.dumps(datos_backup, ensure_ascii=False, indent=2).encode("utf-8")


def generar_backup_sql(datos_backup: Dict[str, Any]) -> bytes:
    """Genera un único archivo SQL PostgreSQL con esquema + datos."""
    return generar_sql_restauracion(datos_backup, incluir_schema=True).encode("utf-8")


def _limpiar_valor_celda_excel(valor: Any) -> Any:
    """Sanitiza valores para escritura segura en XML de Excel (.xlsx)."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)):
        if isinstance(valor, float) and (math.isnan(valor) or math.isinf(valor)):
            return ""
        return valor
    if isinstance(valor, (dict, list)):
        texto = json.dumps(valor, ensure_ascii=False)
    else:
        texto = str(valor)
    texto = _RE_ILLEGAL_EXCEL_CHARS.sub("", texto)
    if len(texto) > 32760:
        texto = texto[:32757] + "..."
    return texto


def _celda_header_wo(ws: Any, texto: str) -> WriteOnlyCell:
    cell = WriteOnlyCell(ws, value=texto)
    cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    cell.fill = PatternFill(start_color="004B87", end_color="004B87", fill_type="solid")
    cell.alignment = Alignment(horizontal="center", vertical="center")
    return cell


def generar_backup_excel(datos_backup: Dict[str, Any]) -> bytes:
    """
    Genera un libro Excel (`.xlsx`) multi-hoja en modo streaming (`write_only=True`)
    para mantener un bajo consumo de RAM incluso con +15.000 filas de matrículas.
    """
    wb = openpyxl.Workbook(write_only=True)
    meta = datos_backup.get("metadata", {})
    resumen = datos_backup.get("resumen_tablas", [])
    tablas_datos = datos_backup.get("tablas", {})

    # 1. Hoja de Resumen
    ws_res = wb.create_sheet(title="Resumen_Backup")
    ws_res.append([_celda_header_wo(ws_res, "Propiedad"), _celda_header_wo(ws_res, "Valor")])
    ws_res.append(["Aplicación", meta.get("aplicacion", "")])
    ws_res.append(["Fecha generación (local)", meta.get("generado_en_local", "")])
    ws_res.append(["Fecha generación (UTC)", meta.get("generado_en_utc", "")])
    ws_res.append(["Total tablas", meta.get("total_tablas", 0)])
    ws_res.append(["Total registros", meta.get("total_registros", 0)])
    ws_res.append(["Incluye hashes clave", "Sí" if meta.get("incluye_hashes_clave") else "No"])
    ws_res.append([])
    ws_res.append(
        [
            _celda_header_wo(ws_res, "Tabla"),
            _celda_header_wo(ws_res, "Descripción"),
            _celda_header_wo(ws_res, "Módulo"),
            _celda_header_wo(ws_res, "Registros"),
            _celda_header_wo(ws_res, "Estado"),
            _celda_header_wo(ws_res, "Detalle"),
        ]
    )
    for item in resumen:
        ws_res.append(
            [
                item.get("tabla", ""),
                item.get("etiqueta", ""),
                item.get("modulo", ""),
                item.get("registros", 0),
                item.get("estado", ""),
                _limpiar_valor_celda_excel(item.get("error") or "OK"),
            ]
        )

    # 2. Una hoja por tabla
    for def_tabla in TABLAS_BACKUP:
        nombre = def_tabla["nombre"]
        if nombre not in tablas_datos:
            continue
        filas = tablas_datos.get(nombre) or []
        nombre_hoja = nombre[:31]
        ws = wb.create_sheet(title=nombre_hoja)

        if not filas:
            ws.append([_celda_header_wo(ws, "Estado")])
            ws.append(["Sin registros en esta tabla"])
            continue

        columnas: List[str] = []
        vistas = set()
        for fila in filas:
            for col in fila.keys():
                if col not in vistas:
                    vistas.add(col)
                    columnas.append(col)

        ws.append([_celda_header_wo(ws, c) for c in columnas])
        for fila in filas:
            ws.append([_limpiar_valor_celda_excel(fila.get(c)) for c in columnas])

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def generar_paquete_backup(
    formato: str = "zip",
    tablas_seleccionadas: Optional[Sequence[str]] = None,
    incluir_hashes_clave: bool = True,
    incluir_respaldos_locales: bool = True,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Tuple[bytes, str, str, Dict[str, Any]]:
    """
    Orquesta la extracción desde Supabase y la serialización al formato solicitado.

    Retorna:
        `(contenido_bytes, nombre_archivo, mime_type, info_resumen)`
    """
    fmt = (formato or "zip").strip().lower()
    if fmt not in FORMATOS_BACKUP:
        raise ValueError(f"Formato de backup no soportado: {fmt}")

    datos_backup = extraer_respaldo_completo(
        tablas_seleccionadas=tablas_seleccionadas,
        incluir_hashes_clave=incluir_hashes_clave,
        incluir_respaldos_locales=incluir_respaldos_locales,
        progress_callback=progress_callback,
    )

    if fmt == "zip":
        contenido = generar_backup_zip(datos_backup)
    elif fmt == "sql":
        contenido = generar_backup_sql(datos_backup)
    elif fmt == "json":
        contenido = generar_backup_json(datos_backup)
    else:
        contenido = generar_backup_excel(datos_backup)

    if progress_callback is not None:
        progress_callback(1.0, "Backup generado y listo para descargar.")

    timestamp = datos_backup["metadata"]["timestamp_archivo"]
    ext = FORMATOS_BACKUP[fmt]["extension"]
    mime = FORMATOS_BACKUP[fmt]["mime"]
    nombre_archivo = f"backup_bd_ecisa_{timestamp}.{ext}"

    info_resumen = {
        "metadata": datos_backup["metadata"],
        "resumen_tablas": datos_backup["resumen_tablas"],
        "tamano_bytes": len(contenido),
        "formato": fmt,
        "nombre_archivo": nombre_archivo,
    }
    return contenido, nombre_archivo, mime, info_resumen


# =============================================================================
# RESTAURACIÓN DE BACKUPS (SOLO ADMINISTRADOR)
# =============================================================================

MODOS_RESTAURACION: Dict[str, Dict[str, str]] = {
    "fusionar": {
        "etiqueta": "🔄 Fusionar / Actualizar (Recomendado — agrega faltantes y actualiza existentes sin borrar)",
        "descripcion": (
            "Inserta registros nuevos y actualiza los coincidentes en las tablas seleccionadas "
            "sin eliminar registros adicionales que existan actualmente."
        ),
    },
    "reemplazar": {
        "etiqueta": "⚠️ Reemplazo Total (Vacía las tablas seleccionadas y restaura exactamente el backup)",
        "descripcion": (
            "Elimina primero los registros actuales de las tablas seleccionadas (respetando el orden "
            "de llaves foráneas) y luego carga únicamente los registros del archivo de respaldo."
        ),
    },
}

TABLAS_HIJAS_DOCENTES: Tuple[str, ...] = (
    "docente_estudios",
    "docente_diplomados_mooc",
    "docente_aportes",
)

_MAX_BYTES_DESCOMPRIMIDOS_ZIP = 150 * 1024 * 1024  # 150 MB límite anti zip-bomb

# Mapeo seguro (whitelist) de rutas relativas aceptadas al restaurar cachés locales
_MAPA_WHITELIST_LOCALES: Dict[str, Path] = {}
for _item_loc in ARCHIVOS_RESPALDO_LOCAL:
    _posix = _item_loc["ruta"].as_posix()
    _MAPA_WHITELIST_LOCALES[_posix] = _item_loc["ruta"]
    _MAPA_WHITELIST_LOCALES[_posix.lstrip(".")] = _item_loc["ruta"]


def _validar_filas_lista(nombre_tabla: str, valor: Any) -> List[Dict[str, Any]]:
    if not isinstance(valor, list):
        raise ValueError(f"La tabla `{nombre_tabla}` en el archivo no contiene una lista válida de registros.")
    filas_validas: List[Dict[str, Any]] = []
    for idx, item in enumerate(valor):
        if not isinstance(item, dict):
            raise ValueError(
                f"Registro #{idx + 1} en tabla `{nombre_tabla}` tiene formato inválido (se esperaba objeto JSON)."
            )
        filas_validas.append(item)
    return filas_validas


def cargar_archivo_backup(contenido_bytes: bytes, nombre_archivo: str) -> Dict[str, Any]:
    """
    Lee, valida e inspecciona un archivo de respaldo `.zip` o `.json` generado por la aplicación,
    retornando su vista previa (metadatos, tablas, registros y respaldos locales autorizados)
    sin modificar todavía la base de datos.
    """
    if not contenido_bytes:
        raise ValueError("El archivo de respaldo está vacío.")

    nombre_limpio = str(nombre_archivo or "").strip()
    ext = Path(nombre_limpio).suffix.lower()

    tablas_raw: Dict[str, List[Dict[str, Any]]] = {}
    respaldos_locales: Dict[str, Any] = {}
    metadata: Dict[str, Any] = {}
    advertencias: List[str] = []

    if ext == ".zip":
        try:
            zf = zipfile.ZipFile(BytesIO(contenido_bytes), mode="r")
        except zipfile.BadZipFile as exc:
            raise ValueError("El archivo `.zip` está dañado o no es un ZIP válido.") from exc

        with zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > _MAX_BYTES_DESCOMPRIMIDOS_ZIP:
                raise ValueError(
                    "El archivo `.zip` excede el tamaño máximo permitido para restauración en memoria (150 MB)."
                )

            nombres_zip = zf.namelist()
            if "manifest.json" in nombres_zip:
                try:
                    man = json.loads(zf.read("manifest.json").decode("utf-8"))
                    if isinstance(man, dict) and isinstance(man.get("metadata"), dict):
                        metadata = man["metadata"]
                except Exception:
                    advertencias.append("No se pudo leer `manifest.json`; se continuará con los archivos `json/*.json`.")

            for entry in nombres_zip:
                norm = entry.replace("\\", "/")
                if norm.startswith("json/") and norm.endswith(".json"):
                    nombre_tabla = Path(norm).stem
                    if nombre_tabla not in MAPA_TABLAS_BACKUP:
                        advertencias.append(f"Tabla desconocida omitida en el ZIP: `{nombre_tabla}`.")
                        continue
                    try:
                        datos_t = json.loads(zf.read(entry).decode("utf-8"))
                        tablas_raw[nombre_tabla] = _validar_filas_lista(nombre_tabla, datos_t)
                    except Exception as exc:
                        raise ValueError(f"Error al leer `{norm}` dentro del ZIP: {exc}") from exc
                elif norm.startswith("respaldos_locales/") and norm.endswith(".json"):
                    subruta = norm[len("respaldos_locales/") :].lstrip("/")
                    ruta_autorizada = _MAPA_WHITELIST_LOCALES.get(subruta)
                    if ruta_autorizada is None:
                        continue
                    try:
                        respaldos_locales[ruta_autorizada.as_posix()] = json.loads(
                            zf.read(entry).decode("utf-8")
                        )
                    except Exception:
                        advertencias.append(f"No se pudo interpretar el respaldo local `{subruta}`.")

        tipo_archivo = "zip"

    elif ext == ".json":
        try:
            data_json = json.loads(contenido_bytes.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"El archivo `.json` no contiene JSON UTF-8 válido: {exc}") from exc

        if not isinstance(data_json, dict) or not isinstance(data_json.get("tablas"), dict):
            raise ValueError(
                "El archivo `.json` no tiene la estructura esperada de respaldo (falta el bloque `tablas`)."
            )

        if isinstance(data_json.get("metadata"), dict):
            metadata = data_json["metadata"]

        for nombre_tabla, filas in data_json["tablas"].items():
            if nombre_tabla not in MAPA_TABLAS_BACKUP:
                advertencias.append(f"Tabla desconocida omitida en el JSON: `{nombre_tabla}`.")
                continue
            tablas_raw[nombre_tabla] = _validar_filas_lista(nombre_tabla, filas)

        if isinstance(data_json.get("respaldos_locales"), dict):
            for ruta_k, contenido_loc in data_json["respaldos_locales"].items():
                clave_norm = str(ruta_k).replace("\\", "/").lstrip("/")
                ruta_autorizada = _MAPA_WHITELIST_LOCALES.get(clave_norm)
                if ruta_autorizada is not None:
                    respaldos_locales[ruta_autorizada.as_posix()] = contenido_loc

        tipo_archivo = "json"
    else:
        raise ValueError(
            "Formato no compatible para restauración desde la app. Sube un archivo `.zip` o `.json` "
            "generado por la opción de Backup (para archivos `.sql`, ejecútalos en Supabase -> SQL Editor)."
        )

    if not tablas_raw:
        raise ValueError(
            "No se encontraron tablas reconocidas del sistema dentro del archivo de respaldo."
        )

    # Ordenar tablas según el orden seguro de dependencias FK
    tablas_ordenadas: Dict[str, List[Dict[str, Any]]] = {}
    resumen_tablas: List[Dict[str, Any]] = []
    total_registros = 0
    for meta_t in TABLAS_BACKUP:
        nombre = meta_t["nombre"]
        if nombre in tablas_raw:
            filas = tablas_raw[nombre]
            tablas_ordenadas[nombre] = filas
            total_registros += len(filas)
            resumen_tablas.append(
                {
                    "tabla": nombre,
                    "etiqueta": meta_t["etiqueta"],
                    "modulo": meta_t["modulo"],
                    "registros": len(filas),
                }
            )

    if "docentes" in tablas_ordenadas and tablas_ordenadas["docentes"]:
        tiene_hashes = any("password_hash" in f for f in tablas_ordenadas["docentes"])
        if not tiene_hashes:
            advertencias.append(
                "Este backup fue generado sin `password_hash` en `docentes`. En modo Fusionar se conservarán "
                "las contraseñas actuales; en modo Reemplazo Total los docentes volverán a su clave inicial (cédula)."
            )

    return {
        "origen_archivo": nombre_limpio,
        "tipo_archivo": tipo_archivo,
        "metadata": {
            "generado_en_local": metadata.get("generado_en_local", "No registrado"),
            "generado_en_utc": metadata.get("generado_en_utc", ""),
            "aplicacion": metadata.get("aplicacion", ""),
            "total_tablas": len(tablas_ordenadas),
            "total_registros": total_registros,
        },
        "tablas": tablas_ordenadas,
        "resumen_tablas": resumen_tablas,
        "respaldos_locales": respaldos_locales,
        "advertencias": advertencias,
    }


def _limpiar_fila_para_escritura(
    fila: Dict[str, Any],
    columnas_omitir: Sequence[str],
) -> Dict[str, Any]:
    omitir_set = set(columnas_omitir)
    return {k: v for k, v in fila.items() if k not in omitir_set}


def _normalizar_clave_valor(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip().lower()


def _clave_logica_fila(nombre_tabla: str, fila: Dict[str, Any]) -> Tuple[str, ...]:
    if nombre_tabla == "homologaciones":
        return (
            _normalizar_clave_valor(fila.get("periodo")),
            _normalizar_clave_valor(fila.get("documento_estudiante")),
            _normalizar_clave_valor(fila.get("programa_destino")),
            _normalizar_clave_valor(fila.get("tipo")),
            _normalizar_clave_valor(fila.get("fecha_resolucion")),
        )
    if nombre_tabla == "proyeccion_creditos_ecisa":
        return (
            _normalizar_clave_valor(fila.get("anio")),
            _normalizar_clave_valor(fila.get("codigo_real_snies")),
            _normalizar_clave_valor(fila.get("pro_descripcion")),
            _normalizar_clave_valor(fila.get("nombrecead")),
        )
    return ()


def _vaciar_tabla_supabase(client: Any, nombre_tabla: str, pk: str) -> None:
    """Elimina todos los registros de una tabla vía PostgREST usando un filtro no-nulo sobre la PK."""
    client.table(nombre_tabla).delete().not_.is_(pk, "null").execute()


def _restaurar_tabla_bigserial_fusion(
    client: Any,
    nombre_tabla: str,
    filas_limpias: List[Dict[str, Any]],
    batch_size: int,
) -> int:
    """
    Fusiona tablas BIGSERIAL sin restricción UNIQUE natural (`homologaciones`, `proyeccion_creditos_ecisa`)
    emparejando por clave lógica: actualiza coincidencias por su `id` actual en BD e inserta nuevos sin `id`,
    manteniendo sincronizada la secuencia BIGSERIAL.
    """
    existentes, err_exist = exportar_tabla_supabase(client, nombre_tabla, pk="id", page_size=1000)
    if err_exist:
        raise RuntimeError(f"No se pudo leer el estado actual de `{nombre_tabla}`: {err_exist}")

    mapa_existentes: Dict[Tuple[str, ...], Any] = {}
    for row_db in existentes:
        clave = _clave_logica_fila(nombre_tabla, row_db)
        if clave and clave not in mapa_existentes and row_db.get("id") is not None:
            mapa_existentes[clave] = row_db["id"]

    a_insertar: List[Dict[str, Any]] = []
    procesados = 0

    for fila in filas_limpias:
        clave = _clave_logica_fila(nombre_tabla, fila)
        id_existente = mapa_existentes.get(clave) if clave else None
        if id_existente is not None:
            client.table(nombre_tabla).update(fila).eq("id", id_existente).execute()
            procesados += 1
        else:
            a_insertar.append(fila)

    for inicio in range(0, len(a_insertar), batch_size):
        lote = a_insertar[inicio : inicio + batch_size]
        client.table(nombre_tabla).insert(lote).execute()
        procesados += len(lote)

    return procesados


def restaurar_backup_bd(
    datos_cargados: Dict[str, Any],
    tablas_seleccionadas: Optional[Sequence[str]] = None,
    modo: str = "fusionar",
    restaurar_respaldos_locales: bool = False,
    batch_size: int = 500,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> Dict[str, Any]:
    """
    Restaura en Supabase las tablas seleccionadas desde un respaldo previamente cargado
    con `cargar_archivo_backup(...)`.

    - Respeta el orden de dependencias FK (borra hijos antes que padres; inserta padres antes que hijos).
    - Omite columnas generadas (`GENERATED ALWAYS AS ... STORED`).
    - Evita desincronizar secuencias `BIGSERIAL` omitiendo `id` en inserciones de tablas seriales.
    """
    modo_clean = (modo or "fusionar").strip().lower()
    if modo_clean not in MODOS_RESTAURACION:
        raise ValueError(f"Modo de restauración no soportado: {modo}")

    client = get_supabase_client()
    if client is None:
        raise RuntimeError(
            "No hay conexión configurada con Supabase. Verifica `.streamlit/secrets.toml`."
        )

    tablas_disponibles: Dict[str, List[Dict[str, Any]]] = datos_cargados.get("tablas") or {}
    definiciones = [
        t for t in _normalizar_lista_tablas(tablas_seleccionadas) if t["nombre"] in tablas_disponibles
    ]
    if not definiciones:
        raise ValueError("Debes seleccionar al menos una tabla presente en el archivo de respaldo.")

    total_pasos = (len(definiciones) * (2 if modo_clean == "reemplazar" else 1)) + (
        1 if restaurar_respaldos_locales else 0
    )
    paso_actual = 0

    def _reportar(texto: str) -> None:
        if progress_callback is not None:
            progress_callback(min(paso_actual / max(total_pasos, 1), 0.99), texto)

    errores_vaciado: Dict[str, str] = {}

    # FASE 1 (solo en modo Reemplazo Total): vaciar tablas en orden inverso de FK (hijos -> padres)
    if modo_clean == "reemplazar":
        for meta in reversed(definiciones):
            nombre = meta["nombre"]
            _reportar(f"Vaciando tabla `{nombre}` antes de restaurar...")
            try:
                _vaciar_tabla_supabase(client, nombre, meta["pk"])
            except Exception as exc:
                errores_vaciado[nombre] = str(exc)
            paso_actual += 1

    # FASE 2: restaurar tablas en orden directo de FK (padres -> hijos)
    detalle_tablas: List[Dict[str, Any]] = []
    total_procesados = 0
    tablas_ok = 0
    tablas_con_error = 0

    for meta in definiciones:
        nombre = meta["nombre"]
        filas_orig = tablas_disponibles.get(nombre) or []
        _reportar(f"Restaurando tabla `{nombre}` ({len(filas_orig):,} registros)...".replace(",", "."))

        if nombre in errores_vaciado:
            tablas_con_error += 1
            detalle_tablas.append(
                {
                    "tabla": nombre,
                    "etiqueta": meta["etiqueta"],
                    "registros_backup": len(filas_orig),
                    "procesados": 0,
                    "estado": "error",
                    "error": f"No se pudo vaciar la tabla: {errores_vaciado[nombre]}",
                }
            )
            paso_actual += 1
            continue

        cols_omitir = list(meta.get("columnas_generadas") or ())
        if meta.get("bigserial"):
            cols_omitir.append(meta["pk"])

        filas_limpias = [_limpiar_fila_para_escritura(f, cols_omitir) for f in filas_orig]
        procesados_tabla = 0

        try:
            if not filas_limpias:
                procesados_tabla = 0
            elif nombre == "matriculas":
                for inicio in range(0, len(filas_limpias), batch_size):
                    lote = filas_limpias[inicio : inicio + batch_size]
                    if modo_clean == "reemplazar":
                        client.table(nombre).insert(lote).execute()
                    else:
                        client.table(nombre).upsert(
                            lote,
                            on_conflict="periodo,documento_estudiante,programa_academico",
                        ).execute()
                    procesados_tabla += len(lote)
            elif meta.get("bigserial"):
                if modo_clean == "reemplazar":
                    for inicio in range(0, len(filas_limpias), batch_size):
                        lote = filas_limpias[inicio : inicio + batch_size]
                        client.table(nombre).insert(lote).execute()
                        procesados_tabla += len(lote)
                else:
                    procesados_tabla = _restaurar_tabla_bigserial_fusion(
                        client=client,
                        nombre_tabla=nombre,
                        filas_limpias=filas_limpias,
                        batch_size=batch_size,
                    )
            else:
                # Tablas UUID (`docentes`, `docente_*`) y `chat_ecisa_config` (PK texto `clave`)
                pk = meta["pk"]
                for inicio in range(0, len(filas_limpias), batch_size):
                    lote = filas_limpias[inicio : inicio + batch_size]
                    client.table(nombre).upsert(lote, on_conflict=pk).execute()
                    procesados_tabla += len(lote)

            tablas_ok += 1
            total_procesados += procesados_tabla
            detalle_tablas.append(
                {
                    "tabla": nombre,
                    "etiqueta": meta["etiqueta"],
                    "registros_backup": len(filas_orig),
                    "procesados": procesados_tabla,
                    "estado": "ok",
                    "error": None,
                }
            )
        except Exception as exc:
            tablas_con_error += 1
            detalle_tablas.append(
                {
                    "tabla": nombre,
                    "etiqueta": meta["etiqueta"],
                    "registros_backup": len(filas_orig),
                    "procesados": procesados_tabla,
                    "estado": "error",
                    "error": str(exc),
                }
            )

        paso_actual += 1

    # FASE 3 (opcional): restaurar respaldos locales autorizados (whitelist estricta)
    archivos_locales_restaurados: List[str] = []
    if restaurar_respaldos_locales:
        _reportar("Restaurando cachés JSON locales autorizados...")
        respaldos_loc = datos_cargados.get("respaldos_locales") or {}
        for ruta_k, contenido_loc in respaldos_loc.items():
            ruta_autorizada = _MAPA_WHITELIST_LOCALES.get(str(ruta_k).replace("\\", "/").lstrip("/"))
            if ruta_autorizada is None:
                continue
            destino = ROOT_PROJECT_DIR / ruta_autorizada
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(
                json.dumps(contenido_loc, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            archivos_locales_restaurados.append(ruta_autorizada.as_posix())
        paso_actual += 1

    if progress_callback is not None:
        progress_callback(1.0, "Proceso de restauración finalizado.")

    return {
        "ok": tablas_con_error == 0,
        "modo": modo_clean,
        "total_procesados": total_procesados,
        "tablas_ok": tablas_ok,
        "tablas_con_error": tablas_con_error,
        "detalle_tablas": detalle_tablas,
        "archivos_locales_restaurados": archivos_locales_restaurados,
    }

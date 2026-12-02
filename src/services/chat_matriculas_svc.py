"""
Servicio del Chat Analítico para el Módulo 3: Matrículas 2025-2026 (ECISA - UNAD).
Características:
- Configuración persistente actualizable por el administrador en Supabase (`public.chat_ecisa_config`,
  clave `matriculas_2025_2026`) con respaldo automático local (`.streamlit/chat_matriculas_config.json`).
- Motor Híbrido ligero (compatible con 1 GB RAM en Streamlit Cloud):
  1. Si existe `GEMINI_API_KEY` (en `st.secrets` o suministrada por el admin en sesión), consulta la API REST
     de Gemini usando `requests` inyectando las cifras exactas de las actas de matrícula 2025-2026.
  2. Si no hay API Key o falla la red, ejecuta el Motor Analítico Local ECISA en Python/Pandas que interpreta
     preguntas sobre comparativo 2025 vs 2026, centros (CEAD/CCAV/UDR), programas, periodos, condición
     (nuevos vs antiguos), estrato y sexo usando las cifras exactas.
- Genera gráficas Plotly dinámicas inline dentro del chat cuando la consulta lo amerita.
- Permite al Admin fijar cualquier respuesta como "Análisis Oficial" para incluirlo en el PDF de Matrículas.
"""

from datetime import datetime
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
from src.db.client import get_supabase_client
from src.services.chat_ecisa_svc import _sin_tildes, obtener_api_key_gemini

CLAVE_CONFIG_MATRICULAS = "matriculas_2025_2026"
RUTA_CHAT_MATRICULAS_LOCAL = Path(".streamlit/chat_matriculas_config.json")

CONFIG_DEFECTO_MATRICULAS: Dict[str, Any] = {
    "clave": CLAVE_CONFIG_MATRICULAS,
    "instrucciones_sistema": (
        "Eres un analista académico senior de la Escuela de Ciencias de la Salud (ECISA - UNAD, Zona Centro Bogotá Cundinamarca). "
        "Analiza con precisión ejecutiva las cifras y gráficas de Actas de Matrícula 2025 y 2026 "
        "(total actas, estudiantes únicos, nuevos vs antiguos, centros regionales, programas académicos, periodos, estrato y sexo). "
        "Siempre cita cifras exactas, participaciones porcentuales, variaciones interanuales y formula recomendaciones accionables "
        "para retención, permanencia y captación de estudiantes nuevos."
    ),
    "notas_contexto": (
        "Actas oficiales de matrícula ECISA - ZCBC (2025 y 2026). Priorizar lectura de variación interanual 2025 vs 2026, "
        "concentración en centros regionales y balance entre estudiantes nuevos y antiguos."
    ),
    "analisis_publicado": "",
    "modelo_ia": "gemini-2.5-flash",
    "actualizado_por": "admin",
    "fecha_actualizacion": "",
}

PREGUNTAS_RAPIDAS_MATRICULAS = [
    "Compara las matrículas de 2025 vs 2026 y analiza la variación",
    "Analiza la distribución de matrículas por Centro Regional (CEAD/CCAV/UDR)",
    "¿Cuáles son los programas académicos con mayor y menor matrícula?",
    "Analiza la proporción de estudiantes nuevos, antiguos y continuidad",
    "Genera un resumen ejecutivo de matrículas (centros, programas, estrato y sexo)",
]


def _fmt_int(val: Any) -> str:
    try:
        return f"{int(val):,}".replace(",", ".")
    except Exception:
        return str(val)


def _fmt_signed_int(val: int) -> str:
    return f"{val:+,}".replace(",", ".")


def _leer_config_local() -> Dict[str, Any]:
    if not RUTA_CHAT_MATRICULAS_LOCAL.exists():
        return {}
    try:
        data = json.loads(RUTA_CHAT_MATRICULAS_LOCAL.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _guardar_config_local(cfg: Dict[str, Any]) -> None:
    try:
        RUTA_CHAT_MATRICULAS_LOCAL.parent.mkdir(parents=True, exist_ok=True)
        RUTA_CHAT_MATRICULAS_LOCAL.write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def obtener_config_chat_matriculas() -> Dict[str, Any]:
    """Obtiene la configuración actualizable del chat de Matrículas desde Supabase o respaldo local."""
    cfg = dict(CONFIG_DEFECTO_MATRICULAS)
    local_cfg = _leer_config_local()
    for k, v in local_cfg.items():
        if v is not None:
            cfg[k] = v

    client = get_supabase_client()
    if client is not None:
        try:
            res = (
                client.table("chat_ecisa_config")
                .select("*")
                .eq("clave", CLAVE_CONFIG_MATRICULAS)
                .limit(1)
                .execute()
            )
            if res.data:
                row = res.data[0]
                for k in cfg.keys():
                    if row.get(k) is not None:
                        cfg[k] = row.get(k)
        except Exception:
            pass
    return cfg


def guardar_config_chat_matriculas(datos: Dict[str, Any]) -> Tuple[bool, str]:
    """Persiste las instrucciones, notas de contexto y análisis publicado del Chat de Matrículas."""
    actual = obtener_config_chat_matriculas()
    nuevo = {**actual, **datos}
    nuevo["clave"] = CLAVE_CONFIG_MATRICULAS
    nuevo["fecha_actualizacion"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    _guardar_config_local(nuevo)

    client = get_supabase_client()
    if client is None:
        return True, "Configuración del chat guardada localmente (sin conexión activa a Supabase)."

    payload_db = {
        "clave": CLAVE_CONFIG_MATRICULAS,
        "instrucciones_sistema": str(nuevo.get("instrucciones_sistema") or ""),
        "notas_contexto": str(nuevo.get("notas_contexto") or ""),
        "analisis_publicado": str(nuevo.get("analisis_publicado") or ""),
        "modelo_ia": str(nuevo.get("modelo_ia") or "gemini-2.5-flash"),
        "actualizado_por": str(nuevo.get("actualizado_por") or "admin"),
        "fecha_actualizacion": datetime.utcnow().isoformat() + "Z",
    }
    try:
        client.table("chat_ecisa_config").upsert(payload_db, on_conflict="clave").execute()
        return True, "Configuración y contexto del Chat de Matrículas actualizados en Supabase."
    except Exception:
        return (
            True,
            "Configuración guardada con respaldo local. (Ejecuta el bloque `chat_ecisa_config` de `src/db/schema.sql` en Supabase para sincronizarla en la nube).",
        )


def fijar_analisis_oficial_matriculas(texto_analisis: str, usuario: str = "admin") -> Tuple[bool, str]:
    """Guarda un análisis generado por el chat como Análisis Oficial visible en el PDF de Matrículas."""
    return guardar_config_chat_matriculas(
        {
            "analisis_publicado": str(texto_analisis or "").strip(),
            "actualizado_por": usuario,
        }
    )


def construir_contexto_datos_matriculas(
    stats: Dict[str, Any],
    filtro_anio: str,
    config: Dict[str, Any],
    stats_todos: Optional[Dict[str, Any]] = None,
) -> str:
    """Construye un snapshot textual estructurado y exacto de las métricas y gráficas de Matrículas."""
    tot = int(stats.get("total_matriculas", 0))
    unicos = int(stats.get("estudiantes_unicos", 0))
    ant = int(stats.get("total_antiguos", 0))
    nue = int(stats.get("total_nuevos", 0))
    otr = int(stats.get("total_continuidad_otros", 0))

    pct_ant = (ant / tot * 100.0) if tot else 0.0
    pct_nue = (nue / tot * 100.0) if tot else 0.0
    pct_otr = (otr / tot * 100.0) if tot else 0.0

    lineas = [
        f"=== RESUMEN MATRÍCULAS ECISA (FILTRO ACTIVO: {filtro_anio}) ===",
        f"- Total actas de matrícula: {_fmt_int(tot)}",
        f"- Estudiantes únicos (por documento): {_fmt_int(unicos)}",
        f"- Estudiantes antiguos: {_fmt_int(ant)} ({pct_ant:.1f}%)",
        f"- Estudiantes nuevos: {_fmt_int(nue)} ({pct_nue:.1f}%)",
        f"- Continuidad / Aplazados / Otros: {_fmt_int(otr)} ({pct_otr:.1f}%)",
        "",
        "=== NOTAS DE CONTEXTO ACTUALIZADAS POR EL ADMINISTRADOR ===",
        str(config.get("notas_contexto") or "Sin notas adicionales."),
        "",
    ]

    ref_anios = (stats_todos or stats).get("por_anio") or {}
    if ref_anios:
        lineas.append("=== COMPARATIVO POR AÑO DE ACTA (TODOS LOS AÑOS CARGADOS) ===")
        for a, c in sorted(ref_anios.items()):
            lineas.append(f"- Actas {a}: {_fmt_int(c)} matrículas")
        if "2025" in ref_anios and "2026" in ref_anios:
            v25, v26 = int(ref_anios["2025"]), int(ref_anios["2026"])
            dif_a = v26 - v25
            var_pct = (dif_a / v25 * 100.0) if v25 else 0.0
            lineas.append(f"- Variación 2026 vs 2025: {_fmt_signed_int(dif_a)} matrículas ({var_pct:+.1f}%)")
        lineas.append("")

    for titulo_sec, clave_dict, limite in [
        ("MATRÍCULAS POR CENTRO REGIONAL", "por_centro", 20),
        ("MATRÍCULAS POR PROGRAMA ACADÉMICO", "por_programa", 25),
        ("TOP PERIODOS ACADÉMICOS", "por_periodo", 15),
        ("DISTRIBUCIÓN POR CONDICIÓN", "por_condicion", 15),
        ("DISTRIBUCIÓN POR ESTRATO SOCIOECONÓMICO", "por_estrato", 10),
        ("DISTRIBUCIÓN POR SEXO", "por_sexo", 10),
    ]:
        dic = stats.get(clave_dict) or {}
        if dic:
            lineas.append(f"=== {titulo_sec} ===")
            for k, v in sorted(dic.items(), key=lambda x: x[1], reverse=True)[:limite]:
                pct = (v / tot * 100.0) if tot else 0.0
                lineas.append(f"- {k}: {_fmt_int(v)} ({pct:.1f}%)")
            lineas.append("")

    return "\n".join(lineas)


def _detectar_centros_en_pregunta(pregunta: str, centros: List[str]) -> List[str]:
    q_norm = _sin_tildes(pregunta)
    if not q_norm:
        return []
    alias_jag = bool(re.search(r"\bjag\b", q_norm))
    encontrados: List[str] = []
    stop_toks = {"cead", "ccav", "udr", "bogota", "cundinamarca", "cra", "zona", "centro", "sede"}
    for c in centros:
        c_norm = _sin_tildes(c)
        if not c_norm:
            continue
        if len(c_norm) >= 4 and c_norm in q_norm:
            encontrados.append(c)
            continue
        if alias_jag and "acevedo" in c_norm:
            encontrados.append(c)
            continue
        tokens = [t for t in re.findall(r"[a-z]{5,}", c_norm) if t not in stop_toks]
        if any(re.search(rf"\b{re.escape(tok)}\b", q_norm) for tok in tokens):
            encontrados.append(c)
    return encontrados


def _detectar_programas_en_pregunta(pregunta: str, programas: List[str]) -> List[str]:
    q_norm = _sin_tildes(pregunta)
    if not q_norm:
        return []
    stop_toks = {
        "programa", "programas", "tecnologia", "especializacion", "salud", "administracion",
        "ciencias", "matricula", "matriculas", "mayor", "menor", "resumen", "ejecutivo", "todos",
    }
    encontrados: List[str] = []
    for p in programas:
        p_norm = _sin_tildes(p)
        if len(p_norm) < 5:
            continue
        if p_norm in q_norm:
            encontrados.append(p)
            continue
        tokens = [t for t in re.findall(r"[a-z]{6,}", p_norm) if t not in stop_toks]
        if any(re.search(rf"\b{re.escape(tok)}\b", q_norm) for tok in tokens):
            encontrados.append(p)
    return encontrados


def _generar_grafica_matriculas_para_pregunta(
    pregunta: str,
    stats: Dict[str, Any],
    stats_todos: Optional[Dict[str, Any]] = None,
) -> Optional[go.Figure]:
    """Construye una gráfica Plotly contextual dentro del chat según el tema consultado."""
    q = _sin_tildes(pregunta)

    # 1. Comparativo 2025 vs 2026
    if any(w in q for w in ["2025", "2026", "compar", "variacion", "evolucion", "interanual", "crecimiento"]):
        por_anio = (stats_todos or stats).get("por_anio") or {}
        if por_anio:
            df_a = pd.DataFrame(sorted(por_anio.items()), columns=["Año", "Matrículas"])
            fig = px.bar(
                df_a,
                x="Año",
                y="Matrículas",
                text="Matrículas",
                title="Comparativo de Actas de Matrícula por Año",
                color="Año",
                color_discrete_sequence=["#64748B", "#004B87", "#0F766E"],
            )
            fig.update_layout(showlegend=False, height=300, margin=dict(t=45, b=20, l=15, r=15))
            return fig

    # 2. Condición (Nuevos vs Antiguos)
    if any(w in q for w in ["nuevo", "antiguo", "condicion", "retencion", "continuidad", "aplazad", "reingreso"]):
        por_cond = stats.get("por_condicion") or {}
        if por_cond:
            df_c = pd.DataFrame(sorted(por_cond.items(), key=lambda x: x[1], reverse=True), columns=["Condición", "Matrículas"])
            fig = px.pie(
                df_c,
                names="Condición",
                values="Matrículas",
                hole=0.45,
                title="Distribución de Matrículas por Condición",
            )
            fig.update_layout(height=300, margin=dict(t=45, b=20, l=15, r=15))
            return fig

    # 3. Estrato o Sexo
    if any(w in q for w in ["estrato", "socioeconom"]):
        por_est = stats.get("por_estrato") or {}
        if por_est:
            df_e = pd.DataFrame(sorted(por_est.items()), columns=["Estrato", "Matrículas"])
            fig = px.bar(df_e, x="Estrato", y="Matrículas", text="Matrículas", title="Matrículas por Estrato Socioeconómico", color="Estrato")
            fig.update_layout(showlegend=False, height=300, margin=dict(t=45, b=20, l=15, r=15))
            return fig

    if any(w in q for w in ["sexo", "genero", "mujer", "hombre"]):
        por_sex = stats.get("por_sexo") or {}
        if por_sex:
            df_s = pd.DataFrame(sorted(por_sex.items(), key=lambda x: x[1], reverse=True), columns=["Sexo", "Matrículas"])
            fig = px.pie(df_s, names="Sexo", values="Matrículas", hole=0.45, title="Distribución de Matrículas por Sexo")
            fig.update_layout(height=300, margin=dict(t=45, b=20, l=15, r=15))
            return fig

    # 4. Periodos
    if any(w in q for w in ["periodo", "periodos"]):
        por_per = stats.get("por_periodo") or {}
        if por_per:
            df_p = pd.DataFrame(sorted(por_per.items(), key=lambda x: x[1], reverse=True)[:10], columns=["Periodo", "Matrículas"])
            fig = px.bar(df_p, x="Periodo", y="Matrículas", text="Matrículas", title="Top 10 Periodos Académicos con Mayor Matrícula", color="Periodo")
            fig.update_layout(showlegend=False, height=300, margin=dict(t=45, b=20, l=15, r=15))
            return fig

    # 5. Programas (o mención directa a un programa)
    por_prog = stats.get("por_programa") or {}
    progs_match = _detectar_programas_en_pregunta(pregunta, list(por_prog.keys())) if por_prog else []
    if (progs_match or any(w in q for w in ["programa", "carrera", "tecnologia", "especializacion"])) and por_prog:
        df_pr = pd.DataFrame(sorted(por_prog.items(), key=lambda x: x[1], reverse=True)[:10], columns=["Programa", "Matrículas"])
        df_pr_plot = df_pr.iloc[::-1]
        colores_pr = ["#D97706" if p in progs_match else "#004B87" for p in df_pr_plot["Programa"]]
        fig = go.Figure(
            go.Bar(
                x=df_pr_plot["Matrículas"],
                y=df_pr_plot["Programa"],
                orientation="h",
                text=df_pr_plot["Matrículas"],
                textposition="auto",
                marker_color=colores_pr,
            )
        )
        fig.update_layout(
            title="Top Programas Académicos por Matrícula (ECISA)",
            xaxis_title="Matrículas",
            yaxis_title="",
            showlegend=False,
            height=max(300, len(df_pr) * 28 + 60),
            margin=dict(t=45, b=20, l=15, r=15),
        )
        return fig

    # 6. Centros (o mención directa a un centro / resumen general)
    por_cen = stats.get("por_centro") or {}
    centros_match = _detectar_centros_en_pregunta(pregunta, list(por_cen.keys())) if por_cen else []
    if (centros_match or any(w in q for w in ["centro", "cead", "ccav", "udr", "sede", "resumen", "grafica", "jag"])) and por_cen:
        df_ce = pd.DataFrame(sorted(por_cen.items(), key=lambda x: x[1], reverse=True), columns=["Centro", "Matrículas"])
        df_ce_plot = df_ce.iloc[::-1]
        colores_ce = ["#D97706" if c in centros_match else "#0F766E" for c in df_ce_plot["Centro"]]
        fig = go.Figure(
            go.Bar(
                x=df_ce_plot["Matrículas"],
                y=df_ce_plot["Centro"],
                orientation="h",
                text=df_ce_plot["Matrículas"],
                textposition="auto",
                marker_color=colores_ce,
            )
        )
        fig.update_layout(
            title="Matrículas por Centro Regional (CEAD / CCAV / UDR)",
            xaxis_title="Matrículas",
            yaxis_title="",
            showlegend=False,
            height=max(290, len(df_ce) * 28 + 60),
            margin=dict(t=45, b=20, l=15, r=15),
        )
        return fig

    return None


def _analisis_local_matriculas(
    pregunta: str,
    stats: Dict[str, Any],
    filtro_anio: str,
    config: Dict[str, Any],
    stats_todos: Optional[Dict[str, Any]] = None,
) -> str:
    """Motor analítico determinista local para Matrículas 2025-2026 (100% gratuito, cifras exactas)."""
    q = _sin_tildes(pregunta)
    tot = int(stats.get("total_matriculas", 0))
    unicos = int(stats.get("estudiantes_unicos", 0))
    ant = int(stats.get("total_antiguos", 0))
    nue = int(stats.get("total_nuevos", 0))
    otr = int(stats.get("total_continuidad_otros", 0))
    notas = str(config.get("notas_contexto") or "").strip()

    if tot == 0:
        return "No hay actas de matrícula cargadas para el filtro de año seleccionado."

    por_centro: Dict[str, int] = stats.get("por_centro") or {}
    por_programa: Dict[str, int] = stats.get("por_programa") or {}
    por_periodo: Dict[str, int] = stats.get("por_periodo") or {}
    por_condicion: Dict[str, int] = stats.get("por_condicion") or {}
    por_estrato: Dict[str, int] = stats.get("por_estrato") or {}
    por_sexo: Dict[str, int] = stats.get("por_sexo") or {}

    # 1. Centro específico mencionado
    centros_ord = sorted(por_centro.items(), key=lambda x: x[1], reverse=True)
    centros_match = _detectar_centros_en_pregunta(pregunta, [c for c, _ in centros_ord])
    if centros_match and not any(w in q for w in ["resumen", "todos", "compar", "2025"]):
        bloques = [f"### 🏛️ Análisis Focalizado por Centro Regional (Vista: `{filtro_anio}`)"]
        rank_map = {c: idx for idx, (c, _) in enumerate(centros_ord, start=1)}
        for cen in centros_match:
            cant = int(por_centro.get(cen, 0))
            pct = (cant / tot * 100.0) if tot else 0.0
            bloques.append(
                f"- **{cen}:** `{_fmt_int(cant)}` actas de matrícula (**{pct:.1f}%** del total zonal, "
                f"posición **#{rank_map.get(cen, '-')}** de {len(centros_ord)} centros)."
            )
        if notas:
            bloques.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(bloques)

    # 2. Programa específico mencionado
    progs_ord = sorted(por_programa.items(), key=lambda x: x[1], reverse=True)
    progs_match = _detectar_programas_en_pregunta(pregunta, [p for p, _ in progs_ord])
    if progs_match and not any(w in q for w in ["resumen", "todos", "mayor y menor", "compar"]):
        bloques = [f"### 📚 Análisis Focalizado por Programa Académico (Vista: `{filtro_anio}`)"]
        rank_p = {p: idx for idx, (p, _) in enumerate(progs_ord, start=1)}
        for prog in progs_match[:4]:
            cant = int(por_programa.get(prog, 0))
            pct = (cant / tot * 100.0) if tot else 0.0
            bloques.append(
                f"- **{prog}:** `{_fmt_int(cant)}` actas de matrícula (**{pct:.1f}%** de participación, "
                f"puesto **#{rank_p.get(prog, '-')}** de {len(progs_ord)} programas)."
            )
        if notas:
            bloques.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(bloques)

    # 3. Comparativo 2025 vs 2026
    if any(w in q for w in ["2025", "2026", "compar", "variacion", "evolucion", "interanual"]):
        ref = stats_todos or stats
        por_anio = ref.get("por_anio") or {}
        partes = ["### 📅 Comparativo Interanual de Matrículas (Actas 2025 vs 2026)"]
        tot_all = sum(int(v) for v in por_anio.values()) or tot
        for anio_k, cant_k in sorted(por_anio.items()):
            pct_a = (int(cant_k) / tot_all * 100.0) if tot_all else 0.0
            partes.append(f"- **Actas {anio_k}:** `{_fmt_int(cant_k)}` matrículas ({pct_a:.1f}% del consolidado)")
        if "2025" in por_anio and "2026" in por_anio:
            v25, v26 = int(por_anio["2025"]), int(por_anio["2026"])
            dif_a = v26 - v25
            var_pct = (dif_a / v25 * 100.0) if v25 else 0.0
            tend = "crecimiento 📈" if dif_a >= 0 else "variación negativa 📉"
            partes.append(
                f"\n**Variación 2026 frente a 2025:** `{_fmt_signed_int(dif_a)}` matrículas (**{var_pct:+.1f}%**, {tend})."
            )
        partes.append(
            f"\nEn la vista activa (`{filtro_anio}`), se registran **{_fmt_int(tot)}** actas y **{_fmt_int(unicos)}** estudiantes únicos "
            f"(**{_fmt_int(ant)}** antiguos y **{_fmt_int(nue)}** nuevos)."
        )
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 4. Distribución por Centro Regional
    if any(w in q for w in ["centro", "cead", "ccav", "udr", "sede"]) and not any(w in q for w in ["resumen", "estrato", "sexo"]):
        partes = [
            f"### 🏛️ Análisis de Matrículas por Centro Regional (Vista: `{filtro_anio}`)",
            f"Total consolidado: **{_fmt_int(tot)}** actas distribuidas en **{len(centros_ord)}** centros.",
            "",
        ]
        for idx, (cen, cant) in enumerate(centros_ord, start=1):
            pct = (cant / tot * 100.0) if tot else 0.0
            partes.append(f"{idx}. **{cen}:** `{_fmt_int(cant)}` matrículas (**{pct:.1f}%**)")
        if len(centros_ord) >= 2:
            top2_pct = sum(c for _, c in centros_ord[:2]) / tot * 100.0
            partes.append(
                f"\n📌 **Concentración:** Los 2 centros líderes (**{centros_ord[0][0]}** y **{centros_ord[1][0]}**) "
                f"concentran el **{top2_pct:.1f}%** de la matrícula zonal."
            )
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 5. Programas Académicos (mayor y menor matrícula)
    if any(w in q for w in ["programa", "carrera", "mayor", "menor", "top"]) and not any(w in q for w in ["resumen", "estrato", "sexo", "periodo"]):
        partes = [
            f"### 📚 Análisis de Matrículas por Programa Académico (Vista: `{filtro_anio}`)",
            f"Se registran **{len(progs_ord)}** programas con un total de **{_fmt_int(tot)}** actas.",
            "\n**🏆 Programas con mayor matrícula:**",
        ]
        for prog, cant in progs_ord[:5]:
            pct = (cant / tot * 100.0) if tot else 0.0
            partes.append(f"- **{prog}:** `{_fmt_int(cant)}` matrículas (**{pct:.1f}%**)")
        if len(progs_ord) > 5:
            partes.append("\n**🔎 Programas con menor volumen de matrícula (oportunidad de fomento):**")
            for prog, cant in progs_ord[-4:]:
                pct = (cant / tot * 100.0) if tot else 0.0
                partes.append(f"- **{prog}:** `{_fmt_int(cant)}` matrículas (**{pct:.1f}%**)")
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 6. Nuevos vs Antiguos / Condición
    if any(w in q for w in ["nuevo", "antiguo", "condicion", "retencion", "continuidad", "aplazad", "reingreso"]):
        pct_ant = (ant / tot * 100.0) if tot else 0.0
        pct_nue = (nue / tot * 100.0) if tot else 0.0
        pct_otr = (otr / tot * 100.0) if tot else 0.0
        partes = [
            f"### ✨ Análisis por Condición de Matrícula (Vista: `{filtro_anio}`)",
            f"- **Estudiantes Antiguos:** `{_fmt_int(ant)}` (**{pct_ant:.1f}%**)",
            f"- **Estudiantes Nuevos:** `{_fmt_int(nue)}` (**{pct_nue:.1f}%**)",
            f"- **Continuidad / Aplazados / Otros:** `{_fmt_int(otr)}` (**{pct_otr:.1f}%**)",
            "",
            "**Desglose detallado por categoría en actas:**",
        ]
        for cond, cant in sorted(por_condicion.items(), key=lambda x: x[1], reverse=True):
            pct = (cant / tot * 100.0) if tot else 0.0
            partes.append(f"- **{cond}:** `{_fmt_int(cant)}` ({pct:.1f}%)")
        ratio_est = (tot / unicos) if unicos else 0.0
        partes.append(
            f"\n📌 **Indicador de recurrencia:** `{ratio_est:.2f}` actas por estudiante único "
            f"(`{_fmt_int(tot)}` actas / `{_fmt_int(unicos)}` estudiantes únicos)."
        )
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 7. Estrato y Sexo (Perfil sociodemográfico)
    if any(w in q for w in ["estrato", "sexo", "genero", "sociodemograf", "demograf"]):
        partes = [f"### 👥 Perfil Sociodemográfico de Matrículas (Vista: `{filtro_anio}`)"]
        if por_estrato:
            partes.append("\n**Distribución por Estrato Socioeconómico:**")
            for est, cant in sorted(por_estrato.items(), key=lambda x: x[1], reverse=True):
                pct = (cant / tot * 100.0) if tot else 0.0
                partes.append(f"- **{est}:** `{_fmt_int(cant)}` (**{pct:.1f}%**)")
        if por_sexo:
            partes.append("\n**Distribución por Sexo:**")
            for sx, cant in sorted(por_sexo.items(), key=lambda x: x[1], reverse=True):
                pct = (cant / tot * 100.0) if tot else 0.0
                partes.append(f"- **{sx}:** `{_fmt_int(cant)}` (**{pct:.1f}%**)")
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 8. Periodos Académicos
    if any(w in q for w in ["periodo", "periodos"]):
        per_ord = sorted(por_periodo.items(), key=lambda x: x[1], reverse=True)
        partes = [
            f"### 🗓️ Concentración por Periodo Académico (Vista: `{filtro_anio}`)",
            f"Se registran **{len(per_ord)}** periodos distintos:",
            "",
        ]
        for per, cant in per_ord[:10]:
            pct = (cant / tot * 100.0) if tot else 0.0
            partes.append(f"- **Periodo `{per}`:** `{_fmt_int(cant)}` matrículas (**{pct:.1f}%**)")
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 9. Resumen Ejecutivo Integral (por defecto)
    pct_ant = (ant / tot * 100.0) if tot else 0.0
    pct_nue = (nue / tot * 100.0) if tot else 0.0
    partes = [
        f"### 📊 Resumen Ejecutivo de Matrículas ECISA (Vista: `{filtro_anio}`)",
        f"1. **Volumen Global:** **{_fmt_int(tot)}** actas de matrícula correspondientes a **{_fmt_int(unicos)}** estudiantes únicos.",
        f"2. **Estructura de Retención y Captación:** **{_fmt_int(ant)}** antiguos (**{pct_ant:.1f}%**), **{_fmt_int(nue)}** nuevos (**{pct_nue:.1f}%**) y **{_fmt_int(otr)}** en continuidad/otros.",
    ]
    ref_anios = (stats_todos or stats).get("por_anio") or {}
    if "2025" in ref_anios and "2026" in ref_anios:
        v25, v26 = int(ref_anios["2025"]), int(ref_anios["2026"])
        dif_a = v26 - v25
        var_pct = (dif_a / v25 * 100.0) if v25 else 0.0
        partes.append(
            f"3. **Comparativo 2025 vs 2026:** `{_fmt_int(v25)}` actas en 2025 frente a `{_fmt_int(v26)}` en 2026 (`{_fmt_signed_int(dif_a)}`, **{var_pct:+.1f}%**)."
        )
    if centros_ord:
        top_c, top_cv = centros_ord[0]
        partes.append(
            f"4. **Centro Líder:** **{top_c}** con `{_fmt_int(top_cv)}` matrículas (**{top_cv / tot * 100.0:.1f}%** de la zona)."
        )
    if progs_ord:
        top_p, top_pv = progs_ord[0]
        partes.append(
            f"5. **Programa de Mayor Demanda:** **{top_p}** con `{_fmt_int(top_pv)}` matrículas (**{top_pv / tot * 100.0:.1f}%**)."
        )
    if por_estrato or por_sexo:
        est_top = sorted(por_estrato.items(), key=lambda x: x[1], reverse=True)[0] if por_estrato else None
        sex_top = sorted(por_sexo.items(), key=lambda x: x[1], reverse=True)[0] if por_sexo else None
        txt_soc = []
        if est_top:
            txt_soc.append(f"mayor concentración en **{est_top[0]}** ({est_top[1] / tot * 100.0:.1f}%)")
        if sex_top:
            txt_soc.append(f"predominio de sexo **{sex_top[0]}** ({sex_top[1] / tot * 100.0:.1f}%)")
        partes.append(f"6. **Perfil Sociodemográfico:** " + "; ".join(txt_soc) + ".")
    if notas:
        partes.append(f"\n> **Contexto actualizado por el Administrador:** {notas}")
    return "\n".join(partes)


def responder_chat_matriculas_ecisa(
    pregunta: str,
    stats: Dict[str, Any],
    filtro_anio: str = "Todos",
    config: Optional[Dict[str, Any]] = None,
    historial: Optional[List[Dict[str, Any]]] = None,
    api_key_override: Optional[str] = None,
    stats_todos: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Genera la respuesta del Chat Analítico de Matrículas ECISA usando Gemini API (si hay clave configurada)
    o el Motor Analítico Local determinista, acompañando una gráfica Plotly cuando corresponde.
    """
    cfg = config or obtener_config_chat_matriculas()
    figura = _generar_grafica_matriculas_para_pregunta(pregunta, stats, stats_todos=stats_todos)
    api_key = obtener_api_key_gemini(api_key_override)

    if api_key:
        modelo = str(cfg.get("modelo_ia") or "gemini-2.5-flash").strip()
        contexto_datos = construir_contexto_datos_matriculas(stats, filtro_anio, cfg, stats_todos=stats_todos)
        instruccion_sys = (
            f"{cfg.get('instrucciones_sistema') or CONFIG_DEFECTO_MATRICULAS['instrucciones_sistema']}\n\n"
            f"DATOS ACTUALES DE MATRÍCULAS ECISA:\n{contexto_datos}"
        )

        contents: List[Dict[str, Any]] = []
        for msg in (historial or [])[-6:]:
            role = "user" if msg.get("role") == "user" else "model"
            txt = str(msg.get("content") or "").strip()
            if txt:
                contents.append({"role": role, "parts": [{"text": txt}]})
        contents.append({"role": "user", "parts": [{"text": pregunta}]})

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={api_key}"
        body = {
            "systemInstruction": {"parts": [{"text": instruccion_sys}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 1200},
        }
        try:
            resp = requests.post(url, json=body, timeout=25)
            if resp.status_code == 200:
                data = resp.json()
                cands = data.get("candidates") or []
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    texto_ia = "".join(str(p.get("text") or "") for p in parts).strip()
                    if texto_ia:
                        return {
                            "texto": texto_ia,
                            "modo": f"Gemini IA ({modelo})",
                            "figura": figura,
                        }
        except Exception:
            pass

    texto_local = _analisis_local_matriculas(pregunta, stats, filtro_anio, cfg, stats_todos=stats_todos)
    return {
        "texto": texto_local,
        "modo": "Motor Analítico Local (ECISA)",
        "figura": figura,
    }

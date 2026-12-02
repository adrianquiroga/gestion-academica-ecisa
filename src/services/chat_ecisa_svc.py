"""
Servicio del Chat Analítico para Proyección de Créditos ECISA (Actualizable por el Admin).
Características:
- Configuración persistente actualizable por el administrador en Supabase (`public.chat_ecisa_config`)
  con respaldo automático local (`.streamlit/chat_ecisa_config.json`).
- Motor Híbrido ligero (compatible con 1 GB RAM en Streamlit Cloud):
  1. Si existe `GEMINI_API_KEY` (en `st.secrets` o suministrada por el admin en sesión), consulta la API REST
     de Gemini usando `requests` (sin SDK pesados) inyectando los datos filtrados de las gráficas y las notas del admin.
  2. Si no hay API Key o falla la red, ejecuta un Motor Analítico Local inteligente en Python que interpreta
     preguntas sobre las gráficas (CEADs, programas, SNIES, brechas, semáforo, comparativos, recomendaciones)
     usando las cifras exactas y el contexto actualizado por el admin.
- Genera gráficas Plotly dinámicas inline dentro del chat cuando la consulta lo amerita.
- Permite al Admin fijar cualquier análisis como "Análisis Oficial" para reutilizarlo en el PDF y la Presentación.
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
import streamlit as st
from src.db.client import get_supabase_client

CLAVE_CONFIG_CREDITOS = "proyeccion_creditos_2026"
RUTA_CHAT_CONFIG_LOCAL = Path(".streamlit/chat_ecisa_config.json")

CONFIG_DEFECTO: Dict[str, Any] = {
    "clave": CLAVE_CONFIG_CREDITOS,
    "instrucciones_sistema": (
        "Eres un analista académico senior de la Escuela de Ciencias de la Salud (ECISA - UNAD, Zona Centro Bogotá Cundinamarca). "
        "Analiza con precisión ejecutiva las gráficas y tablas de Proyección (`proy_zon`) vs Ejecución (`creditos`) de créditos 2026. "
        "Siempre cita cifras exactas, porcentajes de cumplimiento, brechas netas y formula recomendaciones accionables para líderes zonales y de programa."
    ),
    "notas_contexto": (
        "Corte operativo 2026 ECISA - ZCBC. Priorizar seguimiento a CEAD y programas por debajo del umbral crítico, "
        "identificando oportunidades de matrícula y retención para cerrar la brecha de créditos."
    ),
    "analisis_publicado": "",
    "modelo_ia": "gemini-2.5-flash",
    "umbral_critico": 80.0,
    "umbral_meta": 100.0,
    "actualizado_por": "admin",
    "fecha_actualizacion": "",
}

PREGUNTAS_RAPIDAS_ECISA = [
    "Analiza la gráfica de cumplimiento por CEAD e identifica centros críticos",
    "Analiza los programas con mayor déficit de créditos y su código SNIES",
    "¿Qué CEAD y programas superan la meta del 100%?",
    "Genera un resumen ejecutivo de las gráficas para Consejo de Escuela",
    "Propón un plan de acción para cerrar la brecha de créditos",
]


def _leer_config_local() -> Dict[str, Any]:
    if not RUTA_CHAT_CONFIG_LOCAL.exists():
        return {}
    try:
        data = json.loads(RUTA_CHAT_CONFIG_LOCAL.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _guardar_config_local(cfg: Dict[str, Any]) -> None:
    try:
        RUTA_CHAT_CONFIG_LOCAL.parent.mkdir(parents=True, exist_ok=True)
        RUTA_CHAT_CONFIG_LOCAL.write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass


def obtener_config_chat_ecisa() -> Dict[str, Any]:
    """Obtiene la configuración actualizable del chat desde Supabase o respaldo local."""
    cfg = dict(CONFIG_DEFECTO)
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
                .eq("clave", CLAVE_CONFIG_CREDITOS)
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

    try:
        cfg["umbral_critico"] = float(cfg.get("umbral_critico", 80.0))
    except Exception:
        cfg["umbral_critico"] = 80.0
    try:
        cfg["umbral_meta"] = float(cfg.get("umbral_meta", 100.0))
    except Exception:
        cfg["umbral_meta"] = 100.0
    return cfg


def guardar_config_chat_ecisa(datos: Dict[str, Any]) -> Tuple[bool, str]:
    """Persiste las instrucciones, notas de contexto, umbrales y análisis publicado."""
    actual = obtener_config_chat_ecisa()
    nuevo = {**actual, **datos}
    nuevo["clave"] = CLAVE_CONFIG_CREDITOS
    nuevo["fecha_actualizacion"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    _guardar_config_local(nuevo)

    client = get_supabase_client()
    if client is None:
        return True, "Configuración del chat guardada localmente (sin conexión activa a Supabase)."

    payload_db = {
        "clave": CLAVE_CONFIG_CREDITOS,
        "instrucciones_sistema": str(nuevo.get("instrucciones_sistema") or ""),
        "notas_contexto": str(nuevo.get("notas_contexto") or ""),
        "analisis_publicado": str(nuevo.get("analisis_publicado") or ""),
        "modelo_ia": str(nuevo.get("modelo_ia") or "gemini-2.5-flash"),
        "umbral_critico": float(nuevo.get("umbral_critico") or 80.0),
        "umbral_meta": float(nuevo.get("umbral_meta") or 100.0),
        "actualizado_por": str(nuevo.get("actualizado_por") or "admin"),
        "fecha_actualizacion": datetime.utcnow().isoformat() + "Z",
    }
    try:
        client.table("chat_ecisa_config").upsert(payload_db, on_conflict="clave").execute()
        return True, "Configuración y contexto del Chat ECISA actualizados en Supabase."
    except Exception:
        return (
            True,
            "Configuración guardada con respaldo local. (Ejecuta el bloque `chat_ecisa_config` de `src/db/schema.sql` en Supabase para sincronizarla en la nube).",
        )


def fijar_analisis_oficial_ecisa(texto_analisis: str, usuario: str = "admin") -> Tuple[bool, str]:
    """Guarda un análisis generado por el chat como Análisis Oficial visible en PDF y Presentación."""
    return guardar_config_chat_ecisa(
        {
            "analisis_publicado": str(texto_analisis or "").strip(),
            "actualizado_por": usuario,
        }
    )


def obtener_api_key_gemini(override: Optional[str] = None) -> str:
    if override and str(override).strip():
        return str(override).strip()
    try:
        k = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        if k:
            return k
    except Exception:
        pass
    return ""


def _fmt_num(val: float) -> str:
    return f"{val:,.0f}".replace(",", ".")


def _fmt_signed(val: float) -> str:
    return f"{val:+,.0f}".replace(",", ".")


def construir_contexto_datos_ecisa(resumen: Dict[str, Any], config: Dict[str, Any]) -> str:
    """Genera un snapshot textual estructurado y preciso de las gráficas actuales de Créditos ECISA."""
    tot_proy = float(resumen.get("total_proyectado", 0.0))
    tot_real = float(resumen.get("total_realizado", 0.0))
    dif = float(resumen.get("diferencia", 0.0))
    cump = float(resumen.get("cumplimiento_pct", 0.0))
    u_crit = float(config.get("umbral_critico", 80.0))
    u_meta = float(config.get("umbral_meta", 100.0))

    lineas = [
        "=== RESUMEN GLOBAL PROYECCIÓN VS EJECUCIÓN CRÉDITOS ECISA 2026 ===",
        f"- Créditos proyectados (proy_zon): {_fmt_num(tot_proy)}",
        f"- Créditos realizados (creditos): {_fmt_num(tot_real)}",
        f"- Diferencia neta: {_fmt_signed(dif)} créditos",
        f"- Cumplimiento global: {cump:.1f}% (Umbral crítico < {u_crit:.0f}%, Meta >= {u_meta:.0f}%)",
        "",
        "=== NOTAS DE CONTEXTO ACTUALIZADAS POR EL ADMINISTRADOR ===",
        str(config.get("notas_contexto") or "Sin notas adicionales."),
        "",
    ]

    df_cead: pd.DataFrame = resumen.get("df_por_cead")
    if df_cead is not None and not df_cead.empty:
        lineas.append("=== TABLA POR CEAD (nombrecead) ===")
        for _, r in df_cead.iterrows():
            pct = float(r["cumplimiento_pct"])
            estado = "CUMPLIDO" if pct >= u_meta else ("CRITICO" if pct < u_crit else "SEGUIMIENTO")
            lineas.append(
                f"- {r['nombrecead']}: Proy={_fmt_num(float(r['proy_zon']))}, Real={_fmt_num(float(r['creditos']))}, "
                f"Dif={_fmt_signed(float(r['diferencia']))}, Cumpl={pct:.1f}% [{estado}]"
            )
        lineas.append("")

    df_prog: pd.DataFrame = resumen.get("df_por_programa")
    if df_prog is not None and not df_prog.empty:
        lineas.append("=== TABLA POR PROGRAMA (codigo_real_snies | pro_descripcion) ===")
        for _, r in df_prog.iterrows():
            pct = float(r["cumplimiento_pct"])
            estado = "CUMPLIDO" if pct >= u_meta else ("CRITICO" if pct < u_crit else "SEGUIMIENTO")
            lineas.append(
                f"- [SNIES {r['codigo_real_snies']}] {r['pro_descripcion']}: Proy={_fmt_num(float(r['proy_zon']))}, "
                f"Real={_fmt_num(float(r['creditos']))}, Dif={_fmt_signed(float(r['diferencia']))}, Cumpl={pct:.1f}% [{estado}]"
            )

    return "\n".join(lineas)


def _sin_tildes(txt: str) -> str:
    reemp = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return str(txt).translate(reemp).lower().strip()


def _detectar_ceads_en_pregunta(pregunta: str, ceads_unicos: List[str]) -> List[str]:
    q_norm = _sin_tildes(pregunta)
    if not q_norm:
        return []
    alias_jag = bool(re.search(r"\bjag\b", q_norm))
    encontrados: List[str] = []
    stop_toks = {"cead", "ccav", "udr", "bogota", "cundinamarca", "cra", "zona", "centro", "sede"}
    for c in ceads_unicos:
        c_norm = _sin_tildes(c)
        if not c_norm:
            continue
        if len(c_norm) >= 3 and c_norm in q_norm:
            encontrados.append(c)
            continue
        if alias_jag and "acevedo" in c_norm:
            encontrados.append(c)
            continue
        tokens = [t for t in re.findall(r"[a-z]{5,}", c_norm) if t not in stop_toks]
        if any(re.search(rf"\b{re.escape(tok)}\b", q_norm) for tok in tokens):
            encontrados.append(c)
    return encontrados


def _generar_grafica_para_pregunta(
    pregunta: str,
    resumen: Dict[str, Any],
    config: Dict[str, Any],
) -> Optional[go.Figure]:
    """Construye una gráfica Plotly contextual cuando la pregunta refiere a CEADs, programas o brechas."""
    q = pregunta.lower()
    u_crit = float(config.get("umbral_critico", 80.0))
    u_meta = float(config.get("umbral_meta", 100.0))
    df_cead: pd.DataFrame = resumen.get("df_por_cead")
    df_prog: pd.DataFrame = resumen.get("df_por_programa")
    df_det: pd.DataFrame = resumen.get("df_detalle")

    def _color_semaforo(pct: float) -> str:
        if pct >= u_meta:
            return "#16A34A"
        if pct < u_crit:
            return "#DC2626"
        return "#F59E0B"

    # 1. Si menciona un CEAD específico, graficar sus programas
    if df_det is not None and not df_det.empty:
        ceads_match = _detectar_ceads_en_pregunta(pregunta, df_det["nombrecead"].dropna().unique().tolist())
        if ceads_match:
            sub = df_det[df_det["nombrecead"].isin(ceads_match)].sort_values("diferencia", ascending=True)
            fig = go.Figure()
            fig.add_trace(go.Bar(name="Proyectado", y=sub["pro_descripcion"], x=sub["proy_zon"], orientation="h", marker_color="#94A3B8"))
            fig.add_trace(go.Bar(name="Realizado", y=sub["pro_descripcion"], x=sub["creditos"], orientation="h", marker_color="#004B87"))
            fig.update_layout(
                barmode="group",
                title=f"Detalle de Créditos en {', '.join(ceads_match)}",
                height=max(290, len(sub) * 32 + 70),
                margin=dict(t=45, b=25, l=15, r=15),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            return fig

    # 2. Gráfica de brechas o programas
    if any(w in q for w in ["programa", "snies", "déficit", "deficit", "brecha"]) and df_prog is not None and not df_prog.empty:
        sub = df_prog.sort_values("diferencia", ascending=True).head(10)
        colores = ["#DC2626" if v < 0 else "#16A34A" for v in sub["diferencia"]]
        fig = go.Figure(
            go.Bar(
                x=sub["diferencia"],
                y=sub["pro_descripcion"],
                orientation="h",
                marker_color=colores,
                text=sub["diferencia"].apply(lambda v: f"{_fmt_signed(float(v))} ({sub.loc[sub['diferencia']==v, 'cumplimiento_pct'].iloc[0]:.1f}%)"),
                textposition="auto",
            )
        )
        fig.add_vline(x=0, line_color="#334155", line_width=1.5)
        fig.update_layout(
            title="Brecha Neta de Créditos por Programa (Realizados - Proyectados)",
            xaxis_title="Diferencia de Créditos",
            yaxis_title="",
            height=max(300, len(sub) * 30 + 70),
            margin=dict(t=45, b=25, l=15, r=15),
        )
        return fig

    # 3. Gráfica semáforo de cumplimiento por CEAD
    if any(w in q for w in ["cead", "centro", "semáforo", "semaforo", "crítico", "critico", "meta", "100%", "gráfica", "grafica", "resumen"]) and df_cead is not None and not df_cead.empty:
        sub = df_cead.sort_values("cumplimiento_pct", ascending=True)
        fig = go.Figure(
            go.Bar(
                x=sub["cumplimiento_pct"],
                y=sub["nombrecead"],
                orientation="h",
                marker_color=[_color_semaforo(float(v)) for v in sub["cumplimiento_pct"]],
                text=sub["cumplimiento_pct"].apply(lambda v: f"{float(v):.1f}%"),
                textposition="auto",
            )
        )
        fig.add_vline(x=u_crit, line_dash="dot", line_color="#DC2626", annotation_text=f"Crítico {u_crit:.0f}%")
        fig.add_vline(x=u_meta, line_dash="dash", line_color="#16A34A", annotation_text=f"Meta {u_meta:.0f}%")
        fig.update_layout(
            title="Semáforo de Cumplimiento de Meta por CEAD (%)",
            xaxis_title="% Cumplimiento",
            yaxis_title="",
            height=max(290, len(sub) * 30 + 70),
            margin=dict(t=45, b=25, l=15, r=15),
        )
        return fig

    return None


def _analisis_local_ecisa(pregunta: str, resumen: Dict[str, Any], config: Dict[str, Any]) -> str:
    """Motor analítico determinista local (100% gratuito, cifras exactas de las gráficas)."""
    q = pregunta.lower().strip()
    tot_proy = float(resumen.get("total_proyectado", 0.0))
    tot_real = float(resumen.get("total_realizado", 0.0))
    dif = float(resumen.get("diferencia", 0.0))
    cump = float(resumen.get("cumplimiento_pct", 0.0))
    u_crit = float(config.get("umbral_critico", 80.0))
    u_meta = float(config.get("umbral_meta", 100.0))
    notas = str(config.get("notas_contexto") or "").strip()

    df_cead: pd.DataFrame = resumen.get("df_por_cead")
    df_prog: pd.DataFrame = resumen.get("df_por_programa")
    df_det: pd.DataFrame = resumen.get("df_detalle")

    if tot_proy == 0 and tot_real == 0:
        return "No hay datos cargados o visibles bajo los filtros actuales para analizar la Proyección de Créditos ECISA."

    # 1. Consulta específica por CEAD mencionado
    if df_det is not None and not df_det.empty and df_cead is not None and not df_cead.empty:
        ceads_match = _detectar_ceads_en_pregunta(pregunta, df_cead["nombrecead"].dropna().unique().tolist())
        if ceads_match:
            bloques = []
            for cead_nom in ceads_match:
                fila_c = df_cead[df_cead["nombrecead"] == cead_nom].iloc[0]
                pct_c = float(fila_c["cumplimiento_pct"])
                est_c = "🟢 Cumplido" if pct_c >= u_meta else ("🔴 Crítico" if pct_c < u_crit else "🟡 En seguimiento")
                bloques.append(
                    f"### 🏛️ Análisis focalizado: **{cead_nom}** ({est_c})\n"
                    f"- **Proyectado (`proy_zon`):** `{_fmt_num(float(fila_c['proy_zon']))}` créditos\n"
                    f"- **Realizado (`creditos`):** `{_fmt_num(float(fila_c['creditos']))}` créditos\n"
                    f"- **Diferencia neta:** `{_fmt_signed(float(fila_c['diferencia']))}` créditos (**{pct_c:.1f}%** de cumplimiento)\n"
                )
                sub_p = df_det[df_det["nombrecead"] == cead_nom].sort_values("diferencia", ascending=True)
                if not sub_p.empty:
                    bloques.append("**Desglose por programa en este CEAD (ordenado por brecha):**")
                    for _, rp in sub_p.head(8).iterrows():
                        bloques.append(
                            f"  - `{rp['pro_descripcion']}` (SNIES {rp['codigo_real_snies']}): "
                            f"{_fmt_num(float(rp['creditos']))} / {_fmt_num(float(rp['proy_zon']))} "
                            f"(**{float(rp['cumplimiento_pct']):.1f}%**, brecha `{_fmt_signed(float(rp['diferencia']))}`)"
                        )
            return "\n".join(bloques)

    # 2. Consulta específica por Programa mencionado
    if df_prog is not None and not df_prog.empty:
        progs_match = [
            p for p in df_prog["pro_descripcion"].dropna().unique().tolist()
            if len(str(p).strip()) >= 5 and (
                str(p).strip().lower() in q
                or any(tok in q for tok in re.findall(r"[a-záéíóúñ]{6,}", str(p).lower()) if tok not in {"programa", "tecnologia", "especializacion", "salud", "administracion"})
            )
        ]
        if progs_match and not any(w in q for w in ["todos", "resumen", "consejo", "plan de acción", "plan de accion", "superan"]):
            bloques = []
            for p_nom in progs_match[:3]:
                fp = df_prog[df_prog["pro_descripcion"] == p_nom].iloc[0]
                pct_p = float(fp["cumplimiento_pct"])
                est_p = "🟢 Cumplido" if pct_p >= u_meta else ("🔴 Crítico" if pct_p < u_crit else "🟡 En seguimiento")
                bloques.append(
                    f"### 📚 Análisis del Programa: **{p_nom}** (SNIES `{fp['codigo_real_snies']}` — {est_p})\n"
                    f"- **Proyectado:** `{_fmt_num(float(fp['proy_zon']))}` | **Realizado:** `{_fmt_num(float(fp['creditos']))}` | "
                    f"**Brecha:** `{_fmt_signed(float(fp['diferencia']))}` (**{pct_p:.1f}%**)"
                )
                if df_det is not None and not df_det.empty:
                    sub_c = df_det[df_det["pro_descripcion"] == p_nom].sort_values("diferencia", ascending=True)
                    bloques.append("**Comportamiento por CEAD:**")
                    for _, rc in sub_c.iterrows():
                        bloques.append(
                            f"  - **{rc['nombrecead']}:** {_fmt_num(float(rc['creditos']))} / {_fmt_num(float(rc['proy_zon']))} "
                            f"(**{float(rc['cumplimiento_pct']):.1f}%**, `{_fmt_signed(float(rc['diferencia']))}`)"
                        )
            return "\n".join(bloques)

    # 3. Análisis de quienes superan la meta (100%)
    if any(w in q for w in ["superan", "cumplen", "100%", "mejores", "líder", "lider", "top"]):
        partes = [
            f"### 🏆 CEAD y Programas que alcanzan o superan la meta (≥ {u_meta:.0f}%)",
            f"Balance global actual: **{_fmt_num(tot_real)}** realizados frente a **{_fmt_num(tot_proy)}** proyectados (**{cump:.1f}%**, `{_fmt_signed(dif)}` créditos).",
        ]
        if df_cead is not None and not df_cead.empty:
            ok_cead = df_cead[df_cead["cumplimiento_pct"] >= u_meta].sort_values("cumplimiento_pct", ascending=False)
            partes.append(f"\n**🏛️ CEAD en meta ({len(ok_cead)} de {len(df_cead)}):**")
            if ok_cead.empty:
                partes.append("- Ningún CEAD supera aún la meta del 100% bajo los filtros actuales.")
            else:
                for _, r in ok_cead.iterrows():
                    partes.append(
                        f"- **{r['nombrecead']}:** `{float(r['cumplimiento_pct']):.1f}%` "
                        f"({_fmt_num(float(r['creditos']))} vs {_fmt_num(float(r['proy_zon']))}, superávit `{_fmt_signed(float(r['diferencia']))}`)"
                    )
        if df_prog is not None and not df_prog.empty:
            ok_prog = df_prog[df_prog["cumplimiento_pct"] >= u_meta].sort_values("cumplimiento_pct", ascending=False)
            partes.append(f"\n**📚 Programas en meta ({len(ok_prog)} de {len(df_prog)}):**")
            if ok_prog.empty:
                partes.append("- Ningún programa alcanza todavía la meta del 100%.")
            else:
                for _, r in ok_prog.iterrows():
                    partes.append(
                        f"- **{r['pro_descripcion']}** (SNIES `{r['codigo_real_snies']}`): `{float(r['cumplimiento_pct']):.1f}%` "
                        f"(`{_fmt_signed(float(r['diferencia']))}` créditos)"
                    )
        return "\n".join(partes)

    # 4. Análisis de gráfica de CEADs / centros críticos
    if any(w in q for w in ["cead", "centro", "crítico", "critico"]) and not any(w in q for w in ["programa", "consejo", "resumen ejecutivo", "plan de acción", "plan de accion"]):
        partes = [
            "### 🏛️ Análisis de la Gráfica Comparativa por CEAD (`nombrecead`)",
            f"La zona suma **{_fmt_num(tot_real)}** créditos realizados sobre **{_fmt_num(tot_proy)}** proyectados (**{cump:.1f}%** de cumplimiento, diferencia `{_fmt_signed(dif)}`).",
        ]
        if df_cead is not None and not df_cead.empty:
            crit = df_cead[df_cead["cumplimiento_pct"] < u_crit].sort_values("cumplimiento_pct", ascending=True)
            seg = df_cead[(df_cead["cumplimiento_pct"] >= u_crit) & (df_cead["cumplimiento_pct"] < u_meta)].sort_values("cumplimiento_pct", ascending=True)
            ok = df_cead[df_cead["cumplimiento_pct"] >= u_meta].sort_values("cumplimiento_pct", ascending=False)

            partes.append(
                f"\n**Distribución del Semáforo ({len(df_cead)} centros):** "
                f"🔴 **{len(crit)} Críticos** (<{u_crit:.0f}%) | 🟡 **{len(seg)} En seguimiento** ({u_crit:.0f}%–{u_meta:.0f}%) | 🟢 **{len(ok)} Cumplidos** (≥{u_meta:.0f}%)."
            )
            if not crit.empty:
                partes.append("\n**🔴 Focos Críticos prioritarios:**")
                for _, r in crit.iterrows():
                    partes.append(
                        f"- **{r['nombrecead']}:** `{float(r['cumplimiento_pct']):.1f}%` "
                        f"(Proy: {_fmt_num(float(r['proy_zon']))}, Real: {_fmt_num(float(r['creditos']))}, Brecha: `{_fmt_signed(float(r['diferencia']))}`)"
                    )
            if not seg.empty:
                partes.append("\n**🟡 Centros en Seguimiento cercanos a la meta:**")
                for _, r in seg.iterrows():
                    partes.append(
                        f"- **{r['nombrecead']}:** `{float(r['cumplimiento_pct']):.1f}%` (faltan `{_fmt_num(abs(float(r['diferencia'])))}` créditos)"
                    )
            if not ok.empty:
                top_c = ok.iloc[0]
                partes.append(
                    f"\n**🟢 Mejor desempeño:** **{top_c['nombrecead']}** con `{float(top_c['cumplimiento_pct']):.1f}%` (`{_fmt_signed(float(top_c['diferencia']))}` créditos)."
                )
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 5. Análisis de gráfica de Programas / déficit
    if any(w in q for w in ["programa", "snies", "déficit", "deficit", "brecha"]) and not any(w in q for w in ["plan de acción", "plan de accion", "consejo"]):
        partes = [
            "### 📚 Análisis de la Gráfica por Programa Académico (`pro_descripcion`)",
            f"Se evalúan **{len(df_prog) if df_prog is not None else 0}** programas con cumplimiento agregado del **{cump:.1f}%** (`{_fmt_signed(dif)}` créditos).",
        ]
        if df_prog is not None and not df_prog.empty:
            neg = df_prog[df_prog["diferencia"] < 0].sort_values("diferencia", ascending=True)
            pos = df_prog[df_prog["diferencia"] >= 0].sort_values("diferencia", ascending=False)
            if not neg.empty:
                brecha_neg_tot = abs(float(neg["diferencia"].sum()))
                partes.append(f"\n**📉 Programas con mayor déficit de créditos (brecha acumulada negativa: `{_fmt_num(brecha_neg_tot)}` créditos):**")
                for _, r in neg.head(6).iterrows():
                    peso = (abs(float(r["diferencia"])) / brecha_neg_tot * 100.0) if brecha_neg_tot else 0.0
                    partes.append(
                        f"- **{r['pro_descripcion']}** (SNIES `{r['codigo_real_snies']}`): "
                        f"`{_fmt_signed(float(r['diferencia']))}` créditos (`{float(r['cumplimiento_pct']):.1f}%` — concentra el **{peso:.1f}%** del déficit)"
                    )
            if not pos.empty:
                partes.append("\n**📈 Programas con superávit que apalancan la zona:**")
                for _, r in pos.head(4).iterrows():
                    partes.append(
                        f"- **{r['pro_descripcion']}** (SNIES `{r['codigo_real_snies']}`): "
                        f"`{_fmt_signed(float(r['diferencia']))}` créditos (`{float(r['cumplimiento_pct']):.1f}%`)"
                    )
        if notas:
            partes.append(f"\n> **Contexto Admin vigente:** {notas}")
        return "\n".join(partes)

    # 6. Resumen ejecutivo integral / Plan de acción (por defecto)
    est_global = "🟢 Cumplimiento alcanzado" if cump >= u_meta else ("🔴 Alerta crítica" if cump < u_crit else "🟡 En seguimiento hacia la meta")
    partes = [
        f"### 📊 Análisis Ejecutivo de Proyección de Créditos ECISA 2026 ({est_global})",
        f"1. **Balance Global:** Se han ejecutado **{_fmt_num(tot_real)}** créditos frente a una proyección zonal de **{_fmt_num(tot_proy)}**, alcanzando un **{cump:.1f}%** de cumplimiento (diferencia neta de **`{_fmt_signed(dif)}`** créditos).",
    ]
    if df_cead is not None and not df_cead.empty:
        c_min = df_cead.sort_values("cumplimiento_pct", ascending=True).iloc[0]
        c_max = df_cead.sort_values("cumplimiento_pct", ascending=False).iloc[0]
        n_crit_c = int((df_cead["cumplimiento_pct"] < u_crit).sum())
        n_ok_c = int((df_cead["cumplimiento_pct"] >= u_meta).sum())
        partes.append(
            f"2. **Lectura de la Gráfica por CEAD:** De **{len(df_cead)}** centros, **{n_ok_c}** alcanzan la meta (≥{u_meta:.0f}%) y **{n_crit_c}** están en estado crítico (<{u_crit:.0f}%). "
            f"El liderazgo corresponde a **{c_max['nombrecead']}** (`{float(c_max['cumplimiento_pct']):.1f}%`), mientras que la mayor oportunidad de mejora está en **{c_min['nombrecead']}** (`{float(c_min['cumplimiento_pct']):.1f}%`, `{_fmt_signed(float(c_min['diferencia']))}` créditos)."
        )
    if df_prog is not None and not df_prog.empty:
        p_def = df_prog.sort_values("diferencia", ascending=True).head(3)
        lista_def = "; ".join(
            f"**{r['pro_descripcion']}** (`{_fmt_signed(float(r['diferencia']))}`, {float(r['cumplimiento_pct']):.1f}%)"
            for _, r in p_def.iterrows()
        )
        partes.append(f"3. **Lectura de la Gráfica por Programa:** Los 3 focos con mayor brecha negativa son: {lista_def}.")

    partes.append(
        "4. **Recomendaciones Estratégicas Prioritarias:**\n"
        "   - Activar campañas focalizadas de matrícula, reingreso y permanencia en los CEAD y programas por debajo del umbral crítico.\n"
        "   - Replicar las buenas prácticas de captación y acompañamiento de los CEAD que superan el 100%.\n"
        "   - Cruzar las brechas de créditos con los tiempos de homologación y la disponibilidad docente en cada centro para acelerar inscripciones efectivas."
    )
    if notas:
        partes.append(f"\n> **Contexto actualizado por el Administrador:** {notas}")

    return "\n".join(partes)


def responder_chat_creditos_ecisa(
    pregunta: str,
    resumen: Dict[str, Any],
    config: Optional[Dict[str, Any]] = None,
    historial: Optional[List[Dict[str, Any]]] = None,
    api_key_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Genera la respuesta del Chat Analítico ECISA usando Gemini API (si hay clave configurada)
    o el Motor Analítico Local determinista, acompañando una gráfica Plotly cuando corresponde.
    """
    cfg = config or obtener_config_chat_ecisa()
    figura = _generar_grafica_para_pregunta(pregunta, resumen, cfg)
    api_key = obtener_api_key_gemini(api_key_override)

    if api_key:
        modelo = str(cfg.get("modelo_ia") or "gemini-2.5-flash").strip()
        contexto_datos = construir_contexto_datos_ecisa(resumen, cfg)
        instruccion_sys = (
            f"{cfg.get('instrucciones_sistema') or CONFIG_DEFECTO['instrucciones_sistema']}\n\n"
            f"DATOS ACTUALES DE LAS GRÁFICAS DE CRÉDITOS ECISA:\n{contexto_datos}"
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

    # Respaldo determinista local (siempre disponible)
    texto_local = _analisis_local_ecisa(pregunta, resumen, cfg)
    return {
        "texto": texto_local,
        "modo": "Motor Analítico Local (ECISA)",
        "figura": figura,
    }

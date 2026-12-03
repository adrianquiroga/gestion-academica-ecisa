"""
Módulo de conexión singleton a Supabase.
Utiliza @st.cache_resource y st.secrets para garantizar una única instancia segura.

Nota de seguridad (RLS):
Este aplicativo Streamlit opera 100% del lado del servidor. Con Row-Level Security (RLS)
habilitado en todas las tablas de `public` sin políticas públicas, el backend debe
conectarse usando la clave privada de servidor (`SUPABASE_SECRET_KEY`,
`SUPABASE_SERVICE_ROLE_KEY` o `SUPABASE_KEY` con valor `sb_secret_...` / `service_role`).
"""

import base64
import json
from typing import Optional, Tuple
import streamlit as st
from supabase import create_client, Client


def _obtener_credenciales_supabase() -> Tuple[str, str, str]:
    """
    Lee `SUPABASE_URL` y la clave de API desde `st.secrets`.
    Prioriza claves explícitas de servidor (`SUPABASE_SECRET_KEY`,
    `SUPABASE_SERVICE_ROLE_KEY`) y hace fallback a `SUPABASE_KEY`.

    Retorna `(url, key, nombre_variable_clave)`.
    """
    url = str(st.secrets.get("SUPABASE_URL", "")).strip()
    for nombre_var in ("SUPABASE_SECRET_KEY", "SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_KEY"):
        val = str(st.secrets.get(nombre_var, "")).strip()
        if val:
            return url, val, nombre_var
    return url, "", "SUPABASE_KEY"


def es_clave_publica_supabase(key: str) -> bool:
    """
    Detecta si la clave configurada corresponde a una clave pública (`sb_publishable_...`
    o JWT legacy con rol `anon`), la cual queda bloqueada al habilitar RLS sin acceso público.
    """
    k = (key or "").strip()
    if not k:
        return False
    if k.startswith("sb_publishable_"):
        return True
    if k.startswith("eyJ") and k.count(".") == 2:
        try:
            payload_b64 = k.split(".")[1]
            padding = "=" * (-len(payload_b64) % 4)
            payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8"))
            return payload.get("role") == "anon"
        except Exception:
            return False
    return False


def verificar_configuracion_supabase() -> Tuple[bool, str]:
    """
    Verifica si las credenciales de Supabase están configuradas en `.streamlit/secrets.toml`
    y no contienen los valores de plantilla por defecto.
    """
    try:
        url, key, _ = _obtener_credenciales_supabase()
    except Exception:
        return False, "No se encontró el archivo `.streamlit/secrets.toml` o no se pudo leer."

    if not url or not key:
        return (
            False,
            "Faltan las variables `SUPABASE_URL` o `SUPABASE_KEY` (o `SUPABASE_SECRET_KEY`) en `.streamlit/secrets.toml`.",
        )

    if "tu-proyecto-id.supabase.co" in url or key.endswith("..."):
        return False, "Las credenciales de Supabase tienen valores de ejemplo. Actualízalas en `.streamlit/secrets.toml`."

    return True, "Credenciales de Supabase configuradas correctamente."


@st.cache_resource(show_spinner=False)
def _crear_cliente_cacheado(url: str, key: str) -> Client:
    return create_client(url, key)


def get_supabase_client() -> Optional[Client]:
    """
    Retorna la instancia singleton del cliente de Supabase.
    Si la configuración no es válida, retorna None sin lanzar excepciones fatales en la UI.
    """
    ok, _ = verificar_configuracion_supabase()
    if not ok:
        return None

    url, key, _ = _obtener_credenciales_supabase()
    return _crear_cliente_cacheado(url, key)


def probar_conexion_supabase() -> Tuple[bool, str]:
    """
    Realiza una consulta ligera (HEAD/COUNT de 1 registro) a la tabla `docentes`
    para comprobar conectividad y existencia del esquema en Supabase.
    """
    ok_cfg, msg_cfg = verificar_configuracion_supabase()
    if not ok_cfg:
        return False, msg_cfg

    _, key, nombre_var = _obtener_credenciales_supabase()
    usa_clave_publica = es_clave_publica_supabase(key)

    try:
        client = get_supabase_client()
        if client is None:
            return False, "No fue posible inicializar el cliente de Supabase."
        client.table("docentes").select("id", count="exact").limit(1).execute()
        if usa_clave_publica:
            return (
                True,
                f"Conectado a Supabase, pero `{nombre_var}` usa una clave pública (`anon` / `sb_publishable_`). "
                "Cámbiala por la clave privada (`sb_secret_...` o `service_role`) antes de habilitar RLS en Supabase.",
            )
        return True, "Conectado a Supabase y esquema `docentes` verificado (clave privada de servidor)."
    except Exception as exc:
        err_txt = str(exc)
        if usa_clave_publica or "permission denied" in err_txt.lower() or "42501" in err_txt:
            return (
                False,
                f"Acceso bloqueado por permisos/RLS en Supabase: `{nombre_var}` debe usar la clave privada de servidor "
                "(`sb_secret_...` o `service_role`), no la clave pública (`sb_publishable_...` / `anon`). "
                f"Detalle: {exc}",
            )
        return False, f"Error al conectar con Supabase o tabla `docentes` no creada aún: {exc}"

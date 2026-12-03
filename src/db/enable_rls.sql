-- =============================================================================
-- MIGRACIÓN DE SEGURIDAD SUPABASE: HABILITAR ROW-LEVEL SECURITY (RLS)
-- Soluciona la alerta crítica: `rls_disabled_in_public`
-- =============================================================================
-- ARQUITECTURA DE ESTE APLICATIVO:
--   * Streamlit se ejecuta 100% del lado del servidor (Python).
--   * El navegador del usuario NUNCA se conecta directamente a Supabase.
--   * La autenticación (admin / docente) se gestiona en el servidor Streamlit.
--
-- IMPORTANTE — ORDEN SIN TIEMPO DE INACTIVIDAD (ZERO DOWNTIME):
--   1. PRIMERO: Cambia `SUPABASE_KEY` en Streamlit Cloud Secrets y en tu archivo
--      local `.streamlit/secrets.toml` por la clave privada de servidor:
--      **Secret key (`sb_secret_...`)** o legacy **`service_role`**
--      (Supabase Dashboard -> Project Settings -> API Keys).
--   2. DESPUÉS: Ejecuta este script completo en Supabase -> SQL Editor.
--
-- RESULTADO:
--   * Bloquea totalmente el acceso público (roles `anon` y `authenticated`) vía
--     URL + clave pública (`sb_publishable_...` / `anon`).
--   * El backend de Streamlit sigue operando con normalidad usando la clave
--     privada (`sb_secret_...` / `service_role`), que nunca sale del servidor.
-- =============================================================================

-- 1. Habilitar RLS explícitamente en todas las tablas del esquema del proyecto
ALTER TABLE IF EXISTS public.docentes ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.docente_estudios ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.docente_diplomados_mooc ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.docente_aportes ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.matriculas ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.homologaciones ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.proyeccion_creditos_ecisa ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.chat_ecisa_config ENABLE ROW LEVEL SECURITY;

-- 2. Red de seguridad: habilitar RLS en cualquier otra tabla del esquema `public`
DO $$
DECLARE
    tbl RECORD;
BEGIN
    FOR tbl IN
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
          AND NOT rowsecurity
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl.tablename);
    END LOOP;
END $$;

-- 3. Defensa en profundidad: revocar permisos directos de `anon` y `authenticated`
--    y conservar acceso completo únicamente para `service_role` (backend servidor)
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated;

GRANT USAGE ON SCHEMA public TO service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO service_role;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;

-- 4. Endurecer search_path de la función trigger (evita alerta `function_search_path_mutable`)
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_proc p
        JOIN pg_namespace n ON n.oid = p.pronamespace
        WHERE n.nspname = 'public'
          AND p.proname = 'fn_actualizar_timestamp_docente'
    ) THEN
        ALTER FUNCTION public.fn_actualizar_timestamp_docente() SET search_path = public;
    END IF;
END $$;

-- 5. Verificación: todas las tablas en `public` deben mostrar `rowsecurity = true`
SELECT
    schemaname,
    tablename,
    rowsecurity AS rls_habilitado
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;

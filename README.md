# 🎓 Sistema de Gestión Académica — UNAD (ECISA · ZCBC)

Plataforma web modular para la gestión académica de la **Escuela de Ciencias de la Salud (ECISA)** de la **Universidad Nacional Abierta y a Distancia (UNAD — Zona Centro Bogotá Cundinamarca)**.

🌐 **Aplicación en línea (Streamlit Cloud):**  
https://gestion-academica-ecisa-bwmltfkcxtjyflkx7gga4p.streamlit.app/

---

## 🧭 Módulos del Sistema

| Módulo | Archivo | Funcionalidades principales |
|---|---|---|
| **Inicio / Portal Principal** | `app.py` | Diagnóstico de conexión (Supabase + Google Drive), **alertas tempranas de docentes pendientes** (Admin / Consulta), **panel de Respaldo y Restauración de Base de Datos (Backup/Restore)** en `.zip`, `.sql`, `.json` y `.xlsx` (Solo Admin), **barra de progreso de perfil** (Docente) y acceso rápido a los 7 módulos. |
| **1. Registro Docente** | `pages/1_Registro_Docente.py` | Perfil docente, resoluciones UNAD, nivel de inglés (MCER) con carga a Drive, **barra visual de progreso del perfil (0%–100%)**, gestión de **Títulos Académicos**, **Diplomados y Cursos MOOC** (con carga directa a Drive o enlace opcional) y **Aportes** (7 categorías, subcategorías, beneficiarios y colaboradores), sincronización de `Resoluciones Docentes.xlsx` (Solo Admin), vista de **ficha en modo Solo Lectura** (Consulta) y descarga de **Ficha PDF individual**. |
| **2. Panel y PDF** | `pages/2_Panel_y_PDF.py` | Panel gerencial con criterio híbrido (`Estado 'A'`, `Vigentes hoy` por `FECHA TERMINA`, `Histórico`), gráficas Plotly, **Directorio de Docentes**, **Tablero Consolidado de Diplomados y MOOC**, **Módulo de Docentes Pendientes con lista de correos copiables en 1 clic (`;`)**, descarga de **Informe Consolidado PDF** y **Excel institucional multi-hoja (`.xlsx`)**. |
| **3. Matrículas (2025–2026)** | `pages/3_Matriculas.py` | Carga masiva por lotes (*Batching* de 750 filas) de `ACTAS 2025.xlsx` y `ACTAS 2026.xlsx` (Solo Admin), comparativo interanual, distribución por centro, programa, periodo, condición y estrato, **Chat Analítico de Matrículas** (Motor Local + Gemini IA opcional + gráficas inline), explorador paginado SQL (Admin / Consulta), **PDF** y **Excel multi-hoja (`.xlsx`)**. |
| **4. Homologaciones** | `pages/4_Homologaciones.py` | Seguimiento de estudios de homologación 2026 (ZCBC), tiempos de respuesta por actor (Líder Homologación, Tutor, Líder Programa), Centro Regional y Tipo (`int`, `egr`, `ext`), sincronización con Supabase y reporte PDF. |
| **5. Proyección Créditos ECISA** | `pages/5_Proyeccion_Creditos.py` | Comparativo `proy_zon` vs `creditos` 2026 por CEAD y Programa (SNIES), semáforo de cumplimiento, **Chat Analítico de Créditos ECISA** (actualizable por Admin con análisis oficial fijable), **PDF** y **Excel multi-hoja (`.xlsx`)**. |
| **6. Tablero Aportes Docentes** | `pages/6_Tablero_Aportes.py` | Control integral de aportes únicos (sin doble conteo), cobertura de planta, beneficiarios, titular vs. colaboradores, filtros avanzados por 7 categorías/subcategorías/fechas, descarga de **PDF**, CSV y **Excel multi-hoja (`.xlsx`)**. |
| **7. Presentación Ejecutiva** | `pages/7_Presentacion_Ejecutiva.py` | Presentación interactiva (diapositiva a diapositiva o vista completa) que consolida en vivo Docentes, Diplomados/MOOC, Aportes, Matrículas, Homologaciones y Créditos, con descarga a **PDF formato presentación horizontal (A4 Landscape)**. |

---

## ✨ Capacidades Destacadas

- **Chats Analíticos Híbridos (Matrículas y Créditos):**
  - Funcionan sin costo desde el primer momento mediante el **Motor Analítico Local ECISA** (cálculo exacto sobre las cifras filtradas + gráficas Plotly automáticas).
  - Si se configura `GEMINI_API_KEY` en Secrets (o temporalmente en sesión del Admin), activan automáticamente **Google Gemini** (`gemini-2.5-flash` / `gemini-2.5-pro`) con respaldo automático al motor local.
- **Diplomados y Cursos MOOC de extremo a extremo:**
  - Registro y edición en el perfil docente con soporte opcional por **carga directa a Google Drive** o **enlace URL**.
  - Consolidación en **2. Panel y PDF**, **Ficha PDF individual**, **Informe Consolidado Gerencial PDF**, **Excel multi-hoja** y **7. Presentación Ejecutiva**.
- **Seguimiento de Docentes Pendientes y Progreso del Perfil:**
  - Barra visual de completitud (`0%`–`100%`) sobre 5 criterios (Teléfono, Inglés con soporte en Drive, Títulos, Diplomados/MOOC y Aportes).
  - Filtros combinables de pendientes con extracción en 1 clic de correos institucionales separados por `;` para recordatorios masivos.
- **Exportación Institucional a Excel (`.xlsx`) Multi-Hoja:**
  - Disponible en **Panel Docente**, **Tablero de Aportes**, **Matrículas 2025–2026** y **Créditos ECISA**, con encabezados institucionales UNAD (`#004B87`), autofiltros y hojas separadas de resumen y detalle.
- **Respaldo y Restauración de Base de Datos (Solo Admin):**
  - **Backup en memoria (`BytesIO`)** con paginación completa de las 8 tablas de Supabase en 4 formatos: **Paquete Completo `.zip`** (`manifest.json`, `README_RESTAURACION.txt`, `schema.sql`, `backup_datos.sql`, `json/*.json`, `csv/*.csv`), **Script SQL PostgreSQL (`.sql`)**, **JSON Unificado (`.json`)** y **Excel Multi-Hoja (`.xlsx`, modo streaming `write_only`)**, excluyendo siempre credenciales y `secrets.toml`.
  - **Restauración directa desde `.zip` o `.json`** con vista previa obligatoria, selección de tablas, modo **Fusionar / Actualizar** (recomendado) o **Reemplazo Total** (con orden seguro de llaves foráneas, confirmación escrita `RESTAURAR` y limpieza automática de cachés).
- **Seguridad y Control de Acceso por 3 Roles + RLS:**
  - **Row-Level Security (RLS)** habilitado en todas las tablas de Supabase (`src/db/enable_rls.sql`), restringiendo el acceso directo a la clave privada de servidor (`service_role` / `sb_secret_...`).
  - Separación estricta de permisos entre **Administrador (`admin`)**, **Solo Consulta (`consulta`)** y **Docentes**.

---

## 🛠️ Stack Tecnológico y Rendimiento

Diseñado para operar dentro del límite de **1 GB de RAM** de Streamlit Community Cloud:

- **Frontend / App:** Python 3.11+ · `streamlit`
- **Base de Datos:** **Supabase** (PostgreSQL) con paginación SQL (`range`), cachés `@st.cache_data(ttl=300)` e inserción masiva por lotes (*Batching*).
- **Almacenamiento de Soportes:** **Google Drive Institucional** vía puente ligero en **Google Apps Script** (`scripts/google_apps_script_bridge.gs`) para archivos PDF/PNG/JPG (máx. 5 MB).
- **Analítica y Reportes:** `pandas`, `plotly`, `openpyxl` (lectura streaming `read_only=True` y exportación `.xlsx`), `fpdf2` (PDF en memoria con `BytesIO`), `requests`.

---

## 📁 Estructura del Proyecto

```text
├── .streamlit/
│   ├── config.toml                       # Tema visual institucional
│   ├── secrets.toml.example              # Plantilla de secretos (copiar a secrets.toml)
│   └── secrets.toml                      # Credenciales locales (excluido en .gitignore)
├── pages/
│   ├── 1_Registro_Docente.py             # Perfil docente, títulos, Diplomados/MOOC y aportes
│   ├── 2_Panel_y_PDF.py                  # Panel gerencial, Diplomados/MOOC, Pendientes, PDF/Excel
│   ├── 3_Matriculas.py                   # Analítica de Matrículas 2025-2026 + Chat + PDF/Excel
│   ├── 4_Homologaciones.py               # Seguimiento de Homologaciones 2026 y tiempos
│   ├── 5_Proyeccion_Creditos.py          # Créditos ECISA 2026 + Chat + PDF/Excel
│   ├── 6_Tablero_Aportes.py              # Tablero de Control de Aportes + PDF/Excel
│   └── 7_Presentacion_Ejecutiva.py       # Presentación integral + PDF Horizontal
├── scripts/
│   └── google_apps_script_bridge.gs      # Puente Web App para carga de soportes a Google Drive
├── src/
│   ├── db/
│   │   ├── client.py                     # Cliente singleton de Supabase (clave privada servidor)
│   │   ├── schema.sql                    # Esquema PostgreSQL completo e idempotente (con RLS)
│   │   └── enable_rls.sql                # Migración de seguridad para habilitar RLS en BD existente
│   ├── services/
│   │   ├── backup_svc.py                 # Backup (ZIP/SQL/JSON/XLSX) y Restauración de Supabase
│   │   ├── docentes_svc.py               # Docentes, estudios, Diplomados/MOOC, aportes, pendientes
│   │   ├── drive_svc.py                  # Integración con puente de Google Drive
│   │   ├── matriculas_svc.py             # Carga por lotes y estadísticas de Matrículas
│   │   ├── homologaciones_svc.py         # Analítica de Homologaciones 2026
│   │   ├── creditos_svc.py               # Proyección vs Ejecución de Créditos ECISA
│   │   ├── chat_ecisa_svc.py             # Chat Analítico híbrido de Créditos ECISA
│   │   ├── chat_matriculas_svc.py        # Chat Analítico híbrido de Matrículas 2025-2026
│   │   ├── presentacion_svc.py           # Consolidador 360° para Presentación Ejecutiva
│   │   ├── pdf_svc.py                    # Generadores PDF verticales y presentación horizontal
│   │   └── excel_svc.py                  # Exportadores Excel (.xlsx) institucionales multi-hoja
│   └── utils/
│       └── auth.py                       # Autenticación por rol (Admin / Solo Consulta / Docente) y navegación
├── app.py                                # Portal Principal (Diagnóstico, Alertas y Backup/Restore)
├── ARQUITECTURA.md                       # Detalle de arquitectura y reglas de rendimiento
├── iniciar_aplicacion.bat                # Lanzador rápido en Windows
└── requirements.txt                      # Dependencias Python
```

---

## 🚀 Instalación y Ejecución Local

1. **Clonar el repositorio e instalar dependencias:**
   ```bash
   git clone https://github.com/adrianquiroga/gestion-academica-ecisa.git
   cd gestion-academica-ecisa
   python -m venv .venv
   .venv\Scripts\activate   # En Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configurar la base de datos en Supabase:**
   - Abrir el **SQL Editor** de tu proyecto en Supabase y ejecutar el archivo [`src/db/schema.sql`](src/db/schema.sql) (si ya tienes las tablas creadas y quieres activar **Row-Level Security**, ejecuta [`src/db/enable_rls.sql`](src/db/enable_rls.sql)).
   - El script es idempotente, crea/actualiza las tablas (`docentes`, `docente_estudios`, `docente_diplomados_mooc`, `docente_aportes`, `matriculas`, `homologaciones`, `proyeccion_creditos_ecisa`, `chat_ecisa_config`), habilita **RLS** y restringe el acceso únicamente a `service_role`.

3. **Configurar credenciales:**
   - Copiar `.streamlit/secrets.toml.example` a `.streamlit/secrets.toml` y completar los valores:
     ```toml
     SUPABASE_URL = "https://tu-proyecto.supabase.co"
     # Usar clave privada de servidor: Secret key (sb_secret_...) o legacy service_role
     SUPABASE_KEY = "sb_secret_..."

     APPS_SCRIPT_URL = "https://script.google.com/macros/s/.../exec"
     DRIVE_API_TOKEN = "tu-token-seguro"

     ADMIN_USER = "admin"
     ADMIN_PASS = "tu-clave-admin"
     CONSULTA_USER = "consulta"
     CONSULTA_PASS = "tu-clave-consulta"

     # Opcional: habilita Google Gemini en los Chats Analíticos (sin clave usa Motor Local)
     # GEMINI_API_KEY = "AIzaSy..."
     ```

4. **Ejecutar el aplicativo:**
   ```bash
   streamlit run app.py
   ```
   *(En Windows también puedes ejecutar `iniciar_aplicacion.bat`.)*

---

## ☁️ Despliegue en Streamlit Community Cloud

- El aplicativo se actualiza automáticamente con cada `push` a la rama `main`.
- En **Manage app → Settings → Secrets**, configura las mismas variables definidas en `.streamlit/secrets.toml.example` (incluyendo opcionalmente `GEMINI_API_KEY` si deseas usar Google Gemini en los chats de Matrículas y Créditos).

---

## 🔐 Roles de Acceso

- **Administrador (`ADMIN_USER`):** acceso total a importación de Excel, directorio completo de docentes, tablero de Diplomados/MOOC, módulo de Docentes Pendientes y correos, explorador paginado de estudiantes, configuración/contexto de los chats, **Respaldo y Restauración de Base de Datos (Backup/Restore)** y exportación PDF/Excel.
- **Solo Consulta (`CONSULTA_USER`, por defecto `consulta` / `consulta2026`):** acceso de lectura global a todos los módulos, directorio docente, fichas PDF individuales, explorador de actas, homologaciones, créditos ECISA, tablero de aportes, chats analíticos y presentación ejecutiva, **sin permisos de creación, edición, eliminación, carga de Excel, configuración de chats ni backup/restauración**.
- **Docentes:** ingresan con su **número de documento** como usuario y contraseña inicial (con cambio de contraseña obligatorio/disponible en su perfil). Pueden actualizar su perfil, nivel de inglés y soportes en Drive, títulos, Diplomados/MOOC y aportes, y consultar indicadores globales y chats analíticos.

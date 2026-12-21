import os
from pathlib import Path
from dotenv import load_dotenv

# Cargar variables de entorno desde .env
BASE_DIR = Path(__file__).resolve().parent
env_path = BASE_DIR / ".env"
load_dotenv(dotenv_path=env_path)

# Configuración de Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Configuración de Base de Datos
DB_PATH = BASE_DIR / "housing.db"

# Fuente Única: Buscador Oficial EVha Plan VIVE Comunitat Valenciana
EVHA_PLAN_VIVE_INDEX_URL = "https://www.evha.es/PLAN-VIVE/castellano/index.php#buscador_viv"
EVHA_BUSCADOR_URL = "https://www.evha.es/PLAN-VIVE/castellano/buscador_viv.php"

# Filtros del Buscador EVha Plan VIVE
# Códigos de provincia: "46" (VALENCIA), "03" (ALICANTE), "12" (CASTELLÓN), "" (Todas)
EVHA_PROVINCE_CODE = os.getenv("EVHA_PROVINCE_CODE", "46").strip()
EVHA_PROVINCE_NAME = os.getenv("EVHA_PROVINCE_NAME", "VALENCIA").strip().upper()

# Modalidad para el catálogo (DB y report.html): "todas" (todas las promociones de la provincia),
# "venta" (solo Compra) o "alquiler" (solo Alquiler)
EVHA_MODALIDAD = os.getenv("EVHA_MODALIDAD", "todas").strip().lower()

# Modalidad para alertas de Telegram: "venta" (solo Compra), "alquiler" o "todas"
EVHA_NOTIFY_MODALIDAD = os.getenv("EVHA_NOTIFY_MODALIDAD", "venta").strip().lower()

# Incluir promociones en fase de licitación (fase=SL) además de adjudicadas/construcción/terminadas
EVHA_INCLUDE_LICITACION = os.getenv("EVHA_INCLUDE_LICITACION", "true").strip().lower() in (
    "1", "true", "yes", "si", "sí"
)

# Parámetros generales (conservados por compatibilidad con .env / GitHub Actions)
MAX_PRICE_EUR = float(os.getenv("MAX_PRICE_EUR", 300000))
LOOP_INTERVAL_SECONDS = int(os.getenv("CHECK_INTERVAL_SECONDS", 14400))

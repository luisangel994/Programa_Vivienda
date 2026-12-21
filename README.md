# 🏛️ Monitor Exclusivo del Plan VIVE (EVha · Valencia)

Programa automatizado en Python que rastrea **exclusivamente** el **Buscador Oficial de Viviendas del Plan VIVE Comunitat Valenciana (EVha)**:
👉 https://www.evha.es/PLAN-VIVE/castellano/index.php#buscador_viv

Notifica en tiempo real por **Telegram** cuando aparece una nueva promoción o cuando cambia el estado/plazo de inscripción (por ejemplo, cuando se anuncia una próxima apertura o se abre el botón de inscripción), y genera un catálogo visual interactivo en `report.html`.

---

## 🚀 Características Principales

- **Fuente Única Oficial**: Consulta únicamente el buscador oficial del Plan VIVE de EVha (`buscador_viv.php`), cubriendo todas las fases:
  - 📜 **En licitación** (`fase=SL`)
  - 📋 **Adjudicadas** (`fase=SA`)
  - 🏗️ **En construcción** (`fase=CO`)
  - 🔑 **Terminadas** (`fase=TE`)
- **Filtros por Defecto**:
  - **Provincia**: Provincia de **Valencia** (`EVHA_PROVINCE_CODE=46`, `EVHA_PROVINCE_NAME=VALENCIA`).
  - **Modalidad**: **Solo Compra** (promociones con viviendas **en VENTA**, `EVHA_MODALIDAD=venta`).
- **Alertas Inteligentes por Telegram**:
  - 🚨 **Nueva promoción** detectada en el buscador.
  - 🟢 / 🟡 **Cambio de inscripción**: detecta automáticamente cuando una promoción ya registrada pasa a **Próxima apertura**, abre el plazo (**Inscripción abierta** con enlace directo) o cierra plazo.
  - Incluye municipio, dirección, promotor, expediente oficial, número de viviendas en venta, web del promotor, PDF/anuncio y ubicación en Google Maps.
- **Control de Duplicados y Retiradas**: Persistencia en SQLite (`housing.db`) indexada por número de expediente oficial de EVha.
- **Panel HTML Interactivo (`report.html`)**: Filtros por estado de inscripción, fase de obra, buscador en tiempo real y ordenación por prioridad.

---

## 🛠️ Instalación

```bash
pip install -r requirements.txt
```

Configura tu archivo `.env` (puedes copiar `.env.example`):

```env
TELEGRAM_BOT_TOKEN=tu_token_del_bot
TELEGRAM_CHAT_ID=tu_chat_id
EVHA_PROVINCE_CODE=46
EVHA_PROVINCE_NAME=VALENCIA
EVHA_MODALIDAD=venta
EVHA_INCLUDE_LICITACION=true
CHECK_INTERVAL_SECONDS=14400
```

---

## 💻 Modos de Ejecución

### 1. Ejecutar una comprobación manual (con alertas a Telegram)
```bash
py main.py
```

### 2. Actualizar la base de datos sin enviar mensajes a Telegram
```bash
py main.py --no-notify
```

### 3. Generar y abrir el panel HTML interactivo (`report.html`)
```bash
py main.py --html
```

### 4. Listar promociones activas guardadas en la base de datos
```bash
py main.py --list
```

### 5. Probar la conexión con Telegram
```bash
py main.py --test-telegram
```

### 6. Ejecutar en bucle continuo
```bash
py main.py --loop
```

---

## ☁️ Ejecución Automática en GitHub Actions

El flujo [`.github/workflows/housing_tracker.yml`](.github/workflows/housing_tracker.yml) ejecuta `python main.py --notify-summary` y `python export_html.py` automáticamente todos los días, actualizando `housing.db` y `report.html` en el repositorio.

---

## 📁 Estructura del Proyecto

```text
Programa_Vivienda/
├── config.py                  # Configuración del buscador EVha Plan VIVE y Telegram
├── database.py                # Persistencia en SQLite (housing.db) y seguimiento de inscripciones
├── filter_engine.py           # Validación de provincia y modalidad
├── notifier.py                # Alertas de nuevas promociones y cambios de inscripción en Telegram
├── export_html.py             # Generador del panel web interactivo (report.html)
├── main.py                    # Pipeline principal y CLI
├── fetchers/
│   ├── base.py                # Modelo NoticeItem y clase BaseFetcher
│   └── evha_plan_vive.py      # Extractor oficial exclusivo de EVha Plan VIVE
├── requirements.txt           # Dependencias Python
└── .env.example               # Plantilla de variables de entorno
```

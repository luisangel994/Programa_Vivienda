import html
import sys
import webbrowser
from datetime import datetime

from config import BASE_DIR, EVHA_MODALIDAD, EVHA_PLAN_VIVE_INDEX_URL, EVHA_PROVINCE_NAME
from database import get_notices_full

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def _esc(value: str) -> str:
    return html.escape(str(value or ""), quote=True)


def _registration_priority(reg_status: str) -> int:
    s = (reg_status or "").upper()
    if "ABIERTA" in s:
        return 1
    if "PRÓXIMA" in s or "PROXIMA" in s:
        return 2
    if "SIN PLAZO" in s:
        return 3
    return 4  # PLAZO CERRADO


def generate_html_report(output_file: str = "report.html", auto_open: bool = True) -> str:
    """
    Genera un panel HTML interactivo dedicado exclusivamente al Buscador Oficial
    EVha Plan VIVE (Provincia de Valencia · Compra), con filtros por estado de
    inscripción, fase de obra, buscador en tiempo real y enlaces directos.
    """
    notices = get_notices_full(limit=300, only_active=True)
    file_path = BASE_DIR / output_file
    updated_at = datetime.now().strftime("%d/%m/%Y %H:%M")

    total_promos = len(notices)
    total_sale_units = sum(int(n.get("sale_units") or 0) for n in notices)
    total_rental_units = sum(int(n.get("rental_units") or 0) for n in notices)
    open_reg_count = sum(1 for n in notices if (n.get("registration_status") or "") == "INSCRIPCIÓN ABIERTA")
    upcoming_reg_count = sum(1 for n in notices if (n.get("registration_status") or "") == "PRÓXIMA APERTURA")

    # Orden inicial: inscripción abierta -> próxima apertura -> sin plazo -> cerrado,
    # luego promociones con venta primero y más viviendas
    notices.sort(
        key=lambda n: (
            _registration_priority(n.get("registration_status", "")),
            0 if int(n.get("sale_units") or 0) > 0 else 1,
            -(int(n.get("sale_units") or 0) + int(n.get("rental_units") or 0)),
            (n.get("location") or "").lower(),
        )
    )

    province_label = EVHA_PROVINCE_NAME.title() if EVHA_PROVINCE_NAME else "Comunitat Valenciana"
    if EVHA_MODALIDAD == "venta":
        modalidad_label = "Compra (Venta)"
    elif EVHA_MODALIDAD == "alquiler":
        modalidad_label = "Alquiler Asequible"
    else:
        modalidad_label = "Todas las Promociones"

    html_content = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Plan VIVE EVha · Promociones en {province_label} ({modalidad_label})</title>
    <style>
        :root {{
            --primary: #1d4ed8;
            --primary-hover: #1e40af;
            --text-main: #0f172a;
            --text-muted: #64748b;
            --bg: #f1f5f9;
            --card-bg: #ffffff;
            --border-light: #e2e8f0;
            --badge-open: #16a34a;
            --badge-upcoming: #d97706;
            --badge-closed: #dc2626;
            --badge-const: #2563eb;
            --badge-adj: #7c3aed;
            --badge-lic: #0f766e;
            --badge-term: #4f46e5;
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg);
            color: var(--text-main);
            padding: 28px 18px;
        }}

        .container {{
            max-width: 1280px;
            margin: 0 auto;
        }}

        .header-box {{
            background: white;
            border-radius: 20px;
            padding: 26px 30px;
            margin-bottom: 22px;
            border: 1px solid var(--border-light);
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        }}

        .top-nav {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            flex-wrap: wrap;
            gap: 16px;
            margin-bottom: 20px;
        }}

        .main-title {{
            font-size: 1.65rem;
            font-weight: 800;
            color: var(--text-main);
        }}

        .main-subtitle {{
            font-size: 0.92rem;
            color: var(--text-muted);
            margin-top: 6px;
        }}

        .official-btn {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            background: var(--primary);
            color: white;
            text-decoration: none;
            font-weight: 700;
            font-size: 0.9rem;
            padding: 11px 18px;
            border-radius: 12px;
            transition: background 0.2s, transform 0.15s;
        }}

        .official-btn:hover {{
            background: var(--primary-hover);
            transform: translateY(-1px);
        }}

        .stats-row {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 12px;
            margin-bottom: 18px;
        }}

        .stat-pill {{
            background: #f8fafc;
            border: 1px solid var(--border-light);
            border-radius: 14px;
            padding: 12px 16px;
        }}

        .stat-value {{
            font-size: 1.45rem;
            font-weight: 800;
            color: var(--text-main);
        }}

        .stat-value.green {{ color: var(--badge-open); }}
        .stat-value.amber {{ color: var(--badge-upcoming); }}
        .stat-value.blue {{ color: var(--primary); }}

        .stat-label {{
            font-size: 0.78rem;
            font-weight: 700;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.4px;
            margin-top: 2px;
        }}

        .filters-toolbar {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 14px;
            padding-top: 16px;
            border-top: 1px solid var(--border-light);
        }}

        .filter-group {{
            display: flex;
            flex-direction: column;
            gap: 6px;
        }}

        .filter-label {{
            font-size: 0.78rem;
            font-weight: 700;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.4px;
        }}

        .select-control, .input-control {{
            padding: 10px 14px;
            border: 1.5px solid var(--border-light);
            border-radius: 10px;
            font-size: 0.92rem;
            color: var(--text-main);
            background: white;
            outline: none;
            transition: border-color 0.2s, box-shadow 0.2s;
        }}

        .select-control:focus, .input-control:focus {{
            border-color: var(--primary);
            box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.12);
        }}

        .counter-bar {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 18px;
            font-size: 0.9rem;
            color: var(--text-muted);
            font-weight: 600;
        }}

        .counter-bar span {{
            color: var(--primary);
            font-weight: 800;
        }}

        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(365px, 1fr));
            gap: 24px;
        }}

        .card {{
            background: var(--card-bg);
            border-radius: 18px;
            overflow: hidden;
            border: 1px solid var(--border-light);
            box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
            display: flex;
            flex-direction: column;
            transition: transform 0.22s ease, box-shadow 0.22s ease;
        }}

        .card:hover {{
            transform: translateY(-4px);
            box-shadow: 0 12px 24px rgba(15, 23, 42, 0.09);
        }}

        .card-image-wrap {{
            position: relative;
            width: 100%;
            height: 210px;
            overflow: hidden;
            background-color: #cbd5e1;
        }}

        .card-image-wrap img {{
            width: 100%;
            height: 100%;
            object-fit: cover;
            transition: transform 0.35s ease;
        }}

        .card:hover .card-image-wrap img {{
            transform: scale(1.03);
        }}

        .badge-status {{
            position: absolute;
            top: 12px;
            left: 12px;
            padding: 6px 12px;
            border-radius: 20px;
            font-size: 0.72rem;
            font-weight: 800;
            color: white;
            text-transform: uppercase;
            letter-spacing: 0.4px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
        }}

        .badge-open {{ background-color: var(--badge-open); }}
        .badge-upcoming {{ background-color: var(--badge-upcoming); }}
        .badge-closed {{ background-color: var(--badge-closed); }}
        .badge-const {{ background-color: var(--badge-const); }}
        .badge-adj {{ background-color: var(--badge-adj); }}
        .badge-lic {{ background-color: var(--badge-lic); }}
        .badge-term {{ background-color: var(--badge-term); }}

        .phase-tag {{
            position: absolute;
            bottom: 10px;
            right: 10px;
            background: rgba(15, 23, 42, 0.78);
            backdrop-filter: blur(4px);
            color: white;
            font-size: 0.72rem;
            font-weight: 700;
            padding: 4px 10px;
            border-radius: 12px;
            text-transform: uppercase;
        }}

        .card-body {{
            padding: 18px 20px;
            flex-grow: 1;
            display: flex;
            flex-direction: column;
            gap: 8px;
        }}

        .top-meta {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }}

        .location-tag {{
            font-size: 0.78rem;
            font-weight: 800;
            color: var(--primary);
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .exp-code {{
            font-size: 0.74rem;
            font-weight: 700;
            color: var(--text-muted);
            background: #f1f5f9;
            padding: 2px 8px;
            border-radius: 8px;
        }}

        .card-title {{
            font-size: 1.08rem;
            font-weight: 800;
            color: var(--text-main);
            line-height: 1.35;
        }}

        .promoter-line {{
            font-size: 0.84rem;
            color: #475569;
            font-weight: 600;
        }}

        .units-box {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 4px;
        }}

        .unit-chip {{
            font-size: 0.82rem;
            font-weight: 800;
            padding: 5px 10px;
            border-radius: 10px;
        }}

        .unit-sale {{
            background: #dcfce7;
            color: #166534;
        }}

        .unit-rent {{
            background: #e0f2fe;
            color: #075985;
        }}

        .unit-pending {{
            background: #f1f5f9;
            color: #475569;
        }}

        .reg-banner {{
            margin-top: auto;
            padding: 10px 12px;
            border-radius: 10px;
            font-size: 0.82rem;
            font-weight: 700;
            line-height: 1.35;
        }}

        .reg-banner.open {{
            background: #dcfce7;
            color: #14532d;
            border: 1px solid #86efac;
        }}

        .reg-banner.upcoming {{
            background: #fef3c7;
            color: #78350f;
            border: 1px solid #fcd34d;
        }}

        .reg-banner.closed {{
            background: #fee2e2;
            color: #7f1d1d;
            border: 1px solid #fca5a5;
        }}

        .reg-banner.none {{
            background: #f8fafc;
            color: #64748b;
            border: 1px dashed #cbd5e1;
            font-weight: 600;
        }}

        .card-footer {{
            padding: 14px 20px 18px 20px;
            border-top: 1px solid var(--border-light);
            background: #fafafa;
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }}

        .btn-pill {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
            padding: 8px 12px;
            border-radius: 10px;
            font-size: 0.82rem;
            font-weight: 700;
            text-decoration: none;
            transition: opacity 0.2s, transform 0.15s;
        }}

        .btn-pill:hover {{
            opacity: 0.9;
            transform: translateY(-1px);
        }}

        .btn-cta {{
            background: var(--badge-open);
            color: white;
            flex: 1 1 100%;
            padding: 10px 14px;
            font-size: 0.9rem;
        }}

        .btn-secondary {{
            background: white;
            color: var(--text-main);
            border: 1px solid #cbd5e1;
            flex: 1 1 auto;
        }}

        footer {{
            text-align: center;
            margin-top: 40px;
            color: var(--text-muted);
            font-size: 0.84rem;
        }}
    </style>
</head>
<body>
<div class="container">
    <div class="header-box">
        <div class="top-nav">
            <div>
                <h1 class="main-title">🏛️ Plan VIVE EVha · {province_label} ({modalidad_label})</h1>
                <div class="main-subtitle">
                    Monitor exclusivo del Buscador Oficial de Viviendas de Protección Pública (EVha / Generalitat Valenciana)
                </div>
            </div>
            <a href="{_esc(EVHA_PLAN_VIVE_INDEX_URL)}" target="_blank" rel="noopener noreferrer" class="official-btn">
                🌐 Abrir Buscador Oficial EVha &rarr;
            </a>
        </div>

        <div class="stats-row">
            <div class="stat-pill">
                <div class="stat-value blue">{total_promos}</div>
                <div class="stat-label">Promociones activas</div>
            </div>
            <div class="stat-pill">
                <div class="stat-value">{total_sale_units}</div>
                <div class="stat-label">Viviendas en venta</div>
            </div>
            <div class="stat-pill">
                <div class="stat-value">{total_rental_units}</div>
                <div class="stat-label">Viviendas en alquiler</div>
            </div>
            <div class="stat-pill">
                <div class="stat-value green">{open_reg_count}</div>
                <div class="stat-label">Inscripción abierta</div>
            </div>
            <div class="stat-pill">
                <div class="stat-value amber">{upcoming_reg_count}</div>
                <div class="stat-label">Próxima apertura</div>
            </div>
        </div>

        <div class="filters-toolbar">
            <div class="filter-group">
                <label class="filter-label">🔍 Buscar promoción</label>
                <input type="text" id="searchInput" class="input-control" onkeyup="applyFiltersAndSort()" placeholder="Municipio, calle, promotor o expediente...">
            </div>

            <div class="filter-group">
                <label class="filter-label">🏠 Modalidad</label>
                <select id="modalityFilter" class="select-control" onchange="applyFiltersAndSort()">
                    <option value="all">Todas (Compra y Alquiler)</option>
                    <option value="venta">🏠 Compra (en VENTA)</option>
                    <option value="alquiler">🔑 Alquiler / Alquiler EVHA</option>
                    <option value="solo_alquiler">🔑 Solo Alquiler</option>
                </select>
            </div>

            <div class="filter-group">
                <label class="filter-label">📝 Estado de inscripción</label>
                <select id="regFilter" class="select-control" onchange="applyFiltersAndSort()">
                    <option value="all">Todos los estados</option>
                    <option value="abierta">🟢 Inscripción abierta</option>
                    <option value="proxima">🟡 Próxima apertura</option>
                    <option value="sin_plazo">⚪ Sin plazo publicado</option>
                    <option value="cerrado">🔴 Plazo cerrado</option>
                </select>
            </div>

            <div class="filter-group">
                <label class="filter-label">🏗️ Fase de la promoción</label>
                <select id="phaseFilter" class="select-control" onchange="applyFiltersAndSort()">
                    <option value="all">Todas las fases</option>
                    <option value="construccion">🏗️ En construcción</option>
                    <option value="adjudicada">📋 Adjudicada</option>
                    <option value="licitacion">📜 En licitación</option>
                    <option value="terminada">🔑 Terminada</option>
                    <option value="otra">🏛️ Otras / Plan VIVE</option>
                </select>
            </div>

            <div class="filter-group">
                <label class="filter-label">↕️ Ordenar por</label>
                <select id="sortOrder" class="select-control" onchange="applyFiltersAndSort()">
                    <option value="priority">⭐ Prioridad de inscripción</option>
                    <option value="units-desc">🏠 Más viviendas en venta</option>
                    <option value="total-units-desc">🏢 Más viviendas totales</option>
                    <option value="loc-asc">📍 Municipio (A - Z)</option>
                    <option value="date-desc">🕒 Más recientes primero</option>
                </select>
            </div>
        </div>
    </div>

    <div class="counter-bar">
        <div>Mostrando <span id="visibleCount">{total_promos}</span> de <span id="totalCount">{total_promos}</span> promociones en {province_label}</div>
        <div>Última actualización: {updated_at}</div>
    </div>

    <div class="grid" id="cardsGrid">
"""

    fallback_img = "https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=800&q=80"

    for idx, n in enumerate(notices):
        title = n.get("title") or ""
        loc = n.get("location") or ""
        promoter = n.get("promoter") or n.get("bedrooms") or "EVha / Plan VIVE"
        expediente = n.get("expediente") or ""
        phase = n.get("phase") or "PLAN VIVE"
        reg_status = n.get("registration_status") or "SIN PLAZO PUBLICADO"
        reg_detail = n.get("registration_detail") or ""
        reg_url = n.get("registration_url") or ""
        web_url = n.get("website_url") or ""
        pdf_url = n.get("pdf_url") or ""
        maps_url = n.get("maps_url") or ""
        sale_units = int(n.get("sale_units") or 0)
        rental_units = int(n.get("rental_units") or 0)
        created_at = str(n.get("created_at") or "")
        image_url = n.get("image_url") or ""
        final_img = image_url if image_url.startswith("http") else fallback_img

        # Clasificar inscripción y badge
        reg_upper = reg_status.upper()
        phase_upper = phase.upper()
        if "ABIERTA" in reg_upper:
            reg_key = "abierta"
            badge_class = "badge-open"
            badge_text = "🟢 INSCRIPCIÓN ABIERTA"
            banner_class = "open"
            banner_text = f"🟢 {reg_detail or 'Inscripción abierta'}"
        elif "PRÓXIMA" in reg_upper or "PROXIMA" in reg_upper:
            reg_key = "proxima"
            badge_class = "badge-upcoming"
            badge_text = "🟡 PRÓXIMA APERTURA"
            banner_class = "upcoming"
            banner_text = f"🟡 {reg_detail or 'Próxima apertura de inscripciones'}"
        elif "CERRAD" in reg_upper:
            reg_key = "cerrado"
            badge_class = "badge-closed"
            badge_text = "🔴 PLAZO CERRADO"
            banner_class = "closed"
            banner_text = f"🔴 {reg_detail or 'Cerrado el plazo de inscripción'}"
        else:
            reg_key = "sin_plazo"
            banner_class = "none"
            banner_text = "⚪ Pendiente de apertura de plazo de inscripción"
            if "CONSTRUCC" in phase_upper:
                badge_class = "badge-const"
                badge_text = "🏗️ EN CONSTRUCCIÓN"
            elif "ADJUDIC" in phase_upper:
                badge_class = "badge-adj"
                badge_text = "📋 ADJUDICADA"
            elif "LICITAC" in phase_upper:
                badge_class = "badge-lic"
                badge_text = "📜 EN LICITACIÓN"
            elif "TERMINAD" in phase_upper:
                badge_class = "badge-term"
                badge_text = "🔑 TERMINADA"
            else:
                badge_class = "badge-const"
                badge_text = f"🏛️ {phase_upper}"

        if "CONSTRUCC" in phase_upper:
            phase_key = "construccion"
        elif "ADJUDIC" in phase_upper:
            phase_key = "adjudicada"
        elif "LICITAC" in phase_upper:
            phase_key = "licitacion"
        elif "TERMINAD" in phase_upper:
            phase_key = "terminada"
        else:
            phase_key = "otra"

        search_blob = f"{title} {loc} {promoter} {expediente} {phase} {reg_status} {reg_detail}".lower()

        units_html = ""
        if sale_units > 0:
            units_html += f'<span class="unit-chip unit-sale">🏠 {sale_units} en VENTA</span>'
        if rental_units > 0:
            units_html += f'<span class="unit-chip unit-rent">🔑 {rental_units} alquiler EVHA</span>'
        if not units_html:
            units_html = '<span class="unit-chip unit-pending">⏳ Desglose pendiente de publicación</span>'

        total_units = sale_units + rental_units
        has_venta = "1" if sale_units > 0 else "0"
        has_alquiler = "1" if rental_units > 0 else "0"

        footer_buttons = []
        if reg_url:
            footer_buttons.append(
                f'<a href="{_esc(reg_url)}" target="_blank" rel="noopener noreferrer" class="btn-pill btn-cta">📝 Inscríbete ahora &rarr;</a>'
            )
        if web_url and web_url != reg_url:
            footer_buttons.append(
                f'<a href="{_esc(web_url)}" target="_blank" rel="noopener noreferrer" class="btn-pill btn-secondary">🌐 Web promotor</a>'
            )
        if pdf_url:
            footer_buttons.append(
                f'<a href="{_esc(pdf_url)}" target="_blank" rel="noopener noreferrer" class="btn-pill btn-secondary">📄 Ver PDF / Anuncio</a>'
            )
        if maps_url:
            footer_buttons.append(
                f'<a href="{_esc(maps_url)}" target="_blank" rel="noopener noreferrer" class="btn-pill btn-secondary">🗺️ Mapa</a>'
            )
        if not footer_buttons:
            footer_buttons.append(
                f'<a href="{_esc(EVHA_PLAN_VIVE_INDEX_URL)}" target="_blank" rel="noopener noreferrer" class="btn-pill btn-secondary">🏛️ Ver en EVha Plan VIVE</a>'
            )

        html_content += f"""
        <div class="card"
             data-priority="{_registration_priority(reg_status)}"
             data-units="{sale_units}"
             data-total-units="{total_units}"
             data-has-venta="{has_venta}"
             data-has-alquiler="{has_alquiler}"
             data-loc="{_esc(loc.lower())}"
             data-date="{_esc(created_at)}"
             data-reg="{reg_key}"
             data-phase="{phase_key}"
             data-search="{_esc(search_blob)}">
            <div class="card-image-wrap">
                <img src="{_esc(final_img)}" alt="{_esc(title)}" loading="lazy" onerror="this.src='{fallback_img}'">
                <div class="badge-status {badge_class}">{_esc(badge_text)}</div>
                <div class="phase-tag">{_esc(phase)}</div>
            </div>

            <div class="card-body">
                <div class="top-meta">
                    <span class="location-tag">📍 {_esc(loc)}</span>
                    <span class="exp-code">#{_esc(expediente or 'PLAN-VIVE')}</span>
                </div>
                <h3 class="card-title">{_esc(title)}</h3>
                <div class="promoter-line">🏢 {_esc(promoter)}</div>

                <div class="units-box">
                    {units_html}
                </div>

                <div class="reg-banner {banner_class}">
                    {_esc(banner_text)}
                </div>
            </div>

            <div class="card-footer">
                {''.join(footer_buttons)}
            </div>
        </div>
"""

    html_content += """
    </div>

    <footer>
        Monitor Exclusivo EVha Plan VIVE (Generalitat Valenciana) &bull; Datos obtenidos directamente del buscador oficial de vivienda protegida
    </footer>
</div>

<script>
function applyFiltersAndSort() {
    const searchInput = document.getElementById('searchInput').value.toLowerCase();
    const modalityFilter = document.getElementById('modalityFilter').value;
    const regFilter = document.getElementById('regFilter').value;
    const phaseFilter = document.getElementById('phaseFilter').value;
    const sortOrder = document.getElementById('sortOrder').value;

    const grid = document.getElementById('cardsGrid');
    const cards = Array.from(grid.children);
    let visibleCount = 0;

    cards.forEach(card => {
        const textMatch = card.getAttribute('data-search').includes(searchInput);
        const hasVenta = card.getAttribute('data-has-venta') === '1';
        const hasAlquiler = card.getAttribute('data-has-alquiler') === '1';
        const modalityMatch = (modalityFilter === 'all') ||
            (modalityFilter === 'venta' && hasVenta) ||
            (modalityFilter === 'alquiler' && hasAlquiler) ||
            (modalityFilter === 'solo_alquiler' && !hasVenta && hasAlquiler);
        const regMatch = (regFilter === 'all') || (card.getAttribute('data-reg') === regFilter);
        const phaseMatch = (phaseFilter === 'all') || (card.getAttribute('data-phase') === phaseFilter);

        if (textMatch && modalityMatch && regMatch && phaseMatch) {
            card.style.display = "flex";
            visibleCount++;
        } else {
            card.style.display = "none";
        }
    });

    document.getElementById('visibleCount').innerText = visibleCount;

    cards.sort((a, b) => {
        if (sortOrder === 'priority') {
            const pDiff = parseInt(a.getAttribute('data-priority')) - parseInt(b.getAttribute('data-priority'));
            if (pDiff !== 0) return pDiff;
            const vDiff = parseInt(b.getAttribute('data-has-venta')) - parseInt(a.getAttribute('data-has-venta'));
            if (vDiff !== 0) return vDiff;
            return parseInt(b.getAttribute('data-total-units')) - parseInt(a.getAttribute('data-total-units'));
        } else if (sortOrder === 'units-desc') {
            return parseInt(b.getAttribute('data-units')) - parseInt(a.getAttribute('data-units'));
        } else if (sortOrder === 'total-units-desc') {
            return parseInt(b.getAttribute('data-total-units')) - parseInt(a.getAttribute('data-total-units'));
        } else if (sortOrder === 'loc-asc') {
            return a.getAttribute('data-loc').localeCompare(b.getAttribute('data-loc'), 'es');
        } else if (sortOrder === 'date-desc') {
            return b.getAttribute('data-date').localeCompare(a.getAttribute('data-date'));
        }
        return 0;
    });

    cards.forEach(card => grid.appendChild(card));
}

window.onload = function() {
    applyFiltersAndSort();
};
</script>
</body>
</html>
"""

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"✅ Informe HTML Plan VIVE actualizado en: {file_path} ({total_promos} promociones)")

    if auto_open:
        webbrowser.open(file_path.as_uri())

    return str(file_path)


if __name__ == "__main__":
    generate_html_report(auto_open=False)

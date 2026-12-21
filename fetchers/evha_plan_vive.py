import logging
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from config import (
    EVHA_BUSCADOR_URL,
    EVHA_INCLUDE_LICITACION,
    EVHA_MODALIDAD,
    EVHA_PROVINCE_CODE,
    EVHA_PROVINCE_NAME,
)
from fetchers.base import BaseFetcher, NoticeItem

logger = logging.getLogger(__name__)

# Fases oficiales del Plan VIVE en buscador_viv.php?fase=...
PHASE_ENDPOINTS: List[Tuple[str, str]] = [
    ("CO", "EN CONSTRUCCIÓN"),
    ("TE", "TERMINADA"),
    ("SA", "ADJUDICADA"),
    ("SL", "EN LICITACIÓN"),
]

DEFAULT_FALLBACK_IMAGE = (
    "https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?auto=format&fit=crop&w=800&q=80"
)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _extract_maps_url_from_iframe(iframe_src: str) -> str:
    if not iframe_src:
        return ""
    parsed = urlparse(iframe_src)
    qs = parse_qs(parsed.query)
    if "q" in qs and qs["q"]:
        return f"https://www.google.com/maps?q={qs['q'][0]}"
    return iframe_src


class EVhaPlanViveFetcher(BaseFetcher):
    """
    Extractor oficial y exclusivo del Buscador de Viviendas del Plan VIVE (EVha):
    https://www.evha.es/PLAN-VIVE/castellano/index.php#buscador_viv
    (endpoint real de resultados: buscador_viv.php).

    Consulta todas las fases configuradas (En licitación, Adjudicadas,
    En construcción y Terminadas) más una consulta de respaldo al formulario
    del buscador, deduplica por número de expediente oficial y extrae:
    municipio, provincia, promotor, dirección, viviendas en venta/alquiler,
    fase, estado/fecha/enlace de inscripción, web del promotor, PDF y mapa.
    """

    name = "EVha Plan VIVE (Buscador Oficial)"
    source_label = "EVha Plan VIVE"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "es-ES,es;q=0.9",
    }

    def __init__(
        self,
        province_code: str = EVHA_PROVINCE_CODE,
        province_name: str = EVHA_PROVINCE_NAME,
        modalidad: str = EVHA_MODALIDAD,
        include_licitacion: bool = EVHA_INCLUDE_LICITACION,
    ):
        self.province_code = province_code
        self.province_name = province_name.upper() if province_name else ""
        self.modalidad = modalidad.lower() if modalidad else "todas"
        self.include_licitacion = include_licitacion

    def fetch(self) -> List[NoticeItem]:
        session = requests.Session()
        session.headers.update(self.HEADERS)

        items_by_exp: Dict[str, NoticeItem] = {}
        successful_requests = 0

        # 1. Consultar cada fase oficial para conocer con exactitud la fase de cada expediente
        for fase_code, fase_label in PHASE_ENDPOINTS:
            if fase_code == "SL" and not self.include_licitacion:
                continue

            url = f"{EVHA_BUSCADOR_URL}?fase={fase_code}"
            try:
                resp = session.get(url, timeout=20)
                resp.raise_for_status()
                successful_requests += 1
                parsed_items = self._parse_cards_html(resp.text, default_phase=fase_label)
                for item in parsed_items:
                    key = item.expediente or item.raw_identifier
                    if key and key not in items_by_exp:
                        items_by_exp[key] = item
                logger.info(
                    f"  [EVha Plan VIVE · {fase_label}] {len(parsed_items)} promociones coincidentes"
                )
            except Exception as e:
                logger.error(f"Error consultando EVha Plan VIVE fase={fase_code}: {e}")

        # 2. Consulta de respaldo vía POST al formulario del buscador (por si algún expediente
        #    aún no está asignado a ninguna de las 4 fases de los contadores)
        post_payload = {
            "provincia": self.province_code,
            "municipio": "",
            "modalidad": self.modalidad if self.modalidad in ("venta", "alquiler") else "",
        }
        try:
            resp = session.post(EVHA_BUSCADOR_URL, data=post_payload, timeout=20)
            resp.raise_for_status()
            successful_requests += 1
            parsed_items = self._parse_cards_html(resp.text, default_phase="PLAN VIVE")
            added_fallback = 0
            for item in parsed_items:
                key = item.expediente or item.raw_identifier
                if key and key not in items_by_exp:
                    items_by_exp[key] = item
                    added_fallback += 1
            if added_fallback:
                logger.info(
                    f"  [EVha Plan VIVE · Buscador POST] +{added_fallback} promociones adicionales"
                )
        except Exception as e:
            logger.error(f"Error consultando EVha Plan VIVE (POST buscador): {e}")

        if successful_requests == 0:
            raise RuntimeError(
                "No se pudo conectar con ninguna vista del buscador oficial de EVha Plan VIVE."
            )

        return list(items_by_exp.values())

    def _parse_cards_html(self, html: str, default_phase: str) -> List[NoticeItem]:
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select("div.card.card-proyecto")
        results: List[NoticeItem] = []

        for card in cards:
            item = self._parse_single_card(card, default_phase=default_phase)
            if item is not None:
                results.append(item)

        return results

    def _parse_single_card(self, card: Tag, default_phase: str) -> Optional[NoticeItem]:
        # 1. Municipio y Provincia desde <h5 class="card-title">
        title_el = card.select_one("h5.card-title")
        if not title_el:
            return None

        raw_heading = _clean_text(title_el.get_text(" ", strip=True))
        m_loc = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", raw_heading)
        if m_loc:
            municipio = _clean_text(m_loc.group(1))
            provincia = _clean_text(m_loc.group(2)).upper()
        else:
            municipio = raw_heading
            provincia = ""

        # Filtrar por provincia configurada (por defecto VALENCIA)
        if self.province_name and provincia and provincia != self.province_name:
            return None

        # 2. Disponibilidad (viviendas en VENTA / en ALQUILER)
        sale_units = 0
        rental_units = 0
        disp_box = card.select_one("div.disponibilidad-box")
        if disp_box:
            disp_text = _clean_text(disp_box.get_text(" ", strip=True))
            m_venta = re.search(r"(\d+)\s+en\s+VENTA\b", disp_text, re.IGNORECASE)
            if m_venta:
                sale_units = int(m_venta.group(1))
            m_alq = re.search(r"(\d+)\s+en\s+ALQUILER(?:\s+EVHA)?\b", disp_text, re.IGNORECASE)
            if m_alq:
                rental_units = int(m_alq.group(1))

        # Filtrar por modalidad configurada
        if self.modalidad == "venta" and sale_units <= 0:
            return None
        if self.modalidad == "alquiler" and rental_units <= 0:
            return None

        # 3. Expediente oficial (identificador único e inmutable)
        expediente = ""
        exp_el = card.select_one('p[title="Expediente"]')
        if exp_el:
            expediente = _clean_text(exp_el.get_text(" ", strip=True)).lstrip("#").strip()

        # 4. Promotor y Dirección
        promoter = ""
        building_icon = card.select_one("i.fa-building")
        if building_icon and building_icon.parent:
            strong = building_icon.parent.find("strong")
            if strong:
                promoter = _clean_text(strong.get_text(" ", strip=True))
        if not promoter:
            promoter = (
                "Pendiente de adjudicación (En licitación)"
                if default_phase == "EN LICITACIÓN"
                else "EVha / Plan VIVE"
            )

        address = ""
        addr_icon = card.select_one("i.fa-map-marker-alt")
        if addr_icon and addr_icon.parent:
            strong = addr_icon.parent.find("strong")
            if strong:
                address = _clean_text(strong.get_text(" ", strip=True))

        # 5. Imagen (render de la promoción si existe) y Google Maps
        image_url = DEFAULT_FALLBACK_IMAGE
        img_el = card.select_one(".card-image-wrapper img.card-img-top")
        if img_el and img_el.get("src"):
            image_url = urljoin(EVHA_BUSCADOR_URL, img_el["src"].strip())

        maps_url = ""
        map_link = card.select_one('.card-footer a[href*="google.com/maps"]')
        if map_link and map_link.get("href"):
            maps_url = map_link["href"].strip()
        else:
            iframe = card.select_one(".card-image-wrapper iframe[src*='maps.google.com']")
            if iframe and iframe.get("src"):
                maps_url = _extract_maps_url_from_iframe(iframe["src"].strip())

        # 6. Sitio web del promotor y PDF (Más información / Ver anuncio)
        website_url = ""
        globe_icon = card.select_one("i.fa-globe")
        if globe_icon and globe_icon.parent:
            a_web = globe_icon.parent.find("a", href=True)
            if a_web:
                website_url = urljoin(EVHA_BUSCADOR_URL, a_web["href"].strip())

        pdf_url = ""
        for a_tag in card.select(".card-footer a[href]"):
            href = a_tag["href"].strip()
            if href.lower().endswith(".pdf"):
                pdf_url = urljoin(EVHA_BUSCADOR_URL, href)
                break

        # 7. Estado, fecha y enlace de Inscripción
        reg_status, reg_detail, reg_url = self._parse_registration(card)

        # 8. Componer campos legibles del NoticeItem
        units_parts = []
        if sale_units > 0:
            units_parts.append(f"{sale_units} en VENTA")
        if rental_units > 0:
            units_parts.append(f"{rental_units} en ALQUILER EVHA")
        units_str = " · ".join(units_parts) if units_parts else "Consultar"

        location_str = f"{municipio} ({provincia})" if provincia else municipio
        if address:
            title_str = f"{municipio} — {address}"
        elif expediente:
            title_str = f"{municipio} ({expediente})"
        else:
            title_str = municipio

        # Estado principal visible en tarjetas/insignias
        if reg_status in ("INSCRIPCIÓN ABIERTA", "PRÓXIMA APERTURA", "PLAZO CERRADO"):
            primary_status = reg_status
        else:
            primary_status = default_phase

        # Mejor enlace directo disponible para esta promoción
        default_search_url = (
            f"{EVHA_BUSCADOR_URL}?provincia={self.province_code}&modalidad={self.modalidad}"
            if self.province_code
            else EVHA_BUSCADOR_URL
        )
        primary_url = reg_url or website_url or pdf_url or maps_url or default_search_url

        desc_parts = [f"Fase: {default_phase}", f"Promotor: {promoter}"]
        if expediente:
            desc_parts.append(f"Expediente: {expediente}")
        if reg_detail:
            desc_parts.append(f"Inscripción: {reg_detail}")

        raw_id = expediente or f"{municipio}|{address}|{promoter}"

        return NoticeItem(
            title=title_str,
            url=primary_url,
            source=self.source_label,
            location=location_str,
            price=0.0,
            notice_type=f"Plan VIVE · {default_phase}",
            description=" | ".join(desc_parts),
            raw_identifier=raw_id,
            image_url=image_url,
            units=units_str,
            bedrooms=promoter,
            size_m2=f"Exp. {expediente}" if expediente else "Plan VIVE",
            status=primary_status,
            expediente=expediente,
            promoter=promoter,
            address=address,
            phase=default_phase,
            registration_status=reg_status,
            registration_detail=reg_detail,
            registration_url=reg_url,
            pdf_url=pdf_url,
            maps_url=maps_url,
            website_url=website_url,
            sale_units=sale_units,
            rental_units=rental_units,
        )

    def _parse_registration(self, card: Tag) -> Tuple[str, str, str]:
        """Extrae (registration_status, registration_detail, registration_url) de la tarjeta."""
        btn = card.select_one(".btn-inscripcion")
        if not btn:
            return "SIN PLAZO PUBLICADO", "", ""

        title_el = btn.select_one(".inscripcion-title")
        date_el = btn.select_one(".inscripcion-date")
        badge_el = btn.select_one(".badge-solo-venta")

        reg_title = _clean_text(title_el.get_text(" ", strip=True)) if title_el else _clean_text(btn.get_text(" ", strip=True))
        reg_date = _clean_text(date_el.get_text(" ", strip=True)) if date_el else ""
        reg_badge = _clean_text(badge_el.get_text(" ", strip=True)) if badge_el else ""

        reg_url = ""
        if btn.name == "a" and btn.get("href"):
            reg_url = urljoin(EVHA_BUSCADOR_URL, btn["href"].strip())

        title_upper = reg_title.upper()
        if reg_url:
            reg_status = "INSCRIPCIÓN ABIERTA"
        elif "APERTURA" in title_upper or "PRÓXIM" in title_upper or "PROXIM" in title_upper:
            reg_status = "PRÓXIMA APERTURA"
        elif "CERRAD" in title_upper:
            reg_status = "PLAZO CERRADO"
        else:
            reg_status = "SIN PLAZO PUBLICADO"

        detail_parts = []
        if reg_title:
            detail_parts.append(reg_title)
        if reg_badge:
            detail_parts.append(f"({reg_badge})")
        if reg_date:
            detail_parts.append(f"— {reg_date}")
        reg_detail = " ".join(detail_parts).strip()

        return reg_status, reg_detail, reg_url

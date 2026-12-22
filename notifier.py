import html
import logging
import os
import subprocess
import requests

from config import BASE_DIR, EVHA_PLAN_VIVE_INDEX_URL, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
from fetchers.base import NoticeItem

logger = logging.getLogger(__name__)

REPO_SLUG = "luisangel994/Programa_Vivienda"
DEFAULT_DASHBOARD_URL = f"https://raw.githack.com/{REPO_SLUG}/main/report.html"


def get_dashboard_url() -> str:
    """
    Devuelve la URL del catálogo HTML evitando la caché obsoleta de raw.githack.com/main
    usando DASHBOARD_URL (si está definida) o el hash del commit actual en Git.
    """
    env_url = os.getenv("DASHBOARD_URL", "").strip()
    if env_url:
        return env_url

    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(BASE_DIR),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        if sha:
            return f"https://raw.githack.com/{REPO_SLUG}/{sha}/report.html"
    except Exception:
        pass

    return DEFAULT_DASHBOARD_URL


DASHBOARD_URL = DEFAULT_DASHBOARD_URL


def _esc(text: str) -> str:
    return html.escape(str(text or ""), quote=True)


def _format_links_block(item: NoticeItem) -> str:
    links = []
    if item.registration_url:
        links.append(f"📝 <b><a href='{_esc(item.registration_url)}'>IR A INSCRIPCIÓN</a></b>")
    if item.website_url and item.website_url != item.registration_url:
        links.append(f"🌐 <a href='{_esc(item.website_url)}'>Web del promotor</a>")
    if item.pdf_url:
        links.append(f"📄 <a href='{_esc(item.pdf_url)}'>Ver PDF / Anuncio</a>")
    if item.maps_url:
        links.append(f"🗺️ <a href='{_esc(item.maps_url)}'>Ver ubicación en mapa</a>")
    links.append(f"🏛️ <a href='{_esc(EVHA_PLAN_VIVE_INDEX_URL)}'>Buscador Oficial EVha Plan VIVE</a>")
    links.append(f"📊 <a href='{_esc(get_dashboard_url())}'>Ver Catálogo HTML Completo</a>")
    return "\n".join(links)


def _reg_emoji(status: str) -> str:
    s = (status or "").upper()
    if "ABIERTA" in s:
        return "🟢"
    if "PRÓXIMA" in s or "PROXIMA" in s:
        return "🟡"
    if "CERRADO" in s:
        return "🔴"
    return "⚪"


class TelegramNotifier:
    """
    Cliente para enviar notificaciones formateadas al Bot de Telegram
    para promociones y cambios de inscripción del Plan VIVE (EVha).
    """

    def __init__(self, token: str = None, chat_id: str = None):
        self.token = token or TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or TELEGRAM_CHAT_ID
        self.api_url = f"https://api.telegram.org/bot{self.token}/sendMessage" if self.token else ""

    def is_configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def send_message(self, text: str) -> bool:
        """Envía un mensaje de texto formateado en HTML a uno o varios Chat IDs de Telegram."""
        if not self.is_configured():
            logger.warning("Telegram Bot no configurado. Omitiendo envío (TOKEN o CHAT_ID faltantes en .env).")
            return False

        target_chat_ids = [cid.strip() for cid in str(self.chat_id).split(",") if cid.strip()]
        overall_success = True

        for cid in target_chat_ids:
            payload = {
                "chat_id": cid,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }

            try:
                resp = requests.post(self.api_url, json=payload, timeout=10)
                if resp.status_code == 200 and resp.json().get("ok"):
                    logger.info(f"Mensaje enviado correctamente a Telegram (Chat ID: {cid}).")
                else:
                    logger.error(f"Error al enviar mensaje a Telegram ({cid}): {resp.status_code} - {resp.text}")
                    overall_success = False
            except Exception as e:
                logger.error(f"Excepción al conectar con la API de Telegram ({cid}): {e}")
                overall_success = False

        return overall_success

    def notify_item(self, item: NoticeItem) -> bool:
        """Envía alerta de nueva promoción detectada en EVha Plan VIVE."""
        reg_icon = _reg_emoji(item.registration_status)
        reg_line = (
            f"{reg_icon} <b>Inscripción:</b> {_esc(item.registration_status)}"
            + (f"\n   <i>{_esc(item.registration_detail)}</i>" if item.registration_detail else "")
        )

        msg = (
            f"🚨 <b>¡NUEVA PROMOCIÓN PLAN VIVE (VALENCIA · COMPRA)!</b>\n\n"
            f"🏠 <b>{_esc(item.title)}</b>\n"
            f"📍 <b>Ubicación:</b> {_esc(item.location)}\n"
            f"🏢 <b>Promotor:</b> {_esc(item.promoter)}\n"
            f"🏗️ <b>Fase:</b> {_esc(item.phase)}\n"
            f"🔑 <b>Viviendas:</b> {_esc(item.units)}\n"
            f"🆔 <b>Expediente:</b> <code>{_esc(item.expediente)}</code>\n"
            f"{reg_line}\n\n"
            f"{_format_links_block(item)}"
        )
        return self.send_message(msg)

    def notify_registration_update(
        self,
        item: NoticeItem,
        prev_status: str,
        prev_detail: str = "",
    ) -> bool:
        """Envía alerta prioritaria cuando cambia el estado o fecha de inscripción de una promoción."""
        reg_icon = _reg_emoji(item.registration_status)
        if item.registration_status == "INSCRIPCIÓN ABIERTA":
            header = "🟢 <b>¡INSCRIPCIÓN ABIERTA — PLAN VIVE VALENCIA!</b>"
        elif item.registration_status == "PRÓXIMA APERTURA":
            header = "🟡 <b>¡PRÓXIMA APERTURA DE INSCRIPCIONES — PLAN VIVE!</b>"
        elif item.registration_status == "PLAZO CERRADO":
            header = "🔴 <b>PLAZO DE INSCRIPCIÓN CERRADO — PLAN VIVE</b>"
        else:
            header = "🔔 <b>ACTUALIZACIÓN DE INSCRIPCIÓN — PLAN VIVE</b>"

        prev_summary = prev_status or "SIN PLAZO PUBLICADO"
        if prev_detail:
            prev_summary += f" ({prev_detail})"

        curr_summary = item.registration_status
        if item.registration_detail:
            curr_summary += f" — {item.registration_detail}"

        msg = (
            f"{header}\n\n"
            f"🏠 <b>{_esc(item.title)}</b>\n"
            f"📍 <b>Ubicación:</b> {_esc(item.location)}\n"
            f"🏢 <b>Promotor:</b> {_esc(item.promoter)}\n"
            f"🔑 <b>Viviendas:</b> {_esc(item.units)}\n"
            f"🆔 <b>Expediente:</b> <code>{_esc(item.expediente)}</code>\n\n"
            f"↩️ <b>Antes:</b> {_esc(prev_summary)}\n"
            f"{reg_icon} <b>Ahora:</b> <b>{_esc(curr_summary)}</b>\n\n"
            f"{_format_links_block(item)}"
        )
        return self.send_message(msg)

    def notify_phase_update(self, item: NoticeItem, prev_phase: str) -> bool:
        """Envía alerta cuando una promoción avanza de fase (ej. Licitación -> Adjudicada -> Construcción)."""
        msg = (
            f"🏗️ <b>¡CAMBIO DE FASE — PLAN VIVE VALENCIA!</b>\n\n"
            f"🏠 <b>{_esc(item.title)}</b>\n"
            f"📍 <b>Ubicación:</b> {_esc(item.location)}\n"
            f"🏢 <b>Promotor:</b> {_esc(item.promoter)}\n"
            f"🔑 <b>Viviendas:</b> {_esc(item.units)}\n"
            f"🆔 <b>Expediente:</b> <code>{_esc(item.expediente)}</code>\n\n"
            f"↩️ <b>Fase anterior:</b> {_esc(prev_phase)}\n"
            f"➡️ <b>Fase actual:</b> <b>{_esc(item.phase)}</b>\n\n"
            f"{_format_links_block(item)}"
        )
        return self.send_message(msg)

    def send_test_notification(self) -> bool:
        """Envía un mensaje de prueba para validar que el token y el chat_id son correctos."""
        msg = (
            "✅ <b>¡Bot Plan VIVE Valencia Configurado Correctamente!</b>\n\n"
            "El monitor rastrea exclusivamente el buscador oficial de <b>EVha Plan VIVE</b> "
            "(Provincia de Valencia · Compra · todas las fases) y avisará ante nuevas promociones "
            "o cambios en los plazos de inscripción."
        )
        return self.send_message(msg)

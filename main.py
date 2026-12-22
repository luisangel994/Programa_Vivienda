import argparse
import logging
import sys
import time
from typing import List, Tuple

from config import (
    EVHA_INCLUDE_LICITACION,
    EVHA_MODALIDAD,
    EVHA_NOTIFY_MODALIDAD,
    EVHA_PLAN_VIVE_INDEX_URL,
    EVHA_PROVINCE_NAME,
    LOOP_INTERVAL_SECONDS,
)
from database import (
    generate_notice_id,
    get_notice,
    get_notices_full,
    init_db,
    purge_other_sources,
    save_notice,
    sync_active_status,
)
from fetchers.base import NoticeItem
from fetchers.evha_plan_vive import EVhaPlanViveFetcher
from filter_engine import FilterEngine
from notifier import TelegramNotifier, get_dashboard_url

# Forzar codificación UTF-8 en consolas Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Configuración de Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("ValenciaViviendaMain")


def should_notify_item(item: NoticeItem) -> bool:
    """Determina si una promoción cumple el filtro de modalidad para enviar alerta por Telegram."""
    if EVHA_NOTIFY_MODALIDAD == "venta":
        return item.sale_units > 0
    if EVHA_NOTIFY_MODALIDAD == "alquiler":
        return item.rental_units > 0
    return True


def run_pipeline(send_notifications: bool = True) -> Tuple[int, int]:
    """
    Ejecuta el pipeline exclusivo de EVha Plan VIVE:
    extracción -> filtrado -> detección de nuevas promociones y cambios de inscripción -> notificación.
    Devuelve (new_notices_count, updated_registrations_count).
    """
    logger.info("=== INICIANDO MONITOR EVha PLAN VIVE (BUSCADOR OFICIAL) ===")
    logger.info(
        f"Fuente exclusiva: {EVHA_PLAN_VIVE_INDEX_URL} | "
        f"Provincia: {EVHA_PROVINCE_NAME or 'TODAS'} | "
        f"Catálogo: {EVHA_MODALIDAD.upper()} | "
        f"Alertas Telegram: {EVHA_NOTIFY_MODALIDAD.upper()} | "
        f"Incluir licitación: {'SÍ' if EVHA_INCLUDE_LICITACION else 'NO'}"
    )

    # 1. Extractor único: Buscador oficial EVha Plan VIVE
    fetcher = EVhaPlanViveFetcher()

    all_raw_items: List[NoticeItem] = []
    fetch_succeeded = False

    logger.info(f"Ejecutando extractor: {fetcher.name}...")
    try:
        all_raw_items = fetcher.fetch()
        fetch_succeeded = True
        logger.info(f"  -> Encontradas {len(all_raw_items)} promociones en {fetcher.name}")
    except Exception as e:
        logger.error(f"Error procesando {fetcher.name}: {e}")

    if not fetch_succeeded:
        logger.error("Rastreo abortado por error de conexión; se mantiene intacto el estado actual de la DB.")
        return 0, 0

    # 2. Filtrado de seguridad según configuración
    filter_engine = FilterEngine()
    filtered_items = filter_engine.filter_items(all_raw_items)
    logger.info(f"Total promociones válidas tras filtrado: {len(filtered_items)}")

    # 3. Limpiar registros heredados de otras fuentes antiguas (si existen)
    purged = purge_other_sources(allowed_source=fetcher.source_label)
    if purged > 0:
        logger.info(f"Limpiados {purged} registros antiguos de otras fuentes en housing.db.")

    # 4. Deduplicación, detección de cambios de inscripción y notificación
    notifier = TelegramNotifier()
    if send_notifications and not notifier.is_configured():
        logger.warning("⚠️  Telegram Bot no está configurado en el archivo .env.")
        logger.warning("   Configura TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID para recibir alertas.")

    new_notices_count = 0
    updated_registrations_count = 0

    for item in filtered_items:
        notice_id = generate_notice_id(item.source, item.raw_identifier or item.url)
        existing = get_notice(notice_id)

        if existing is None:
            logger.info(
                f"🚨 ¡NUEVA PROMOCIÓN PLAN VIVE! [{item.expediente}] {item.title} "
                f"| {item.phase} | {item.units} | {item.registration_status}"
            )
            notified_success = False
            if send_notifications and notifier.is_configured() and should_notify_item(item):
                notified_success = notifier.notify_item(item)

            save_notice(
                notice_id=notice_id,
                url=item.url,
                title=item.title,
                source=item.source,
                location=item.location,
                price=item.price,
                notice_type=item.notice_type,
                notified=notified_success,
                image_url=item.image_url,
                units=item.units,
                bedrooms=item.bedrooms,
                size_m2=item.size_m2,
                status=item.status,
                expediente=item.expediente,
                promoter=item.promoter,
                address=item.address,
                phase=item.phase,
                registration_status=item.registration_status,
                registration_detail=item.registration_detail,
                registration_url=item.registration_url,
                pdf_url=item.pdf_url,
                maps_url=item.maps_url,
                website_url=item.website_url,
                description=item.description,
                sale_units=item.sale_units,
                rental_units=item.rental_units,
            )
            new_notices_count += 1
        else:
            prev_reg = (
                existing.get("registration_status") or "SIN PLAZO PUBLICADO",
                existing.get("registration_detail") or "",
                existing.get("registration_url") or "",
            )
            curr_reg = (
                item.registration_status,
                item.registration_detail,
                item.registration_url,
            )
            prev_phase = (existing.get("phase") or "").strip()
            prev_sale_units = int(existing.get("sale_units") or 0)

            notified_update = False
            if prev_reg != curr_reg:
                logger.info(
                    f"🔔 ¡CAMBIO EN INSCRIPCIÓN! [{item.expediente}] {item.title}: "
                    f"'{prev_reg[0]}' -> '{curr_reg[0]}' ({curr_reg[1]})"
                )
                if send_notifications and notifier.is_configured() and should_notify_item(item):
                    notified_update = notifier.notify_registration_update(
                        item=item,
                        prev_status=prev_reg[0],
                        prev_detail=prev_reg[1],
                    )
                updated_registrations_count += 1
            elif prev_sale_units == 0 and item.sale_units > 0:
                logger.info(
                    f"🚨 ¡NUEVAS VIVIENDAS EN VENTA PUBLICADAS! [{item.expediente}] {item.title}: {item.units}"
                )
                if send_notifications and notifier.is_configured() and should_notify_item(item):
                    notified_update = notifier.notify_item(item)
                updated_registrations_count += 1
            elif prev_phase and item.phase and prev_phase != item.phase:
                logger.info(
                    f"🏗️ ¡CAMBIO DE FASE! [{item.expediente}] {item.title}: "
                    f"'{prev_phase}' -> '{item.phase}'"
                )
                if send_notifications and notifier.is_configured() and should_notify_item(item):
                    notified_update = notifier.notify_phase_update(item=item, prev_phase=prev_phase)
                updated_registrations_count += 1

            # Actualizar siempre metadatos, fase y last_seen preservando created_at
            save_notice(
                notice_id=notice_id,
                url=item.url,
                title=item.title,
                source=item.source,
                location=item.location,
                price=item.price,
                notice_type=item.notice_type,
                notified=notified_update,
                image_url=item.image_url,
                units=item.units,
                bedrooms=item.bedrooms,
                size_m2=item.size_m2,
                status=item.status,
                expediente=item.expediente,
                promoter=item.promoter,
                address=item.address,
                phase=item.phase,
                registration_status=item.registration_status,
                registration_detail=item.registration_detail,
                registration_url=item.registration_url,
                pdf_url=item.pdf_url,
                maps_url=item.maps_url,
                website_url=item.website_url,
                description=item.description,
                sale_units=item.sale_units,
                rental_units=item.rental_units,
            )

    # 5. Sincronizar estado de promociones activas vs retiradas
    current_run_ids = {
        generate_notice_id(item.source, item.raw_identifier or item.url) for item in filtered_items
    }
    sync_active_status(current_run_ids)

    logger.info(
        f"=== PIPELINE COMPLETADO. Nuevas promociones: {new_notices_count} | "
        f"Cambios de inscripción: {updated_registrations_count} ==="
    )
    return new_notices_count, updated_registrations_count


def main():
    parser = argparse.ArgumentParser(
        description="Bot de Monitorización Exclusivo del Buscador EVha Plan VIVE (Valencia · Compra)"
    )
    parser.add_argument("--once", action="store_true", help="Ejecutar una sola vez y salir (por defecto)")
    parser.add_argument("--loop", action="store_true", help="Ejecutar en bucle continuo según CHECK_INTERVAL_SECONDS")
    parser.add_argument("--test-telegram", action="store_true", help="Enviar un mensaje de prueba al bot de Telegram")
    parser.add_argument("--list", action="store_true", help="Listar promociones activas guardadas en la base de datos")
    parser.add_argument("--html", action="store_true", help="Generar informe HTML interactivo y abrirlo en el navegador")
    parser.add_argument("--notify-summary", action="store_true", help="Enviar un resumen de ejecución a Telegram")
    parser.add_argument("--only-summary", action="store_true", help="Enviar solo el resumen actual de la DB a Telegram sin volver a rastrear")
    parser.add_argument("--no-notify", action="store_true", help="Actualizar la base de datos sin enviar alertas a Telegram")

    args = parser.parse_args()

    # Inicializar Base de Datos SQLite
    init_db()

    if args.html:
        from export_html import generate_html_report

        if not get_notices_full(limit=1, only_active=True):
            logger.info("Base de datos sin promociones activas. Ejecutando rastreo inicial...")
            run_pipeline(send_notifications=not args.no_notify)
        generate_html_report(auto_open=True)
        return

    if args.test_telegram:
        notifier = TelegramNotifier()
        if not notifier.is_configured():
            print("ERROR: Telegram no configurado. Revisa tu archivo .env (TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID).")
            sys.exit(1)
        print("Enviando mensaje de prueba a Telegram...")
        dashboard_url = get_dashboard_url()
        test_msg = (
            f"<b>🤖 Prueba de Conexión: Bot EVha Plan VIVE (Valencia)</b>\n\n"
            f"¡El sistema de alertas está conectado y monitorizando exclusivamente el buscador oficial "
            f"del Plan VIVE (Provincia de Valencia)!\n\n"
            f"🏛️ <a href='{EVHA_PLAN_VIVE_INDEX_URL}'>Buscador Oficial EVha Plan VIVE</a>\n"
            f"🌐 <b><a href='{dashboard_url}'>VER CATÁLOGO DE VIVIENDAS (WEB HTML)</a></b>"
        )
        if notifier.send_message(test_msg):
            print("¡Mensaje enviado con éxito! Revisa tu Telegram.")
        else:
            print("Error al enviar el mensaje de prueba. Revisa el log.")
        return

    if args.list:
        notices = get_notices_full(limit=100, only_active=True)
        print(f"\n--- PROMOCIONES ACTIVAS EVha PLAN VIVE EN DB ({len(notices)}) ---")
        for n in notices:
            exp = n.get("expediente") or "-"
            phase = n.get("phase") or "-"
            reg = n.get("registration_status") or "SIN PLAZO PUBLICADO"
            reg_det = n.get("registration_detail") or ""
            print(
                f"[{exp}] {n['title']} | {phase} | {n['units']} | "
                f"Inscripción: {reg}" + (f" ({reg_det})" if reg_det else "")
            )
            print(f"   Promotor: {n.get('promoter') or '-'} | URL: {n['url']}\n")
        return

    def send_summary(new_count: int = 0, updated_count: int = 0):
        active_notices = get_notices_full(limit=300, only_active=True)
        total_active = len(active_notices)
        sale_promos = [n for n in active_notices if int(n.get("sale_units") or 0) > 0]
        open_count = sum(1 for n in active_notices if n.get("registration_status") == "INSCRIPCIÓN ABIERTA")
        upcoming_count = sum(1 for n in active_notices if n.get("registration_status") == "PRÓXIMA APERTURA")
        total_sale_units = sum(int(n.get("sale_units") or 0) for n in active_notices)
        total_rental_units = sum(int(n.get("rental_units") or 0) for n in active_notices)
        dashboard_url = get_dashboard_url()

        notifier = TelegramNotifier()
        summary_msg = (
            f"<b>🤖 Monitor EVha Plan VIVE (Provincia de Valencia)</b>\n\n"
            f"✅ Catálogo actualizado con éxito.\n"
            f"📊 Promociones en catálogo: <b>{total_active}</b> ({len(sale_promos)} con venta)\n"
            f"🏠 Viviendas: <b>{total_sale_units}</b> en venta · <b>{total_rental_units}</b> en alquiler\n"
            f"🟢 Con inscripción abierta: <b>{open_count}</b>\n"
            f"🟡 Próxima apertura anunciada: <b>{upcoming_count}</b>\n"
            f"🚨 Nuevas promociones hoy: <b>{new_count}</b>\n"
            f"🔔 Cambios de inscripción hoy: <b>{updated_count}</b>\n\n"
            f"🏛️ <a href='{EVHA_PLAN_VIVE_INDEX_URL}'>Buscador Oficial EVha Plan VIVE</a>\n"
            f"🌐 <b><a href='{dashboard_url}'>VER CATÁLOGO COMPLETO (WEB HTML)</a></b>"
        )
        notifier.send_message(summary_msg)

    if args.only_summary:
        send_summary(0, 0)
        return

    if args.loop:
        logger.info(f"Modo bucle activado. Se ejecutará cada {LOOP_INTERVAL_SECONDS} segundos.")
        while True:
            try:
                run_pipeline(send_notifications=not args.no_notify)
            except Exception as e:
                logger.error(f"Error durante la ejecución en bucle: {e}")
            logger.info(f"Esperando {LOOP_INTERVAL_SECONDS} segundos para la próxima comprobación...")
            time.sleep(LOOP_INTERVAL_SECONDS)
    else:
        new_count, updated_count = run_pipeline(send_notifications=not args.no_notify)
        if args.notify_summary and not args.no_notify:
            send_summary(new_count, updated_count)


if __name__ == "__main__":
    main()

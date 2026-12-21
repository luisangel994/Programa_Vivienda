import logging
from typing import List, Tuple

from config import EVHA_MODALIDAD, EVHA_PROVINCE_NAME, MAX_PRICE_EUR
from fetchers.base import NoticeItem

logger = logging.getLogger(__name__)


class FilterEngine:
    """
    Motor de filtrado para validar las promociones extraídas del Buscador Oficial
    EVha Plan VIVE según provincia, modalidad (compra/alquiler) y presupuesto máximo.
    """

    def evaluate(self, item: NoticeItem) -> Tuple[bool, str]:
        # 1. Comprobar provincia configurada (por defecto VALENCIA)
        if EVHA_PROVINCE_NAME:
            loc_upper = (item.location or "").upper()
            if EVHA_PROVINCE_NAME not in loc_upper:
                return False, f"Descartado por provincia distinta de {EVHA_PROVINCE_NAME}: '{item.location}'"

        # 2. Comprobar modalidad configurada (por defecto solo compra / venta)
        if EVHA_MODALIDAD == "venta" and item.sale_units <= 0:
            return False, "Descartado: la promoción no tiene viviendas en VENTA"
        if EVHA_MODALIDAD == "alquiler" and item.rental_units <= 0:
            return False, "Descartado: la promoción no tiene viviendas en ALQUILER"

        # 3. Comprobar precio máximo (si algún registro incluye precio explícito)
        if item.price > 0 and item.price > MAX_PRICE_EUR:
            return (
                False,
                f"Descartado por exceder el presupuesto máximo ({item.price:.2f} € > {MAX_PRICE_EUR:.2f} €)",
            )

        return True, "Apto para seguimiento y notificación"

    def filter_items(self, items: List[NoticeItem]) -> List[NoticeItem]:
        valid_items: List[NoticeItem] = []
        for item in items:
            passed, reason = self.evaluate(item)
            if passed:
                valid_items.append(item)
            else:
                logger.debug(f"Item omitido '{item.title}': {reason}")
        return valid_items

from dataclasses import dataclass


@dataclass
class NoticeItem:
    title: str
    url: str
    source: str
    location: str = "Valencia / Área Metropolitana"
    price: float = 0.0
    notice_type: str = "Plan VIVE"
    description: str = ""
    raw_identifier: str = ""
    image_url: str = ""
    units: str = "Consultar"
    bedrooms: str = "Consultar"
    size_m2: str = "Consultar"
    status: str = "EN VENTA"
    # Campos específicos del Buscador EVha Plan VIVE
    expediente: str = ""
    promoter: str = ""
    address: str = ""
    phase: str = ""
    registration_status: str = "SIN PLAZO PUBLICADO"
    registration_detail: str = ""
    registration_url: str = ""
    pdf_url: str = ""
    maps_url: str = ""
    website_url: str = ""
    sale_units: int = 0
    rental_units: int = 0


class BaseFetcher:
    """Clase base para todos los extractores de noticias/promociones."""
    name: str = "BaseFetcher"

    def fetch(self):
        raise NotImplementedError("Cada fetcher debe implementar el metodo fetch()")

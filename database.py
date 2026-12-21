import hashlib
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from config import DB_PATH


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_db():
    """Inicializa y migra las tablas de la base de datos SQLite."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS notices (
            id TEXT PRIMARY KEY,
            url TEXT,
            title TEXT,
            source TEXT,
            location TEXT,
            price REAL,
            notice_type TEXT,
            created_at TIMESTAMP,
            notified BOOLEAN DEFAULT 0,
            image_url TEXT DEFAULT '',
            units TEXT DEFAULT 'Consultar',
            bedrooms TEXT DEFAULT 'Consultar',
            size_m2 TEXT DEFAULT 'Consultar',
            status TEXT DEFAULT 'EN VENTA',
            last_seen TIMESTAMP,
            is_active BOOLEAN DEFAULT 1,
            expediente TEXT DEFAULT '',
            promoter TEXT DEFAULT '',
            address TEXT DEFAULT '',
            phase TEXT DEFAULT '',
            registration_status TEXT DEFAULT 'SIN PLAZO PUBLICADO',
            registration_detail TEXT DEFAULT '',
            registration_url TEXT DEFAULT '',
            pdf_url TEXT DEFAULT '',
            maps_url TEXT DEFAULT '',
            website_url TEXT DEFAULT '',
            description TEXT DEFAULT '',
            sale_units INTEGER DEFAULT 0,
            rental_units INTEGER DEFAULT 0
        )
    """)

    cursor.execute("PRAGMA table_info(notices)")
    columns = [row[1] for row in cursor.fetchall()]

    new_cols = {
        "image_url": "TEXT DEFAULT ''",
        "units": "TEXT DEFAULT 'Consultar'",
        "bedrooms": "TEXT DEFAULT 'Consultar'",
        "size_m2": "TEXT DEFAULT 'Consultar'",
        "status": "TEXT DEFAULT 'EN VENTA'",
        "last_seen": "TIMESTAMP",
        "is_active": "BOOLEAN DEFAULT 1",
        "expediente": "TEXT DEFAULT ''",
        "promoter": "TEXT DEFAULT ''",
        "address": "TEXT DEFAULT ''",
        "phase": "TEXT DEFAULT ''",
        "registration_status": "TEXT DEFAULT 'SIN PLAZO PUBLICADO'",
        "registration_detail": "TEXT DEFAULT ''",
        "registration_url": "TEXT DEFAULT ''",
        "pdf_url": "TEXT DEFAULT ''",
        "maps_url": "TEXT DEFAULT ''",
        "website_url": "TEXT DEFAULT ''",
        "description": "TEXT DEFAULT ''",
        "sale_units": "INTEGER DEFAULT 0",
        "rental_units": "INTEGER DEFAULT 0",
    }

    for col_name, col_type in new_cols.items():
        if col_name not in columns:
            cursor.execute(f"ALTER TABLE notices ADD COLUMN {col_name} {col_type}")

    conn.commit()
    conn.close()


def generate_notice_id(source: str, identifier: str) -> str:
    return hashlib.sha256(f"{source}:{identifier}".encode("utf-8")).hexdigest()


def is_notice_seen(notice_id: str) -> bool:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM notices WHERE id = ?", (notice_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None


def get_notice(notice_id: str) -> Optional[Dict[str, Any]]:
    """Devuelve el registro completo de una promoción como diccionario, o None si no existe."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM notices WHERE id = ?", (notice_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def save_notice(
    notice_id: str,
    url: str,
    title: str,
    source: str,
    location: str = "",
    price: float = 0.0,
    notice_type: str = "Plan VIVE",
    notified: bool = False,
    image_url: str = "",
    units: str = "Consultar",
    bedrooms: str = "Consultar",
    size_m2: str = "Consultar",
    status: str = "EN VENTA",
    expediente: str = "",
    promoter: str = "",
    address: str = "",
    phase: str = "",
    registration_status: str = "SIN PLAZO PUBLICADO",
    registration_detail: str = "",
    registration_url: str = "",
    pdf_url: str = "",
    maps_url: str = "",
    website_url: str = "",
    description: str = "",
    sale_units: int = 0,
    rental_units: int = 0,
):
    """
    Inserta una nueva promoción o actualiza una existente preservando su created_at original
    y refrescando last_seen, estado de inscripción y metadatos.
    """
    conn = get_connection()
    cursor = conn.cursor()
    now = datetime.now()

    cursor.execute("SELECT created_at, notified FROM notices WHERE id = ?", (notice_id,))
    existing = cursor.fetchone()

    if existing:
        existing_notified = bool(existing[1])
        cursor.execute(
            """
            UPDATE notices
            SET url = ?, title = ?, source = ?, location = ?, price = ?, notice_type = ?,
                notified = ?, image_url = ?, units = ?, bedrooms = ?, size_m2 = ?,
                status = ?, last_seen = ?, is_active = 1,
                expediente = ?, promoter = ?, address = ?, phase = ?,
                registration_status = ?, registration_detail = ?, registration_url = ?,
                pdf_url = ?, maps_url = ?, website_url = ?, description = ?,
                sale_units = ?, rental_units = ?
            WHERE id = ?
            """,
            (
                url,
                title,
                source,
                location,
                price,
                notice_type,
                1 if (notified or existing_notified) else 0,
                image_url,
                units,
                bedrooms,
                size_m2,
                status,
                now,
                expediente,
                promoter,
                address,
                phase,
                registration_status,
                registration_detail,
                registration_url,
                pdf_url,
                maps_url,
                website_url,
                description,
                sale_units,
                rental_units,
                notice_id,
            ),
        )
    else:
        cursor.execute(
            """
            INSERT INTO notices (
                id, url, title, source, location, price, notice_type, created_at, notified,
                image_url, units, bedrooms, size_m2, status, last_seen, is_active,
                expediente, promoter, address, phase,
                registration_status, registration_detail, registration_url,
                pdf_url, maps_url, website_url, description, sale_units, rental_units
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                notice_id,
                url,
                title,
                source,
                location,
                price,
                notice_type,
                now,
                1 if notified else 0,
                image_url,
                units,
                bedrooms,
                size_m2,
                status,
                now,
                expediente,
                promoter,
                address,
                phase,
                registration_status,
                registration_detail,
                registration_url,
                pdf_url,
                maps_url,
                website_url,
                description,
                sale_units,
                rental_units,
            ),
        )

    conn.commit()
    conn.close()


def purge_other_sources(allowed_source: str = "EVha Plan VIVE") -> int:
    """Elimina de la base de datos registros antiguos de fuentes que ya no se monitorizan."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM notices WHERE source != ?", (allowed_source,))
    deleted = cursor.rowcount
    conn.commit()
    conn.close()
    return deleted


def sync_active_status(current_run_notice_ids: set):
    """
    Marca como inactivas/retiradas las promociones que ya no aparecen en el buscador
    tras la ejecución actual.
    """
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM notices WHERE is_active = 1")
    all_active_ids = [row[0] for row in cursor.fetchall()]

    for nid in all_active_ids:
        if nid not in current_run_notice_ids:
            cursor.execute(
                "UPDATE notices SET is_active = 0, status = 'RETIRADA / FINALIZADA' WHERE id = ?",
                (nid,),
            )

    conn.commit()
    conn.close()


def get_notices_full(limit: int = 300, only_active: bool = True) -> List[Dict[str, Any]]:
    """Obtiene los registros completos de promociones como lista de diccionarios."""
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = "SELECT * FROM notices"
    if only_active:
        query += " WHERE is_active = 1"
    query += " ORDER BY created_at DESC LIMIT ?"

    cursor.execute(query, (limit,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows


def get_recent_notices(limit: int = 300, only_active: bool = True):
    """Compatibilidad con llamadas anteriores: devuelve tuplas estándar."""
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT id, title, source, location, price, url, created_at, notified,
               image_url, units, bedrooms, size_m2, status
        FROM notices
    """
    if only_active:
        query += " WHERE is_active = 1 "

    query += " ORDER BY created_at DESC LIMIT ?"

    cursor.execute(query, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return rows


init_db()

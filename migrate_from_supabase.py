"""
Script to migrate data from Supabase (PostgreSQL) to local SQLite db.
Run with:  uv run python migrate_from_supabase.py
"""

import os
import sys
import django
import psycopg2
from dotenv import load_dotenv

load_dotenv()

# ── Django bootstrap ──────────────────────────────────────────────
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, os.path.dirname(__file__))
django.setup()

from inscripciones.models import Bicicleta, FranjaHorario, Reserva

# ── Supabase connection details (from .env) ───────────────────────
PG_CONN = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", 5432)),
    "dbname": os.getenv("DB", "postgres"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "sslmode": "require",
}


def fetch_all(cursor, table, order_by="id"):
    cursor.execute(f"SELECT * FROM {table} ORDER BY {order_by}")
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def migrate():
    print("Connecting to Supabase PostgreSQL …")
    conn = psycopg2.connect(**PG_CONN)
    cur = conn.cursor()

    # ── 1. Bicicletas ─────────────────────────────────────────────
    rows = fetch_all(cur, "inscripciones_bicicleta")
    print(f"  Bicicletas: {len(rows)} rows")
    for r in rows:
        Bicicleta.objects.update_or_create(
            id=r["id"],
            defaults={"numero": r["numero"]},
        )

    # ── 2. Franjas horarias ───────────────────────────────────────
    rows = fetch_all(cur, "inscripciones_franjahorario")
    print(f"  Franjas:    {len(rows)} rows")
    for r in rows:
        FranjaHorario.objects.update_or_create(
            id=r["id"],
            defaults={"hora": r["hora"]},
        )

    # ── 3. Reservas ───────────────────────────────────────────────
    rows = fetch_all(cur, "inscripciones_reserva")
    print(f"  Reservas:   {len(rows)} rows")
    for r in rows:
        Reserva.objects.update_or_create(
            id=r["id"],
            defaults={
                "bicicleta_id": r["bicicleta_id"],
                "franja_id": r["franja_id"],
                "nombre": r.get("nombre", ""),
                "email": r.get("email", ""),
                "token_confirmacion": r.get("token_confirmacion"),
                "confirmada": r.get("confirmada", False),
                "bloqueada_hasta": r.get("bloqueada_hasta"),
                "usuario_id": r.get("usuario_id"),
                "created_at": r.get("created_at"),
                "updated_at": r.get("updated_at"),
            },
        )

    cur.close()
    conn.close()
    print("\n✅ Migration complete!")


if __name__ == "__main__":
    migrate()

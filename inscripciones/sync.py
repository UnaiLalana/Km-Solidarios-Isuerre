"""
Background sync between local SQLite and Supabase PostgreSQL.

 • pull_from_supabase()  — runs once at startup to hydrate SQLite.
 • push_to_supabase()    — full upsert + delete to keep PG in sync.
 • start_sync_loop()     — daemon timer that calls push every N seconds.
"""

import logging
import os
import threading

import psycopg2
import psycopg2.extensions
from psycopg2.extras import execute_values, register_uuid

# Register Python's uuid.UUID so psycopg2 can serialise it
register_uuid()

logger = logging.getLogger("supabase_sync")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())

# ── helpers ───────────────────────────────────────────────────────────


def _pg_conn_params():
    """Return a dict for psycopg2.connect, or None if not configured."""
    host = os.getenv("DB_HOST")
    if not host:
        return None
    return {
        "host": host,
        "port": int(os.getenv("DB_PORT", 5432)),
        "dbname": os.getenv("DB", "postgres"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "sslmode": "require",
    }


def _pg_connect():
    params = _pg_conn_params()
    if params is None:
        return None
    return psycopg2.connect(**params)


# ── PULL (Supabase → SQLite)  — startup ──────────────────────────────


def pull_from_supabase():
    """Read all rows from Supabase PG and upsert into local SQLite."""
    from django.contrib.auth.models import User
    from django.db import transaction
    from inscripciones.models import Bicicleta, FranjaHorario, Reserva

    conn = _pg_connect()
    if conn is None:
        logger.info("Supabase sync: DB_HOST not set — skipping pull.")
        return

    try:
        cur = conn.cursor()

        with transaction.atomic():
            # Auth users (superusers / staff)
            cur.execute(
                "SELECT id, password, last_login, is_superuser, username, "
                "first_name, last_name, email, is_staff, is_active, date_joined "
                "FROM auth_user ORDER BY id"
            )
            for r in cur.fetchall():
                User.objects.update_or_create(
                    id=r[0],
                    defaults={
                        "password": r[1],
                        "last_login": r[2],
                        "is_superuser": r[3],
                        "username": r[4],
                        "first_name": r[5] or "",
                        "last_name": r[6] or "",
                        "email": r[7] or "",
                        "is_staff": r[8],
                        "is_active": r[9],
                        "date_joined": r[10],
                    },
                )
            logger.info("Supabase sync: pulled %d users.", cur.rowcount)

            # Bicicletas
            cur.execute("SELECT id, numero FROM inscripciones_bicicleta ORDER BY id")
            for row in cur.fetchall():
                Bicicleta.objects.update_or_create(id=row[0], defaults={"numero": row[1]})
            logger.info("Supabase sync: pulled %d bicicletas.", cur.rowcount)

            # Franjas
            cur.execute("SELECT id, hora FROM inscripciones_franjahorario ORDER BY id")
            for row in cur.fetchall():
                FranjaHorario.objects.update_or_create(id=row[0], defaults={"hora": row[1]})
            logger.info("Supabase sync: pulled %d franjas.", cur.rowcount)

            # Reservas
            cur.execute(
                "SELECT id, bicicleta_id, franja_id, nombre, email, "
                "token_confirmacion, confirmada, bloqueada_hasta, "
                "usuario_id, created_at, updated_at "
                "FROM inscripciones_reserva ORDER BY id"
            )
            for r in cur.fetchall():
                Reserva.objects.update_or_create(
                    id=r[0],
                    defaults={
                        "bicicleta_id": r[1],
                        "franja_id": r[2],
                        "nombre": r[3] or "",
                        "email": r[4] or "",
                        "token_confirmacion": r[5],
                        "confirmada": r[6],
                        "bloqueada_hasta": r[7],
                        "usuario_id": r[8],
                        "created_at": r[9],
                        "updated_at": r[10],
                    },
                )
            logger.info("Supabase sync: pulled %d reservas.", cur.rowcount)

        cur.close()
        conn.close()
        logger.info("Supabase sync: pull complete ✓")
    except Exception:
        logger.exception("Supabase sync: pull failed!")
        if conn:
            conn.close()


# ── PUSH (SQLite → Supabase)  — periodic ─────────────────────────────


def push_to_supabase():
    """Push all local SQLite data to Supabase PG (upsert + delete stale rows)."""
    from django.contrib.auth.models import User
    from inscripciones.models import Bicicleta, FranjaHorario, Reserva

    conn = _pg_connect()
    if conn is None:
        return

    try:
        cur = conn.cursor()

        # ── Auth users ────────────────────────────────────────────
        users = list(
            User.objects.values_list(
                "id", "password", "last_login", "is_superuser", "username",
                "first_name", "last_name", "email", "is_staff", "is_active",
                "date_joined",
            )
        )
        if users:
            execute_values(
                cur,
                "INSERT INTO auth_user "
                "(id, password, last_login, is_superuser, username, "
                " first_name, last_name, email, is_staff, is_active, date_joined) "
                "VALUES %s "
                "ON CONFLICT (id) DO UPDATE SET "
                " password=EXCLUDED.password, last_login=EXCLUDED.last_login, "
                " is_superuser=EXCLUDED.is_superuser, username=EXCLUDED.username, "
                " first_name=EXCLUDED.first_name, last_name=EXCLUDED.last_name, "
                " email=EXCLUDED.email, is_staff=EXCLUDED.is_staff, "
                " is_active=EXCLUDED.is_active, date_joined=EXCLUDED.date_joined",
                users,
            )
            cur.execute(
                "DELETE FROM auth_user WHERE id != ALL(%s)",
                ([u[0] for u in users],),
            )
        else:
            cur.execute("DELETE FROM auth_user")

        # ── Bicicletas ────────────────────────────────────────────
        bicis = list(Bicicleta.objects.values_list("id", "numero"))
        if bicis:
            execute_values(
                cur,
                "INSERT INTO inscripciones_bicicleta (id, numero) VALUES %s "
                "ON CONFLICT (id) DO UPDATE SET numero = EXCLUDED.numero",
                bicis,
            )
            cur.execute(
                "DELETE FROM inscripciones_bicicleta WHERE id != ALL(%s)",
                ([b[0] for b in bicis],),
            )
        else:
            cur.execute("DELETE FROM inscripciones_bicicleta")

        # ── Franjas ───────────────────────────────────────────────
        franjas = list(FranjaHorario.objects.values_list("id", "hora"))
        if franjas:
            execute_values(
                cur,
                "INSERT INTO inscripciones_franjahorario (id, hora) VALUES %s "
                "ON CONFLICT (id) DO UPDATE SET hora = EXCLUDED.hora",
                franjas,
            )
            cur.execute(
                "DELETE FROM inscripciones_franjahorario WHERE id != ALL(%s)",
                ([f[0] for f in franjas],),
            )
        else:
            cur.execute("DELETE FROM inscripciones_franjahorario")

        # ── Reservas ──────────────────────────────────────────────
        reservas = list(
            Reserva.objects.values_list(
                "id", "bicicleta_id", "franja_id", "nombre", "email",
                "token_confirmacion", "confirmada", "bloqueada_hasta",
                "usuario_id", "created_at", "updated_at",
            )
        )
        if reservas:
            execute_values(
                cur,
                "INSERT INTO inscripciones_reserva "
                "(id, bicicleta_id, franja_id, nombre, email, "
                " token_confirmacion, confirmada, bloqueada_hasta, "
                " usuario_id, created_at, updated_at) "
                "VALUES %s "
                "ON CONFLICT (id) DO UPDATE SET "
                " bicicleta_id=EXCLUDED.bicicleta_id, franja_id=EXCLUDED.franja_id, "
                " nombre=EXCLUDED.nombre, email=EXCLUDED.email, "
                " token_confirmacion=EXCLUDED.token_confirmacion, "
                " confirmada=EXCLUDED.confirmada, bloqueada_hasta=EXCLUDED.bloqueada_hasta, "
                " usuario_id=EXCLUDED.usuario_id, "
                " created_at=EXCLUDED.created_at, updated_at=EXCLUDED.updated_at",
                reservas,
            )
            cur.execute(
                "DELETE FROM inscripciones_reserva WHERE id != ALL(%s)",
                ([r[0] for r in reservas],),
            )
        else:
            cur.execute("DELETE FROM inscripciones_reserva")

        conn.commit()
        cur.close()
        conn.close()
        logger.info("Supabase sync: push complete ✓")
    except Exception:
        logger.exception("Supabase sync: push failed!")
        if conn:
            conn.close()


# ── Background loop ──────────────────────────────────────────────────

_timer = None


def _sync_tick():
    """Called by the timer — push, then re‑schedule."""
    global _timer
    try:
        push_to_supabase()
    finally:
        from django.conf import settings
        interval = getattr(settings, "SUPABASE_SYNC_INTERVAL", 900)
        _timer = threading.Timer(interval, _sync_tick)
        _timer.daemon = True
        _timer.start()


def start_sync_loop():
    """Start the repeating background push (daemon thread)."""
    if _pg_conn_params() is None:
        logger.info("Supabase sync: DB_HOST not set — background sync disabled.")
        return

    from django.conf import settings
    interval = getattr(settings, "SUPABASE_SYNC_INTERVAL", 900)

    global _timer
    _timer = threading.Timer(interval, _sync_tick)
    _timer.daemon = True
    _timer.start()
    logger.info("Supabase sync: push scheduled every %ds.", interval)

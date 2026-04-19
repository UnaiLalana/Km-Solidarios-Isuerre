"""
populate_db.py — Create all initial data needed for the Km Solidarios project.

Run with:  uv run python populate_db.py

Creates:
  - 10 bicycles (numbered 1–10)
  - 4 time slots (10:00, 10:15, 10:30, 10:45)
  - 1 superuser (admin / admin) for the admin panel
"""
import os
import django
from dotenv import load_dotenv

load_dotenv()

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth.models import User
from inscripciones.models import Bicicleta, FranjaHorario
from datetime import time


# ── Bicicletas ───────────────────────────────────────────────────────────────
bikes_created = 0
for i in range(1, 11):
    _, created = Bicicleta.objects.get_or_create(numero=i)
    if created:
        bikes_created += 1
print(f"  Bicicletas: {bikes_created} creadas, {10 - bikes_created} ya existían")

# ── Franjas horarias ─────────────────────────────────────────────────────────
horas = []
for h in range(10, 14):
    for m in [0, 15, 30, 45]:
        horas.append(time(h, m))
for h in range(16, 19):
    for m in [0, 15, 30, 45]:
        horas.append(time(h, m))
slots_created = 0
for h in horas:
    _, created = FranjaHorario.objects.get_or_create(hora=h)
    if created:
        slots_created += 1
print(f"  Franjas:    {slots_created} creadas, {len(horas) - slots_created} ya existían")

# ── Superusuario ─────────────────────────────────────────────────────────────
admin_password = os.getenv("ADMIN_PASSWORD", "admin")
if not User.objects.filter(username="admin").exists():
    User.objects.create_superuser(username="admin", password=admin_password, email="admin@km.local")
    print("  Superuser:  'admin' creado")
else:
    print("  Superuser:  'admin' ya existía")

gestor_password = os.getenv("GESTOR_PASSWORD", "gestor")
if not User.objects.filter(username="gestor").exists():
    gestor = User.objects.create_user(username="gestor", password=gestor_password, email="gestor@km.local")
    gestor.is_staff = True
    gestor.save()
    print("  Gestor:  'gestor' creado")
else:
    print("  Gestor:  'gestor' ya existía")

print("\nBase de datos lista.")
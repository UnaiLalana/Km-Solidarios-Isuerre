import json
import uuid
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from .models import Bicicleta, FranjaHorario, Reserva
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.decorators import user_passes_test
from django.core.mail import send_mail, EmailMultiAlternatives
from django.template.loader import render_to_string
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

from .utils import enviar_correo_confirmacion_async

# ─── Helpers ─────────────────────────────────────────────────────────────────

def _leer_cookie_reservas(request):
    """Lee la cookie 'mis_reservas' y devuelve una lista de IDs (int)."""
    raw = request.COOKIES.get("mis_reservas", "[]")
    try:
        ids = json.loads(raw)
        if isinstance(ids, list):
            result = []
            for i in ids:
                try:
                    result.append(int(i))
                except (ValueError, TypeError):
                    pass
            return result
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _guardar_cookie_reservas(response, ids):
    """Escribe la cookie 'mis_reservas' con max_age=30 días."""
    response.set_cookie(
        "mis_reservas",
        json.dumps(ids),
        max_age=50 * 24 * 3600,
        samesite="Lax",
        httponly=False,
    )
    return response


def _get_or_create_usuario_id(request, response=None):
    """Lee usuario_id de la cookie. Si no existe, genera uno nuevo.
    Si se pasa response, guarda la cookie."""
    if hasattr(request, "_nuevo_usuario_id"):
        uid = request._nuevo_usuario_id
    else:
        uid = request.COOKIES.get("usuario_id", "")
        if not uid:
            uid = str(uuid.uuid4())
            request._nuevo_usuario_id = uid

    if response and hasattr(request, "_nuevo_usuario_id"):
        response.set_cookie(
            "usuario_id", uid,
            max_age=365 * 24 * 3600,
            samesite="Lax",
            httponly=False,
        )
    return uid


def _limpiar_expiradas():
    """Elimina bloqueos temporales expirados."""
    Reserva.objects.filter(
        confirmada=False, bloqueada_hasta__lt=timezone.now()
    ).delete()


# ─── Vistas principales ─────────────────────────────────────────────────────

def home(request):
    """Página principal con información del evento y patrocinadores."""
    return render(request, "home.html")

def privacidad(request):
    """Página de privacidad."""
    return render(request, "privacidad.html")

def aviso_legal(request):
    """Página de aviso legal."""
    return render(request, "aviso_legal.html")

def reservas(request):
    """Muestra la página de carga."""
    return render(request, "reservas_loading.html")

def reservas_data(request):
    bicicletas = Bicicleta.objects.all().order_by("numero")
    # Obtener todas las horas únicas para los botones
    franjas_all = FranjaHorario.objects.all().order_by("hora")
    # Extraer horas únicas (grouper)
    horas_unicas = sorted(list(set(f.hora.hour for f in franjas_all)))

    _limpiar_expiradas()

    mis_ids = _leer_cookie_reservas(request)
    mis_ids_validos = list(
        Reserva.objects.filter(id__in=mis_ids, confirmada=True)
        .values_list("id", flat=True)
    )

    # Solo generamos el grid para las 10:00 (o la primera disponible) por defecto
    hora_inicial = 10
    if hora_inicial not in horas_unicas and horas_unicas:
        hora_inicial = horas_unicas[0]
    
    franjas_inicial = [f for f in franjas_all if f.hora.hour == hora_inicial]
    
    # Contadores globales (optimizados)
    total = Bicicleta.objects.count() * len(franjas_all)
    disponibles = total - Reserva.objects.count()

    grid_inicial = []
    for franja in franjas_inicial:
        fila = []
        for bici in bicicletas:
            reserva = Reserva.objects.filter(bicicleta=bici, franja=franja).first()
            estado = "libre"
            if reserva:
                estado = reserva.estado()
                if reserva.confirmada and reserva.id in mis_ids_validos:
                    estado = "mia"
            fila.append({
                "bicicleta": bici,
                "franja": franja,
                "estado": estado,
            })
        grid_inicial.append({"franja": franja, "celdas": fila})

    response = render(request, "reservas.html", {
        "grid_inicial": grid_inicial,
        "hora_inicial": hora_inicial,
        "horas_unicas": horas_unicas,
        "total": total,
        "disponibles": disponibles,
    })

    if set(mis_ids) != set(mis_ids_validos):
        _guardar_cookie_reservas(response, mis_ids_validos)

    _get_or_create_usuario_id(request, response)
    return response


def api_grid_hora(request, hora):
    """Devuelve el fragmento HTML del grid para una hora específica."""
    _limpiar_expiradas()
    bicicletas = Bicicleta.objects.all().order_by("numero")
    franjas = FranjaHorario.objects.filter(hora__hour=hora).order_by("hora")
    
    mis_ids = _leer_cookie_reservas(request)
    mis_ids_validos = list(
        Reserva.objects.filter(id__in=mis_ids, confirmada=True)
        .values_list("id", flat=True)
    )

    grid = []
    for franja in franjas:
        fila = []
        for bici in bicicletas:
            reserva = Reserva.objects.filter(bicicleta=bici, franja=franja).first()
            estado = "libre"
            if reserva:
                estado = reserva.estado()
                if reserva.confirmada and reserva.id in mis_ids_validos:
                    estado = "mia"
            fila.append({
                "bicicleta": bici,
                "franja": franja,
                "estado": estado,
            })
        grid.append({"franja": franja, "celdas": fila})

    html = render_to_string("includes/_grid_hora_partial.html", {
        "hora_list": grid,
        "hora_grouper": hora,
        "user": request.user,
    }, request=request)
    
    return JsonResponse({"html": html})


def _es_gestor(user):
    """Devuelve True si el usuario es gestor (is_staff pero no superuser)."""
    return user.is_authenticated and user.is_staff and not user.is_superuser


def reservar_bici(request, bici_id, franja_id):
    bicicleta = get_object_or_404(Bicicleta, id=bici_id)
    franja = get_object_or_404(FranjaHorario, id=franja_id)

    _limpiar_expiradas()

    usuario_id = _get_or_create_usuario_id(request)

    try:
        with transaction.atomic():
            reserva, created = Reserva.objects.select_for_update().get_or_create(
                bicicleta=bicicleta,
                franja=franja,
                defaults={
                    "nombre": "", 
                    "email": "",
                    "confirmada": False,
                    "usuario_id": usuario_id,
                },
            )
            
            if not created:
                if reserva.confirmada:
                    return redirect("reservas")
                if reserva.esta_bloqueada() and str(reserva.usuario_id) != str(usuario_id):
                    # Blocking by another user
                    return redirect("reservas")
            
            if request.method != "POST":
                reserva.bloqueada_hasta = timezone.now() + timedelta(seconds=30)
                reserva.usuario_id = usuario_id
                reserva.save()
    except IntegrityError:
        return redirect("reservas")

    if request.method == "POST":
        # Check inside a transaction
        with transaction.atomic():
            reserva = Reserva.objects.select_for_update().get(id=reserva.id)
            if reserva.confirmada:
                response = render(request, "reservar.html", {
                    "bicicleta": bicicleta,
                    "franja": franja,
                    "reserva": reserva,
                    "error": "Esta bicicleta y franja ya están reservadas.",
                })
                _get_or_create_usuario_id(request, response)
                return response

        nombre = request.POST.get("nombre", "")
        email = request.POST.get("email", "")
        usuario_id = _get_or_create_usuario_id(request)

        # Si es gestor, confirmar directamente sin email
        if _es_gestor(request.user):
            reserva.nombre = nombre
            reserva.email = email
            reserva.confirmada = True
            reserva.bloqueada_hasta = None
            if usuario_id:
                reserva.usuario_id = usuario_id
            reserva.save()

            mis_ids = _leer_cookie_reservas(request)
            if reserva.id not in mis_ids:
                mis_ids.append(reserva.id)

            response = render(request, "confirmacion.html", {
                "reserva": reserva,
                "usuario_id": usuario_id,
            })
            _guardar_cookie_reservas(response, mis_ids)
            _get_or_create_usuario_id(request, response)
            return response

        # Generar token y guardar datos
        token = uuid.uuid4()
        reserva.nombre = nombre
        reserva.email = email
        reserva.token_confirmacion = token
        reserva.bloqueada_hasta = timezone.now() + timedelta(minutes=7)
        if usuario_id:
            reserva.usuario_id = usuario_id
        reserva.save()

        # Enviar email de confirmación
        enlace = request.build_absolute_uri(f"/confirmar/{token}/")
        html_content = render_to_string(
            "plantilla_correo.html",
            {
                "nombre": nombre,
                "bicicleta": bicicleta,
                "franja": franja,
                "enlace": enlace,
                "usuario_id": usuario_id,
            }
        )
        enviar_correo_confirmacion_async(
            subject="Confirma tu reserva · Kilómetros Solidarios",
            message=(
                f"Hola {nombre},\n\n"
                f"Has reservado la Bici {bicicleta.numero} en la franja {franja}.\n\n"
                f"Confirma tu reserva haciendo clic en el siguiente enlace:\n"
                f"{enlace}\n\n"
                f"⏱ Tienes 7 minutos para confirmar. Si no confirmas, la reserva se cancelará automáticamente.\n\n"
                f"¡Gracias!\n"
                f"Kilómetros Solidarios · Isuerre 2026"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            html_message=html_content,
        )

        # Redirigir a página de espera con countdown
        response = redirect("pendiente_confirmacion", reserva_id=reserva.id)
        _get_or_create_usuario_id(request, response)
        return response

    response = render(request, "reservar.html", {
        "bicicleta": bicicleta.numero,
        "franja": franja,
        "reserva": reserva,
        "es_gestor": _es_gestor(request.user),
    })
    _get_or_create_usuario_id(request, response)
    return response


def reservar_nueva(request):
    """Reservar sin pre-seleccionar bici/franja. Muestra dropdowns dinámicos."""
    _limpiar_expiradas()

    franjas = FranjaHorario.objects.all().order_by("hora")

    # Filtrar franjas que tengan al menos una bici disponible
    franjas_disponibles = []
    for franja in franjas:
        bicis_ocupadas = Reserva.objects.filter(
            franja=franja
        ).filter(
            Q(confirmada=True) | Q(bloqueada_hasta__gt=timezone.now())
        ).values_list("bicicleta_id", flat=True)
        total_bicis = Bicicleta.objects.count()
        if len(set(bicis_ocupadas)) < total_bicis:
            franjas_disponibles.append(franja)

    if request.method == "POST":
        franja_id = request.POST.get("franja_id")
        bici_id = request.POST.get("bici_id")
        nombre = request.POST.get("nombre", "")
        email = request.POST.get("email", "")

        if not franja_id or not bici_id:
            response = render(request, "reservar_nueva.html", {
                "franjas": franjas_disponibles,
                "error": "Debes seleccionar una franja y una bicicleta.",
                "es_gestor": _es_gestor(request.user),
            })
            _get_or_create_usuario_id(request, response)
            return response

        bicicleta = get_object_or_404(Bicicleta, id=bici_id)
        franja = get_object_or_404(FranjaHorario, id=franja_id)

        usuario_id = _get_or_create_usuario_id(request)

        # Verificar disponibilidad de forma concurrente
        try:
            with transaction.atomic():
                reserva, created = Reserva.objects.select_for_update().get_or_create(
                    bicicleta=bicicleta,
                    franja=franja,
                    defaults={
                        "nombre": nombre,
                        "email": email,
                        "confirmada": _es_gestor(request.user),
                        "usuario_id": usuario_id,
                    },
                )
                
                if not created:
                    if reserva.confirmada or (reserva.esta_bloqueada() and str(reserva.usuario_id) != str(usuario_id)):
                        response = render(request, "reservar_nueva.html", {
                            "franjas": franjas_disponibles,
                            "error": "Esa bicicleta ya no está disponible en esa franja.",
                            "es_gestor": _es_gestor(request.user),
                        })
                        _get_or_create_usuario_id(request, response)
                        return response

                # Si es gestor, confirmar directamente
                if _es_gestor(request.user):
                    reserva.nombre = nombre
                    reserva.email = email
                    reserva.confirmada = True
                    reserva.bloqueada_hasta = None
                    reserva.usuario_id = usuario_id
                    reserva.save()

                    mis_ids = _leer_cookie_reservas(request)
                    if reserva.id not in mis_ids:
                        mis_ids.append(reserva.id)

                    response = render(request, "confirmacion.html", {
                        "reserva": reserva,
                        "usuario_id": usuario_id if usuario_id else _get_or_create_usuario_id(request),
                    })
                    _guardar_cookie_reservas(response, mis_ids)
                    _get_or_create_usuario_id(request, response)
                    return response

                # Usuario normal: actualizar token temporal
                token = uuid.uuid4()
                reserva.nombre = nombre
                reserva.email = email
                reserva.token_confirmacion = token
                reserva.bloqueada_hasta = timezone.now() + timedelta(minutes=7)
                reserva.usuario_id = usuario_id
                reserva.save()
        except IntegrityError:
            response = render(request, "reservar_nueva.html", {
                "franjas": franjas_disponibles,
                "error": "Esa bicicleta ya no está disponible en esa franja.",
                "es_gestor": _es_gestor(request.user),
            })
            _get_or_create_usuario_id(request, response)
            return response

        enlace = request.build_absolute_uri(f"/confirmar/{token}/")

        html_content = render_to_string(
            "plantilla_correo.html",
            {
                "nombre": nombre,
                "bicicleta": bicicleta,
                "franja": franja,
                "enlace": enlace,
                "usuario_id": usuario_id,
            }
        )

        enviar_correo_confirmacion_async(
            subject="Confirma tu reserva · Kilómetros Solidarios",
            message="Confirma tu reserva visitando este enlace: " + enlace,
            recipient_list=[email],
            html_message=html_content,
        )

        response = redirect("pendiente_confirmacion", reserva_id=reserva.id)
        _get_or_create_usuario_id(request, response)
        return response

    response = render(request, "reservar_nueva.html", {
        "franjas": franjas_disponibles,
        "es_gestor": _es_gestor(request.user),
    })
    _get_or_create_usuario_id(request, response)
    return response


def api_bicis_disponibles(request, franja_id):
    """Devuelve JSON con las bicis disponibles para una franja dada."""
    _limpiar_expiradas()
    franja = get_object_or_404(FranjaHorario, id=franja_id)

    bicis_ocupadas = Reserva.objects.filter(
        franja=franja
    ).filter(
        Q(confirmada=True) | Q(bloqueada_hasta__gt=timezone.now())
    ).values_list("bicicleta_id", flat=True)

    bicis_libres = Bicicleta.objects.exclude(id__in=bicis_ocupadas).order_by("numero")

    return JsonResponse({
        "bicis": [{"id": b.id, "numero": b.numero} for b in bicis_libres]
    })


# ─── Confirmación por email ─────────────────────────────────────────────────

def pendiente_confirmacion(request, reserva_id):
    """Página con countdown de 7 minutos mientras espera confirmación por email."""
    reserva = get_object_or_404(Reserva, id=reserva_id)

    # Si ya está confirmada, redirigir a confirmación
    if reserva.confirmada:
        return redirect("reservas")

    # Si ha expirado, limpiar y redirigir a home
    if reserva.bloqueada_hasta and reserva.bloqueada_hasta <= timezone.now():
        reserva.delete()
        return redirect("reservas")

    # Calcular segundos restantes
    segundos_restantes = 0
    if reserva.bloqueada_hasta:
        delta = reserva.bloqueada_hasta - timezone.now()
        segundos_restantes = max(0, int(delta.total_seconds()))

    return render(request, "pendiente_confirmacion.html", {
        "reserva": reserva,
        "segundos_restantes": segundos_restantes,
    })


def confirmar_reserva(request, token):
    """Confirma la reserva a partir del token UUID enviado por email."""
    reserva = get_object_or_404(Reserva, token_confirmacion=token)

    # Si ya está confirmada
    if reserva.confirmada:
        return render(request, "cerrar_pagina.html", {
            "reserva": reserva,
        })

    # Verificar que no ha expirado
    if reserva.bloqueada_hasta and reserva.bloqueada_hasta <= timezone.now():
        reserva.delete()
        return redirect("reservas")

    # Confirmar la reserva
    reserva.confirmada = True
    reserva.bloqueada_hasta = None

    # Asociar usuario_id si está disponible
    usuario_id = _get_or_create_usuario_id(request)
    if usuario_id and not reserva.usuario_id:
        reserva.usuario_id = usuario_id

    reserva.save()

    # Guardar en cookie
    mis_ids = _leer_cookie_reservas(request)
    if reserva.id not in mis_ids:
        mis_ids.append(reserva.id)

    response = render(request, "cerrar_pagina.html", {
        "reserva": reserva,
    })
    _guardar_cookie_reservas(response, mis_ids)
    _get_or_create_usuario_id(request, response)
    return response


def resumen_reserva(request, reserva_id):
    """Muestra el resumen de una reserva recién confirmada para el polling redirect."""
    reserva = get_object_or_404(Reserva, id=reserva_id)
    
    # Check that it belongs to the user or is in cookie
    mis_ids = _leer_cookie_reservas(request)
    if reserva.id not in mis_ids and (not reserva.usuario_id or str(reserva.usuario_id) != str(_get_or_create_usuario_id(request))):
        return redirect("reservas")
        
    return render(request, "confirmacion.html", {
        "reserva": reserva,
        "usuario_id": reserva.usuario_id or _get_or_create_usuario_id(request),
    })


def api_estado_reserva(request, reserva_id):
    """JSON endpoint para el polling del countdown."""
    _limpiar_expiradas()

    try:
        reserva = Reserva.objects.get(id=reserva_id)
    except Reserva.DoesNotExist:
        return JsonResponse({"estado": "expirada", "segundos_restantes": 0})

    if reserva.confirmada:
        return JsonResponse({"estado": "confirmada", "segundos_restantes": 0})

    if reserva.bloqueada_hasta:
        delta = reserva.bloqueada_hasta - timezone.now()
        segundos = max(0, int(delta.total_seconds()))
        if segundos == 0:
            reserva.delete()
            return JsonResponse({"estado": "expirada", "segundos_restantes": 0})
        return JsonResponse({"estado": "pendiente", "segundos_restantes": segundos})

    return JsonResponse({"estado": "expirada", "segundos_restantes": 0})


@csrf_exempt
def api_cancelar_pendiente(request, reserva_id):
    """Cancela (borra) una reserva pendiente. Usado por sendBeacon al salir de la página."""
    if request.method == "POST":
        try:
            reserva = Reserva.objects.get(id=reserva_id, confirmada=False)
            reserva.delete()
            return JsonResponse({"ok": True})
        except Reserva.DoesNotExist:
            pass
    return JsonResponse({"ok": False})


# ─── Mis reservas ───────────────────────────────────────────────────────────

def mis_reservas(request):
    mis_ids = _leer_cookie_reservas(request)
    usuario_id = _get_or_create_usuario_id(request)

    # Buscar por cookie IDs y por usuario_id
    filtro = Q(id__in=mis_ids, confirmada=True)
    if usuario_id:
        filtro = filtro | Q(usuario_id=usuario_id, confirmada=True)

    reservas = Reserva.objects.filter(filtro).select_related(
        "bicicleta", "franja"
    ).distinct()

    ids_activos = list(reservas.values_list("id", flat=True))

    response = render(request, "mis_reservas.html", {
        "reservas": reservas,
    })

    if set(mis_ids) != set(ids_activos):
        _guardar_cookie_reservas(response, ids_activos)

    _get_or_create_usuario_id(request, response)
    return response


def recuperar_reservas(request):
    """Permite recuperar reservas introduciendo el usuario_id."""
    reservas_encontradas = None
    usuario_id_buscado = ""

    if request.method == "POST":
        usuario_id_buscado = request.POST.get("usuario_id", "").strip()
        if usuario_id_buscado:
            reservas_encontradas = Reserva.objects.filter(
                usuario_id=usuario_id_buscado, confirmada=True
            ).select_related("bicicleta", "franja")

            if reservas_encontradas.exists():
                usuario_id_actual = _get_or_create_usuario_id(request)

                # Guardar las reservas en memoria antes de actualizar la BB.DD.
                reservas_list = list(reservas_encontradas)
                nuevos_ids = [r.id for r in reservas_list]

                # Convertir las reservas recuperadas al usuario_id_actual
                reservas_encontradas.update(usuario_id=usuario_id_actual)

                # Actualizar cookie con los IDs encontrados
                mis_ids = _leer_cookie_reservas(request)
                todos_ids = list(set(mis_ids + nuevos_ids))

                response = render(request, "recuperar_reservas.html", {
                    "reservas": reservas_list,
                    "usuario_id": usuario_id_buscado,
                    "nuevo_usuario_id": usuario_id_actual,
                    "encontradas": True,
                })
                _guardar_cookie_reservas(response, todos_ids)
                _get_or_create_usuario_id(request, response)
                return response
            else:
                return render(request, "recuperar_reservas.html", {
                    "usuario_id": usuario_id_buscado,
                    "encontradas": False,
                })

    return render(request, "recuperar_reservas.html", {})


def cancelar_reserva(request, id):
    mis_ids = _leer_cookie_reservas(request)
    reserva = get_object_or_404(Reserva, id=id)

    # Solo permitir cancelar si está en la cookie del usuario
    reserva_id = int(reserva.id)
    if reserva_id not in mis_ids:
        return redirect("reservas")

    # Eliminar de la lista ANTES de borrar el objeto
    mis_ids = [i for i in mis_ids if i != reserva_id]
    reserva.delete()

    response = redirect("mis_reservas")
    _guardar_cookie_reservas(response, mis_ids)
    return response


# ─── API JSON (actualización en tiempo real) ─────────────────────────────────

def api_estado_grid(request):
    """Devuelve el estado de todas las celdas como JSON para AJAX polling."""
    _limpiar_expiradas()

    mis_ids = _leer_cookie_reservas(request)
    mis_ids_validos = set(
        Reserva.objects.filter(id__in=mis_ids, confirmada=True)
        .values_list("id", flat=True)
    )

    bicicletas = Bicicleta.objects.all().order_by("numero")
    franjas = FranjaHorario.objects.all().order_by("hora")

    total = 0
    disponibles = 0
    celdas = []

    for franja in franjas:
        for bici in bicicletas:
            total += 1
            reserva = Reserva.objects.filter(bicicleta=bici, franja=franja).first()
            estado = "libre"
            if reserva:
                estado = reserva.estado()
                if reserva.confirmada and reserva.id in mis_ids_validos:
                    estado = "mia"
            if estado == "libre":
                disponibles += 1
            celdas.append({
                "bici_id": bici.id,
                "franja_id": franja.id,
                "estado": estado,
            })

    return JsonResponse({
        "celdas": celdas,
        "total": total,
        "disponibles": disponibles,
    })


# ─── Admin ───────────────────────────────────────────────────────────────────

@user_passes_test(lambda u: u.is_superuser)
def info_reserva(request, bici_id, franja_id):
    bicicleta = get_object_or_404(Bicicleta, id=bici_id)
    franja = get_object_or_404(FranjaHorario, id=franja_id)
    reserva = Reserva.objects.get(bicicleta=bicicleta, franja=franja)
    return render(request, "eliminar.html", {"info_reserva": reserva})


@user_passes_test(lambda u: u.is_superuser)
def borrar_reserva(request, id):
    reserva = get_object_or_404(Reserva, id=id)
    reserva.delete()
    return redirect("reservas")


# ─── Errores Personalizados ──────────────────────────────────────────────────

def error_404(request, exception):
    return render(request, '404.html', status=404)

def error_500(request):
    return render(request, '500.html', status=500)

def error_403(request, exception):
    return render(request, '403.html', status=403)

def error_400(request, exception):
    return render(request, '400.html', status=400)

def test_500(request):
    raise Exception("Error forzado para probar 500")

from django.core.exceptions import PermissionDenied

def test_403(request):
    raise PermissionDenied

def test_400(request):
    response = render(request, "400.html", status=400)
    return response

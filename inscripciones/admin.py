from django.contrib import admin
from .models import Bicicleta, FranjaHorario, Reserva


@admin.register(Bicicleta)
class BicicletaAdmin(admin.ModelAdmin):
    list_display = ('numero',)
    ordering = ('numero',)


@admin.register(FranjaHorario)
class FranjaHorarioAdmin(admin.ModelAdmin):
    list_display = ('hora',)
    ordering = ('hora',)


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ('bicicleta', 'franja', 'nombre', 'email', 'confirmada', 'usuario_id')
    list_filter = ('confirmada', 'franja')
    search_fields = ('nombre', 'email')

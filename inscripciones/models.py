import uuid
from django.db import models
from django.utils import timezone

class Bicicleta(models.Model):
    numero = models.PositiveIntegerField(unique=True)

    def __str__(self):
        return f"Bici {self.numero}"

class FranjaHorario(models.Model):
    hora = models.TimeField()

    def __str__(self):
        return self.hora.strftime("%H:%M")

class Reserva(models.Model):
    bicicleta = models.ForeignKey("Bicicleta", on_delete=models.CASCADE)
    franja = models.ForeignKey("FranjaHorario", on_delete=models.CASCADE)
    nombre = models.CharField(max_length=255, blank=True)
    email = models.EmailField(blank=True)

    token_confirmacion = models.UUIDField(null=True, blank=True, unique=True)
    confirmada = models.BooleanField(default=False)
    bloqueada_hasta = models.DateTimeField(null=True, blank=True)


    usuario_id = models.UUIDField(null=True, blank=True, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    def esta_bloqueada(self):
        return not self.confirmada and self.bloqueada_hasta and self.bloqueada_hasta > timezone.now()


    def estado(self):
        if self.confirmada:
            return "ocupada"
        elif self.esta_bloqueada():
            return "bloqueada"
        return "libre"


    def __str__(self):
        return f"{self.bicicleta} - {self.franja} ({self.estado()})"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['bicicleta', 'franja'], name='unica_reserva_por_bici_y_franja')
        ]
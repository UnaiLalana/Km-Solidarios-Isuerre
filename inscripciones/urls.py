from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('reservas/', views.reservas, name='reservas'),
    path('reservas-data/', views.reservas_data, name='reservas_data'),
    path('reservar/<int:bici_id>/<int:franja_id>/', views.reservar_bici, name='reservar'),
    path('reservar/', views.reservar_nueva, name='reservar_nueva'),
    path('pendiente/<int:reserva_id>/', views.pendiente_confirmacion, name='pendiente_confirmacion'),
    path('confirmar/<uuid:token>/', views.confirmar_reserva, name='confirmar_reserva'),
    path('mis_reservas/', views.mis_reservas, name='mis_reservas'),
    path('resumen/<int:reserva_id>/', views.resumen_reserva, name='resumen_reserva'),
    path('recuperar-reservas/', views.recuperar_reservas, name='recuperar_reservas'),
    path('cancelar/<int:id>/', views.cancelar_reserva, name='cancelar_reserva'),
    path('api/estado-grid/', views.api_estado_grid, name='api_estado_grid'),
    path('api/grid-hora/<int:hora>/', views.api_grid_hora, name='api_grid_hora'),
    path('api/estado-reserva/<int:reserva_id>/', views.api_estado_reserva, name='api_estado_reserva'),
    path('api/cancelar-pendiente/<int:reserva_id>/', views.api_cancelar_pendiente, name='api_cancelar_pendiente'),
    path('api/bicis-disponibles/<int:franja_id>/', views.api_bicis_disponibles, name='api_bicis_disponibles'),
    path('info_reserva/<int:bici_id>/<int:franja_id>/', views.info_reserva, name='info_reserva'),
    path('borrar_reserva/<int:id>/', views.borrar_reserva, name='borrar_reserva'),
    path('test-500/', views.test_500),
    path('test-403/', views.test_403),
    path('test-400/', views.test_400),
    path('aviso_legal/', views.aviso_legal, name='aviso_legal'),
    path('privacidad/', views.privacidad, name='privacidad'),
]
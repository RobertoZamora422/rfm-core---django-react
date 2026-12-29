from django.urls import path, register_converter
from datetime import date
from . import views


class FechaConverter:
    regex = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    def to_python(self, value):
        d = date.fromisoformat(value)
        if not 2000 <= d.year <= 2100:
            raise ValueError()
        return d
    def to_url(self, value):
        return str(value)


register_converter(FechaConverter, "opfecha")
urlpatterns = [
    path("pases/<int:pid>/imagen/", views.PaseImagen.as_view()),
    path("pases/validar/", views.ValidarPase.as_view()),
    path("pases/entrada/", views.EntradaPase.as_view()),
    path("mensajes/", views.Mensajes.as_view()),
    path("mensajes/recordatorio/", views.PrepararRecordatorio.as_view()),
    path("mensajes/<int:aid>/registrar/", views.RegistrarEnvio.as_view()),
    path("semana/", views.Semana.as_view()),
    path("movimientos/", views.Movimientos.as_view()),
    path("extractos/", views.Extractos.as_view()),
    path("extractos/<int:cid>/capturar/", views.CapturarCredito.as_view()),
    path("movimientos/<int:mid>/verificar/", views.Verificar.as_view()),
    path("movimientos/<int:mid>/corregir/", views.CorregirComprobante.as_view()),
    path("jornadas/<opfecha:fecha>/", views.JornadaView.as_view()),
    path("jornadas/<opfecha:fecha>/cortes/", views.CortesJornada.as_view()),
    path("jornadas/<opfecha:fecha>/<str:accion>/", views.Accion.as_view()),
    path("jornadas/<opfecha:fecha>/grupos/<int:rid>/<str:accion>/", views.Accion.as_view()),
    path("jornadas/<opfecha:fecha>/grupos/<int:rid>/<str:accion>/<int:item>/", views.Accion.as_view()),
]

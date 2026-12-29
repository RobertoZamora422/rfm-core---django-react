from rest_framework.permissions import BasePermission
from .activacion import disponible

ROLES = {"RFM Caja": "caja", "RFM Atención": "atencion", "RFM Servicio": "servicio",
         "RFM Puerta": "puerta"}


def rol(user):
    if not user or not user.is_authenticated or not user.is_active or not disponible():
        return None
    if user.is_staff:
        return "administracion"
    grupos = list(user.groups.filter(name__in=ROLES).values_list("name", flat=True))
    return ROLES[grupos[0]] if len(grupos) == 1 else None


class AccesoOperaciones(BasePermission):
    def has_permission(self, request, view):
        perfil = rol(request.user)
        return perfil in view.roles

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from rest_framework import serializers
from rest_framework.response import Response

from .views import Operaciones, ADMIN, datos
from . import meta_ensayo as lab, meta_whatsapp as meta


class MetaEnvioInput(serializers.Serializer):
    intento=serializers.UUIDField()
    destino=serializers.RegexField(r"^[a-f0-9]{64}$")
    tipo=serializers.ChoiceField(choices=sorted(lab.TIPOS))
    confirmado=serializers.BooleanField()


class EstadoMeta(Operaciones):
    roles=ADMIN
    def get(self,request):
        return Response(lab.estado())


class SimularMeta(Operaciones):
    roles=ADMIN
    def post(self,request):
        lab.simular_recepcion()
        return Response(lab.estado())


class EnviarMeta(Operaciones):
    roles=ADMIN
    def post(self,request):
        d=datos(MetaEnvioInput,request)
        if d.pop("confirmado") is not True:
            raise serializers.ValidationError("Confirma expresamente el intento de prueba.")
        return Response(lab.enviar(**d,user=request.user))


@csrf_exempt
@require_http_methods(["GET","POST"])
def webhook(request):
    # Esta ruta solo se incluye en urls_ensayo. En simulación no admite
    # solicitudes externas; sin credenciales verificadas devuelve 404.
    if not getattr(settings,"RFM_META_ENSAYO",False):
        return HttpResponse(status=404)
    c=lab.canal()
    if c.modo!="sandbox":
        return HttpResponse(status=404)
    if request.method=="GET":
        try:
            challenge=meta.verificar_desafio(request.GET.get("hub.mode"),request.GET.get("hub.verify_token"),
                request.GET.get("hub.challenge"),c.verify_token)
        except meta.CanalBloqueado:
            return HttpResponse(status=403)
        response=HttpResponse(challenge,content_type="text/plain")
        response["Cache-Control"]="no-store"
        return response
    try:
        length=request.META.get("CONTENT_LENGTH","")
        if length and (not length.isdecimal() or int(length)>meta.MAX_RESPONSE):
            return HttpResponse(status=413)
        raw=request.body
    except RequestDataTooBig:
        return HttpResponse(status=413)
    try:
        lab.registrar_webhook(c,raw,request.headers.get("X-Hub-Signature-256"))
    except meta.CanalBloqueado:
        return HttpResponse(status=403)
    return HttpResponse(status=200)

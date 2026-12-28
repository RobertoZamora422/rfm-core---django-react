from django.conf import settings
from django.http import FileResponse, HttpResponseNotFound
from django.shortcuts import redirect
from django.urls import path, re_path
from .urls import urlpatterns as core_urls


def _html(request, archivo):
    if request.method not in {"GET", "HEAD"} or not archivo.is_file():
        return HttpResponseNotFound()
    response = FileResponse(archivo.open("rb"), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store"
    return response


def frontend(request):
    return _html(request, settings.FRONTEND_DIST / "index.html")


def operaciones_frontend(request):
    return _html(request, settings.FRONTEND_DIST / "operaciones" / "index.html")


urlpatterns = [
    path("", lambda request: redirect("/operaciones/")),
    *[item for item in core_urls if getattr(item, "name", None) != "api-root"],
    re_path(r"^operaciones(?:/.*)?$", operaciones_frontend),
    re_path(r"^(?!api(?:/|$)|admin(?:/|$)|assets(?:/|$)|ocr(?:/|$)|static(?:/|$)).+$", frontend),
]

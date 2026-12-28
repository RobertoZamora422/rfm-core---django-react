from django.conf import settings
from django.http import FileResponse, HttpResponseNotFound
from django.shortcuts import redirect
from django.urls import path, re_path
from .urls import urlpatterns as core_urls

def frontend(request):
    archivo = settings.FRONTEND_DIST / "index.html"
    if request.method not in {"GET","HEAD"} or not archivo.is_file():
        return HttpResponseNotFound()
    r = FileResponse(archivo.open("rb"), content_type="text/html; charset=utf-8")
    r["Cache-Control"] = "no-store"
    return r

urlpatterns = [
    path("", lambda request: redirect("/login")),
    *[item for item in core_urls if getattr(item, "name", None) != "api-root"],
    re_path(r"^(?!api(?:/|$)|admin(?:/|$)|assets(?:/|$)|ocr(?:/|$)|static(?:/|$)).+$", frontend),
]

"""Datos de autenticación y registros privados no se guardan en cachés HTTP."""
from django.utils.cache import patch_vary_headers


class ApiPrivadaSinCache:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/") and not request.path.startswith(
            ("/api/public/", "/api/pre-cotizacion/", "/api/health/", "/api/ready/")
        ):
            response["Cache-Control"] = "private, no-store"
            patch_vary_headers(response, ("Authorization", "Cookie"))
        return response

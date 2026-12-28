from django.http import HttpResponseNotFound

class AislarEnsayo:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(("/api/pre-cotizacion/", "/api/public/")):
            return HttpResponseNotFound("Este entorno solo admite operaciones de ensayo.")
        response = self.get_response(request)
        response["X-Robots-Tag"] = "noindex, nofollow"
        response["X-RFM-Environment"] = "ensayo"
        return response

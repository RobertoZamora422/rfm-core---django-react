"""La experiencia de Operaciones y la de CORE sirven documentos distintos."""
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase, override_settings


@override_settings(ROOT_URLCONF="config.urls_ensayo")
class EntradaEnsayoTests(SimpleTestCase):
    def test_entradas_independientes_y_api(self):
        with TemporaryDirectory() as directory:
            dist = Path(directory)
            (dist / "operaciones").mkdir()
            (dist / "index.html").write_text("<title>RFM Core</title>")
            (dist / "operaciones" / "index.html").write_text("<title>RFM Operaciones</title>")
            with override_settings(FRONTEND_DIST=dist):
                self.assertRedirects(self.client.get("/"), "/operaciones/", fetch_redirect_response=False)
                for url in ("/operaciones/", "/operaciones/agenda?fecha=2026-12-31", "/operaciones/caja",
                            "/operaciones/servicio", "/operaciones/puerta", "/operaciones/login"):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200, url)
                    self.assertEqual(b"".join(response.streaming_content), b"<title>RFM Operaciones</title>")
                    self.assertEqual(response["Cache-Control"], "no-store")
                response = self.client.get("/inicio")
                self.assertEqual(b"".join(response.streaming_content), b"<title>RFM Core</title>")
                self.assertEqual(self.client.get("/api/health/").status_code, 200)
                self.assertEqual(self.client.get("/api/operaciones/semana/").status_code, 401)
                self.assertEqual(self.client.post("/operaciones/caja").status_code, 404)
                self.assertEqual(self.client.get("/api/no-existe-ensayo/").status_code, 404)

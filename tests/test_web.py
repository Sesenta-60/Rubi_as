import unittest
from unittest.mock import patch

from herramientas import web


class FakeResponse:
    def __init__(self, contenido):
        self.contenido = contenido

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.contenido.encode("utf-8")


class BuscarWebTests(unittest.TestCase):
    def _feed(self, items):
        elementos = []
        for titulo, url, descripcion in items:
            elementos.append(
                "<item><title>%s</title><link>%s</link>"
                "<description>%s</description><source>Fuente de prueba</source>"
                "<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>"
                % (titulo, url, descripcion)
            )
        return "<rss><channel>%s</channel></rss>" % "".join(elementos)

    def test_busqueda_parcial_pide_revisar_contexto_sin_sustitucion_fija(self):
        ruido = "contenido irrelevante " * 80
        feed = self._feed([
            ("Envidia y su significado", "https://example.org/envidia", ruido),
        ])

        def responder(request, timeout):
            return FakeResponse(feed)

        consulta = "Que esta pasando con envidia y su jefe"
        with patch("herramientas.web.urllib.request.urlopen", side_effect=responder) as abrir:
            resultado = web.buscar_web(consulta, limite=3, profundidad=0)

        urls = [llamada.args[0].full_url for llamada in abrir.call_args_list]
        self.assertTrue(all("/news/search?format=rss" in url for url in urls))
        self.assertEqual(len(urls), 1)
        self.assertTrue(resultado.startswith("Búsqueda parcial:"))
        self.assertIn("Envidia y su significado", resultado)
        self.assertIn("[coincidencias literales] envidia", resultado)

    def test_descripcion_larga_no_hace_relevante_un_resultado(self):
        ruido = "resultado sin relacion " * 100
        feed = self._feed([
            ("Calendario Outlook", "https://outlook.example/", ruido),
        ])

        with patch(
            "herramientas.web.urllib.request.urlopen",
            return_value=FakeResponse(feed),
        ):
            resultado = web.buscar_web("Nvidia CEO", profundidad=0)

        self.assertTrue(resultado.startswith("FALLO:"))
        self.assertNotIn("Outlook", resultado)

    def test_fallback_duckduckgo_devuelve_fuente_sin_error(self):
        pagina = (
            '<a class="result-link" href="https://duckduckgo.com/l/'
            '?uddg=https%3A%2F%2Fnews.example%2Fnvidia">'
            "Nvidia CEO news</a>"
            '<td class="result-snippet">News about Nvidia CEO.</td>'
        )

        def responder(request, timeout):
            if "bing.com" in request.full_url:
                raise OSError("Bing no disponible")
            return FakeResponse(pagina)

        with patch("herramientas.web.urllib.request.urlopen", side_effect=responder):
            resultado = web.buscar_web("Nvidia CEO", profundidad=0)

        self.assertIn("Nvidia CEO news", resultado)
        self.assertIn("news.example", resultado)
        self.assertIn("DuckDuckGo", resultado)

    def test_consulta_en_espanol_ignora_verbos_de_pregunta(self):
        self.assertEqual(
            web.extraer_conceptos("Qué está pasando con Nvidia y su jefe"),
            ["nvidia", "jefe"],
        )


if __name__ == "__main__":
    unittest.main()

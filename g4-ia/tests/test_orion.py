import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import orion


class FakeResponse:
    """Dublê de resposta do urlopen: devolve JSON e um status."""

    def __init__(self, payload=None, status=200):
        self._payload = payload
        self.status = status

    def read(self, *_):
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class OrionTestCase(unittest.TestCase):
    def setUp(self):
        self.urls_pedidas = []
        self.metodos = []
        self.tenants_fora_do_ar = set()
        self.status_do_post = 201
        self.entidade_do_get = None
        self.erro_do_get = None

    def _fake_urlopen(self, request, timeout=None):
        tenant = request.get_header("Ngsild-tenant")
        self.urls_pedidas.append(request.full_url)
        self.metodos.append((request.get_method(), request.full_url))
        self.ultimo_corpo = request.data or b"{}"

        if tenant in self.tenants_fora_do_ar:
            raise URLError("broker fora do ar")

        if request.get_method() == "POST" and "/subscriptions" not in request.full_url:
            if self.status_do_post == 409:
                raise HTTPError(request.full_url, 409, "Already Exists", {}, None)
            return FakeResponse(status=self.status_do_post)
        if request.get_method() == "PATCH":
            return FakeResponse(status=204)

        if self.erro_do_get is not None:
            raise self.erro_do_get
        if self.entidade_do_get is not None:
            return FakeResponse(self.entidade_do_get)

        # GET de entidades: uma entidade por tenant, página única
        return FakeResponse([{"id": f"urn:ngsi-ld:Alert:{tenant}", "type": "Alert"}])

    def _patch(self):
        return patch.object(orion, "urlopen", self._fake_urlopen)


TENANTS = [("natal", "http://natal"), ("parnamirim", "http://metro")]


class CollectTests(OrionTestCase):
    def test_collect_nao_usa_local_true(self):
        with self._patch():
            orion.collect(TENANTS, ["Alert"])
        self.assertTrue(self.urls_pedidas)
        for url in self.urls_pedidas:
            self.assertNotIn("local=true", url)

    def test_collect_le_cada_tenant_no_broker_dele(self):
        """Sem isso, o `CitizenReport` dos outros municípios não chega: o G1
        tirou esse tipo da federação, e a consulta volta vazia, sem erro."""
        with self._patch():
            orion.collect(TENANTS, ["CitizenReport"])
        self.assertEqual(
            sorted(url.split("/ngsi-ld/")[0] for url in self.urls_pedidas),
            ["http://metro", "http://natal"],
        )

    def test_collect_marca_o_tenant_de_origem(self):
        with self._patch():
            resultado = orion.collect(TENANTS, ["Alert"])
        self.assertEqual(
            {e["_tenant"] for e in resultado["Alert"]}, {"natal", "parnamirim"}
        )

    def test_collect_segue_com_tenant_fora_do_ar(self):
        self.tenants_fora_do_ar = {"parnamirim"}
        with self._patch(), self.assertLogs("g4-ia", level="WARNING") as registro:
            resultado = orion.collect(TENANTS, ["Alert"])
        self.assertEqual([e["_tenant"] for e in resultado["Alert"]], ["natal"])
        self.assertIn("parnamirim", "\n".join(registro.output))


class GetEntityTests(OrionTestCase):
    def test_devolve_a_entidade_quando_existe(self):
        self.entidade_do_get = {"id": "urn:x", "type": "T"}
        with self._patch():
            self.assertEqual(
                orion.get_entity("http://b", "natal", "urn:x"),
                {"id": "urn:x", "type": "T"},
            )

    def test_devolve_none_quando_nao_existe(self):
        self.erro_do_get = HTTPError("http://b", 404, "Not Found", {}, None)
        with self._patch():
            self.assertIsNone(orion.get_entity("http://b", "natal", "urn:x"))


class UpsertTests(OrionTestCase):
    def test_upsert_cria_quando_nao_existe(self):
        with self._patch():
            status = orion.upsert_entity(
                "http://b", "natal", {"id": "urn:x", "type": "T"}
            )
        self.assertEqual(status, 201)
        self.assertEqual([m for m, _ in self.metodos], ["POST"])

    def test_patch_nao_reescreve_atributos_de_outro_grupo(self):
        """Reescrever status desfaria a aprovação que o gestor deu pelo G5."""
        self.status_do_post = 409
        self.corpos = []
        with self._patch():
            orion.upsert_entity(
                "http://b", "natal",
                {"id": "urn:x", "type": "T",
                 "status": {"type": "Property", "value": "emAnalise"},
                 "summary": {"type": "Property", "value": "texto"}},
                patch_exclude=("status",),
            )
        corpo = json.loads(self.ultimo_corpo)
        self.assertNotIn("status", corpo)
        self.assertIn("summary", corpo)

    def test_upsert_recusa_status_http_inesperado(self):
        self.status_do_post = 200
        with self._patch(), self.assertRaises(ValueError):
            orion.upsert_entity("http://b", "natal", {"id": "urn:x", "type": "T"})

    def test_upsert_faz_patch_quando_ja_existe(self):
        self.status_do_post = 409
        with self._patch():
            status = orion.upsert_entity(
                "http://b", "natal", {"id": "urn:x", "type": "T"}
            )
        self.assertEqual(status, 204)
        metodo, url = self.metodos[-1]
        self.assertEqual(metodo, "PATCH")
        self.assertTrue(url.endswith("entities/urn:x/attrs"), url)


if __name__ == "__main__":
    unittest.main()

"""Testa a rota /policy-recommendation subindo o servidor de verdade."""

import json
import unittest
from datetime import datetime, timezone
from contextlib import ExitStack
from http.server import ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import webhook
from tests.test_correlation import cenario_br101


AGORA = datetime(2026, 12, 19, 16, 44, tzinfo=timezone.utc)


class RotaPolicyRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.publicadas = []
        webhook.AIWebhook.groq_api_key = ""
        webhook.AIWebhook.broker_uri = "http://broker"
        webhook.AIWebhook.broker_tenants = [("natal", "http://broker"),
                                            ("parnamirim", "http://metro")]
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), webhook.AIWebhook)
        self.porta = self.server.server_address[1]
        Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _upsert(self, broker_uri, tenant, entity, patch_exclude=()):
        self.publicadas.append((broker_uri, tenant, entity))
        self.patch_exclude = patch_exclude
        return 201

    def post(self, caminho):
        request = Request(f"http://127.0.0.1:{self.porta}{caminho}", method="POST")
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read() or b"{}")
        except HTTPError as error:
            return error.code, {}

    def _patches(self, entidades, existente=None):
        """Dubla as duas bordas de rede e o relógio."""
        pilha = ExitStack()
        for alvo, substituto in (
            ("collect", lambda *a, **k: entidades),
            ("upsert_entity", self._upsert),
            ("utc_now", lambda: AGORA),
            ("get_entity", lambda *a, **k: existente),
        ):
            pilha.enter_context(patch.object(webhook, alvo, substituto))
        return pilha

    def test_nao_mexe_em_recomendacao_que_o_gestor_ja_decidiu(self):
        """Depois de decidida, a evidência que embasou a decisão congela."""
        ja_aprovada = {
            "id": "urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630",
            "status": {"type": "Property", "value": "aprovada"},
        }
        with self._patches(cenario_br101(), existente=ja_aprovada):
            status, corpo = self.post("/policy-recommendation")
        self.assertEqual(status, 200)
        self.assertEqual(self.publicadas, [])
        self.assertEqual(
            corpo["preservadas"],
            ["urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630"],
        )

    def test_rejeitada_tambem_fica_congelada(self):
        ja_rejeitada = {
            "id": "urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630",
            "status": {"type": "Property", "value": "rejeitada"},
        }
        with self._patches(cenario_br101(), existente=ja_rejeitada):
            _, corpo = self.post("/policy-recommendation")
        self.assertEqual(self.publicadas, [])
        self.assertEqual(len(corpo["preservadas"]), 1)

    def test_em_analise_continua_sendo_atualizada(self):
        em_analise = {
            "id": "urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630",
            "status": {"type": "Property", "value": "emAnalise"},
        }
        with self._patches(cenario_br101(), existente=em_analise):
            _, corpo = self.post("/policy-recommendation")
        self.assertEqual(len(self.publicadas), 1)
        self.assertEqual(corpo["preservadas"], [])

    def test_rota_publica_e_responde_com_os_ids(self):
        with self._patches(cenario_br101()):
            status, corpo = self.post("/policy-recommendation")
        self.assertEqual(status, 200)
        self.assertEqual(corpo["candidatos"], 1)
        self.assertEqual(
            corpo["publicadas"],
            ["urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630"],
        )

    def test_rota_le_cada_municipio_no_broker_dele(self):
        """O `CitizenReport` saiu da federação do G1: lendo tudo pelo broker de
        Natal, os relatos dos outros municípios voltariam vazios, sem erro."""
        lidos = []

        def _collect(tenants, types):
            lidos.append((list(tenants), list(types)))
            return cenario_br101()

        with self._patches(cenario_br101()):
            with patch.object(webhook, "collect", _collect):
                status, _ = self.post("/policy-recommendation")

        self.assertEqual(status, 200)
        self.assertEqual(
            lidos,
            [(
                [("natal", "http://broker"), ("parnamirim", "http://metro")],
                list(webhook.CORRELATION_TYPES),
            )],
        )
        self.assertIn("CitizenReport", lidos[0][1])

    def test_rota_responde_404_sem_candidato(self):
        with self._patches({"Alert": [], "TrafficFlowObserved": [],
                            "CitizenReport": []}):
            status, _ = self.post("/policy-recommendation")
        self.assertEqual(status, 404)

    def test_com_severidades_iguais_o_lider_sai_pelo_desempate_de_id(self):
        with self._patches(cenario_br101()):
            self.post("/policy-recommendation")
        broker_uri, tenant, _ = self.publicadas[0]
        self.assertEqual(tenant, "natal")
        self.assertEqual(broker_uri, "http://broker")

    def test_publica_no_broker_do_municipio_do_alerta_mais_severo(self):
        entidades = cenario_br101()
        # rebaixa o alerta de Natal: a liderança passa para Parnamirim,
        # que mora no outro broker
        entidades["Alert"][1]["severity"] = {"type": "Property", "value": "medium"}
        with self._patches(entidades):
            self.post("/policy-recommendation")
        broker_uri, tenant, _ = self.publicadas[0]
        self.assertEqual(tenant, "parnamirim")
        self.assertEqual(broker_uri, "http://metro")

    def test_republicacao_nao_mexe_no_status_que_pertence_ao_g5(self):
        with self._patches(cenario_br101()):
            self.post("/policy-recommendation")
        self.assertIn("status", self.patch_exclude)
        self.assertIn("citizenResponse", self.patch_exclude)

    def test_rota_responde_503_sem_broker_configurado(self):
        webhook.AIWebhook.broker_uri = ""
        status, _ = self.post("/policy-recommendation")
        self.assertEqual(status, 503)

    def test_entidade_publicada_usa_scope_level_e_nao_scope(self):
        with self._patches(cenario_br101()):
            self.post("/policy-recommendation")
        _, _, entidade = self.publicadas[0]
        self.assertNotIn("scope", entidade)
        self.assertEqual(entidade["scopeLevel"]["value"], "inter")


class ConfiguracaoTenantsTests(unittest.TestCase):
    def test_parse_tenants_usa_broker_padrao_quando_nao_ha_arroba(self):
        self.assertEqual(
            webhook.parse_tenants("natal,parnamirim", "http://padrao"),
            [("natal", "http://padrao"), ("parnamirim", "http://padrao")],
        )

    def test_parse_tenants_aceita_broker_proprio_por_tenant(self):
        self.assertEqual(
            webhook.parse_tenants("natal,parnamirim@http://metro:1026", "http://padrao"),
            [("natal", "http://padrao"), ("parnamirim", "http://metro:1026")],
        )

    def test_os_cinco_municipios_da_grande_natal_mapeiam_para_seus_tenants(self):
        """O módulo não é de Natal: vale para qualquer município da região."""
        metro = "http://orion-metro:1026"
        tenants = webhook.parse_tenants(
            f"natal,parnamirim@{metro},saogoncalo@{metro},macaiba@{metro},"
            f"extremoz@{metro}",
            "http://orion-natal:1026",
        )
        esperado = {
            "Natal": ("natal", "http://orion-natal:1026"),
            "Parnamirim": ("parnamirim", metro),
            "SaoGoncalo": ("saogoncalo", metro),
            "Macaiba": ("macaiba", metro),
            "Extremoz": ("extremoz", metro),
        }
        for slug, alvo in esperado.items():
            with self.subTest(municipio=slug):
                self.assertEqual(
                    webhook.tenant_of(f"urn:ngsi-ld:Municipality:{slug}", tenants),
                    alvo,
                )

    def test_parse_tenants_ignora_entradas_vazias(self):
        self.assertEqual(
            webhook.parse_tenants(" natal , ,", "http://padrao"),
            [("natal", "http://padrao")],
        )


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import recommendation
from correlation import Candidate
from recommendation import GROQ_MODEL, build_entity, recommendation_id, write_summary


AGORA = datetime(2026, 12, 19, 16, 44, tzinfo=timezone.utc)
MUN_PNM = "urn:ngsi-ld:Municipality:Parnamirim"
MUN_NAT = "urn:ngsi-ld:Municipality:Natal"


def candidato(evidence=None, corridor="BR-101", scope_value="inter"):
    return Candidate(
        corridor=corridor,
        municipality=MUN_PNM,
        municipalities=[MUN_NAT, MUN_PNM],
        alerts=[{"id": "urn:ngsi-ld:Alert:Parnamirim:BR101-acidente"}],
        flows=[{"id": "urn:ngsi-ld:TrafficFlowObserved:Parnamirim:BR101"}],
        reports=[
            {"id": "urn:ngsi-ld:CitizenReport:g4-pnm-br101-01"},
            {"id": "urn:ngsi-ld:CitizenReport:g4-nat-br101-01"},
        ],
        evidence=evidence if evidence is not None else ["um", "dois", "tres"],
        scope_value=scope_value,
    )


class IdentificadorTests(unittest.TestCase):
    def test_id_e_estavel_dentro_da_mesma_janela(self):
        a = recommendation_id(candidato(), datetime(2026, 12, 19, 16, 44, tzinfo=timezone.utc), 30)
        b = recommendation_id(candidato(), datetime(2026, 12, 19, 16, 59, tzinfo=timezone.utc), 30)
        self.assertEqual(a, b)
        self.assertEqual(a, "urn:ngsi-ld:PolicyRecommendation:g4-br-101-202612191630")

    def test_id_muda_na_janela_seguinte(self):
        a = recommendation_id(candidato(), datetime(2026, 12, 19, 16, 44, tzinfo=timezone.utc), 30)
        b = recommendation_id(candidato(), datetime(2026, 12, 19, 17, 5, tzinfo=timezone.utc), 30)
        self.assertNotEqual(a, b)

    def test_slug_do_corredor_com_pontos_e_espacos(self):
        gerado = recommendation_id(
            candidato(corridor="Av. Prudente de Morais"), AGORA, 30
        )
        self.assertEqual(
            gerado,
            "urn:ngsi-ld:PolicyRecommendation:g4-av-prudente-de-morais-202612191630",
        )


class EntidadeTests(unittest.TestCase):
    def test_entidade_tem_todos_os_campos_exigidos_pelo_schema(self):
        entidade = build_entity(candidato(), "texto", now=AGORA)
        for campo in ("id", "type", "municipality", "summary", "status", "evidence"):
            self.assertIn(campo, entidade)
        self.assertEqual(entidade["type"], "PolicyRecommendation")
        self.assertEqual(entidade["status"]["value"], "emAnalise")

    def test_escopo_sai_sob_o_nome_configurado_e_nunca_como_scope(self):
        entidade = build_entity(candidato(), "texto", now=AGORA)
        self.assertNotIn("scope", entidade)
        self.assertEqual(entidade["scopeLevel"]["value"], "inter")

    def test_nome_do_atributo_de_escopo_e_configuravel(self):
        with patch.object(recommendation, "SCOPE_ATTRIBUTE", "escopo"):
            entidade = build_entity(candidato(), "texto", now=AGORA)
        self.assertEqual(entidade["escopo"]["value"], "inter")
        self.assertNotIn("scopeLevel", entidade)

    def test_evidence_continua_lista_com_um_item_so(self):
        entidade = build_entity(candidato(evidence=["unico"]), "texto", now=AGORA)
        self.assertIsInstance(entidade["evidence"]["value"], list)
        self.assertEqual(entidade["evidence"]["value"], ["unico"])

    def test_relacionamentos_apontam_para_os_urns_certos(self):
        entidade = build_entity(candidato(), "texto", now=AGORA)
        self.assertEqual(entidade["municipality"]["object"], MUN_PNM)
        self.assertEqual(
            entidade["affectedMunicipalities"]["object"], [MUN_NAT, MUN_PNM]
        )
        self.assertIn(
            "urn:ngsi-ld:CitizenReport:g4-pnm-br101-01",
            entidade["sourceReports"]["object"],
        )

    def test_summary_e_corridor_vao_como_property(self):
        entidade = build_entity(candidato(), "a proposta", now=AGORA)
        self.assertEqual(entidade["summary"]["value"], "a proposta")
        self.assertEqual(entidade["corridor"]["value"], "BR-101")

    def test_contexto_e_o_do_contrato(self):
        entidade = build_entity(candidato(), "texto", now=AGORA)
        self.assertEqual(entidade["@context"], "http://g1-context/context.jsonld")

    def test_llm_model_sempre_presente_para_a_procedencia_nao_ficar_velha(self):
        """Atributo condicional + PATCH de merge deixaria crédito ao modelo que não escreveu."""
        sem = build_entity(candidato(), "texto", now=AGORA)
        self.assertEqual(sem["llmModel"]["value"], "fallback")
        com = build_entity(candidato(), "texto", now=AGORA, model="openai/gpt-oss-120b")
        self.assertEqual(com["llmModel"]["value"], "openai/gpt-oss-120b")


class RespostaGroq:
    def __init__(self, conteudo):
        self._conteudo = conteudo

    def read(self, *_):
        return json.dumps(
            {"choices": [{"message": {"content": self._conteudo}}]}
        ).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class TextoTests(unittest.TestCase):
    def setUp(self):
        self.candidato = candidato(
            evidence=[
                "Alerta de trafficJam na BR-101, severidade high (urn:a)",
                "Velocidade média de 13.1 km/h no trecho Parnamirim, via congestionada (urn:f)",
                "5 relatos de cidadãos sobre BR-101 em Natal e Parnamirim",
            ]
        )

    def _groq(self, resultado):
        def fake(request, timeout=None):
            if isinstance(resultado, Exception):
                raise resultado
            return RespostaGroq(resultado)
        return patch.object(recommendation, "urlopen", fake)

    def test_usa_o_texto_do_groq_quando_responde(self):
        with self._groq("proposta gerada"), self.assertLogs("g4-ia", level="INFO"):
            texto, modelo = write_summary(self.candidato, "chave")
        self.assertEqual(texto, "proposta gerada")
        self.assertEqual(modelo, GROQ_MODEL)

    def test_cai_no_fallback_sem_chave(self):
        texto, modelo = write_summary(self.candidato, None)
        self.assertIsNone(modelo)
        self.assertIn("BR-101", texto)

    def test_cai_no_fallback_quando_o_groq_falha(self):
        erro = HTTPError("http://groq", 429, "Too Many Requests", {}, None)
        with self._groq(erro), self.assertLogs("g4-ia", level="INFO"):
            texto, modelo = write_summary(self.candidato, "chave")
        self.assertIsNone(modelo)
        self.assertTrue(texto.strip())

    def test_cai_no_fallback_quando_a_rede_falha(self):
        with self._groq(URLError("sem rede")), self.assertLogs("g4-ia", level="INFO"):
            texto, modelo = write_summary(self.candidato, "chave")
        self.assertIsNone(modelo)
        self.assertIn("BR-101", texto)

    def test_cai_no_fallback_quando_o_groq_devolve_vazio(self):
        with self._groq("   "), self.assertLogs("g4-ia", level="INFO"):
            texto, modelo = write_summary(self.candidato, "chave")
        self.assertIsNone(modelo)
        self.assertTrue(texto.strip())

    def test_fallback_cita_as_evidencias(self):
        texto, _ = write_summary(self.candidato, None)
        self.assertIn("5 relatos de cidadãos", texto)

    def test_registra_o_prompt_no_log(self):
        with self._groq("proposta"), self.assertLogs("g4-ia", level="INFO") as registro:
            write_summary(self.candidato, "chave")
        juntado = "\n".join(registro.output).lower()
        self.assertIn("prompt", juntado)
        self.assertIn(GROQ_MODEL.lower(), juntado)

    def test_entidade_com_fallback_tem_summary_nao_vazio(self):
        """O schema exige summary com minLength 1 mesmo sem o Groq."""
        texto, modelo = write_summary(self.candidato, None)
        entidade = build_entity(self.candidato, texto, now=AGORA, model=modelo)
        self.assertTrue(entidade["summary"]["value"].strip())
        self.assertEqual(entidade["llmModel"]["value"], "fallback")


if __name__ == "__main__":
    unittest.main()

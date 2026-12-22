"""Testes da ponte, sem rede. Uso: cd ponte && python3 -m unittest"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

import ponte
from relato import GAZETTEER, MUNICIPIOS, TEMA_POR_TAG, limpar_texto, montar

SALT = b"salt-de-teste"
SCHEMA = Path(__file__).parents[2] / "contrato/schemas/CitizenReport.schema.json"


def post(texto, cidade="natal", autor="maria", tags=(), mencoes=(), numero="1", visibilidade="public"):
    return {
        "id": numero,
        "uri": f"https://{cidade}.fala.test/ap/users/9/statuses/{numero}",
        "content": f"<p>{texto}</p>",
        "created_at": "2026-12-20T07:42:00.000Z",
        "visibility": visibilidade,
        "tags": [{"name": t} for t in tags],
        "mentions": [{"username": c, "url": f"https://{c}.fala.test/@{c}"} for c in mencoes],
        "account": {"username": autor, "acct": autor, "url": f"https://{cidade}.fala.test/@{autor}"},
    }


class Relato(unittest.TestCase):
    def montar(self, *args, **kwargs):
        return montar(post(*args, **kwargs), SALT)

    def test_br101_liga_ao_trecho_do_municipio(self):
        tenant, e = self.montar("Parado na BR-101 sentido Natal", "parnamirim", tags=["trânsito"])
        self.assertEqual(tenant, "parnamirim")
        self.assertEqual(e["theme"]["value"], "transito")
        self.assertEqual(e["refRoadSegment"]["object"], "urn:ngsi-ld:RoadSegment:Parnamirim:BR101")
        self.assertEqual(e["address_string"]["value"], "BR-101, Parnamirim")

    def test_sem_local_usa_centroide_e_omite_campos(self):
        _, e = self.montar("Semáforo apagado", tags=["transito"])
        self.assertEqual(e["location"]["value"]["coordinates"], MUNICIPIOS["natal"]["centroide"])
        self.assertNotIn("address_string", e)
        self.assertNotIn("refRoadSegment", e)

    def test_ordem_do_municipio(self):
        self.assertEqual(self.montar("buraco na rua", tags=["saude", "macaiba"])[0], "macaiba")
        self.assertEqual(self.montar("buraco em Nova Parnamirim", mencoes=["natal"])[0], "parnamirim")
        self.assertEqual(self.montar("buraco na rua", mencoes=["parnamirim"])[0], "parnamirim")
        self.assertEqual(self.montar("buraco na rua")[0], "natal")

    def test_tema_por_palavra_e_outro(self):
        self.assertEqual(self.montar("o ônibus não passou")[1]["theme"]["value"], "transporte")
        self.assertEqual(self.montar("quando liberam a BR-101?")[1]["theme"]["value"], "transito")
        self.assertEqual(self.montar("ônibus parado na BR-101 #x", tags=["onibus"])[1]["theme"]["value"], "transporte")
        self.assertEqual(self.montar("falta poda de árvore")[1]["theme"]["value"], "outro")

    def test_lgpd_no_texto(self):
        html = (
            '<span class="h-card"><a href="https://x">@<span>natal</span></a></span> fale com '
            "@ze@natal.fala.test, ze@mail.com, (84) 99999-1234, 123.456.789-09 https://a.b/c<br>na BR-101 &amp; 40 min"
        )
        limpo = limpar_texto(html)
        for pessoal in ["@", "ze", "mail", "99999", "1234", "456", "http"]:
            self.assertNotIn(pessoal, limpo)
        self.assertIn("na BR-101 & 40 min", limpo)

    def test_nada_identifica_autor_nem_post(self):
        status = post("teste na BR-101", autor="maria")
        texto = json.dumps(montar(status, SALT)[1])
        self.assertNotIn("maria", texto)
        self.assertNotIn(status["uri"], texto)
        self.assertNotEqual(montar(status, SALT)[1]["id"], montar(status, b"outro")[1]["id"])

    def test_so_mencao_nao_vira_relato(self):
        self.assertIsNone(self.montar("@natal", mencoes=["natal"]))

    def test_valido_no_schema_do_g1(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema não instalado")
        schema = json.loads(SCHEMA.read_text("utf-8"))
        jsonschema.validate(self.montar("sem local")[1], schema)
        jsonschema.validate(self.montar("BR-101 em Neópolis", tags=["onibus"])[1], schema)

    def test_gazetteer_coerente(self):
        for lugar in GAZETTEER["lugares"]:
            with self.subTest(lugar["nome"]):
                self.assertIn(lugar["municipio"], MUNICIPIOS)
                lon, lat = lugar["coordenadas"]
                self.assertTrue(-35.5 < lon < -35.1 and -6.05 < lat < -5.6)


class Hashtags(unittest.TestCase):
    def test_grupos_cobrem_os_temas_no_limite_do_mastodon(self):
        grupos = ponte.GRUPOS_TAGS.values()
        self.assertTrue(all(len(g) <= 4 for g in grupos))
        self.assertEqual({t for g in grupos for t in g}, set(TEMA_POR_TAG))


class Leitura(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.banco = ponte.abrir_banco(Path(pasta.name))
        self.addCleanup(self.banco.close)
        self.gravados = []

    def gravar(self, tenant, entidade):
        self.gravados.append((tenant, entidade["id"]))
        return True

    def processar(self, status, instancia="natal"):
        ponte.processar(self.banco, SALT, instancia, status, self.gravar)

    def test_mesmo_post_por_duas_fontes_grava_uma_vez(self):
        self.processar(post("na BR-101"))
        self.processar(post("na BR-101"), "parnamirim")
        self.assertEqual(len(self.gravados), 1)

    def test_ignora_conta_oficial_e_post_restrito(self):
        self.processar(post("resposta #transito", autor="natal", tags=["transito"]))
        self.processar(post("segredo", visibilidade="direct"))
        self.processar(post("segredo", visibilidade="private"))
        self.assertEqual(self.gravados, [])

    def test_autor_de_outro_servidor_nao_derruba_a_ponte(self):
        status = post("buraco na rua", mencoes=["natal", "parnamirim"])
        status["uri"] = "https://mastodon.social/users/x/statuses/7"
        self.processar(status, "parnamirim")
        self.assertEqual([t for t, _ in self.gravados], ["parnamirim"])

    def test_homonimo_da_conta_oficial_em_outra_instancia_vale(self):
        self.processar(post("na BR-101", cidade="parnamirim", autor="natal"))
        self.assertEqual(len(self.gravados), 1)

    @staticmethod
    def mastodon(itens, paginadas):
        """Como o Mastodon: sem min_id, os mais recentes; com min_id, os logo depois dele."""

        def buscar(limit, min_id=None):
            if min_id is None:
                return list(reversed(itens))[:limit]
            paginadas.append(min_id)
            return list(reversed([i for i in itens if int(i["id"]) > int(min_id)][:limit]))

        return buscar

    def test_queda_no_meio_retoma_sem_perder_nem_repetir(self):
        itens = [{"id": str(i)} for i in range(1, 6)]
        vistos, falhar = [], {"3"}
        buscar = self.mastodon(itens, [])

        def tratar(item):
            if item["id"] in falhar:
                raise requests.ConnectionError("fora do ar")
            vistos.append(item["id"])

        ponte.salvar_cursor(self.banco, "f", "0")
        with self.assertRaises(requests.ConnectionError):
            ponte.ler_fonte(self.banco, "f", buscar, tratar)
        falhar.clear()
        ponte.ler_fonte(self.banco, "f", buscar, tratar)
        self.assertEqual(vistos, ["1", "2", "3", "4", "5"])

    def test_consulta_normal_nao_pagina(self):
        # O Mastodon permite só 300 consultas paginadas por conta a cada 15 min.
        itens, paginadas, vistos = [{"id": str(i)} for i in range(1, 7)], [], []
        ponte.salvar_cursor(self.banco, "f", "4")
        with mock.patch.object(ponte, "LOTE", 3):
            ponte.ler_fonte(self.banco, "f", self.mastodon(itens, paginadas), lambda i: vistos.append(i["id"]))
        self.assertEqual((vistos, paginadas), (["5", "6"], []))

    def test_rajada_maior_que_o_lote_pagina_sem_perder(self):
        itens, paginadas, vistos = [{"id": str(i)} for i in range(1, 8)], [], []
        ponte.salvar_cursor(self.banco, "f", "0")
        with mock.patch.object(ponte, "LOTE", 2):
            ponte.ler_fonte(self.banco, "f", self.mastodon(itens, paginadas), lambda i: vistos.append(i["id"]))
        self.assertEqual(vistos, [str(i) for i in range(1, 8)])
        self.assertEqual(paginadas, ["0", "2", "4", "6", "7"])

    def test_so_descarta_dado_invalido(self):
        def responde(codigo):
            resposta = mock.Mock(status_code=codigo, text="")
            with mock.patch.object(ponte.requests, "post", return_value=resposta):
                return ponte.gravar_no_orion("natal", {"id": "urn:x"})

        self.assertTrue(responde(204))
        with self.assertLogs("ponte", "ERROR"):
            self.assertFalse(responde(400))
        for codigo in (401, 404, 429, 503):
            with self.subTest(codigo), self.assertRaises(requests.HTTPError):
                responde(codigo)

    def test_primeira_leitura_nao_importa_historico(self):
        vistos = []
        ponte.ler_fonte(self.banco, "f", lambda limit: [{"id": "9"}], vistos.append)
        self.assertEqual(vistos, [])
        self.assertEqual(
            self.banco.execute("SELECT ultimo_id FROM cursor").fetchone()[0], "9"
        )


if __name__ == "__main__":
    unittest.main()

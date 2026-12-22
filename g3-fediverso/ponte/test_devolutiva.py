"""Testes da devolutiva, sem rede. Uso: cd ponte && python3 -m unittest"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

import devolutiva

R1, R2, R3 = (f"urn:ngsi-ld:CitizenReport:{i}" for i in "123")


def rec(resposta="Use o desvio.", cidade="Natal", evidencias=(), status="aprovada", quando="2026-12-19T01:00:00.000Z"):
    d = {
        "id": "urn:ngsi-ld:PolicyRecommendation:x",
        "municipality": {"object": f"urn:ngsi-ld:Municipality:{cidade}"},
        "status": {"value": status, "modifiedAt": quando},
        "evidence": {"value": evidencias},
    }
    if resposta is not None:
        d["citizenResponse"] = {"value": resposta}
    return d


class Devolutiva(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.banco = devolutiva.abrir_banco(Path(pasta.name))
        self.addCleanup(self.banco.close)
        self.banco.executemany(
            "INSERT INTO relato VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("u1", R1, "natal", "natal", "11", "maria"),
                ("u2", R2, "parnamirim", "parnamirim", "22", "ana"),
                ("u3", R3, "macaiba", "parnamirim", "33", "pedro"),
            ],
        )
        self.postados, self.fechados = [], []

    def destinos(self, r):
        return [p["destino"] for p in devolutiva.planejar(self.banco, r)]

    def publicar(self, r, postar=None):
        def padrao(_, __, post):
            self.postados.append(post["destino"])
            return True

        devolutiva.publicar(
            self.banco, {}, r, postar or padrao, lambda p: self.fechados.append(p["destino"])
        )

    def test_sem_texto_aprovado_nada_sai(self):
        self.assertEqual(self.destinos(rec(None, evidencias=[R1])), [])
        self.assertEqual(self.destinos(rec("  ", evidencias=[R1])), [])
        self.assertEqual(self.destinos(rec(status="emAnalise", evidencias=[R1])), [])
        self.assertEqual(self.destinos(rec(status="rejeitada", evidencias=[R1])), [])

    def test_conta_oficial_e_threads(self):
        posts = devolutiva.planejar(self.banco, rec(evidencias=[R1, "urn:ngsi-ld:Alert:a"]))
        self.assertEqual([p["destino"] for p in posts], ["conta:natal", R1])
        self.assertEqual(posts[0]["texto"], "Resposta da gestão de Natal: Use o desvio.")
        self.assertEqual(posts[1]["texto"], "@maria Use o desvio.")
        self.assertEqual(posts[1]["in_reply_to_id"], "11")

    def test_evidencia_unica_vem_como_texto(self):
        self.assertEqual(self.destinos(rec(evidencias=R1)), ["conta:natal", R1])

    def test_formato_do_g4_e_recomendacao_nao_e_alterada(self):
        r = rec(evidencias=["2 relatos de cidadãos sobre BR-101 (urn:ngsi-ld:Alert:a)"])
        r["sourceReports"] = {"object": [R1, R2]}
        self.assertEqual(self.destinos(r), ["conta:natal", "conta:parnamirim", R1, R2])
        self.assertEqual(r["sourceReports"]["object"], [R1, R2])

    def test_relatos_de_duas_cidades_publicam_nas_duas(self):
        self.assertEqual(
            self.destinos(rec(evidencias=[R1, R2])), ["conta:natal", "conta:parnamirim", R1, R2]
        )

    def test_municipios_afetados_recebem_o_post_oficial(self):
        r = rec(cidade="SaoGoncalo")
        r["affectedMunicipalities"] = {
            "object": [f"urn:ngsi-ld:Municipality:{m}" for m in ("SaoGoncalo", "Natal", "Parnamirim", "X")]
        }
        self.assertEqual(self.destinos(r), ["conta:natal", "conta:parnamirim"])
        r["affectedMunicipalities"] = {"object": "urn:ngsi-ld:Municipality:Natal"}
        self.assertEqual(self.destinos(r), ["conta:natal"])

    def test_municipio_sem_instancia_usa_a_do_relato(self):
        self.assertEqual(self.destinos(rec(cidade="Macaiba", evidencias=[R3])), ["conta:parnamirim", R3])
        self.assertEqual(self.destinos(rec(cidade="Macaiba")), [])

    def test_texto_longo_demais_nao_sai_pela_metade(self):
        self.assertEqual(self.destinos(rec("x" * 480, evidencias=[R1])), [])

    def test_nao_repete_e_fecha_relato(self):
        self.publicar(rec(evidencias=[R1]))
        self.publicar(rec(evidencias=[R1]))
        self.assertEqual(self.postados, ["conta:natal", R1])
        self.assertEqual(self.fechados, [R1])

    def test_falha_no_meio_retoma_do_que_falta(self):
        def falha_na_thread(_, __, post):
            if post["destino"] == R1:
                raise requests.ConnectionError
            self.postados.append(post["destino"])
            return True

        with self.assertRaises(requests.ConnectionError):
            self.publicar(rec(evidencias=[R1]), falha_na_thread)
        self.publicar(rec(evidencias=[R1]))
        self.assertEqual(self.postados, ["conta:natal", R1])

    def test_so_aprovacoes_novas_e_tenant_fora_do_ar_nao_para_os_outros(self):
        def ler(tenant):
            if tenant == "natal":
                raise requests.ConnectionError
            if tenant == "macaiba":
                return [rec(quando="2026-12-18T00:00:00.000Z"), rec()]
            return []

        vistos = []
        with mock.patch.object(devolutiva, "ler_aprovadas", ler), self.assertLogs("devolutiva"):
            falhou = devolutiva.ciclo(self.banco, vistos.append, desde="2026-12-19T00:00:00.000Z")
        self.assertTrue(falhou)
        self.assertEqual(len(vistos), 1)

    def test_falha_ao_fechar_nao_repete_a_resposta(self):
        orion_fora = [True]

        def fechar(post):
            if orion_fora[0]:
                raise requests.HTTPError("401")
            self.fechados.append(post["destino"])

        r = rec(evidencias=[R1])
        with self.assertLogs("devolutiva", "WARNING"):
            devolutiva.publicar(self.banco, {}, r, lambda _, __, p: self.postados.append(p["destino"]) or True, fechar)
            devolutiva.publicar(self.banco, {}, r, lambda _, __, p: self.postados.append(p["destino"]) or True, fechar)
        self.assertEqual(self.postados, ["conta:natal", R1])
        self.assertEqual(self.fechados, [])
        orion_fora[0] = False
        devolutiva.publicar(self.banco, {}, r, lambda *_: self.fail("postou de novo"), fechar)
        devolutiva.publicar(self.banco, {}, r, lambda *_: self.fail("postou de novo"), fechar)
        self.assertEqual(self.fechados, [R1])

    def test_recomendacao_malformada_nao_para_as_outras(self):
        sem_municipio = {"id": "urn:ngsi-ld:PolicyRecommendation:ruim", "status": {"value": "aprovada"}}
        boa = rec(evidencias=[R1])
        vistos = []

        def tratar(r):
            devolutiva.planejar(self.banco, r)
            vistos.append(r["id"])

        devolutiva.MALFORMADAS.clear()
        ler = lambda tenant: [sem_municipio, boa] if tenant == "natal" else []
        with mock.patch.object(devolutiva, "ler_aprovadas", ler), self.assertLogs("devolutiva", "ERROR") as logs:
            self.assertFalse(devolutiva.ciclo(self.banco, tratar))
            devolutiva.ciclo(self.banco, tratar)
        self.assertEqual(vistos, [boa["id"], boa["id"]])
        self.assertEqual(len(logs.records), 1)
        self.assertEqual(self.destinos({**boa, "municipality": None}), [])


if __name__ == "__main__":
    unittest.main()

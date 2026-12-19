import unittest
from pathlib import Path

from app import tipos_da_leitura
from politica import Politicas

POLITICAS = Path(__file__).resolve().parents[2] / "contrato" / "politicas"


class TestPolitica(unittest.TestCase):
    def setUp(self):
        self.p = Politicas.carregar(POLITICAS)

    def test_natal_le_onibus_de_parnamirim(self):
        d = self.p.avaliar("parnamirim", "Vehicle", "natal")
        self.assertEqual((d.decisao, d.motivo), ("permitiria", "permissão ODRL"))

    def test_natal_nao_le_relatos_de_parnamirim(self):
        d = self.p.avaliar("parnamirim", "CitizenReport", "natal")
        self.assertEqual((d.decisao, d.motivo), ("bloquearia", "proibição ODRL"))

    def test_parnamirim_le_os_proprios_relatos(self):
        self.assertEqual(self.p.avaliar("parnamirim", "CitizenReport", "parnamirim").decisao, "permitiria")

    def test_sem_identidade_em_alvo_proibido(self):
        self.assertEqual(self.p.avaliar("parnamirim", "CitizenReport", None).decisao, "bloquearia")

    def test_sem_identidade_em_alvo_livre(self):
        self.assertEqual(self.p.avaliar("natal", "CitizenReport", None).decisao, "permitiria")

    def test_tipo_desconhecido_em_tenant_protegido(self):
        self.assertEqual(self.p.avaliar("parnamirim", None, "natal").decisao, "bloquearia")

    def test_outro_municipio_sem_regra(self):
        self.assertEqual(self.p.avaliar("parnamirim", "CitizenReport", "macaiba").decisao, "permitiria")


class TestTiposDaLeitura(unittest.TestCase):
    def test_consulta_por_tipo(self):
        self.assertEqual(tipos_da_leitura("GET", "/ngsi-ld/v1/entities", {"type": "Vehicle,CitizenReport"}, b""),
                         ["Vehicle", "CitizenReport"])

    def test_tipo_por_uri(self):
        self.assertEqual(tipos_da_leitura("GET", "/ngsi-ld/v1/entities",
                                          {"type": "https://uri.fala-grande-natal.br/CitizenReport"}, b""),
                         ["CitizenReport"])

    def test_consulta_por_id(self):
        self.assertEqual(tipos_da_leitura("GET", "/ngsi-ld/v1/entities/urn:ngsi-ld:CitizenReport:abc", {}, b""),
                         ["CitizenReport"])

    def test_consulta_sem_tipo(self):
        self.assertEqual(tipos_da_leitura("GET", "/ngsi-ld/v1/entities", {"id": "urn:x"}, b""), [None])

    def test_query_em_lote(self):
        corpo = b'{"type":"Query","entities":[{"type":"CitizenReport"}]}'
        self.assertEqual(tipos_da_leitura("POST", "/ngsi-ld/v1/entityOperations/query", {}, corpo), ["CitizenReport"])

    def test_escrita_nao_e_leitura(self):
        self.assertEqual(tipos_da_leitura("POST", "/ngsi-ld/v1/entityOperations/upsert", {}, b"[]"), [])
        self.assertEqual(tipos_da_leitura("GET", "/version", {}, b""), [])


if __name__ == "__main__":
    unittest.main()

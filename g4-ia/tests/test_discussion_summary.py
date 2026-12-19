"""A DiscussionSummary sofre do mesmo problema que a PolicyRecommendation sofria:
`scope` é palavra reservada e o Orion descarta em silêncio. Aqui ela passa a usar
o mesmo atributo configurável.
"""

import unittest
from unittest.mock import patch

import recommendation
import webhook


MUN_NAT = "urn:ngsi-ld:Municipality:Natal"
MUN_PNM = "urn:ngsi-ld:Municipality:Parnamirim"


class DiscussionSummaryTests(unittest.TestCase):
    def test_nunca_publica_sob_o_nome_reservado_scope(self):
        entidade = webhook.build_discussion_summary([MUN_NAT], "texto")
        self.assertNotIn("scope", entidade)

    def test_um_municipio_e_intra(self):
        entidade = webhook.build_discussion_summary([MUN_NAT], "texto")
        self.assertEqual(entidade["scopeLevel"]["value"], "intra")

    def test_mais_de_um_municipio_e_inter(self):
        entidade = webhook.build_discussion_summary([MUN_NAT, MUN_PNM], "texto")
        self.assertEqual(entidade["scopeLevel"]["value"], "inter")

    def test_usa_o_mesmo_atributo_configuravel_da_recomendacao(self):
        with patch.object(recommendation, "SCOPE_ATTRIBUTE", "escopo"):
            entidade = webhook.build_discussion_summary([MUN_NAT], "texto")
        self.assertEqual(entidade["escopo"]["value"], "intra")
        self.assertNotIn("scopeLevel", entidade)

    def test_mantem_o_resto_da_entidade_como_era(self):
        entidade = webhook.build_discussion_summary([MUN_PNM, MUN_NAT], "a síntese")
        self.assertTrue(entidade["id"].startswith("urn:ngsi-ld:DiscussionSummary:"))
        self.assertEqual(entidade["type"], "DiscussionSummary")
        self.assertEqual(entidade["municipality"]["object"], MUN_PNM)
        self.assertEqual(entidade["summary"]["value"], "a síntese")
        self.assertEqual(entidade["@context"], "http://g1-context/context.jsonld")

    def test_cada_chamada_gera_um_id_proprio(self):
        a = webhook.build_discussion_summary([MUN_NAT], "x")["id"]
        b = webhook.build_discussion_summary([MUN_NAT], "x")["id"]
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()

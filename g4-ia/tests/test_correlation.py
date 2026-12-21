"""Testes da regra de correlação.

As fixtures espelham o cenário verificado ao vivo em 19/12 contra o G1 e o G2:
acidente na BR-101 na divisa Parnamirim/Natal, com ruído de outro corredor e de
outros temas que a regra precisa descartar.
"""

import unittest
from datetime import datetime, timedelta, timezone

from correlation import correlate


AGORA = datetime(2026, 12, 19, 16, 44, tzinfo=timezone.utc)

BR101_PNM = "urn:ngsi-ld:RoadSegment:Parnamirim:BR101"
BR101_NAT = "urn:ngsi-ld:RoadSegment:Natal:BR101"
PRUDENTE = "urn:ngsi-ld:RoadSegment:Natal:PrudenteDeMorais"
MUN_PNM = "urn:ngsi-ld:Municipality:Parnamirim"
MUN_NAT = "urn:ngsi-ld:Municipality:Natal"


def quando(minutos_atras):
    return (AGORA - timedelta(minutes=minutos_atras)).strftime("%Y-%m-%dT%H:%M:%SZ")


def prop(value):
    return {"type": "Property", "value": value}


def rel(target):
    return {"type": "Relationship", "object": target}


def alerta(entity_id, corridor, severity, municipality, road, minutos=10,
           sub_category="trafficJam"):
    return {
        "id": entity_id,
        "type": "Alert",
        "category": prop("traffic"),
        "subCategory": prop(sub_category),
        "severity": prop(severity),
        "description": prop("acidente"),
        "corridor": prop(corridor),
        "municipality": rel(municipality),
        "refRoadSegment": rel(road),
        "dateIssued": prop(quando(minutos)),
    }


def fluxo(entity_id, corridor, name, speed, congested, municipality, road, minutos=2):
    return {
        "id": entity_id,
        "type": "TrafficFlowObserved",
        "name": prop(name),
        "corridor": prop(corridor),
        "municipality": rel(municipality),
        "refRoadSegment": rel(road),
        "averageVehicleSpeed": prop(speed),
        "congested": prop(congested),
        "dateObserved": prop(quando(minutos)),
    }


def relato(entity_id, theme, municipality, minutos=5, road=None, com_requested=True,
           created_at=None):
    entity = {
        "id": entity_id,
        "type": "CitizenReport",
        "theme": prop(theme),
        "description": prop("relato"),
        "channel": prop("@teste.social"),
        "municipality": rel(municipality),
    }
    if road:
        entity["refRoadSegment"] = rel(road)
    if com_requested:
        entity["requested_datetime"] = prop(quando(minutos))
    if created_at:
        entity["createdAt"] = created_at
    return entity


def cenario_br101(relatos=None):
    """Cenário completo: sinal da BR-101 mais o ruído que deve ser descartado."""
    if relatos is None:
        relatos = [
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-01", "transito", MUN_PNM, 12, BR101_PNM),
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-02", "transporte", MUN_PNM, 9, BR101_PNM),
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-03", "transito", MUN_PNM, 18, BR101_PNM),
            relato("urn:ngsi-ld:CitizenReport:g4-nat-br101-01", "transito", MUN_NAT, 7, BR101_NAT),
            relato("urn:ngsi-ld:CitizenReport:g4-nat-br101-02", "transporte", MUN_NAT, 5, BR101_NAT),
        ]
    ruido = [
        relato("urn:ngsi-ld:CitizenReport:g4-nat-prudente-01", "transito", MUN_NAT, 20, PRUDENTE),
        relato("urn:ngsi-ld:CitizenReport:g4-nat-saude-01", "saude", MUN_NAT, 25),
        relato("urn:ngsi-ld:CitizenReport:g4-nat-seguranca-01", "seguranca", MUN_NAT, 22),
        # "Semáforo apagado no cruzamento #transito": post 7 do roteiro do G3.
        # Trânsito, mesmo município, sem via reconhecida — nem refRoadSegment
        # nem address_string. É o relato que recebeu a resposta do acidente.
        relato("urn:ngsi-ld:CitizenReport:g4-nat-semaforo-01", "transito", MUN_NAT, 20),
    ]
    return {
        "Alert": [
            alerta("urn:ngsi-ld:Alert:Parnamirim:BR101-acidente", "BR-101", "high", MUN_PNM, BR101_PNM),
            alerta("urn:ngsi-ld:Alert:Natal:BR101-reflexo", "BR-101", "high", MUN_NAT, BR101_NAT),
        ],
        "TrafficFlowObserved": [
            fluxo("urn:ngsi-ld:TrafficFlowObserved:Parnamirim:BR101", "BR-101",
                  "BR-101 · Trecho Parnamirim", 13.1, True, MUN_PNM, BR101_PNM),
            fluxo("urn:ngsi-ld:TrafficFlowObserved:Natal:BR101", "BR-101",
                  "BR-101 · Trecho Natal", 10.6, True, MUN_NAT, BR101_NAT),
            # ruído: outro corredor, sem alerta e fluindo bem
            fluxo("urn:ngsi-ld:TrafficFlowObserved:Natal:PrudenteDeMorais",
                  "Av. Prudente de Morais", "Prudente de Morais", 42.5, False,
                  MUN_NAT, PRUDENTE),
        ],
        "CitizenReport": relatos + ruido,
    }


class CorrelacaoTests(unittest.TestCase):
    def setUp(self):
        self.entidades = cenario_br101()

    def test_cenario_br101_gera_um_candidato_inter(self):
        candidatos = correlate(self.entidades, now=AGORA)
        self.assertEqual(len(candidatos), 1)
        self.assertEqual(candidatos[0].corridor, "BR-101")
        self.assertEqual(candidatos[0].scope_value, "inter")

    def test_prudente_sem_alerta_nao_vira_candidato(self):
        corredores = [c.corridor for c in correlate(self.entidades, now=AGORA)]
        self.assertNotIn("Av. Prudente de Morais", corredores)

    def test_relatos_de_outro_corredor_e_de_outros_temas_ficam_de_fora(self):
        ids = {r["id"] for r in correlate(self.entidades, now=AGORA)[0].reports}
        self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-prudente-01", ids)
        self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-saude-01", ids)
        self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-seguranca-01", ids)
        self.assertEqual(len(ids), 5)

    def test_semaforo_em_outro_ponto_nao_entra_na_br101(self):
        """Caso relatado pelo G3 no ciclo completo: um "semáforo apagado" em
        outro ponto de Natal entrou na recomendação da BR-101 e acabou
        recebendo a resposta do acidente."""
        candidato = correlate(self.entidades, now=AGORA)[0]
        self.assertNotIn(
            "urn:ngsi-ld:CitizenReport:g4-nat-semaforo-01",
            {r["id"] for r in candidato.reports},
        )

    def test_relato_de_outro_tema_nao_entra_nem_citando_a_via(self):
        """Tema manda também no caminho do trecho: relato de saúde que cite a
        BR-101 não é evidência de trânsito."""
        entidades = cenario_br101()
        entidades["CitizenReport"].append(
            relato("urn:ngsi-ld:CitizenReport:g4-nat-saude-br101", "saude",
                   MUN_NAT, 8, BR101_NAT)
        )
        ids = {r["id"] for r in correlate(entidades, now=AGORA)[0].reports}
        self.assertNotIn("urn:ngsi-ld:CitizenReport:g4-nat-saude-br101", ids)

    def test_municipality_vem_do_alerta_mais_severo(self):
        entidades = cenario_br101()
        entidades["Alert"][1]["severity"] = prop("medium")
        candidato = correlate(entidades, now=AGORA)[0]
        self.assertEqual(candidato.municipality, MUN_PNM)

    def test_municipalities_traz_os_dois_municipios_ordenados(self):
        candidato = correlate(self.entidades, now=AGORA)[0]
        self.assertEqual(candidato.municipalities, [MUN_NAT, MUN_PNM])

    def test_poucos_relatos_nao_viram_candidato(self):
        entidades = cenario_br101(relatos=[
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-01", "transito",
                   MUN_PNM, 12, BR101_PNM),
        ])
        self.assertEqual(correlate(entidades, now=AGORA), [])

    def test_alerta_sem_corridor_e_ignorado_sem_quebrar(self):
        self.assertEqual(
            correlate({"Alert": [{"id": "urn:a", "type": "Alert"}]}, now=AGORA), []
        )

    def test_relato_sem_requested_datetime_usa_created_at(self):
        entidades = cenario_br101(relatos=[
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-01", "transito", MUN_PNM,
                   road=BR101_PNM, com_requested=False, created_at=quando(11)),
            relato("urn:ngsi-ld:CitizenReport:g4-pnm-br101-02", "transporte", MUN_PNM,
                   road=BR101_PNM, com_requested=False, created_at=quando(8)),
        ])
        candidato = correlate(entidades, now=AGORA)[0]
        self.assertEqual(len(candidato.reports), 2)

    def test_relato_antigo_fica_fora_da_janela(self):
        entidades = cenario_br101(relatos=[
            relato("urn:ngsi-ld:CitizenReport:g4-velho-01", "transito", MUN_PNM,
                   minutos=60 * 24, road=BR101_PNM),
            relato("urn:ngsi-ld:CitizenReport:g4-velho-02", "transito", MUN_PNM,
                   minutos=60 * 25, road=BR101_PNM),
        ])
        self.assertEqual(correlate(entidades, now=AGORA), [])

    def test_relato_sem_road_segment_fica_de_fora_do_corredor(self):
        """Sem `refRoadSegment` não dá para saber se o relato é daquele
        corredor. Só esses dois relatos, não sobra candidato."""
        entidades = cenario_br101(relatos=[
            relato("urn:ngsi-ld:CitizenReport:g4-sem-road-01", "transito", MUN_PNM, 10),
            relato("urn:ngsi-ld:CitizenReport:g4-sem-road-02", "transporte", MUN_NAT, 6),
        ])
        self.assertEqual(correlate(entidades, now=AGORA), [])

    def test_fluxo_livre_sem_congestionamento_nao_gera_candidato(self):
        entidades = cenario_br101()
        for flow in entidades["TrafficFlowObserved"][:2]:
            flow["congested"] = prop(False)
            flow["averageVehicleSpeed"] = prop(60.0)
        self.assertEqual(correlate(entidades, now=AGORA), [])

    def test_alerta_de_outra_categoria_nao_gera_recomendacao_de_transito(self):
        entidades = cenario_br101()
        for alert in entidades["Alert"]:
            alert["category"] = prop("health")
            alert["subCategory"] = prop("flooding")
        self.assertEqual(correlate(entidades, now=AGORA), [])

    def test_alerta_sem_categoria_ainda_vale(self):
        entidades = cenario_br101()
        for alert in entidades["Alert"]:
            del alert["category"]
        self.assertEqual(len(correlate(entidades, now=AGORA)), 1)

    def test_municipality_cai_para_o_do_fluxo_quando_o_alerta_nao_tem(self):
        entidades = cenario_br101()
        for alert in entidades["Alert"]:
            del alert["municipality"]
        candidato = correlate(entidades, now=AGORA)[0]
        self.assertIsNotNone(candidato.municipality)
        self.assertTrue(candidato.municipality.startswith("urn:ngsi-ld:Municipality:"))

    def test_evidencia_nao_afirma_congestionamento_quando_a_entidade_nega(self):
        """O fluxo entrou só pelo limiar de velocidade; dizer 'congestionada' seria inventar."""
        entidades = cenario_br101()
        for flow in entidades["TrafficFlowObserved"][:2]:
            flow["congested"] = prop(False)
            flow["averageVehicleSpeed"] = prop(15.0)
        evidencias = correlate(entidades, now=AGORA)[0].evidence
        velocidade = [e for e in evidencias if "15.0 km/h" in e]
        self.assertTrue(velocidade)
        for linha in velocidade:
            self.assertNotIn("via congestionada", linha)
            self.assertIn("abaixo do limiar", linha)

    def test_evidencias_no_formato_combinado(self):
        evidencias = correlate(self.entidades, now=AGORA)[0].evidence
        self.assertIn(
            "Alerta de trafficJam na BR-101, severidade high "
            "(urn:ngsi-ld:Alert:Parnamirim:BR101-acidente)",
            evidencias,
        )
        self.assertIn(
            "Velocidade média de 13.1 km/h no trecho BR-101 · Trecho Parnamirim, "
            "via congestionada (urn:ngsi-ld:TrafficFlowObserved:Parnamirim:BR101)",
            evidencias,
        )
        self.assertIn(
            "5 relatos de cidadãos sobre BR-101 em Natal e Parnamirim", evidencias
        )

    def test_le_atributo_com_nome_expandido(self):
        """O Orion pode devolver o termo expandido quando não há header Link."""
        entidades = cenario_br101()
        for alert in entidades["Alert"]:
            alert["https://uri.fala-grande-natal.br/corridor"] = alert.pop("corridor")
        self.assertEqual(len(correlate(entidades, now=AGORA)), 1)


if __name__ == "__main__":
    unittest.main()

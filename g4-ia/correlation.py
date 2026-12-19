"""A regra que liga alerta de trânsito, fluxo viário e relato do cidadão.

Função pura, sem rede: recebe as entidades lidas do Orion e devolve candidatos
a recomendação. É o **ponto de troca** do desenho — uma segunda implementação
de `correlate` com a mesma assinatura passa a decisão para um LLM sem que o
resto do módulo mude.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


FALA_PREFIX = "https://uri.fala-grande-natal.br/"
ETSI_PREFIX = "https://uri.etsi.org/ngsi-ld/default-context/"
TRAFFIC_THEMES = ("transito", "transporte")
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}


@dataclass
class Candidate:
    corridor: str
    municipality: str
    municipalities: list[str]
    alerts: list[dict] = field(default_factory=list)
    flows: list[dict] = field(default_factory=list)
    reports: list[dict] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    scope_value: str = "intra"


def attribute(entity, name, key="value"):
    """Lê um atributo aceitando o nome curto ou qualquer das formas expandidas."""
    for candidate in (name, f"{FALA_PREFIX}{name}", f"{ETSI_PREFIX}{name}"):
        found = entity.get(candidate)
        if isinstance(found, dict) and key in found:
            return found[key]
        if candidate == name and found is not None and not isinstance(found, dict):
            return found
    return None


def municipality_name(urn):
    return urn.rsplit(":", 1)[-1] if urn else ""


def _parse_moment(text):
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _timestamp(entity):
    """Momento da entidade. Sem nenhuma marcação, conta como recente."""
    for name in ("dateIssued", "dateObserved", "requested_datetime"):
        moment = _parse_moment(attribute(entity, name))
        if moment:
            return moment
    return _parse_moment(entity.get("createdAt"))


def _within(entity, now, window_minutes):
    moment = _timestamp(entity)
    return moment is None or moment >= now - timedelta(minutes=window_minutes)


def _is_congested(flow, speed_threshold):
    if attribute(flow, "congested") is True:
        return True
    speed = attribute(flow, "averageVehicleSpeed")
    return isinstance(speed, (int, float)) and speed < speed_threshold


def _severity_rank(alert):
    severity = attribute(alert, "severity")
    return SEVERITY_ORDER.get(severity, len(SEVERITY_ORDER))


def _join_names(names):
    """'A', 'A e B', 'A, B e C' — sem 'e' repetido."""
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} e {names[-1]}"


def _build_evidence(corridor, alerts, flows, reports, speed_threshold):
    evidence = []
    for alert in alerts:
        evidence.append(
            f"Alerta de {attribute(alert, 'subCategory')} na {corridor}, "
            f"severidade {attribute(alert, 'severity')} ({alert['id']})"
        )
    for flow in flows:
        # a entidade diz o que diz: só afirmamos congestionamento quando ela afirma
        if attribute(flow, "congested") is True:
            motivo = "via congestionada"
        else:
            motivo = f"abaixo do limiar de {speed_threshold} km/h"
        evidence.append(
            f"Velocidade média de {attribute(flow, 'averageVehicleSpeed')} km/h "
            f"no trecho {attribute(flow, 'name')}, {motivo} ({flow['id']})"
        )
    if reports:
        nomes = sorted({
            nome for report in reports
            if (nome := municipality_name(attribute(report, "municipality", "object")))
        })
        evidence.append(
            f"{len(reports)} relatos de cidadãos sobre {corridor} em "
            f"{_join_names(nomes)}"
        )
    return evidence


def correlate(entities, *, now, window_minutes=30, speed_threshold=20.0,
              min_reports=2):
    """Agrupa por corredor viário e devolve os candidatos a recomendação."""
    alerts = [
        alert for alert in entities.get("Alert", [])
        if attribute(alert, "corridor")
        # o contrato pede alerta de trânsito; sem categoria declarada, aceitamos
        and attribute(alert, "category") in (None, "traffic")
        and _within(alert, now, window_minutes)
    ]
    flows = [
        flow for flow in entities.get("TrafficFlowObserved", [])
        if attribute(flow, "corridor") and _within(flow, now, window_minutes)
    ]
    reports = [
        report for report in entities.get("CitizenReport", [])
        if _within(report, now, window_minutes)
    ]

    candidates = []
    corridors = sorted({attribute(alert, "corridor") for alert in alerts})
    for corridor in corridors:
        corridor_alerts = [a for a in alerts if attribute(a, "corridor") == corridor]
        corridor_flows = [
            flow for flow in flows
            if attribute(flow, "corridor") == corridor
            and _is_congested(flow, speed_threshold)
        ]
        if not corridor_flows:
            continue

        roads = {
            attribute(entity, "refRoadSegment", "object")
            for entity in corridor_alerts + corridor_flows
        } - {None}
        municipalities = {
            attribute(entity, "municipality", "object")
            for entity in corridor_alerts + corridor_flows
        } - {None}

        corridor_reports = [
            report for report in reports
            if _matches(report, roads, municipalities)
        ]
        if len(corridor_reports) < min_reports:
            continue

        for report in corridor_reports:
            municipality = attribute(report, "municipality", "object")
            if municipality:
                municipalities.add(municipality)

        leader = min(corridor_alerts, key=lambda a: (_severity_rank(a), a["id"]))
        # sem município no alerta líder a entidade sairia inválida pelo schema:
        # caímos para os municípios já reunidos a partir dos fluxos e relatos
        leading_municipality = (
            attribute(leader, "municipality", "object")
            or (sorted(municipalities)[0] if municipalities else None)
        )
        if not leading_municipality:
            continue

        candidates.append(Candidate(
            corridor=corridor,
            municipality=leading_municipality,
            municipalities=sorted(municipalities),
            alerts=corridor_alerts,
            flows=corridor_flows,
            reports=corridor_reports,
            evidence=_build_evidence(
                corridor, corridor_alerts, corridor_flows, corridor_reports,
                speed_threshold,
            ),
            scope_value="inter" if len(municipalities) > 1 else "intra",
        ))
    return candidates


def _matches(report, roads, municipalities):
    """Relato entra pelo trecho de via; sem trecho, por tema mais município."""
    road = attribute(report, "refRoadSegment", "object")
    if road:
        return road in roads
    return (
        attribute(report, "theme") in TRAFFIC_THEMES
        and attribute(report, "municipality", "object") in municipalities
    )

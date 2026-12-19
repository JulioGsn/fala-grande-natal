"""Monta a entidade PolicyRecommendation a partir de um candidato correlacionado.

O atributo de escopo **não** pode se chamar `scope`: é palavra reservada do
NGSI-LD e o Orion-LD descarta em silêncio (verificado em 19/12 contra a 1.14.0).
Por isso o nome é configurável, com `scopeLevel` como padrão.
"""

import os
import re
from datetime import timedelta

from orion import CONTEXT_URL


SCOPE_ATTRIBUTE = os.environ.get("SCOPE_ATTRIBUTE", "scopeLevel")


def _prop(value):
    return {"type": "Property", "value": value}


def _rel(target):
    return {"type": "Relationship", "object": target}


def corridor_slug(corridor):
    return re.sub(r"[^a-z0-9]+", "-", corridor.lower()).strip("-")


def window_stamp(now, window_minutes):
    """Trunca o instante para baixo no múltiplo da janela."""
    minutes = (now.hour * 60 + now.minute) // window_minutes * window_minutes
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
        minutes=minutes
    )
    return start.strftime("%Y%m%d%H%M")


def recommendation_id(candidate, now, window_minutes):
    slug = corridor_slug(candidate.corridor)
    return (
        "urn:ngsi-ld:PolicyRecommendation:"
        f"g4-{slug}-{window_stamp(now, window_minutes)}"
    )


def build_entity(candidate, summary, *, now, window_minutes=30, model=None):
    entity = {
        "id": recommendation_id(candidate, now, window_minutes),
        "type": "PolicyRecommendation",
        "municipality": _rel(candidate.municipality),
        "affectedMunicipalities": _rel(list(candidate.municipalities)),
        "sourceReports": _rel([report["id"] for report in candidate.reports]),
        "corridor": _prop(candidate.corridor),
        SCOPE_ATTRIBUTE: _prop(candidate.scope_value),
        "status": _prop("emAnalise"),
        "summary": _prop(summary),
        "evidence": _prop(list(candidate.evidence)),
        "@context": CONTEXT_URL,
    }
    if model:
        entity["llmModel"] = _prop(model)
    return entity

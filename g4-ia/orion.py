"""Conversa com o Orion-LD: consulta, coleta multi-tenant e publicação.

A coleta lê cada município no broker dono dele. O G1 tirou o `CitizenReport` da
federação por privacidade, então a consulta por tipo num broker só volta sem os
relatos dos outros municípios — sem erro, apenas vazia.

Nenhuma consulta usa `local=true`: a federação continua valendo para os demais
tipos e desligá-la esconderia o que um broker encaminha do outro.
"""

import json
import logging
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


CONTEXT_URL = "http://g1-context/context.jsonld"
LOGGER = logging.getLogger("g4-ia")


def broker_request(broker_uri, tenant, path, *, method="GET", payload=None):
    headers = {
        "NGSILD-Tenant": tenant,
        "Accept": "application/ld+json",
        "User-Agent": "g4-ia/1.0",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/ld+json"
        data = json.dumps(payload).encode("utf-8")
    else:
        headers["Link"] = (
            f'<{CONTEXT_URL}>; rel="http://www.w3.org/ns/json-ld#context"; '
            'type="application/ld+json"'
        )
    request = Request(
        f"{broker_uri.rstrip('/')}/ngsi-ld/v1/{path}",
        data=data, headers=headers, method=method,
    )
    with urlopen(request, timeout=30) as response:
        if method == "GET":
            return json.load(response)
        expected_status = 201 if method == "POST" else 204
        if response.status != expected_status:
            raise ValueError(f"Unexpected Orion-LD status: {response.status}")


def broker_items(broker_uri, tenant, resource, **filters):
    limit = 100
    offset = 0
    while True:
        query = urlencode({**filters, "limit": limit, "offset": offset})
        page = broker_request(broker_uri, tenant, f"{resource}?{query}")
        if not isinstance(page, list) or not all(isinstance(item, dict) for item in page):
            raise ValueError("Orion-LD did not return a list of objects")
        yield from page
        if len(page) < limit:
            break
        offset += len(page)


def collect(tenants, types):
    """Lê cada tipo no broker dono de cada tenant.

    `tenants` é `[(tenant, broker_uri), ...]`. Ler tudo por um broker só
    dependeria da federação, e o `CitizenReport` saiu dela. Um broker fora do ar
    não derruba os outros.
    """
    collected = {entity_type: [] for entity_type in types}
    for entity_type in types:
        for tenant, broker_uri in tenants:
            try:
                entities = list(broker_items(
                    broker_uri, tenant, "entities", type=entity_type,
                ))
            except (OSError, ValueError) as error:
                LOGGER.warning(
                    "Não foi possível ler %s em %s (%s). Seguindo sem esse tenant.",
                    entity_type, tenant, type(error).__name__,
                )
                continue
            for entity in entities:
                entity["_tenant"] = tenant
            collected[entity_type].extend(entities)
    return collected


def get_entity(broker_uri, tenant, entity_id):
    """Devolve a entidade, ou `None` quando ela ainda não existe."""
    try:
        return broker_request(
            broker_uri, tenant, f"entities/{quote(entity_id, safe=':')}"
        )
    except HTTPError as error:
        with error:
            if error.code == 404:
                return None
            raise


def upsert_entity(broker_uri, tenant, entity, patch_exclude=()):
    """Cria a entidade; se já existe, atualiza os atributos.

    `patch_exclude` lista atributos que só vão na criação. Serve para não
    reescrever o que outro grupo é dono: o G5 muda o `status` da recomendação,
    e um PATCH nosso com `emAnalise` desfaria a decisão do gestor.
    """
    headers = {
        "NGSILD-Tenant": tenant,
        "Content-Type": "application/ld+json",
        "User-Agent": "g4-ia/1.0",
    }
    base = f"{broker_uri.rstrip('/')}/ngsi-ld/v1"
    create = Request(
        f"{base}/entities",
        data=json.dumps(entity, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(create, timeout=30) as response:
            if response.status != 201:
                raise ValueError(f"Unexpected Orion-LD status on create: {response.status}")
            return response.status
    except HTTPError as error:
        with error:
            if error.code != 409:
                raise

    ignored = ("id", "type", *patch_exclude)
    attributes = {
        key: value for key, value in entity.items() if key not in ignored
    }
    attributes["@context"] = entity.get("@context", CONTEXT_URL)
    update = Request(
        f"{base}/entities/{quote(entity['id'], safe=':')}/attrs",
        data=json.dumps(attributes, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="PATCH",
    )
    with urlopen(update, timeout=30) as response:
        if response.status != 204:
            raise ValueError(f"Unexpected Orion-LD status on update: {response.status}")
        return response.status

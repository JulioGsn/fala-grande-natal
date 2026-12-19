"""Transforma um post do Mastodon em CitizenReport (NGSI-LD).

Só funções puras: sem rede e sem banco. A leitura do Mastodon e a gravação no
Orion ficam em ponte.py.
"""

import hashlib
import hmac
import html
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

CONTEXTO = "http://g1-context/context.jsonld"
GAZETTEER = json.loads((Path(__file__).parent / "gazetteer.json").read_text("utf-8"))
MUNICIPIOS = GAZETTEER["municipios"]
DOMINIO = ".fala.test"

# Hashtag (sem acento) -> theme do contrato
TEMA_POR_TAG = {
    "transito": "transito",
    "onibus": "transporte",
    "transporte": "transporte",
    "saude": "saude",
    "seguranca": "seguranca",
}

# Radicais procurados no texto normalizado quando nenhuma hashtag decide
TEMA_POR_PALAVRA = {
    "transito": r"transito|engarrafa|congestion|acidente|semaforo|batida|colisao",
    "transporte": r"onibus|parada de|terminal rodoviario|passagem cara|vlt\b",
    "saude": r"saude|hospital|upa\b|ubs\b|medic[oa]s?\b|vacina|dengue",
    "seguranca": r"seguranca|assalt|roub[oa]|furto|tiroteio|policia",
}


def normalizar(texto):
    """Minúsculas, sem acento."""
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def limpar_texto(conteudo_html):
    """HTML do post -> texto sem menções, e-mails, telefones, CPF nem links (LGPD).

    Nomes de pessoas escritos por extenso não são detectados.
    """
    texto = re.sub(r"<br\s*/?>|</p>", " ", conteudo_html)
    texto = html.unescape(re.sub(r"<[^>]+>", "", texto))
    texto = re.sub(r"https?://\S+", "", texto)
    texto = re.sub(r"@?[\w.+-]*@\w[\w.-]*", "", texto)  # @conta, @conta@dominio e e-mail
    texto = re.sub(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", "", texto)
    texto = re.sub(r"(\+?55\s?)?(\(\d{2}\)\s?|\b\d{2}\s)?\b9?\d{4}[-\s]?\d{4}\b", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


def classificar(tags, texto, br101=False):
    for tag in tags:
        if tag in TEMA_POR_TAG:
            return TEMA_POR_TAG[tag]
    normalizado = normalizar(texto)
    pontos = {
        tema: len(re.findall(rf"\b(?:{padrao})", normalizado))
        for tema, padrao in TEMA_POR_PALAVRA.items()
    }
    melhor = max(pontos, key=pontos.get)
    if pontos[melhor]:
        return melhor
    return "transito" if br101 else "outro"


def _cita(termos, normalizado):
    return any(re.search(rf"\b{re.escape(t)}\b", normalizado) for t in termos)


def localizar(tags, texto, mencoes, instancia):
    """Devolve (tenant, lugar ou None, cita_br101).

    O município vem, nesta ordem: da hashtag, do bairro ou via citada, da conta
    @cidade mencionada e da instância do autor. Depende só do post, então o mesmo
    post lido pelas duas instâncias cai sempre no mesmo tenant.
    """
    normalizado = normalizar(texto)
    br101 = "br101" in tags or bool(re.search(r"\bbr[\s-]?101\b", normalizado))
    citados = [p for p in GAZETTEER["lugares"] if _cita(p["termos"], normalizado)]

    por_tag = {t for t in tags if t in MUNICIPIOS}
    por_lugar = {p["municipio"] for p in citados}
    if len(por_tag) == 1:
        tenant = por_tag.pop()
    elif len(por_lugar) == 1:
        tenant = por_lugar.pop()
    elif len(mencoes) == 1:
        tenant = next(iter(mencoes))
    else:
        tenant = instancia

    lugar = next((p for p in citados if p["municipio"] == tenant), None)
    return tenant, lugar, br101


def contas_cidade(status):
    """Municípios cujas contas oficiais (@natal em natal.fala.test) o post menciona."""
    achados = set()
    for mencao in status.get("mentions", []):
        host = urlsplit(mencao["url"]).hostname or ""
        cidade = host.removesuffix(DOMINIO)
        if cidade in MUNICIPIOS and mencao["username"].lower() == cidade:
            achados.add(cidade)
    return achados


def pseudonimo(valor, salt):
    """HMAC, e não hash simples: posts e contas são públicos e enumeráveis."""
    return hmac.new(salt, valor.encode(), hashlib.sha256).hexdigest()


def _prop(valor):
    return {"type": "Property", "value": valor}


def _rel(urn):
    return {"type": "Relationship", "object": urn}


def montar(status, salt, lido_em="natal"):
    """Devolve (tenant, CitizenReport), ou None se não sobrar texto.

    lido_em é a instância que recebeu o post: vale quando o autor é de outro servidor.
    """
    texto = limpar_texto(status["content"])
    if not texto:
        return None
    tags = [normalizar(t["name"]) for t in status.get("tags", [])]
    host = urlsplit(status["uri"]).hostname or ""
    instancia = host.removesuffix(DOMINIO)
    if instancia not in MUNICIPIOS:
        instancia = lido_em
    tenant, lugar, br101 = localizar(tags, texto, contas_cidade(status), instancia)
    municipio = MUNICIPIOS[tenant]

    identificador = pseudonimo(status["uri"], salt)
    if lugar:
        coordenadas = lugar["coordenadas"]
    elif br101:
        coordenadas = municipio["br101"]
    else:
        coordenadas = municipio["centroide"]

    entidade = {
        "id": f"urn:ngsi-ld:CitizenReport:{identificador}",
        "type": "CitizenReport",
        "theme": _prop(classificar(tags, texto, br101)),
        "description": _prop(texto),
        "channel": _prop("fediverse"),
        "municipality": _rel(f"urn:ngsi-ld:Municipality:{municipio['slug']}"),
        "location": {
            "type": "GeoProperty",
            "value": {"type": "Point", "coordinates": [round(c, 3) for c in coordenadas]},
        },
        "service_request_id": _prop(identificador),
        "requested_datetime": _prop({"@type": "DateTime", "@value": status["created_at"]}),
        "status": _prop("open"),
        "reporterPseudonym": _prop(pseudonimo(status["account"]["url"], salt)[:32]),
    }
    # Sem local reconhecido, os dois campos ficam ausentes: é o sinal de "centroide".
    partes = (["BR-101"] if br101 else []) + ([lugar["nome"]] if lugar else [])
    if partes:
        entidade["address_string"] = _prop(", ".join([*partes, municipio["nome"]]))
    if br101:
        entidade["refRoadSegment"] = _rel(f"urn:ngsi-ld:RoadSegment:{municipio['slug']}:BR101")
    entidade["@context"] = CONTEXTO
    return tenant, entidade

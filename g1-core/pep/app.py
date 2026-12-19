"""PEP em modo observação: repassa tudo ao Orion e registra o que a política ODRL faria com cada leitura."""
import base64
import collections
import json
import logging
import os
import re
from datetime import datetime, timezone

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from politica import Politicas

UPSTREAM = os.environ.get("PEP_UPSTREAM", "http://orion-natal:1026")
BROKER = os.environ.get("PEP_BROKER", "natal")
PASTA_POLITICAS = os.environ.get("PEP_POLITICAS", "/politicas")

NAO_REPASSAR = {"host", "content-length", "connection", "keep-alive", "transfer-encoding", "te", "trailer",
                "upgrade", "proxy-connection"}
# httpx já descompacta o corpo, então o content-encoding de cima não vale mais.
NAO_DEVOLVER = {"content-length", "connection", "keep-alive", "transfer-encoding", "content-encoding"}

ENTIDADES = re.compile(r"^/ngsi-ld/v1/entities/?$")
ENTIDADE = re.compile(r"^/ngsi-ld/v1/entities/([^/]+)/?$")
QUERY = re.compile(r"^/ngsi-ld/v1/entityOperations/query/?$")

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("pep")

politicas = Politicas.carregar(PASTA_POLITICAS)
cliente = httpx.AsyncClient(base_url=UPSTREAM, timeout=60)
ultimas: collections.deque = collections.deque(maxlen=500)
contagem: collections.Counter = collections.Counter()


def _curto(tipo: str) -> str:
    return re.split(r"[/#]", tipo)[-1]


def tipos_da_leitura(metodo: str, caminho: str, params, corpo: bytes) -> list[str | None]:
    """Tipos lidos pelo pedido. [] = não é leitura de entidades; [None] = leitura sem tipo identificável."""
    if metodo == "GET" and ENTIDADES.match(caminho):
        tipos = [t for t in params.get("type", "").split(",") if t]
        return [_curto(t) for t in tipos] or [None]
    if metodo == "GET" and (m := ENTIDADE.match(caminho)):
        partes = m.group(1).split(":")
        return [partes[2]] if len(partes) > 3 and partes[:2] == ["urn", "ngsi-ld"] else [None]
    if metodo == "POST" and QUERY.match(caminho):
        try:
            tipos = [e["type"] for e in json.loads(corpo).get("entities", []) if "type" in e]
        except (ValueError, AttributeError, TypeError):
            tipos = []
        return [_curto(t) for t in tipos] or [None]
    return []


def requisitante(request: Request) -> str | None:
    """Município de quem pede, pela claim `municipio` do token. Em observação, a assinatura não é verificada."""
    partes = request.headers.get("authorization", "").split()
    if len(partes) != 2 or partes[0].lower() != "bearer" or partes[1].count(".") != 2:
        return None
    carga = partes[1].split(".")[1]
    try:
        claims = json.loads(base64.urlsafe_b64decode(carga + "=" * (-len(carga) % 4)))
    except ValueError:
        return None
    return claims.get("municipio") if isinstance(claims, dict) else None


def registrar(request: Request, corpo: bytes) -> None:
    tenant = request.headers.get("ngsild-tenant")
    if not tenant:
        return
    quem = requisitante(request)
    for tipo in tipos_da_leitura(request.method, request.url.path, request.query_params, corpo):
        d = politicas.avaliar(tenant, tipo, quem)
        entrada = {
            "hora": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "broker": BROKER,
            "metodo": request.method,
            "caminho": request.url.path,
            "tenant": tenant,
            "tipo": tipo,
            "requisitante": quem,
            "decisao": d.decisao,
            "motivo": d.motivo,
            "regra": d.regra,
        }
        ultimas.append(entrada)
        contagem[f"{d.decisao} · {tenant} · {tipo or '?'}"] += 1
        if d.decisao == "bloquearia":
            log.info(json.dumps(entrada, ensure_ascii=False))


async def repassar(request: Request) -> Response:
    corpo = await request.body()
    registrar(request, corpo)
    caminho = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    cabecalhos = [(k, v) for k, v in request.headers.items() if k.lower() not in NAO_REPASSAR]
    r = await cliente.request(request.method, caminho, headers=cabecalhos, content=corpo)
    resposta = Response(content=r.content, status_code=r.status_code)
    resposta.raw_headers += [(k.encode("latin-1"), v.encode("latin-1"))
                             for k, v in r.headers.multi_items() if k.lower() not in NAO_DEVOLVER]
    return resposta


async def decisoes(request: Request) -> JSONResponse:
    filtro = request.query_params.get("decisao")
    limite = int(request.query_params.get("limite", "50"))
    lista = [e for e in reversed(ultimas) if not filtro or e["decisao"] == filtro][:limite]
    return JSONResponse({
        "modo": "observação",
        "broker": BROKER,
        "politicas": politicas.uids,
        "contagem": dict(contagem.most_common()),
        "ultimas": lista,
    })


async def saude(_: Request) -> Response:
    return Response("ok", media_type="text/plain")


app = Starlette(routes=[
    Route("/pep/decisoes", decisoes),
    Route("/pep/saude", saude),
    Route("/{caminho:path}", repassar, methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS", "HEAD"]),
])

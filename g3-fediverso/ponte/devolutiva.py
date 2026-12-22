"""Devolutiva do G3: publica no Mastodon a resposta que o gestor aprovou no cockpit.

Consulta as PolicyRecommendation aprovadas nos 5 tenants. Só publica o texto de
citizenResponse: sem ele, nada sai (humano no circuito).

Uso (em g3-fediverso/):
  docker compose --profile devolutiva run --rm devolutiva                        # ensaio, não posta
  docker compose --profile devolutiva run --rm devolutiva --id <urn> --publicar  # só uma
  docker compose --profile devolutiva run -d --name g3-devolutiva devolutiva --publicar  # contínua
"""

import argparse
import logging
import os
import time
from datetime import datetime, timezone

import requests

import ponte
from relato import CONTEXTO, MUNICIPIOS

log = logging.getLogger("devolutiva")

INTERVALO = float(os.environ.get("DEVOLUTIVA_INTERVALO", "15"))
LIMITE_POST = 500
LINK = f'<{CONTEXTO}>; rel="http://www.w3.org/ns/json-ld#context"; type="application/ld+json"'
PAGINA = 100
MALFORMADAS = set()  # para avisar uma vez só por recomendação


def abrir_banco(pasta):
    banco = ponte.abrir_banco(pasta)
    # destino: "conta:<cidade>" ou o id do CitizenReport respondido
    banco.execute(
        """CREATE TABLE IF NOT EXISTS devolutiva (
            recomendacao TEXT NOT NULL, destino TEXT NOT NULL, resultado TEXT NOT NULL,
            PRIMARY KEY (recomendacao, destino))"""
    )
    # Relatos já respondidos que ainda não passaram a closed no Orion
    banco.execute(
        """CREATE TABLE IF NOT EXISTS fechamento (
            relato TEXT PRIMARY KEY, tenant TEXT NOT NULL, recomendacao TEXT NOT NULL)"""
    )
    banco.commit()
    return banco


def em_lista(valor):
    """O Orion devolve lista de um item só como valor simples."""
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


def relatos_citados(rec):
    """Ids de CitizenReport em sourceReports (é onde o G4 publica) ou evidence."""
    ids = [
        *em_lista(rec.get("sourceReports", {}).get("object")),
        *em_lista(rec.get("evidence", {}).get("value")),
    ]
    return list(dict.fromkeys(i for i in ids if str(i).startswith("urn:ngsi-ld:CitizenReport:")))


def tenant_do(urn):
    """urn:ngsi-ld:Municipality:SaoGoncalo -> saogoncalo; None se for desconhecido."""
    slug = str(urn).rsplit(":", 1)[-1]
    return next((t for t, m in MUNICIPIOS.items() if m["slug"] == slug), None)


def planejar(banco, rec):
    """Posts que a recomendação gera: um por conta oficial envolvida e um por relato.

    Não consulta a rede. Devolve [] se faltar o texto aprovado.
    """
    resposta = str(rec.get("citizenResponse", {}).get("value") or "").strip()
    if rec.get("status", {}).get("value") != "aprovada" or not resposta:
        return []
    municipio = (rec.get("municipality") or {}).get("object")
    tenant = tenant_do(municipio)
    if tenant is None:
        log.error("%s: município desconhecido %s", rec["id"], municipio)
        return []
    # affectedMunicipalities é opcional (proposta do G3, já usada pelo G5)
    afetados = {
        tenant_do(urn) for urn in em_lista(rec.get("affectedMunicipalities", {}).get("object"))
    }

    origem = []
    for entidade in relatos_citados(rec):
        linha = banco.execute(
            "SELECT entidade, tenant, instancia, status_id, acct FROM relato WHERE entidade = ?",
            (entidade,),
        ).fetchone()
        if linha:
            origem.append(linha)

    # Município sem instância própria (ex.: Macaíba) responde por onde o relato chegou.
    contas = {tenant, *afetados, *(o[1] for o in origem)} & set(ponte.INSTANCIAS)
    contas = contas or {o[2] for o in origem}
    if not contas:
        log.warning("%s: nenhuma conta oficial para publicar (%s)", rec["id"], tenant)

    posts = [
        {
            "destino": f"conta:{cidade}",
            "instancia": cidade,
            "texto": f"Resposta da gestão de {MUNICIPIOS[tenant]['nome']}: {resposta}",
            "visibility": "public",
        }
        for cidade in sorted(contas)
    ]
    posts += [
        {
            "destino": entidade,
            "instancia": instancia,
            "texto": f"@{acct} {resposta}",
            "visibility": "unlisted",
            "in_reply_to_id": status_id,
            "tenant": tenant_relato,
        }
        for entidade, tenant_relato, instancia, status_id, acct in origem
    ]
    longos = [p["destino"] for p in posts if len(p["texto"]) > LIMITE_POST]
    if longos:
        log.error("%s: texto passa de %s caracteres, nada publicado", rec["id"], LIMITE_POST)
        return []
    return posts


def pendentes(banco, rec):
    feitos = {
        d
        for (d,) in banco.execute(
            "SELECT destino FROM devolutiva WHERE recomendacao = ?", (rec["id"],)
        )
    }
    return [p for p in planejar(banco, rec) if p["destino"] not in feitos]


def postar(sessoes, rec, post):
    """True se publicou; False se o post original não existe mais. Outra falha levanta exceção."""
    corpo = {"status": post["texto"], "visibility": post["visibility"], "language": "pt"}
    if "in_reply_to_id" in post:
        corpo["in_reply_to_id"] = post["in_reply_to_id"]
    r = sessoes[post["instancia"]].post(
        f"https://{post['instancia']}.fala.test/api/v1/statuses",
        json=corpo,
        # Se cair depois de postar e antes de registrar, a repetição não duplica o post.
        headers={"Idempotency-Key": f"{rec['id']}|{post['destino']}"},
        timeout=15,
    )
    if r.status_code == 404 and "in_reply_to_id" in post:
        return False
    r.raise_for_status()
    return True


def _orion(tenant):
    return ponte.ORION[MUNICIPIOS[tenant]["broker"]] + "/ngsi-ld/v1/entities"


def fechar_relato(post):
    """CitizenReport passa de open a closed, como pede o contrato."""
    r = requests.patch(
        f"{_orion(post['tenant'])}/{post['destino']}/attrs",
        json={"status": {"type": "Property", "value": "closed"}, "@context": CONTEXTO},
        headers={"Content-Type": "application/ld+json", "NGSILD-Tenant": post["tenant"]},
        timeout=15,
    )
    if r.status_code != 404:  # relato apagado do Orion: nada a fechar
        r.raise_for_status()


def ler_aprovadas(tenant):
    itens = []
    while True:
        r = requests.get(
            _orion(tenant),
            params={
                "type": "PolicyRecommendation",
                "q": 'status=="aprovada"',
                "local": "true",
                "options": "sysAttrs",
                "limit": PAGINA,
                "offset": len(itens),
            },
            headers={"Accept": "application/json", "NGSILD-Tenant": tenant, "Link": LINK},
            timeout=15,
        )
        r.raise_for_status()
        pagina = r.json()
        itens += pagina
        if len(pagina) < PAGINA:
            return itens


def publicar(banco, sessoes, rec, postar=postar, fechar=fechar_relato):
    for post in pendentes(banco, rec):
        publicou = postar(sessoes, rec, post)
        # Registra o post antes de fechar o relato: se o Orion falhar no fechamento,
        # a resposta não é postada de novo (o Idempotency-Key do Mastodon vale só ~1 h).
        banco.execute(
            "INSERT INTO devolutiva VALUES (?, ?, ?)",
            (rec["id"], post["destino"], "publicado" if publicou else "post apagado"),
        )
        if "tenant" in post:
            banco.execute(
                "INSERT OR IGNORE INTO fechamento VALUES (?, ?, ?)",
                (post["destino"], post["tenant"], rec["id"]),
            )
        banco.commit()
        log.info("%s -> %s: %s", rec["id"], post["destino"][:50], "ok" if publicou else "post apagado")
    fechar_pendentes(banco, rec["id"], fechar)


def fechar_pendentes(banco, recomendacao, fechar=fechar_relato):
    """Passa a closed os relatos já respondidos; o que falhar fica para o próximo ciclo."""
    linhas = banco.execute(
        "SELECT relato, tenant FROM fechamento WHERE recomendacao = ?", (recomendacao,)
    ).fetchall()
    for relato, tenant in linhas:
        try:
            fechar({"destino": relato, "tenant": tenant})
        except requests.RequestException as erro:
            log.warning("%s: relato respondido, mas não fechado; tento de novo: %s", relato[:50], erro)
            continue
        banco.execute("DELETE FROM fechamento WHERE relato = ?", (relato,))
        banco.commit()


def inicio(banco):
    """Momento da primeira execução contínua. Aprovações anteriores só saem com --id."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    banco.execute("INSERT OR IGNORE INTO config VALUES ('devolutiva_inicio', ?)", (agora,))
    banco.commit()
    return banco.execute("SELECT valor FROM config WHERE chave='devolutiva_inicio'").fetchone()[0]


def ciclo(banco, tratar, so_id=None, desde=""):
    """Aplica tratar às aprovadas. Uma falha não impede as demais; devolve se houve alguma."""
    falhou = False
    for tenant in MUNICIPIOS:
        try:
            aprovadas = ler_aprovadas(tenant)
        except requests.RequestException as erro:
            log.warning("%s: Orion indisponível: %s", tenant, erro)
            falhou = True
            continue
        for rec in aprovadas:
            try:
                if so_id and rec["id"] != so_id:
                    continue
                if rec["status"]["modifiedAt"] < desde:
                    continue
                tratar(rec)
            except requests.RequestException as erro:
                banco.rollback()
                log.warning("%s: falha, tento de novo: %s", rec.get("id"), erro)
                falhou = True
            except (KeyError, TypeError, AttributeError, ValueError) as erro:
                # O Orion é compartilhado: uma entidade malformada não pode parar as outras.
                banco.rollback()
                if rec.get("id") not in MALFORMADAS:
                    MALFORMADAS.add(rec.get("id"))
                    log.error("%s: recomendação malformada, ignorada: %r", rec.get("id"), erro)
    return falhou


def ensaiar(banco, rec):
    print(f"\n{rec['id']}")
    if not str(rec.get("citizenResponse", {}).get("value") or "").strip():
        print("  sem citizenResponse: nada seria publicado")
        return
    posts = pendentes(banco, rec)
    if not posts:
        print("  nada pendente")
    for p in posts:
        tipo = "resposta na thread" if "in_reply_to_id" in p else "post da conta oficial"
        print(f"  [{tipo}] @{p['instancia']}: {p['texto']}")


def main():
    opcoes = argparse.ArgumentParser(description="Devolutiva ao cidadão (G3)")
    opcoes.add_argument("--publicar", action="store_true", help="posta de verdade; sem isso, só mostra")
    opcoes.add_argument("--id", help="trata só esta recomendação, uma vez")
    args = opcoes.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    banco = abrir_banco(ponte.DADOS)

    if not args.publicar:
        print("ENSAIO: nada será postado")
        raise SystemExit(ciclo(banco, lambda rec: ensaiar(banco, rec), args.id))

    sessoes = {
        c: ponte.Mastodon(c, os.environ[f"{c.upper()}_{c.upper()}_TOKEN"]).http
        for c in ponte.INSTANCIAS
    }

    def tratar(rec):
        publicar(banco, sessoes, rec)

    if args.id:
        raise SystemExit(ciclo(banco, tratar, args.id))
    desde = inicio(banco)
    log.info("devolutiva no ar, a cada %ss, aprovações desde %s", INTERVALO, desde)
    while True:
        ciclo(banco, tratar, desde=desde)
        time.sleep(INTERVALO)


if __name__ == "__main__":
    main()

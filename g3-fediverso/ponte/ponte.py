"""Ponte do G3: lê posts das instâncias Mastodon e grava CitizenReport no Orion-LD.

Faz polling das hashtags e das menções às contas oficiais. O vínculo entre relato
e post fica só no SQLite (data/ponte), nunca no Orion.
"""

import logging
import os
import secrets
import sqlite3
import time
from functools import partial
from pathlib import Path

import requests

from relato import MUNICIPIOS, montar

log = logging.getLogger("ponte")

INSTANCIAS = ["natal", "parnamirim"]
INTERVALO = float(os.environ.get("PONTE_INTERVALO", "5"))
LOTE = 40  # máximo de itens por consulta no Mastodon
DADOS = Path(os.environ.get("PONTE_DADOS", "/dados"))
ORION = {
    "natal": os.environ.get("ORION_NATAL", "http://orion-natal:1026"),
    "metro": os.environ.get("ORION_METRO", "http://orion-metro:1026"),
}
# O Mastodon considera só 4 hashtags por consulta, contando a principal, e descarta as
# demais sem avisar. Por isso há mais de um grupo. Acentos são ignorados por ele.
GRUPOS_TAGS = {
    "hashtags": ["transito", "onibus", "transporte", "saude"],
    "hashtags-2": ["seguranca"],
}


def abrir_banco(pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    banco = sqlite3.connect(pasta / "ponte.db")
    banco.executescript(
        """
        CREATE TABLE IF NOT EXISTS config (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cursor (fonte TEXT PRIMARY KEY, ultimo_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS relato (
            uri TEXT PRIMARY KEY,        -- post original
            entidade TEXT NOT NULL,      -- id do CitizenReport
            tenant TEXT NOT NULL,        -- onde foi gravado no Orion
            instancia TEXT NOT NULL,     -- onde foi lido: é por ela que se responde
            status_id TEXT NOT NULL,     -- id do post nessa instância
            acct TEXT NOT NULL           -- autor, para a menção na resposta
        );
        """
    )
    banco.execute(
        "INSERT OR IGNORE INTO config VALUES ('salt', ?)", (secrets.token_hex(32),)
    )
    banco.commit()
    (pasta / "ponte.db").chmod(0o600)
    return banco


def ler_salt(banco):
    return bytes.fromhex(
        banco.execute("SELECT valor FROM config WHERE chave = 'salt'").fetchone()[0]
    )


class Mastodon:
    def __init__(self, cidade, token):
        self.cidade = cidade
        self.base = f"https://{cidade}.fala.test/api/v1"
        self.http = requests.Session()
        self.http.headers["Authorization"] = f"Bearer {token}"

    def _get(self, caminho, parametros):
        r = self.http.get(self.base + caminho, params=parametros, timeout=15)
        r.raise_for_status()
        return r.json()

    def hashtags(self, tags, **pagina):
        return self._get(
            f"/timelines/tag/{tags[0]}", {"any[]": tags[1:], "local": "true", **pagina}
        )

    def mencoes(self, **pagina):
        return self._get("/notifications", {"types[]": "mention", **pagina})


def gravar_no_orion(tenant, entidade):
    """True se gravou; False se o dado é inválido. Qualquer outra falha levanta exceção.

    Só dado inválido é descartado. Rede fora, 5xx, 401/404 (porta privada ou Orion
    externo desligado) e 429 são passageiros: o post é tentado de novo.
    """
    r = requests.post(
        ORION[MUNICIPIOS[tenant]["broker"]] + "/ngsi-ld/v1/entityOperations/upsert",
        json=[entidade],
        headers={"Content-Type": "application/ld+json", "NGSILD-Tenant": tenant},
        timeout=15,
    )
    if r.status_code in (200, 201, 204):
        return True
    if r.status_code in (207, 400, 422):
        log.error("Orion recusou %s: HTTP %s %s", entidade["id"], r.status_code, r.text[:300])
        return False
    raise requests.HTTPError(f"Orion respondeu HTTP {r.status_code} para o tenant {tenant}")


def deve_ignorar(status):
    """Posts restritos (privacidade) e das contas oficiais (a devolutiva viraria relato)."""
    if status["visibility"] not in ("public", "unlisted"):
        return True
    usuario = status["account"]["username"].lower()
    return any(
        usuario == c and status["account"]["url"].startswith(f"https://{c}.fala.test/")
        for c in MUNICIPIOS
    )


def processar(banco, salt, instancia, status, gravar=gravar_no_orion):
    if deve_ignorar(status):
        return
    if banco.execute("SELECT 1 FROM relato WHERE uri = ?", (status["uri"],)).fetchone():
        return
    resultado = montar(status, salt, instancia)
    if resultado is None:
        return
    tenant, entidade = resultado
    if not gravar(tenant, entidade):
        return
    banco.execute(
        "INSERT INTO relato VALUES (?, ?, ?, ?, ?, ?)",
        (status["uri"], entidade["id"], tenant, instancia, status["id"], status["account"]["acct"]),
    )
    log.info(
        "relato %s tenant=%s theme=%s local=%s",
        entidade["id"][-64:][:12],
        tenant,
        entidade["theme"]["value"],
        "reconhecido" if "address_string" in entidade else "centroide",
    )


def ler_fonte(banco, fonte, buscar, tratar):
    """Trata os itens novos, do mais antigo para o mais recente.

    O cursor só avança depois de cada item tratado: se o Orion ou o Mastodon cair,
    o próximo ciclo recomeça do ponto certo. Na primeira vez, começa do post mais
    recente, sem importar o histórico.

    A consulta normal não usa min_id: o Mastodon limita as consultas paginadas
    (min_id, max_id, since_id) a 300 por conta a cada 15 minutos, e a ponte faria
    540. Só pagina a partir do cursor quando os mais recentes vêm todos novos,
    sinal de que pode haver mais itens entre eles e o cursor.
    """
    linha = banco.execute("SELECT ultimo_id FROM cursor WHERE fonte = ?", (fonte,)).fetchone()
    if linha is None:
        recentes = buscar(limit=1)
        salvar_cursor(banco, fonte, recentes[0]["id"] if recentes else "0")
        return
    ultimo = linha[0]
    novos = [i for i in buscar(limit=LOTE) if int(i["id"]) > int(ultimo)]
    if len(novos) < LOTE:
        tratar_em_ordem(banco, fonte, novos, tratar)
        return
    while itens := buscar(min_id=ultimo, limit=LOTE):
        ultimo = tratar_em_ordem(banco, fonte, itens, tratar)


def tratar_em_ordem(banco, fonte, itens, tratar):
    """Trata do mais antigo para o mais recente, salvando o cursor a cada item."""
    ultimo = None
    for item in sorted(itens, key=lambda i: int(i["id"])):
        tratar(item)
        ultimo = item["id"]
        salvar_cursor(banco, fonte, ultimo)
    return ultimo


def salvar_cursor(banco, fonte, ultimo):
    banco.execute("INSERT OR REPLACE INTO cursor VALUES (?, ?)", (fonte, ultimo))
    banco.commit()


def ciclo(banco, salt, clientes):
    for cliente in clientes:

        def tratar(status, cidade=cliente.cidade):
            processar(banco, salt, cidade, status)

        fontes = {
            **{n: (partial(cliente.hashtags, t), tratar) for n, t in GRUPOS_TAGS.items()},
            "mencoes": (cliente.mencoes, lambda n, t=tratar: n.get("status") and t(n["status"])),
        }
        for nome, (buscar, acao) in fontes.items():
            try:
                ler_fonte(banco, f"{cliente.cidade}:{nome}", buscar, acao)
            except requests.RequestException as erro:
                banco.rollback()
                log.warning("%s:%s indisponível, tento de novo: %s", cliente.cidade, nome, erro)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    banco = abrir_banco(DADOS)
    salt = ler_salt(banco)
    clientes = [Mastodon(c, os.environ[f"{c.upper()}_{c.upper()}_TOKEN"]) for c in INSTANCIAS]
    log.info("ponte no ar: %s, a cada %ss", ", ".join(INSTANCIAS), INTERVALO)
    while True:
        ciclo(banco, salt, clientes)
        time.sleep(INTERVALO)


if __name__ == "__main__":
    main()

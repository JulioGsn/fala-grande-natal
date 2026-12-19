"""Simulador de cidadãos: dispara a crise da BR-101 no G2 e posta o roteiro no Mastodon.

Uso (em g3-fediverso/):
  docker compose --profile demo run --rm simulador            # alerta do G2 + posts
  docker compose --profile demo run --rm simulador --sem-g2   # só os posts
  docker compose --profile demo run --rm simulador --rapido   # sem pausas
  docker compose --profile demo run --rm simulador --sem-g2 --roteiro roteiro-municipios.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

G2 = os.environ.get("G2_URL", "http://g2-transito:8002")


def disparar_crise():
    # Só orquestra a demo; a integração entre os módulos continua sendo pelo Orion.
    r = requests.post(f"{G2}/scenario/br101_crisis", timeout=15)
    r.raise_for_status()
    print("G2: crise na BR-101 disparada")


def postar(item):
    token = os.environ[f"{item['cidade']}_{item['conta']}_TOKEN".upper()]
    r = requests.post(
        f"https://{item['cidade']}.fala.test/api/v1/statuses",
        headers={"Authorization": f"Bearer {token}"},
        json={"status": item["texto"], "visibility": "public", "language": "pt"},
        timeout=15,
    )
    r.raise_for_status()
    print(f"@{item['conta']}@{item['cidade']}: {item['texto']}")


def main():
    opcoes = argparse.ArgumentParser(description="Simulador de cidadãos do G3")
    opcoes.add_argument("--sem-g2", action="store_true", help="não dispara o cenário do G2")
    opcoes.add_argument("--rapido", action="store_true", help="posta sem pausas")
    opcoes.add_argument("--roteiro", default="roteiro.json", help="arquivo de posts em simulador/")
    args = opcoes.parse_args()

    if not args.sem_g2:
        try:
            disparar_crise()
        except requests.RequestException as erro:
            sys.exit(f"G2 não respondeu ({erro}). Suba o g2-transito ou use --sem-g2.")
    for item in json.loads((Path(__file__).parent / args.roteiro).read_text("utf-8")):
        if not args.rapido:
            time.sleep(item["espera"])
        postar(item)


if __name__ == "__main__":
    main()

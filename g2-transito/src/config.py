"""
Leitura centralizada de configuração do G2 (brokers.yaml + contrato/context.jsonld + .env).
Alinhado à topologia e ao contrato oficial do G1.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CORE_CONTEXT = "https://uri.etsi.org/ngsi-ld/v1/ngsi-ld-core-context.jsonld"


@dataclass(frozen=True)
class BrokerTarget:
    key: str
    name: str
    slug: str
    broker_url: str
    tenant: str

    @property
    def municipality_urn(self) -> str:
        return f"urn:ngsi-ld:Municipality:{self.slug}"


@dataclass
class G2Settings:
    ngsi_context: Any  # lista/string pronta para ir no campo "@context" do JSON-LD
    context_source: str
    intermunicipal_tenant_key: str
    municipalities: dict[str, BrokerTarget]
    simulation_interval: float
    ingestion_mode: str  # "realtime" ou "replay"
    auth_enabled: bool
    keycloak_token_url: str
    keycloak_client_id: str
    keycloak_client_secret: str
    replay_file_path: Path

    def target_for(self, municipality_key: str) -> BrokerTarget:
        if municipality_key in self.municipalities:
            return self.municipalities[municipality_key]
        return self.municipalities["natal"]

    def municipality_urn(self, municipality_key: str) -> str:
        return self.target_for(municipality_key).municipality_urn


def _load_contract_context() -> tuple[Any, str]:
    """
    Carrega o @context conforme CONTEXT_MODE:
    - "core" (padrão): usa o mesmo core context da ETSI adotado em g1-core/seed/app.py,
      garantindo compatibilidade imediata com a federação e consultas sem header Link.
    - "contract": carrega o array de ../contrato/context.jsonld (Smart Data Models + extensões).
    - Se NGSILD_CONTEXT_URL estiver definida (ex.: URL raw do GitHub), usa essa URL diretamente.
    """
    override_url = os.getenv("NGSILD_CONTEXT_URL", "").strip()
    if override_url:
        return override_url, override_url

    mode = os.getenv("CONTEXT_MODE", "core").strip().lower()
    if mode == "contract":
        repo_default = Path(__file__).resolve().parent.parent.parent / "contrato" / "context.jsonld"
        ctx_path = Path(os.getenv("CONTRACT_CONTEXT_PATH", str(repo_default)))
        if ctx_path.exists():
            data = json.loads(ctx_path.read_text(encoding="utf-8"))
            ctx = data.get("@context", DEFAULT_CORE_CONTEXT)
            return ctx, f"contract ({ctx_path})"

    return DEFAULT_CORE_CONTEXT, f"core ({DEFAULT_CORE_CONTEXT})"


def load_settings() -> G2Settings:
    default_yaml = Path(__file__).resolve().parent.parent / "config" / "brokers.yaml"
    config_path = Path(os.getenv("BROKERS_CONFIG_PATH", str(default_yaml)))

    raw: dict[str, Any] = {}
    if config_path.exists():
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    ngsi_context, context_source = _load_contract_context()

    intermunicipal_key = os.getenv(
        "INTERMUNICIPAL_TENANT_KEY",
        raw.get("intermunicipal_tenant_key", "parnamirim"),
    )

    municipalities: dict[str, BrokerTarget] = {}
    for key, info in (raw.get("municipalities") or {}).items():
        municipalities[key] = BrokerTarget(
            key=key,
            name=info.get("name", key.title()),
            slug=info.get("slug", key.title()),
            broker_url=info["broker_url"].rstrip("/"),
            tenant=info.get("tenant", ""),
        )

    default_replay = Path(__file__).resolve().parent.parent / "data" / "replay_br101_crisis.jsonl"
    replay_path = Path(os.getenv("REPLAY_FILE_PATH", str(default_replay)))

    return G2Settings(
        ngsi_context=ngsi_context,
        context_source=context_source,
        intermunicipal_tenant_key=intermunicipal_key,
        municipalities=municipalities,
        simulation_interval=float(os.getenv("SIMULATION_INTERVAL_SECONDS", "5")),
        ingestion_mode=os.getenv("INGESTION_MODE", "realtime").lower(),
        auth_enabled=os.getenv("AUTH_ENABLED", "false").lower() == "true",
        keycloak_token_url=os.getenv("KEYCLOAK_TOKEN_URL", ""),
        keycloak_client_id=os.getenv("KEYCLOAK_CLIENT_ID", ""),
        keycloak_client_secret=os.getenv("KEYCLOAK_CLIENT_SECRET", ""),
        replay_file_path=replay_path,
    )

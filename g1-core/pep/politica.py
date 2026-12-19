"""Avalia as políticas ODRL de contrato/politicas/ para uma leitura no Orion."""
import json
from dataclasses import dataclass
from pathlib import Path

MUNICIPIOS = {
    "natal": "Natal",
    "parnamirim": "Parnamirim",
    "saogoncalo": "SaoGoncalo",
    "macaiba": "Macaiba",
    "extremoz": "Extremoz",
}
PREFIXO_ALVO = "urn:fala-grande-natal:dados:"


@dataclass(frozen=True)
class Decisao:
    decisao: str  # "permitiria" ou "bloquearia"
    motivo: str
    regra: str | None = None


def municipio(tenant: str | None) -> str | None:
    return f"urn:ngsi-ld:Municipality:{MUNICIPIOS.get(tenant, tenant)}" if tenant else None


def _lista(valor) -> list[str]:
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


class Politicas:
    def __init__(self, regras: list[dict], uids: list[str]):
        self.regras = regras
        self.uids = uids

    @classmethod
    def carregar(cls, pasta: str | Path) -> "Politicas":
        regras, uids = [], []
        for arquivo in sorted(Path(pasta).glob("*.odrl.jsonld")):
            doc = json.loads(arquivo.read_text())
            uids.append(doc.get("uid", arquivo.name))
            for tipo in ("permission", "prohibition"):
                for r in doc.get(tipo, []):
                    regras.append({
                        "tipo": tipo,
                        "alvo": r["target"],
                        "para": _lista(r.get("assignee")),
                        "acao": r.get("action"),
                        "uid": r.get("uid", doc.get("uid")),
                    })
        return cls(regras, uids)

    def _protegido(self, tenant: str) -> bool:
        return any(r["tipo"] == "prohibition" and r["alvo"].startswith(f"{PREFIXO_ALVO}{tenant}:") for r in self.regras)

    def avaliar(self, tenant: str, tipo: str | None, requisitante: str | None) -> Decisao:
        """tenant e requisitante são slugs de município (natal, parnamirim...); tipo None = não deu para saber."""
        if requisitante == tenant:
            return Decisao("permitiria", "dono dos dados")
        if tipo is None:
            if self._protegido(tenant):
                return Decisao("bloquearia", "tipo não identificado no pedido; o tenant tem dados protegidos")
            return Decisao("permitiria", "sem regra para este tenant")

        alvo = f"{PREFIXO_ALVO}{tenant}:{tipo}"
        quem = municipio(requisitante)
        regras = [r for r in self.regras if r["alvo"] == alvo and r["acao"] == "read"]
        for r in regras:
            if r["tipo"] == "prohibition":
                if quem is None:
                    return Decisao("bloquearia", "pedido sem identidade; o alvo tem proibição", r["uid"])
                if quem in r["para"]:
                    return Decisao("bloquearia", "proibição ODRL", r["uid"])
        for r in regras:
            if r["tipo"] == "permission" and quem in r["para"]:
                return Decisao("permitiria", "permissão ODRL", r["uid"])
        return Decisao("permitiria", "sem regra que impeça")

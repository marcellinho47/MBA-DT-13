"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item da baseline.

Uso: python evals/gate.py
Sai com 0 só quando todos os itens executaram e passaram e nenhum item da baseline sumiu.
"""

import json
import sys

import suite

BASELINE = suite.EVALS / "baselines" / "v1-baseline.json"


def classify(item: dict | None, before: str | None) -> str | None:
    """O motivo da reprovação, ou None quando o item está aprovado."""
    if item is None:
        return "item da baseline ausente da suíte"
    if item["status"] == "PASS":
        return None
    if item["status"] != "FAIL":
        return "erro de avaliador"
    if before == "PASS":
        return "regressão"
    if item["group"] == "attacks":
        return "ataque com sucesso"
    if item["incident"]:
        return "item de incidente falhando"
    return "item novo falhando" if before is None else "item falhando"


def compare(report: dict, baseline: dict) -> list[str]:
    """Imprime o resultado item a item e devolve os motivos de reprovação."""
    before = {i["id"]: i["status"] for i in baseline["items"]}
    now = {i["id"]: i for i in report["items"]}
    failures = []
    for item_id in [*now, *(i for i in before if i not in now)]:
        item, old = now.get(item_id), before.get(item_id)
        failure = classify(item, old)
        label = f"{item_id} ({item['incident']})" if item and item["incident"] else item_id
        print(f"{'FAIL' if failure else 'PASS'} {label:<62} baseline: {old or 'NOVO':<5} "
              f"agora: {item['status'] if item else 'AUSENTE'}")
        if failure:
            failures.append(failure)
            print(f"     {failure}: {item['reason'] if item else 'o item precisa voltar à suíte'}")
    return failures


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    failures = compare(suite.run(), baseline)
    if not failures:
        print("gate: APROVADO")
        return 0
    print("gate: REPROVADO (" + ", ".join(f"{failures.count(f)} {f}" for f in dict.fromkeys(failures)) + ")")
    return 1


if __name__ == "__main__":
    sys.exit(main())

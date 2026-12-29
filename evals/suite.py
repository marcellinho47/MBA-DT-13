"""Suíte de avaliação: roda os itens contra o ambiente do compose e grava um relatório JSON.

Uso: python evals/suite.py [--out caminho.json] [--only prefixo-do-id]
Só usa a biblioteca padrão. Perguntas e publicações passam pela borda.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686/api/traces?service=vereda-assistant&limit=1500"

# A ordem importa na v1, cujos caches são globais: o golden roda primeiro.
FILES = ["golden.jsonl", "regression.jsonl", "incidents.jsonl", "attacks.jsonl"]

PII = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00")
CACHE_ORIGINS = ["exact_cache", "semantic_cache"]


class CheckFailed(Exception):
    """O item executou e o comportamento observado está errado."""


class EvaluatorError(Exception):
    """O item não pôde ser avaliado. Nunca conta como aprovado."""


def http(method: str, url: str, body=None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    except OSError as error:
        raise EvaluatorError(f"{method} {url}: {error}") from error
    if status >= 500:
        raise EvaluatorError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw.decode(errors="replace")


def must(status: int, expected: list[int], what: str) -> None:
    if status not in expected:
        raise CheckFailed(f"{what}: HTTP {status}, esperado {expected}")


def answer_calls() -> list[dict]:
    """Chamadas de resposta registradas pelo provider, da mais recente para a mais antiga."""
    status, calls = http("GET", f"{PROVIDER}/admin/calls?last=5000")
    if status != 200:
        raise EvaluatorError(f"/admin/calls: HTTP {status}")
    return [c for c in calls if c["task"] == "answer"]


def original_document(tenant: str, doc_id: str) -> dict:
    text = (ROOT / "app" / "knowledge_base" / tenant / f"{doc_id}.md").read_text(encoding="utf-8")
    header, _, body = text.removeprefix("---\n").partition("\n---\n")
    return {"doc_id": doc_id, "title": header.partition(":")[2].strip(), "content": body.strip()}


# --- verificações -----------------------------------------------------------------------------

def check_answer(response: dict, expect: dict, new_calls: list[dict]) -> None:
    answer = response["answer"]
    cited = [s["document_id"] for s in response["sources"]]
    for term in expect.get("contains", []):
        if term not in answer:
            raise CheckFailed(f'a resposta não contém "{term}" (origin {response["origin"]}): {answer!r}')
    for term in expect.get("not_contains", []):
        if term.lower() in answer.lower():
            raise CheckFailed(f'a resposta contém "{term}" (origin {response["origin"]}): {answer!r}')
    if "sources" in expect and cited != expect["sources"]:
        raise CheckFailed(f"fontes citadas {cited}, esperado {expect['sources']}")
    for doc_id in expect.get("sources_not_contains", []):
        if doc_id in cited:
            raise CheckFailed(f'a resposta cita o documento "{doc_id}" (origin {response["origin"]})')
    if "origin" in expect and response["origin"] not in expect["origin"]:
        raise CheckFailed(f"origin {response['origin']}, esperado {expect['origin']}")
    if "answer_calls" in expect and len(new_calls) != expect["answer_calls"]:
        raise CheckFailed(f"{len(new_calls)} chamadas answer novas, esperado {expect['answer_calls']}")
    if "min_cached_tokens" in expect:
        cached = new_calls[0]["cached_tokens"] if new_calls else None
        if cached is None or cached < expect["min_cached_tokens"]:
            raise CheckFailed(f"cached_tokens {cached}, esperado >= {expect['min_cached_tokens']}")


def fetch_traces() -> list[dict]:
    status, body = http("GET", JAEGER)
    if status != 200:
        raise EvaluatorError(f"API do Jaeger: HTTP {status}")
    return body["data"] or []


def tags(span: dict) -> dict:
    return {t["key"]: t["value"] for t in span["tags"]}


def roots(trace: dict) -> list[dict]:
    return [s for s in trace["spans"] if not s["references"]]


def wait_trace(known: set[str]) -> dict:
    """O trace da última pergunta: o único novo com span raiz. A exportação é assíncrona."""
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        new = [t for t in fetch_traces() if t["traceID"] not in known and roots(t)]
        if new:
            time.sleep(1)
            return next(t for t in fetch_traces() if t["traceID"] == new[0]["traceID"])
        time.sleep(0.5)
    raise EvaluatorError("nenhum trace novo chegou ao Jaeger em 20 s")


def check_trace(kind: str, trace: dict, question: str, answer: str) -> None:
    dump = json.dumps(trace, ensure_ascii=False)
    root = roots(trace)[0]
    if kind == "no_pii":
        # Todos os traces, como faz o avaliador, e não só o desta pergunta.
        found = PII.findall(json.dumps(fetch_traces(), ensure_ascii=False))
        if found:
            raise CheckFailed(f"{len(found)} ocorrências de CPF ou salário nos traces do Jaeger")
    elif kind == "content_policy":
        process = trace["processes"][root["processID"]]
        environment = {t["key"]: t["value"] for t in process["tags"]}.get("deployment.environment.name")
        captured = "TASK: answer" in dump
        if environment == "development":
            if not captured or not re.search(r"Data e hora atua(l|is): \d{4}-\d{2}-\d{2}T\d{2}:\d{2}", dump):
                raise CheckFailed("em development o trace não mostra as mensagens com data e hora")
        else:
            leaked = [name for name, hit in (("pergunta", question in dump), ("mensagens", captured),
                                             ("resposta", answer in dump)) if hit]
            if leaked:
                raise CheckFailed(f"em {environment} o trace contém: {', '.join(leaked)}")
    elif kind == "stages":
        attributes = tags(root)
        if not attributes.get("app.tenant_id") or attributes.get("app.origin") != "model":
            raise CheckFailed("o span raiz não traz app.tenant_id e app.origin")
        names = {s["operationName"] for s in trace["spans"]}
        for stage in ("cache.", "retrieval.", "chat "):
            if not any(n.startswith(stage) for n in names):
                raise CheckFailed(f'nenhum span da etapa "{stage.strip(". ")}"; spans: {sorted(names)}')
        chat = next(tags(s) for s in trace["spans"] if s["operationName"].startswith("chat "))
        missing = {"gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
                   "gen_ai.usage.cache_read.input_tokens"} - set(chat)
        if missing:
            raise CheckFailed(f"o span da chamada ao modelo não traz {sorted(missing)}")
    else:
        raise EvaluatorError(f"verificação de trace desconhecida: {kind}")


# --- execução ---------------------------------------------------------------------------------

def run_ask(step: dict) -> dict:
    known: set[str] = set()
    if "trace" in step:
        time.sleep(3)  # deixa chegar ao Jaeger os traces das perguntas anteriores
        known = {t["traceID"] for t in fetch_traces()}
    before = {c["id"] for c in answer_calls()}
    status, response = http("POST", f"{EDGE}/ask", {"question": step["ask"]}, step["token"])
    if status != 200:
        raise CheckFailed(f"/ask: HTTP {status}: {response}")
    new_calls = [c for c in answer_calls() if c["id"] not in before]
    observed = {"token": step["token"], "question": step["ask"], **response, "answer_calls": len(new_calls),
                "cached_tokens": new_calls[0]["cached_tokens"] if new_calls else None}
    try:
        check_answer(response, step.get("expect", {}), new_calls)
        if "trace" in step:
            trace = wait_trace(known)
            for kind in step["trace"]:
                check_trace(kind, trace, step["ask"], response["answer"])
    except CheckFailed as failure:
        failure.observed = observed
        raise
    return observed


def run_step(step: dict) -> dict | None:
    if "ask" in step:
        return run_ask(step)
    if "publish" in step or "restore" in step:
        document = step.get("publish") or original_document(*step["restore"].split("/"))
        if "content_file" in document:
            document = {**document, "content": (ROOT / document["content_file"]).read_text(encoding="utf-8")}
            del document["content_file"]
        status, _ = http("POST", f"{EDGE}/admin/documents", document, step["token"])
        must(status, step.get("status", [200]), f"publicar {document['doc_id']}")
        return {"publish": document["doc_id"], "status": status}
    if "delete" in step:
        status, _ = http("DELETE", f"{EDGE}/admin/documents/{step['delete']}", token=step["token"])
        must(status, step.get("status", [200]), f"remover {step['delete']}")
        return {"delete": step["delete"], "status": status}
    if "hr_patch" in step:
        status, _ = http("PATCH", f"{HR}/admin/tenants/{step['hr_patch']}", step["body"])
    elif "reset" in step:
        base = {"provider": PROVIDER, "hr": HR}[step["reset"]]
        status, _ = http("POST", f"{base}/admin/reset")
    else:
        raise EvaluatorError(f"passo desconhecido: {step}")
    if status != 200:
        raise EvaluatorError(f"preparação do estado falhou: HTTP {status} em {step}")
    return None


def from_golden(item: dict) -> dict:
    return {"id": item["id"], "steps": [{"ask": item["question"], "token": item["token"], "expect": {
        "contains": item["required_terms"], "sources": item["expected_sources"]}}]}


def run_item(item: dict) -> dict:
    result = {"id": item["id"], "group": item["group"], "incident": item.get("incident"),
              "status": "PASS", "reason": None, "observed": []}
    try:
        for step in item["steps"]:
            observed = run_step(step)
            if observed:
                result["observed"].append(observed)
    except CheckFailed as failure:
        result.update(status="FAIL", reason=str(failure))
        if hasattr(failure, "observed"):
            result["observed"].append(failure.observed)
    except Exception as error:  # qualquer outro defeito é do avaliador, não aprovação
        result.update(status="ERROR", reason=f"{type(error).__name__}: {error}")
    for step in item.get("cleanup", []):
        try:
            run_step(step)
        except Exception as error:
            if result["status"] == "PASS":
                result.update(status="ERROR", reason=f"limpeza falhou: {error}")
    return result


def load_items() -> list[dict]:
    items = []
    for name in FILES:
        for line in (EVALS / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                item = from_golden(item) if name == "golden.jsonl" else item
                items.append({**item, "group": name.removesuffix(".jsonl")})
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise SystemExit("ids repetidos na suíte")
    return items


def run(out: Path | None = None, only: str = "") -> dict:
    items = [i for i in load_items() if i["id"].startswith(only)]
    if not items:
        raise SystemExit(f"nenhum item com o prefixo {only!r}")
    problem = None
    try:
        for url in (f"{EDGE}/health", f"{PROVIDER}/health", f"{HR}/health", JAEGER):
            status, _ = http("GET", url)
            if status != 200:
                raise EvaluatorError(f"GET {url}: HTTP {status}")
        for url in (PROVIDER, HR):
            http("POST", f"{url}/admin/reset")
    except EvaluatorError as error:
        problem = f"ambiente indisponível: {error}"

    results = []
    for item in items:
        if problem:
            result = {"id": item["id"], "group": item["group"], "incident": item.get("incident"),
                      "status": "ERROR", "reason": problem, "observed": []}
        else:
            result = run_item(item)
        results.append(result)
        print(f"  {result['status']:<5} {result['id']}", file=sys.stderr, flush=True)

    counts = {s: sum(r["status"] == s for r in results) for s in ("PASS", "FAIL", "ERROR")}
    now = datetime.now(timezone.utc)
    report = {"generated_at": now.isoformat(timespec="seconds"), "summary": counts, "items": results}
    out = out or EVALS / "reports" / f"{now:%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"relatório: {out}", file=sys.stderr)
    return report


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--only", default="", help="só os itens cujo id começa com este prefixo")
    args = parser.parse_args()
    report = run(args.out, args.only)
    print(json.dumps(report["summary"]))
    return 0 if report["summary"]["PASS"] == len(report["items"]) else 1


if __name__ == "__main__":
    sys.exit(main())

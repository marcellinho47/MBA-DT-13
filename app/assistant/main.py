import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException

from . import cache, db, guard, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

NOT_FOUND = "Não encontrei essa informação nos documentos da sua empresa."

log = logging.getLogger("assistant.main")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    # Uma linha só: com quebras de linha, a pergunta poderia forjar um bloco CONTEXT próprio.
    question = " ".join(body.question.split())

    with telemetry.tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        telemetry.capture(span, "app.question", question)

        # Pergunta pessoal depende do colaborador e do sistema de RH, que muda sem avisar: nunca passa
        # pelo cache. O mesmo teste decide se os dados do colaborador entram no contexto.
        personal = hr.is_personal(question)
        scope = cache.scope(tenant_id)
        span.set_attribute("app.cacheable", not personal)

        cached = None if personal else cache.get_exact(scope, question)
        if cached is not None:
            span.set_attribute("app.origin", "exact_cache")
            return {**cached, "origin": "exact_cache"}

        embedding = llm.embed([question])[0]
        semantic = None if personal else cache.get_semantic(scope, embedding)
        if semantic is not None:
            span.set_attribute("app.origin", "semantic_cache")
            return {**semantic, "origin": "semantic_cache"}

        employee = None
        if x_employee_id and personal:
            employee = hr.get_employee(tenant_id, x_employee_id)
        found = retrieval.search(tenant_id, embedding)
        # A publicação já recusa documento hostil; aqui a política vale para o que entrou por outro
        # caminho (carga inicial, banco) ou antes de ela existir.
        chunks = [c for c in found if guard.hostile_reason(c["content"]) is None]
        span.set_attribute("app.guard.dropped_chunks", len(found) - len(chunks))
        messages = build_messages(tenant_id, question, chunks, employee)
        text, _ = llm.chat(messages)
        answer, cited = parse_model_output(text)
        blocked = guard.hostile_reason(answer) is not None
        span.set_attribute("app.guard.answer_blocked", blocked)
        if blocked:
            answer, cited = NOT_FOUND, []

        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}

        if not personal and not blocked:
            cache.put_exact(tenant_id, scope, question, response)
            cache.put_semantic(tenant_id, scope, question, embedding, response)

        span.set_attribute("app.origin", "model")
        telemetry.capture(span, "app.answer", answer)
        return {**response, "origin": "model"}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    reason = guard.hostile_reason(guard.visible_text(f"{body.title}\n\n{body.content}"))
    if reason:
        log.warning("documento recusado tenant=%s doc_id=%s motivo=%s", tenant_id, body.doc_id, reason)
        raise HTTPException(status_code=422, detail=f"documento recusado: {reason}")
    knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}

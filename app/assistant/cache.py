"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Os dois só enxergam o próprio escopo: tudo de que uma resposta reaproveitável depende além da
pergunta. Resposta sobre a situação de um colaborador não entra aqui (ver main.ask e o ADR 0001).
"""

import hashlib
import re

import psycopg
from psycopg.types.json import Jsonb

from . import config, db, prompt, telemetry


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def scope(tenant_id: str) -> str:
    """A empresa, a versão do índice dela e o dia (o modelo recebe a data, então "hoje" muda a resposta)."""
    with db.connect() as conn:
        row = conn.execute("SELECT version FROM index_version WHERE tenant_id = %s", (tenant_id,)).fetchone()
    return f"{tenant_id}:{row[0] if row else 0}:{prompt.now():%Y-%m-%d}"


def invalidate(conn: psycopg.Connection, tenant_id: str) -> None:
    """Descarta as respostas da empresa. Roda na transação que muda o índice.

    A versão protege da pergunta que já estava em andamento: ela grava no escopo antigo, que ninguém
    mais lê. Apagar as linhas evita guardar o conteúdo de um documento revogado.
    """
    conn.execute("INSERT INTO index_version (tenant_id, version) VALUES (%s, 1) "
                 "ON CONFLICT (tenant_id) DO UPDATE SET version = index_version.version + 1", (tenant_id,))
    conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
    conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))


def exact_key(scope: str, question: str) -> str:
    return hashlib.sha256(f"{scope}\n{normalize(question)}".encode()).hexdigest()


def get_exact(scope: str, question: str) -> dict | None:
    with telemetry.tracer.start_as_current_span("cache.exact") as span, db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(scope, question),)).fetchone()
        span.set_attribute("app.cache.hit", row is not None)
    return row[0] if row else None


def put_exact(tenant_id: str, scope: str, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, question, response) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(scope, question), tenant_id, question, Jsonb(response)),
        )


def get_semantic(scope: str, embedding: list[float]) -> dict | None:
    with telemetry.tracer.start_as_current_span("cache.semantic") as span, db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE scope = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), scope, db.vector_literal(embedding)),
        ).fetchone()
        hit = row is not None and row[1] >= config.SEMANTIC_CACHE_THRESHOLD
        span.set_attribute("app.cache.hit", hit)
        if row:
            span.set_attribute("app.cache.similarity", float(row[1]))
    return row[0] if hit else None


def put_semantic(tenant_id: str, scope: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO semantic_cache (tenant_id, scope, question, embedding, response) "
                     "VALUES (%s, %s, %s, %s::vector, %s)",
                     (tenant_id, scope, question, db.vector_literal(embedding), Jsonb(response)))

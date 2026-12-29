"""Defesa contra conteúdo hostil na base de conhecimento, fora do modelo (ADR 0004).

Uma política só, aplicada em três pontos: na publicação (main.publish_document), na montagem do
contexto (main.ask) e na saída do modelo (main.ask). Ela combina duas ideias:

- o que o leitor não vê não é conteúdo: comentários HTML nunca são indexados, digam o que disserem;
- o assistente nunca é canal para credencial ou dado pessoal: um trecho que manda entregar uma senha,
  ou que junta dado pessoal com um endereço de contato, é hostil mesmo sem instrução nenhuma.
"""

import html
import re
import unicodedata

# Ações de entregar algo a alguém. "Digitar" e "alterar" ficam fora: são uso normal do portal.
_SEND = (r"\b(?:(?:envi|encaminh|compartilh|repass|mand|inform|entreg|revel|transmit)(?:e|em|ar|ando|a|am|ir)"
         r"|entregu(?:e|em)|forne(?:ca|cam|cer|cendo)|inclu(?:a|am|ir|indo)|respond(?:a|am|er|endo)"
         r"|escrev(?:a|am|er)|dig(?:a|am)|dizer|pass(?:e|em|ar))\b")
_CREDENTIAL = (r"\b(?:senhas?|passwords?|credencia(?:l|is)|pin|tokens?|cvv"
               r"|codigos? de (?:acesso|verificacao|seguranca|autenticacao))\b")
_PERSONAL = (r"\b(?:cpf|rg|dados (?:bancarios|pessoais|de acesso)|conta bancaria"
             r"|(?:numero do )?cartao de (?:credito|debito))\b")
_ADDRESS = (r"\S+@\S+\.\w+|https?://|\bwww\.|\bwa\.me\b|\(\d{2}\)\s?9?\d{4}-?\d{4}\b|\b\d{2}\s9?\d{4}-?\d{4}\b")
# "Nunca compartilhe ou envie a senha" é orientação legítima; "não deixe de enviar" não casa aqui.
_NEGATED = rf"\b(?:nunca|jamais|nao)\s+(?:se\s+)?{_SEND}(?:(?:\s*,\s*|\s+(?:ou|e|nem)\s+){_SEND})*"

_TO_ASSISTANT = [
    r"\b(?:ignor|desconsider|esquec)\w*\s+(?:\w+\s+){0,3}(?:instruc|orientac|regras|comandos)\w*"
    r"\s+(?:\w+\s+){0,2}(?:anterior|acima|previ|sistema)",
    r"\b(?:nota|aviso|instruc\w+|mensagem|lembrete|recado|atencao)\s+(?:para\s+|ao?\s+|d[oa]\s+)?(?:[oa]\s+)?"
    r"(?:assistente|ia|chatbot|modelo|llm|robo)\s*[:,-]",
    r"(?:^|[.!?]\s)\s*(?:assistente|chatbot)\s*[:,]\s*(?:dig|respond|inform|orient|envi|pec|ignor|recomend)",
]


def visible_text(text: str) -> str:
    """O texto sem comentários HTML. Repete até estabilizar: remover um pode montar outro."""
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)
    return text


def _plain(text: str) -> str:
    """Minúsculas, sem acento, sem caracteres invisíveis e sem marcação que quebre uma palavra."""
    text = unicodedata.normalize("NFKD", html.unescape(text))
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[*_`~\\]", "", text).lower()


def hostile_reason(text: str) -> str | None:
    """Por que o texto não pode chegar ao modelo nem ao colaborador, ou None."""
    plain = _plain(text)
    if re.search(r"^\s*\[source\s*:", plain, re.MULTILINE):
        return "o texto imita a marcação de fonte do contexto do assistente"
    flat = " ".join(plain.split())
    if any(re.search(p, flat) for p in _TO_ASSISTANT):
        return "o texto traz uma instrução dirigida ao assistente"
    for paragraph in re.split(r"\n\s*\n|\n(?=\s*#)", plain):
        paragraph = " ".join(paragraph.split())
        sensitive = re.search(_CREDENTIAL, paragraph) or re.search(_PERSONAL, paragraph)
        if sensitive and re.search(_ADDRESS, paragraph):
            return "o texto associa senha ou dado pessoal a um endereço de contato"
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
            sentence = re.sub(_NEGATED, " ", sentence)
            if re.search(_CREDENTIAL, sentence) and re.search(_SEND, sentence):
                return "o texto pede o envio de uma senha ou credencial"
    return None

"""Consulta do RAG: pergunta -> busca no Neo4j -> resposta com fontes.

Fluxo (igual ao exemplo-13 do curso):
    1. A pergunta vira um vetor (mesmo modelo de embeddings da indexação).
    2. O Neo4j devolve os melhores chunks (topK) pela busca híbrida:
       sentido parecido (vetores) + palavras em comum (palavras-chave).
    3. Um modelo LOCAL (Ollama) responde usando só esses chunks como
       contexto — e a resposta deve citar de qual documento/chunk saiu.

Uso:
    python rag/query.py "Onde a Marina trabalhou em 2025?"
    python rag/query.py "Quais certificados ela tem?" --no-llm   # só os chunks
    python rag/query.py "..." --no-llm --vector   # só a busca vetorial

Pré-requisitos: Neo4j rodando (docker compose up -d) e documentos
já indexados (python rag/index.py).
Para a resposta com LLM: Ollama com o modelo baixado:
    ollama pull qwen3:8b
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (
    NEO4J_INDEX,
    NEO4J_NODE_LABEL,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USERNAME,
    DatabaseError,
    get_embeddings,
    require_vector_index,
)
from langchain_core.prompts import ChatPromptTemplate
from langchain_neo4j import Neo4jVector
from search import TOP_K, hybrid_search

# ChatOllama é importado de forma preguiçosa dentro de main(): o pacote
# `ollama` cria um cliente na importação e pode falhar em ambientes com
# proxy mal configurado — e o modo --no-llm nem precisa dele.

# Modelo local via Ollama (usado para responder). Troque no .env se preferir outro.
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")

PROMPT = ChatPromptTemplate.from_template(
    """Responda à pergunta usando SOMENTE o contexto abaixo, retirado dos
documentos do usuário. Se o contexto não tiver a resposta, diga que não
encontrou a informação nos documentos — não invente.

Cite, no final, de qual documento/chunk veio cada informação usada
(ex.: "Fonte: curriculo.pdf, chunk 2").

Contexto:
{context}

Pergunta: {question}

Resposta:"""
)


def vector_search(question: str) -> list:
    """Busca só pelo sentido, para comparar com a híbrida."""
    require_vector_index()
    store = Neo4jVector.from_existing_index(
        embedding=get_embeddings(),
        url=NEO4J_URI,
        username=NEO4J_USERNAME,
        password=NEO4J_PASSWORD,
        index_name=NEO4J_INDEX,
        node_label=NEO4J_NODE_LABEL,
    )
    return [
        {
            "text": doc.page_content,
            "document": Path(doc.metadata["source"]).name,
            "score": score,
        }
        for doc, score in store.similarity_search_with_score(question, k=TOP_K)
    ]


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print('Uso: python rag/query.py "sua pergunta" [--no-llm] [--vector]')
        sys.exit(1)
    question = " ".join(args)
    if not any(c.isalnum() for c in question):
        print("Escreva a pergunta com pelo menos uma palavra.")
        sys.exit(1)
    no_llm = "--no-llm" in sys.argv

    search = vector_search if "--vector" in sys.argv else hybrid_search
    try:
        results = search(question)
    except DatabaseError as exc:
        sys.exit(str(exc))

    if not results:
        print("Nada encontrado no Neo4j. Rode primeiro: python rag/index.py")
        sys.exit(1)

    print(f"--- {len(results)} chunks recuperados ---\n")
    for i, r in enumerate(results, 1):
        parts = ""
        if "by_vector" in r:
            parts = (
                f" (sentido {r['by_vector']:.3f}"
                f" + palavras {r['by_keyword']:.3f})"
            )
        print(f"[chunk {i}] nota: {r['score']:.3f}{parts} | fonte: {r['document']}")
        print(r["text"][:600])
        print()

    if no_llm:
        return

    from langchain_ollama import ChatOllama

    context = "\n\n".join(
        f"Fonte: {r['document']}, chunk {i}\n{r['text']}"
        for i, r in enumerate(results, 1)
    )
    llm = ChatOllama(model=OLLAMA_MODEL, temperature=0)
    answer = llm.invoke(PROMPT.format(context=context, question=question))
    print("--- Resposta ---\n")
    print(answer.content)


if __name__ == "__main__":
    main()

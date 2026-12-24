"""Consulta do RAG: pergunta -> busca no Neo4j -> resposta com fontes.

Fluxo (igual ao exemplo-13 do curso):
    1. A pergunta vira um vetor (mesmo modelo de embeddings da indexação).
    2. O Neo4j devolve os chunks mais parecidos (topK) pelo índice
       vetorial criado automaticamente na indexação.
    3. Um modelo LOCAL (Ollama) responde usando só esses chunks como
       contexto — e a resposta deve citar de qual documento/chunk saiu.

Uso:
    python rag/query.py "Onde o João trabalhou em 2025?"
    python rag/query.py "Quais certificados ele tem?" --no-llm   # só os chunks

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
    EMBEDDING_MODEL,
    NEO4J_INDEX,
    NEO4J_NODE_LABEL,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USERNAME,
    require_vector_index,
)
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_neo4j import Neo4jVector
from langchain_core.prompts import ChatPromptTemplate

# ChatOllama é importado de forma preguiçosa dentro de main(): o pacote
# `ollama` cria um cliente na importação e pode falhar em ambientes com
# proxy mal configurado — e o modo --no-llm nem precisa dele.

# Modelo local via Ollama (usado para responder). Troque no .env se preferir outro.
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
TOP_K = 4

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


def get_store() -> Neo4jVector:
    """Abre o vector store já indexado no Neo4j."""
    require_vector_index()
    embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)
    return Neo4jVector.from_existing_index(
        embedding=embeddings,
        url=NEO4J_URI,
        username=NEO4J_USERNAME,
        password=NEO4J_PASSWORD,
        index_name=NEO4J_INDEX,
        node_label=NEO4J_NODE_LABEL,
    )


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print('Uso: python rag/query.py "sua pergunta" [--no-llm]')
        sys.exit(1)
    question = " ".join(args)
    no_llm = "--no-llm" in sys.argv

    store = get_store()
    docs = store.similarity_search(question, k=TOP_K)

    if not docs:
        print("Nada encontrado no Neo4j. Rode primeiro: python rag/index.py")
        sys.exit(1)

    print(f"--- {len(docs)} chunks recuperados ---\n")
    for i, d in enumerate(docs, 1):
        source = d.metadata.get("source", "desconhecido")
        print(f"[chunk {i}] fonte: {source}")
        print(d.page_content[:600])
        print()

    if no_llm:
        return

    from langchain_ollama import ChatOllama

    context = "\n\n".join(
        f"Fonte: {d.metadata.get('source', 'desconhecido')}\n{d.page_content}"
        for d in docs
    )
    llm = ChatOllama(model=OLLAMA_MODEL, temperature=0)
    answer = llm.invoke(PROMPT.format(context=context, question=question))
    print("--- Resposta ---\n")
    print(answer.content)


if __name__ == "__main__":
    main()

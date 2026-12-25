"""Indexação do RAG: PDF -> pedaços -> embeddings -> Neo4j.

Espelha o exemplo-13 do curso (TypeScript), em Python:
    PDFLoader -> RecursiveCharacterTextSplitter
              -> HuggingFaceEmbeddings (modelo local)
              -> Neo4jVector (vector store do Neo4j)

O schema do Neo4j (constraint de unicidade em Document.id e
índice vetorial cv_docs) é criado automaticamente por este
script na primeira execução (rag/common.py, idempotente com
IF NOT EXISTS) — não há passo separado de criação de schema.

Uso:
    docker compose up -d        # sobe o Neo4j
    python rag/index.py         # indexa todos os PDFs de docs/
    python rag/index.py --clear # apaga os chunks antigos e indexa de novo
                                # (o schema/índice é preservado)

O Neo4j precisa estar rodando. As credenciais vêm do .env (ver .env.example).
"""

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
    DatabaseError,
    get_embeddings,
    require_vector_index,
)
from langchain_community.document_loaders import PyPDFLoader
from langchain_neo4j import Neo4jVector
from langchain_text_splitters import RecursiveCharacterTextSplitter
from neo4j import GraphDatabase

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"


def load_pdfs() -> list:
    """Lê todos os PDFs de docs/ e devolve os documentos (1 por página)."""
    pdfs = sorted(DOCS_DIR.glob("*.pdf"))
    if not pdfs:
        print("Nenhum PDF em docs/. Coloque seus PDFs lá e rode de novo.")
        sys.exit(1)
    docs = []
    for pdf in pdfs:
        print(f"Lendo {pdf.name} ...")
        docs.extend(PyPDFLoader(str(pdf)).load())
    print(f"{len(docs)} páginas lidas de {len(pdfs)} PDF(s).")
    return docs


def clear_chunks() -> None:
    """Apaga os chunks (:Document) — o schema e o índice ficam intactos."""
    driver = GraphDatabase.driver(
        NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
    )
    with driver.session() as session:
        session.run(f"MATCH (n:{NEO4J_NODE_LABEL}) DETACH DELETE n")
    driver.close()
    print("Chunks antigos apagados (schema e índice preservados).")


def main() -> None:
    clear = "--clear" in sys.argv

    # Garante o schema (constraint + índice vetorial), criando-o se
    # ainda não existir.
    try:
        require_vector_index()
    except DatabaseError as exc:
        sys.exit(str(exc))

    docs = load_pdfs()

    # 1) Quebra o texto em pedaços (chunks).
    chunk_size, chunk_overlap = 300, 50
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    chunks = splitter.split_documents(docs)
    print(f"{len(chunks)} chunks gerados ({chunk_size} caracteres, overlap {chunk_overlap}).")

    # 2) Embeddings locais: cada chunk vira um vetor de números.
    print(f"Carregando modelo de embeddings {EMBEDDING_MODEL} ...")
    embeddings = get_embeddings()

    if clear:
        clear_chunks()

    # 3) Grava chunks + vetores no índice vetorial (criado acima,
    #    se ainda não existia).
    #    from_existing_index NÃO cria índice — ele usa o que já existe.
    store = Neo4jVector.from_existing_index(
        embedding=embeddings,
        url=NEO4J_URI,
        username=NEO4J_USERNAME,
        password=NEO4J_PASSWORD,
        index_name=NEO4J_INDEX,
        node_label=NEO4J_NODE_LABEL,
    )
    store.add_documents(chunks)
    print(f"Indexado no Neo4j ({NEO4J_URI}, índice '{NEO4J_INDEX}'). Pronto!")


if __name__ == "__main__":
    main()

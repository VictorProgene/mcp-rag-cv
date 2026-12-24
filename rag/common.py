"""Configuração compartilhada do Neo4j + criação do schema.

O schema do Neo4j — constraint de unicidade em Document.id e
índice vetorial cv_docs — é criado pelo próprio código Python,
na primeira vez que rag/index.py ou rag/query.py roda. A criação
é idempotente (IF NOT EXISTS): rodar de novo não muda nada.
Não há versionamento do schema neste projeto.
"""

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")
NEO4J_INDEX = os.getenv("NEO4J_INDEX", "cv_docs")
NEO4J_NODE_LABEL = os.getenv("NEO4J_NODE_LABEL", "Document")

# Mesmo modelo do exemplo-13 do curso (local, roda na sua máquina).
# Dimensão dos vetores: 384 — tem que bater com o índice vetorial
# criado abaixo.
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384


def require_vector_index() -> None:
    """Garante que o schema do Neo4j existe, criando-o se necessário.

    Cria (só se ainda não existirem):
      - constraint de unicidade em Document.id;
      - índice vetorial cv_docs (dimensão 384, similaridade cosine).
    Depois espera o índice ficar ONLINE (até 30 s).
    Se o Neo4j estiver fora do ar, para com uma mensagem clara.
    """
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(
        NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
    )
    try:
        with driver.session() as session:
            session.run(
                "CREATE CONSTRAINT document_id_unique IF NOT EXISTS "
                f"FOR (n:{NEO4J_NODE_LABEL}) REQUIRE n.id IS UNIQUE"
            )
            session.run(
                f"CREATE VECTOR INDEX {NEO4J_INDEX} IF NOT EXISTS "
                f"FOR (n:{NEO4J_NODE_LABEL}) ON (n.embedding) "
                "OPTIONS {indexConfig: {"
                f"`vector.dimensions`: {EMBEDDING_DIMENSION}, "
                "`vector.similarity_function`: 'cosine'}}"
            )
            # O índice é criado de forma assíncrona: espera ficar ONLINE.
            for _ in range(30):
                result = session.run(
                    "SHOW INDEXES YIELD name, type, state "
                    "WHERE name = $index AND type = 'VECTOR' "
                    "RETURN state AS state",
                    index=NEO4J_INDEX,
                )
                row = result.single()
                if row and row["state"] == "ONLINE":
                    return
                time.sleep(1)
            print(
                f"Índice vetorial '{NEO4J_INDEX}' criado, mas não ficou "
                "ONLINE em 30 s. Tente rodar o comando de novo em instantes."
            )
            sys.exit(1)
    except Exception as exc:  # Neo4j fora do ar, senha errada, etc.
        print(f"Não consegui falar com o Neo4j em {NEO4J_URI}: {exc}")
        print("Suba o Neo4j primeiro:  docker compose up -d")
        sys.exit(1)
    finally:
        driver.close()

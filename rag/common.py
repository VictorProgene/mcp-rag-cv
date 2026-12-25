"""Configuração compartilhada do Neo4j + criação do schema.

O schema do Neo4j — constraint de unicidade em Document.id e
índice vetorial cv_docs — é criado pelo próprio código Python,
na primeira vez que rag/index.py ou rag/query.py roda. A criação
é idempotente (IF NOT EXISTS): rodar de novo não muda nada.
Não há versionamento do schema neste projeto.
"""

import os
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# 127.0.0.1 em vez de "localhost": o Windows pode tentar antes o endereço
# IPv6, onde o banco não escuta, e perder uns segundos a cada conexão.
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")
NEO4J_INDEX = os.getenv("NEO4J_INDEX", "cv_docs")
NEO4J_NODE_LABEL = os.getenv("NEO4J_NODE_LABEL", "Document")
# Índice de palavras-chave, usado junto com o vetorial na busca híbrida.
NEO4J_KEYWORD_INDEX = os.getenv("NEO4J_KEYWORD_INDEX", "cv_docs_keywords")

# Modelo multilíngue (local, roda na sua máquina). O exemplo-13 do curso
# usa o all-MiniLM-L6-v2, que é voltado ao inglês.
# Dimensão dos vetores: 384 — tem que bater com o índice vetorial
# criado abaixo.
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
EMBEDDING_DIMENSION = 384


class DatabaseError(Exception):
    """O banco não pode ser usado agora. A mensagem diz o que fazer."""


def get_embeddings(local_only: bool = False):
    """Carrega o modelo que transforma texto em vetor.

    O e5 foi treinado com um prefixo em cada texto: "passage: " nos
    trechos dos documentos e "query: " nas perguntas. Sem eles, a busca
    piora. A indexação e a busca usam esta mesma função.

    Com local_only=True, usa só o modelo já baixado, sem ir à internet.
    """
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL,
        model_kwargs={"local_files_only": local_only},
        encode_kwargs={"prompt": "passage: "},
        query_encode_kwargs={"prompt": "query: "},
    )


def require_vector_index() -> None:
    """Garante que o schema do Neo4j existe, criando-o se necessário.

    Cria (só se ainda não existirem):
      - constraint de unicidade em Document.id;
      - índice vetorial cv_docs (dimensão 384, similaridade cosine);
      - índice de palavras-chave cv_docs_keywords, em português.
    Depois espera os índices ficarem ONLINE (até 30 s).
    Se o banco não puder ser usado, levanta DatabaseError. Quem chama decide
    o que fazer: o terminal mostra a mensagem e para; o servidor MCP devolve
    o erro para a IA e continua funcionando.
    """
    from neo4j import GraphDatabase
    from neo4j.exceptions import AuthError, ServiceUnavailable

    driver = GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
        # Sem isto, o banco avisa "índice já existe" a cada busca.
        notifications_min_severity="WARNING",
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
            # "brazilian" ignora palavras como "de" e "ela" e junta
            # variações como "idioma" e "idiomas".
            session.run(
                f"CREATE FULLTEXT INDEX {NEO4J_KEYWORD_INDEX} IF NOT EXISTS "
                f"FOR (n:{NEO4J_NODE_LABEL}) ON EACH [n.text] "
                "OPTIONS {indexConfig: {`fulltext.analyzer`: 'brazilian'}}"
            )
            # Os índices são criados de forma assíncrona: espera ONLINE.
            for _ in range(30):
                result = session.run(
                    "SHOW INDEXES YIELD name, state "
                    "WHERE name IN $indexes AND state = 'ONLINE' "
                    "RETURN count(*) AS online",
                    indexes=[NEO4J_INDEX, NEO4J_KEYWORD_INDEX],
                )
                if result.single()["online"] == 2:
                    return
                time.sleep(1)
            raise DatabaseError(
                "Os índices foram criados, mas não ficaram "
                "ONLINE em 30 s. Tente de novo em instantes."
            )
    # Só os erros que sabemos explicar. Qualquer outro aparece completo,
    # para não receber uma explicação errada.
    except ServiceUnavailable as exc:
        raise DatabaseError(
            f"O Neo4j não respondeu em {NEO4J_URI}. "
            "Suba o banco primeiro: docker compose up -d"
        ) from exc
    except AuthError as exc:
        raise DatabaseError(
            "O Neo4j recusou o usuário ou a senha. Confira o .env."
        ) from exc
    finally:
        driver.close()

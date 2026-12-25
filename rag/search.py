"""Busca híbrida nos documentos: sentido (vetores) + palavras-chave.

Usada pelo rag/query.py (terminal) e pelo servidor MCP. Por isso este
arquivo não imprime nada: no MCP, a saída do programa é o canal de
conversa com o host, e um print solto atrapalharia.
"""

from functools import lru_cache
from pathlib import Path
from threading import Lock

from common import (
    NEO4J_INDEX,
    NEO4J_KEYWORD_INDEX,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USERNAME,
    get_embeddings,
    require_vector_index,
)
from langchain_neo4j.vectorstores.neo4j_vector import remove_lucene_chars
from neo4j import GraphDatabase

# Quantos chunks a busca devolve.
TOP_K = 4
# Quantos chunks cada busca indica antes de juntar as notas.
CANDIDATES = 20
# Peso da busca vetorial na híbrida. O resto (1 - ALPHA) é das palavras-chave.
ALPHA = 0.5

# Roda as duas buscas, divide cada nota pela melhor da sua lista (o melhor
# vira 1) e soma as duas por chunk. Quem não aparece numa busca leva 0 nela.
HYBRID_QUERY = """
CALL () {
    CALL db.index.vector.queryNodes($vector_index, $candidates, $vector)
    YIELD node, score
    WITH collect({node: node, score: score}) AS rows, max(score) AS best
    UNWIND rows AS row
    RETURN row.node AS node, row.score / best AS by_vector, 0.0 AS by_keyword
    UNION ALL
    CALL db.index.fulltext.queryNodes($keyword_index, $text, {limit: $candidates})
    YIELD node, score
    WITH collect({node: node, score: score}) AS rows, max(score) AS best
    UNWIND rows AS row
    RETURN row.node AS node, 0.0 AS by_vector, row.score / best AS by_keyword
}
WITH node, sum(by_vector) AS by_vector, sum(by_keyword) AS by_keyword
RETURN node.text AS text, node.source AS source, node.page AS page,
       by_vector, by_keyword,
       $alpha * by_vector + (1 - $alpha) * by_keyword AS score
ORDER BY score DESC LIMIT $top_k
"""


_loading = Lock()


@lru_cache
def _load_embeddings():
    # O index.py já baixou o modelo, então aqui a internet não é necessária.
    return get_embeddings(local_only=True)


def load_model():
    """Devolve o modelo de embeddings, carregado uma vez só.

    O servidor MCP chama esta função em segundo plano ao iniciar. Se uma
    pergunta chegar antes do fim, a trava faz ela esperar esse mesmo
    carregamento em vez de começar outro.
    """
    with _loading:
        return _load_embeddings()


def hybrid_search(question: str) -> list[dict]:
    """Devolve os melhores chunks para a pergunta, do maior para o menor.

    Levanta DatabaseError se o Neo4j não puder ser usado.
    """
    if not any(c.isalnum() for c in question):
        return []
    require_vector_index()
    vector = load_model().embed_query(question)
    with GraphDatabase.driver(
        NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD)
    ) as driver:
        records, _, _ = driver.execute_query(
            HYBRID_QUERY,
            vector_index=NEO4J_INDEX,
            keyword_index=NEO4J_KEYWORD_INDEX,
            vector=vector,
            # Sinais como "?" e palavras como "AND" são comandos na busca
            # por palavras-chave, então limpamos a pergunta antes.
            text=remove_lucene_chars(question).lower(),
            candidates=CANDIDATES,
            alpha=ALPHA,
            top_k=TOP_K,
        )
    return [
        {
            "text": r["text"],
            "document": Path(r["source"]).name,
            "page": r["page"] + 1,  # o PyPDFLoader conta a partir de 0
            "score": round(r["score"], 3),
            "by_vector": r["by_vector"],
            "by_keyword": r["by_keyword"],
        }
        for r in records
    ]

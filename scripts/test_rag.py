"""Teste da busca nos PDFs pelo servidor MCP, como o Jan faz.

Faz a mesma pergunta duas vezes e mostra o tempo de cada uma: a primeira
carrega o modelo de embeddings, a segunda já encontra tudo pronto.

Pré-requisitos: Neo4j rodando (docker compose up -d) e PDFs indexados
(python rag/index.py --clear).
Uso (na raiz do projeto, com o venv ativo):
    python scripts/test_rag.py

As mensagens internas do servidor vão para rag.log. Se o teste falhar, a
causa está lá.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
QUESTION = "Que nota a Marina tirou em Redes de Computadores?"
MAX_SECONDS = 180
LOG_PATH = ROOT / "rag.log"


async def main(log) -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_server" / "server.py")],
        cwd=str(ROOT),
        env={
            # Repassa as variáveis deste terminal (ex.: NEO4J_URI no Docker).
            **os.environ,
            "CV_PATH": str(ROOT / "data" / "cv.example.json"),
            # Testes não entram nas métricas do uso real.
            "OTEL_SDK_DISABLED": "true",
        },
    )
    async with stdio_client(params, errlog=log) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for attempt in (1, 2):
                print(f"Busca {attempt}: esperando a resposta...", flush=True)
                start = time.perf_counter()
                async with asyncio.timeout(MAX_SECONDS):
                    result = await session.call_tool(
                        "search_documents", {"question": QUESTION}
                    )
                seconds = time.perf_counter() - start
                text = " ".join(c.text for c in result.content)
                print(f"Busca {attempt}: {seconds:.1f} s")
                assert not result.is_error, f"{text} (veja a causa em rag.log)"
                assert "Redes de Computadores — nota 8,0" in text, (
                    "o trecho com a nota de Redes deveria aparecer"
                )

    print("\nTESTE DO RAG PASSOU")


if __name__ == "__main__":
    with open(LOG_PATH, "w", encoding="utf-8") as log:
        asyncio.run(main(log))

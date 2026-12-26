"""Teste da observabilidade: a métrica e o log chegam ao destino?

1. Confere se Prometheus, Loki e Grafana respondem.
2. Liga o servidor MCP e chama uma tool que funciona e uma que falha. A
   falha é de propósito: a busca recebe um endereço de banco que não existe.
3. Espera a chamada aparecer no Prometheus e o erro aparecer no Loki.

Diferente dos outros testes, este envia dados de verdade: a chamada e o
erro entram nos painéis, e o alerta HighErrorRate pode disparar por uns
minutos.

Pré-requisitos: observabilidade no ar
(docker compose -f docker-compose-obs.yml up -d) e modelo de embeddings
já baixado (python rag/index.py). O Neo4j não é necessário.
Uso (na raiz do projeto, com o venv ativo):
    python scripts/test_observability.py

As mensagens internas do servidor vão para observability.log.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "observability.log"

PROMETHEUS = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")
LOKI = os.getenv("LOKI_URL", "http://127.0.0.1:3100")
GRAFANA = os.getenv("GRAFANA_URL", "http://127.0.0.1:3000")
COLLECTOR = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:4317")

# Ninguém atende na porta 1, então a busca falha.
WRONG_DATABASE = "bolt://127.0.0.1:1"
MAX_SECONDS = 60


def get_json(url: str, **params) -> dict:
    query = f"?{urlencode(params)}" if params else ""
    with urlopen(url + query, timeout=5) as response:
        return json.load(response)


def check_services() -> None:
    """Para o teste com uma mensagem clara se algum serviço não responde."""
    for name, url in {
        "Prometheus": f"{PROMETHEUS}/-/ready",
        "Loki": f"{LOKI}/ready",
        "Grafana": f"{GRAFANA}/api/health",
    }.items():
        try:
            urlopen(url, timeout=5).close()
        except OSError as exc:
            sys.exit(
                f"{name} não respondeu ({exc}).\n"
                "Suba com: docker compose -f docker-compose-obs.yml up -d\n"
                "Se acabou de subir, espere uns 30 segundos e tente de novo."
            )
        print(f"ok    {name} no ar")


def count_calls() -> float:
    """Total de chamadas de get_profile guardado no Prometheus."""
    # Cada vez que o servidor liga, nasce um contador novo, do zero. Somamos
    # o maior valor de cada um para ter o total.
    data = get_json(
        f"{PROMETHEUS}/api/v1/query",
        query='sum(max_over_time(mcp_tool_calls_total{tool="get_profile"}[1d]))',
    )
    result = data["data"]["result"]
    return float(result[0]["value"][1]) if result else 0


def error_arrived(since_ns: int) -> bool:
    """O erro provocado por este teste já está no Loki?"""
    data = get_json(
        f"{LOKI}/loki/api/v1/query_range",
        query=f'{{service_name="cv-mcp"}} |= "{WRONG_DATABASE}"',
        start=since_ns,
    )
    return bool(data["data"]["result"])


async def wait_for(what: str, arrived) -> bool:
    """Pergunta a cada 2 s até a resposta ser sim ou o tempo acabar."""
    start = time.monotonic()
    while not arrived():
        if time.monotonic() - start > MAX_SECONDS:
            print(f"ERRO  {what} não chegou em {MAX_SECONDS} s")
            return False
        await asyncio.sleep(2)
    print(f"ok    {what} chegou")
    return True


async def main(log) -> None:
    check_services()
    calls_before = count_calls()
    start_ns = time.time_ns()

    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_server" / "server.py")],
        cwd=str(ROOT),
        env={
            "CV_PATH": str(ROOT / "data" / "cv.example.json"),
            "NEO4J_URI": WRONG_DATABASE,
            "OTEL_EXPORTER_OTLP_ENDPOINT": COLLECTOR,
        },
    )
    async with stdio_client(params, errlog=log) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            good = await session.call_tool("get_profile", {})
            assert not good.is_error, "get_profile deveria funcionar"
            print("ok    get_profile respondeu")

            print("      provocando um erro na busca...", flush=True)
            bad = await session.call_tool("search_documents", {"question": "teste"})
            assert bad.is_error, "a busca deveria falhar sem o banco"
            print("ok    a busca falhou, como esperado")

            # O servidor fica ligado enquanto esperamos, enviando os dados.
            metric_ok = await wait_for(
                "a chamada no Prometheus", lambda: count_calls() > calls_before
            )
            log_ok = await wait_for(
                "o erro no Loki", lambda: error_arrived(start_ns)
            )

    if not (metric_ok and log_ok):
        sys.exit(
            "\nTESTE DA OBSERVABILIDADE FALHOU. O Collector está no ar?\n"
            "Confira: docker compose -f docker-compose-obs.yml ps"
        )
    print("\nTESTE DA OBSERVABILIDADE PASSOU")


if __name__ == "__main__":
    with open(LOG_PATH, "w", encoding="utf-8") as log:
        asyncio.run(main(log))

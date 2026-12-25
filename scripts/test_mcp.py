"""Teste rápido do servidor MCP pelo protocolo real (stdio).

Roda o servidor como subprocesso, lista as tools e chama duas delas.
Usa sempre o currículo fictício (data/cv.example.json), então dá o
mesmo resultado em qualquer computador.
Uso (na raiz do projeto, com o venv ativo):
    python scripts/test_mcp.py
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_server" / "server.py")],
        cwd=str(ROOT),
        env={
            "CV_PATH": str(ROOT / "data" / "cv.example.json"),
            # Testes não entram nas métricas do uso real.
            "OTEL_SDK_DISABLED": "true",
        },
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])

            resources = await session.list_resources()
            print("RESOURCES:", [str(r.uri) for r in resources.resources])

            profile = await session.call_tool("get_profile", {})
            assert "FICTÍCIO" in profile.content[0].text, (
                "o teste deveria usar o currículo fictício"
            )
            print("\nget_profile:", profile.content[0].text[:400])

            exp = await session.call_tool(
                "get_experience", {"company": "Aurora"}
            )
            print("\nget_experience(company=Aurora):", exp.content[0].text[:600])

            # 2025 fica no meio do período da Aurora (2022 até hoje): o ano
            # não aparece escrito no JSON, então só um filtro por
            # intervalo encontra.
            exp_2025 = await session.call_tool("get_experience", {"year": 2025})
            text = " ".join(c.text for c in exp_2025.content)
            assert "Aurora" in text, "year=2025 deveria encontrar a Aurora"
            assert "Pixel" not in text, "year=2025 não deveria trazer a Pixel"

            certs = await session.call_tool("get_certifications", {})
            text = " ".join(c.text for c in certs.content)
            assert "TODO" not in text, "nenhum TODO deveria chegar até a IA"
            assert "Exemplo em Dados" in text, "certificação de exemplo deveria aparecer"

            print("\nTODOS OS TESTES PASSARAM")


if __name__ == "__main__":
    asyncio.run(main())

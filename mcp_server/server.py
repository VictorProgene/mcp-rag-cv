"""Servidor MCP com os dados de um currículo.

O que ele faz: expõe os fatos do currículo (data/cv.json) como TOOLS que
uma IA pode chamar sob demanda. A IA nunca recebe o JSON inteiro de uma
vez — ela vê só a lista de ferramentas (nome, descrição, parâmetros) e
chama a que precisa, quando precisa. É isso que o MCP resolve: dado
estruturado direto da fonte, sem alucinação.

SDK: MCP Python SDK 2.x (mcp==2.4.1). Na versão 2.x o FastMCP foi
renomeado para MCPServer — a API de decorators é a mesma
(@server.tool(), @server.resource(), server.run()).

Como rodar (transporte stdio — o host, ex.: Jan, inicia o processo):
    python mcp_server/server.py

Como testar:
    npx @modelcontextprotocol/inspector python mcp_server/server.py

Como pacote (ver pyproject.toml), sem clonar o projeto:
    uvx --from git+https://github.com/VictorProgene/mcp-rag-cv mcp-rag-cv

Para registrar no Jan: Settings -> MCP Servers -> Add, comando `python`
e argumento com o caminho absoluto deste arquivo.
"""

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from threading import Thread

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# Instalado como pacote, o Python exige o ponto (arquivo vizinho). Rodando
# o arquivo direto, não aceita.
if __package__:
    from .telemetry import measured
else:
    from telemetry import measured

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAG_DIR = ROOT / "rag"
# O pacote não leva a pasta rag/: nele, a busca nos PDFs não existe.
HAS_SEARCH = (RAG_DIR / "search.py").exists()
if HAS_SEARCH:
    # Deixa o servidor importar os arquivos da pasta rag/.
    sys.path.insert(0, str(RAG_DIR))


def _find_cv_path() -> Path:
    """Escolhe qual currículo ler, nesta ordem:

    1. o arquivo indicado no comando ou na variável de ambiente CV_PATH;
    2. data/cv.json, com os dados reais (fora do git);
    3. o currículo de exemplo, com uma pessoa fictícia.
    """
    if os.getenv("CV_PATH"):
        return Path(os.environ["CV_PATH"])
    # No projeto, os dois ficam em data/. No pacote, só existe o exemplo, ao
    # lado deste arquivo.
    for path in (DATA_DIR / "cv.json", DATA_DIR / "cv.example.json"):
        if path.exists():
            return path
    return Path(__file__).with_name("cv.example.json")


server = MCPServer("cv-mcp")


def _load_cv() -> dict:
    """Lê o cv.json do disco a cada chamada (sempre atualizado)."""
    with open(_find_cv_path(), encoding="utf-8") as f:
        return json.load(f)


def _worked_in(job: dict, year: int) -> bool:
    """Diz se o emprego cobre o ano: início <= ano <= fim."""
    start_year = int(job["start"][:4])  # "2022-06" -> 2022
    # end = null no JSON (None no Python) significa "emprego atual"
    end_year = int(job["end"][:4]) if job["end"] else date.today().year
    return start_year <= year <= end_year

def _remove_todo(items: list) -> list:
    """Tira os campos TODO e descarta os itens que ficaram sem nome."""
    clean_items = []
    for item in items:
        clean_item = {k: v for k, v in item.items() if not str(v).startswith("TODO")}

        
        if "name" in clean_item:
            clean_items.append(clean_item)


    return clean_items

@server.tool()
@measured
def get_profile() -> dict:
    """Retorna o perfil: nome, cargo atual, localização, resumo e idiomas."""
    return _load_cv()["profile"]


@server.tool()
@measured
def get_experience(company: str | None = None, year: int | None = None) -> list:
    """Lista a experiência profissional.

    Args:
        company: filtra por empresa (basta parte do nome). Opcional.
        year: filtra por ano dentro do período (ex.: 2025). Opcional.
    """
    jobs = _load_cv()["experience"]
    if company:
        jobs = [j for j in jobs if company.lower() in j["company"].lower()]
    if year:
        jobs = [j for j in jobs if _worked_in(j, year)]
    return jobs


@server.tool()
@measured
def get_education() -> list:
    """Lista a formação acadêmica (graduação e pós-graduação)."""
    return _load_cv()["education"]


@server.tool()
@measured
def get_skills(area: str | None = None) -> dict:
    """Lista as habilidades técnicas, agrupadas por área.

    Args:
        area: uma das áreas — "automacao_ot", "programacao",
            "ia_dados" ou "ferramentas". Sem filtro, retorna todas.
    """
    skills = _load_cv()["skills"]
    if area:
        return {area: skills.get(area, [])}
    return skills


@server.tool()
@measured
def get_courses() -> list:
    """Lista os cursos realizados (nome, instituição e status)."""
    return _remove_todo(_load_cv()["courses"])


@server.tool()
@measured
def get_certifications() -> list:
    """Lista as certificações (nome, emissor e ano)."""
    return _remove_todo(_load_cv()["certifications"])

NOTICE = (
    "Estes são os trechos mais parecidos com a pergunta. Leia todos: a "
    "resposta pode estar no meio de um trecho ou com outras palavras. Para "
    "notas, a matéria tem que ser a mesma; nunca use a nota de outra. Se "
    "nenhum trecho responder, diga que a informação não está nos documentos."
)

@measured
def search_documents(question: str) -> list:
    """Busca trechos nos documentos em PDF: currículo e histórico escolar. Use para detalhes que as outras ferramentas não têm, como notas, matérias cursadas e atividades da faculdade. Para empregos, idiomas, cursos e certificações, prefira as outras ferramentas. Args:question: a pergunta completa, em português."""
    from common import DatabaseError
    from search import hybrid_search

    try:
        return [NOTICE, *hybrid_search(question)]
    except DatabaseError as exc:
        raise ToolError(str(exc)) from exc


# Sem a pasta rag/, a IA nem fica sabendo que esta ferramenta existe.
if HAS_SEARCH:
    server.add_tool(search_documents)


@server.resource("cv://profile")
def cv_profile_resource() -> str:
    """Recurso: resumo curto do perfil, para contexto rápido."""
    p = _load_cv()["profile"]
    langs = ", ".join(f"{x['language']} ({x['level']})" for x in p["languages"])
    return (
        f"{p['name']} — {p['title']}\n"
        f"Localização: {p['location']}\n"
        f"Idiomas: {langs}\n"
        f"{p['summary']}"
    )



def _prepare_search() -> None:
    """Carrega o modelo da busca antes da primeira pergunta."""
    from search import load_model

    load_model()


def main() -> None:
    """Liga o servidor. É o que o comando mcp-rag-cv chama."""
    parser = argparse.ArgumentParser(
        prog="mcp-rag-cv", description="Servidor MCP com os dados de um currículo."
    )
    parser.add_argument(
        "cv", nargs="?", help="caminho do seu cv.json (sem ele, usa o exemplo)"
    )
    args = parser.parse_args()
    if args.cv:
        if not Path(args.cv).is_file():
            parser.error(f"arquivo não encontrado: {args.cv}")
        os.environ["CV_PATH"] = args.cv

    if HAS_SEARCH:
        # Em segundo plano (Thread), para as outras tools responderem na hora.
        Thread(target=_prepare_search, daemon=True).start()
    # stdio é o transporte padrão: o host (Jan, VS Code, Inspector)
    # inicia este processo e fala com ele pela entrada/saída.
    server.run()


if __name__ == "__main__":
    main()

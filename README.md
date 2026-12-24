# MCP + RAG do currículo — scaffold em Python

Projeto de estudo: um **servidor MCP** com os fatos do currículo
+ um **RAG** sobre os documentos reais dele (CVs, cartas, certificados,
diploma, CREA). Tudo local e open source, com o **Jan** como host do MCP.

Base: curso UNIPDS — Engenharia de Software em IA Aplicada, Módulo 01
(exemplo-13-embeddings-neo4j-rag e videoaula 01 do Módulo 08, sobre MCP).

## A ideia em 30 segundos

- **MCP = fatos estruturados, sob demanda.** O servidor (`mcp_server/`)
  lê `data/cv.json` e expõe ferramentas (`get_profile`, `get_experience`,
  `get_skills`...). A IA só vê a lista de ferramentas e chama a que
  precisa, quando precisa. Ela nunca recebe o JSON inteiro — é isso que
  evita alucinação: dado direto da fonte.
- **RAG = documentos com prova.** Os PDFs em `docs/` são quebrados em
  pedaços, viram vetores e vão para o Neo4j. Na pergunta, os pedaços mais
  parecidos voltam como contexto e o modelo responde citando a fonte.

Os dois se completam: o MCP responde "o quê" rápido; o RAG mostra o
documento que prova.

## Estrutura

```
mcp-rag-cv-scaffold/
├── mcp_server/server.py   # servidor MCP (FastMCP, stdio)
├── data/cv.json           # SEUS dados reais (não vai para o git)
├── data/cv.example.json   # currículo fictício de exemplo
├── Makefile               # atalhos: up, down, index, query, test-mcp
├── rag/common.py          # config do Neo4j + criação do schema
├── rag/index.py           # indexa os PDFs no Neo4j
├── rag/query.py           # pergunta -> busca -> resposta (Ollama local)
├── docker-compose.yml     # Neo4j 5.14 local (igual ao exemplo-13)
├── requirements.txt
├── .env.example           # copie para .env e ajuste
└── docs/                  # SEUS PDFs aqui (não vão para o git)
    └── exemplo-curriculo.pdf   # PDF de exemplo p/ testar o fluxo
```

## Setup (no notebook)

```bash
# 1) Neo4j (precisa do Docker instalado)
docker compose up -d

# 2) Ambiente Python
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt

# 3) Configuração
cp .env.example .env        # ajuste a senha se quiser

# 4) Modelo local do Ollama (para o rag/query.py responder)
ollama pull qwen3:8b
```

## Usando o RAG

```bash
# Coloque seus PDFs em docs/ e indexe:
python rag/index.py            # indexa tudo
python rag/index.py --clear    # apaga o índice antigo e indexa de novo

# Pergunte:
python rag/query.py "Onde o João trabalhou em 2025?"
python rag/query.py "Quais certificados ele tem?" --no-llm   # só os chunks
```

## Usando o MCP no Jan

O Jan é o host: ele inicia o servidor MCP sozinho (transporte stdio —
não precisa de container nem de deixar nada rodando).

1. No Jan: **Settings → MCP Servers → Add Server**.
2. Preencha:
   - **Name:** `cv-mcp`
   - **Command:** `python`
   - **Args:** caminho absoluto de `mcp_server/server.py`
     (ex.: `C:\Users\voce\projetos\mcp-rag-cv\mcp_server\server.py`)
   - Se usar venv: o Command deve ser o python do venv
     (ex.: `C:\...\mcp-rag-cv\.venv\Scripts\python.exe`).
3. Salve, ative o servidor e pergunte no chat, por exemplo:
   "Onde a Marina trabalhou?" — o Jan vai chamar `get_experience`.
   Se a pergunta for sobre um documento, ele ainda não tem o RAG:
   use o `rag/query.py` para isso (ou, no futuro, exponha o RAG como
   mais uma tool do MCP).

### Testar o MCP sem o Jan (MCP Inspector)

```bash
npx @modelcontextprotocol/inspector python mcp_server/server.py
```

Abre uma página local: liste as tools, rode `get_profile` e veja o
retorno vindo do `cv.json`.

Também há um teste direto pelo protocolo, sem navegador:

```bash
python scripts/test_mcp.py
```

Ele lista as 6 tools e o resource `cv://profile` e chama
`get_profile` e `get_experience(company="Aurora")` de verdade, sempre com o currículo
fictício de `data/cv.example.json`.

> Nota: o SDK Python do MCP está na versão 2.x (`mcp==2.4.1`), onde
> o `FastMCP` foi renomeado para `MCPServer` — a API de decorators
> (`@server.tool()`, `@server.resource()`, `server.run()`) é a mesma.

## Depois: converter para TypeScript

O curso usa TypeScript. Quando o projeto estiver rodando em Python, a
conversão é mecânica: **as tools e o `cv.json` continuam iguais** — só
muda o SDK:

- Python: `mcp` (FastMCP) → TypeScript: `@modelcontextprotocol/sdk`
- Python: `langchain` → TypeScript: `langchain` (JS) / `@langchain/*`
- `docker-compose.yml`, `cv.json` e os PDFs não mudam.

Aí dá para publicar as duas versões no GitHub e mostrar as duas stacks.

## Notas

- **Versionamento do schema:** o schema do Neo4j (constraint de
  unicidade + índice vetorial `cv_docs`) é criado automaticamente
  pelo `rag/index.py` na primeira indexação (`rag/common.py`,
  idempotente). O versionamento com migrations foi deixado de fora
  de propósito, para manter o projeto simples — se o schema começar
  a mudar com frequência, dá para reintroduzir as migrations
  versionadas depois.
- `data/cv.json` tem um campo `_note`: revise e complete com seus dados
  reais. Entradas `TODO` são placeholders — não invente dados.
- Nenhum documento real seu está neste scaffold: só os fatos públicos
  do currículo e um PDF de exemplo gerado a partir do resumo.
- Modelo de embeddings: `sentence-transformers/all-MiniLM-L6-v2`
  (local, igual ao do exemplo-13). Modelo de resposta:
  `qwen3:8b` via Ollama (trocável no `.env`).
- **Primeiro uso dos embeddings:** na primeira vez que o
  `rag/index.py` ou `rag/query.py` rodar, o modelo MiniLM (~90 MB) é
  baixado do Hugging Face e guardado em cache — precisa de internet
  só nessa primeira vez.
- **Aviso do `langchain-community`:** ao rodar os scripts aparece um
  `DeprecationWarning` dizendo que o pacote está sendo descontinuado.
  É só um aviso — o `PyPDFLoader` continua funcionando. Se um dia ele
  for removido, a troca é ler o PDF direto com `pypdf` (já é
  dependência do projeto).
- **Instalação do torch:** o `pip install -r requirements.txt` baixa
  o torch com CUDA (~2,5 GB). Sem GPU, instale antes o torch de CPU
  (ver o comentário no topo do `requirements.txt`).

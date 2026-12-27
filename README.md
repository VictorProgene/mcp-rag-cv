# Résumé Assistant with MCP + RAG

An assistant that answers questions about a résumé using real data from the
source, instead of relying on the model's memory. Everything runs on your
own computer, using only open tools.

Study project for a postgraduate program in Software Engineering with
Applied AI (UNIPDS, Brazil). The person, companies and grades in the examples
are **fictional**. The sample documents, tool responses and dashboards are in
Portuguese.

## How it works

```mermaid
flowchart LR
    U[You] --> J[Jan + local model]
    J -->|MCP| S[cv-mcp server]
    S -->|facts| C[(cv.json)]
    S -->|PDF search| N[(Neo4j)]
    S -.->|metrics and logs| O[OpenTelemetry]
    O -.-> G[Grafana]
```

- **MCP for facts:** tools such as `get_experience` and `get_skills` read the
  résumé from a JSON file.
- **RAG for documents:** `search_documents` finds the PDF passages that best
  match the question. The search combines meaning (vectors) with exact words,
  because vectors alone missed short answers.
- **Observability:** every call reports its duration, count and errors to
  Grafana. Questions and answers are never written to the logs.

**Tech stack:** Python 3.11, MCP SDK 2, LangChain, Neo4j, OpenTelemetry,
Prometheus, Loki, Grafana and Docker.

## Quick install

To try the résumé tools without cloning the project, install
[uv](https://docs.astral.sh/uv/) and Git, then add a server in Jan, in
**Settings → MCP Servers**:

| Field | Value |
|---|---|
| Name | `cv-mcp` |
| Command | `uvx` |
| Args | `--from git+https://github.com/VictorProgene/mcp-rag-cv mcp-rag-cv` |

It starts with the fictional résumé. To use yours, fill in a copy of
[cv.example.json](data/cv.example.json) and add its full path at the end of
**Args**.

This version doesn't include the PDF search (`search_documents`), which needs
Neo4j. For the full project, follow the steps below.

## Getting started

You need Python 3.11, Docker and [Jan](https://jan.ai).

```bash
# 1. Python environment (on Windows, use Git Bash)
python -m venv .venv
source .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 2. Database and PDFs
docker compose up -d
python rag/index.py

# 3. Observability (optional)
docker compose -f docker-compose-obs.yml up -d
```

The embedding model is downloaded from Hugging Face on the first run. If you
don't have an NVIDIA GPU, see the top of `requirements.txt` for how to install
a much smaller version of `torch`.

### Connect it to Jan

In **Settings → MCP Servers**, add a server:

| Field | Value |
|---|---|
| Name | `cv-mcp` |
| Command | full path to the Python in `.venv` (on Windows, `...\.venv\Scripts\python.exe`) |
| Args | full path to `mcp_server/server.py` |

Then create the assistant described in
[rag/assistente-curriculo.md](rag/assistente-curriculo.md) (in Portuguese). It
lowers the risk of the model making up answers. Now ask:

- *Onde a Marina trabalha hoje?* (Where does Marina work today?)
- *Que nota ela tirou em Redes de Computadores?* (What grade did she get in
  Computer Networks?)

### Use your own résumé

1. Copy `data/cv.example.json` to `data/cv.json` and fill it in.
2. Put your PDFs in `docs/`, remove the sample ones and run
   `python rag/index.py --clear`.

The `.gitignore` keeps `cv.json` and your PDFs out of Git. Scanned PDFs don't
work, because they are images with no text to read.

## Observability

With the observability stack running, open http://localhost:3000. There are
two dashboards:

- **Servidor MCP** (MCP server): calls, duration and error rate of each tool.
- **Busca nos documentos (RAG)** (document search): embedding model time,
  Neo4j time and passages found.

![MCP server dashboard: 25 calls, 3 errors and the duration of each tool](observability/images/painel-mcp.png)

![Search dashboard: 7 searches, 16.9 s average duration, split between embedding and Neo4j](observability/images/painel-rag.png)

The second screenshot shows why the dashboard is useful: the average rose to
16.9 s with the laptop on battery and the server just started. The chart
splits the steps and shows that only a few searches were slow. The first
search after starting the server is always the slowest, because it waits for
the model to load.

Four alerts warn about too many errors, slow searches, slow tools and the
collector being down. You can also ask Jan about all of this: see
[observability/assistente-grafana.md](observability/assistente-grafana.md)
(in Portuguese).

## Tests

| Command | What it checks |
|---|---|
| `python scripts/test_mcp.py` | the tools respond over the MCP protocol |
| `python scripts/test_rag.py` | the search finds a grade in the transcript |
| `python scripts/test_quality.py` | 10 questions with an answer key; requires 80% correct |
| `python scripts/test_observability.py` | metrics and errors reach Prometheus and Loki |

To run them all in clean containers, without touching your database:

```bash
docker compose -f docker-compose.test.yaml up --build --attach tests --exit-code-from tests
docker compose -f docker-compose.test.yaml down
```

## Results and limitations

- The search returned the right passage in the top 4 for **9 out of 10**
  questions. The one that fails is "Quais tecnologias ela conhece?" (Which
  technologies does she know?).
- **Finding the passage doesn't guarantee the right answer.** When asked about
  a course that isn't in the transcript, the local model answered with the
  grade from another one. The assistant's instructions fixed that case, but
  the result still depends on the model.

## Project structure

```
mcp_server/      MCP server and metrics export
rag/             PDF indexing and search
data/            sample résumé
docs/            sample PDFs
observability/   Grafana collector, alerts and dashboards
scripts/         tests
tests/           questions with an answer key
```

The `Makefile` has shortcuts for the most common commands, such as `make up`
and `make obs-up`.

## License

[MIT](LICENSE)

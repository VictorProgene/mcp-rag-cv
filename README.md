# Currículo com MCP + RAG

Um assistente que responde perguntas sobre um currículo usando dados reais
da fonte, em vez de confiar na memória do modelo. Tudo roda no seu
computador, só com ferramentas abertas.

Projeto de estudo da pós em Engenharia de Software com IA Aplicada
(UNIPDS). A pessoa, as empresas e as notas dos exemplos são **fictícias**.

## Como funciona

```mermaid
flowchart LR
    U[Você] --> J[Jan + modelo local]
    J -->|MCP| S[Servidor cv-mcp]
    S -->|fatos| C[(cv.json)]
    S -->|busca nos PDFs| N[(Neo4j)]
    S -.->|métricas e logs| O[OpenTelemetry]
    O -.-> G[Grafana]
```

- **MCP para fatos:** ferramentas como `get_experience` e `get_skills` leem
  o currículo de um arquivo JSON.
- **RAG para documentos:** `search_documents` procura nos PDFs os trechos
  mais parecidos com a pergunta. A busca combina significado (vetores) e
  palavras exatas, porque só vetores deixavam escapar respostas curtas.
- **Observabilidade:** cada chamada gera tempo, contagem e erros no Grafana.
  Perguntas e respostas nunca são gravadas nos logs.

**Tecnologias:** Python 3.11, MCP SDK 2, LangChain, Neo4j, OpenTelemetry,
Prometheus, Loki, Grafana e Docker.

## Como rodar

Você precisa de Python 3.11, Docker e [Jan](https://jan.ai).

```bash
# 1. Ambiente Python (no Windows, use o Git Bash)
python -m venv .venv
source .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

# 2. Banco e PDFs
docker compose up -d
python rag/index.py

# 3. Observabilidade (opcional)
docker compose -f docker-compose-obs.yml up -d
```

Na primeira vez, o modelo de embeddings é baixado do Hugging Face. Sem placa
de vídeo NVIDIA, veja no topo do `requirements.txt` como instalar uma versão
bem menor do `torch`.

### Ligar no Jan

Em **Settings → MCP Servers**, adicione um servidor:

| Campo | Valor |
|---|---|
| Name | `cv-mcp` |
| Command | caminho completo do Python do `.venv` (no Windows, `...\.venv\Scripts\python.exe`) |
| Args | caminho completo de `mcp_server/server.py` |

Depois crie o assistente descrito em
[rag/assistente-curriculo.md](rag/assistente-curriculo.md). Ele diminui o
risco de o modelo inventar respostas. Então pergunte:

- Onde a Marina trabalha hoje?
- Que nota ela tirou em Redes de Computadores?

### Usar o seu currículo

1. Copie `data/cv.example.json` para `data/cv.json` e preencha.
2. Coloque seus PDFs em `docs/`, tire os de exemplo e rode
   `python rag/index.py --clear`.

O `.gitignore` deixa o `cv.json` e os seus PDFs fora do Git. PDFs
escaneados não funcionam, porque são imagens e não têm texto para ler.

## Observabilidade

Com a observabilidade ligada, abra http://localhost:3000. Há dois painéis:

- **Servidor MCP:** chamadas, tempo e taxa de erro de cada ferramenta.
- **Busca nos documentos (RAG):** tempo do modelo de embeddings, tempo do Neo4j e trechos achados.

![Painel do servidor MCP: 25 chamadas, 3 erros e o tempo de cada ferramenta](observability/images/painel-mcp.png)

![Painel da busca: 7 buscas, tempo médio de 16,9 s e a divisão entre embedding e Neo4j](observability/images/painel-rag.png)

O segundo print mostra para que o painel serve: a média subiu para 16,9 s
com o notebook na bateria e o servidor recém-ligado. O gráfico separa as
etapas e mostra que a demora ficou em poucas buscas. A primeira busca depois
de ligar o servidor é sempre a mais lenta, porque espera o modelo carregar.

Quatro alertas avisam sobre muitos erros, busca lenta, ferramenta lenta e
coletor fora do ar. Também dá para perguntar sobre tudo isso ao Jan: veja
[observability/assistente-grafana.md](observability/assistente-grafana.md).

## Testes

| Comando | O que confere |
|---|---|
| `python scripts/test_mcp.py` | as ferramentas respondem pelo protocolo MCP |
| `python scripts/test_rag.py` | a busca acha uma nota no histórico |
| `python scripts/test_quality.py` | 10 perguntas com gabarito; exige 80% de acerto |
| `python scripts/test_observability.py` | métricas e erros chegam ao Prometheus e ao Loki |

Para rodar todos em containers limpos, sem mexer no seu banco:

```bash
docker compose -f docker-compose.test.yaml up --build --attach tests --exit-code-from tests
docker compose -f docker-compose.test.yaml down
```

## Resultados e limites

- A busca trouxe o trecho certo entre os 4 primeiros em **9 de 10**
  perguntas. A que falha é "Quais tecnologias ela conhece?".
- **Achar o trecho não garante a resposta certa.** Perguntado sobre uma
  matéria que não existe no histórico, o modelo local respondeu com a nota
  de outra. As instruções do assistente resolveram esse caso, mas o
  resultado ainda depende do modelo.

## Estrutura

```
mcp_server/      servidor MCP e envio de métricas
rag/             indexação e busca nos PDFs
data/            currículo de exemplo
docs/            PDFs de exemplo
observability/   coletor, alertas e painéis do Grafana
scripts/         testes
tests/           perguntas com gabarito
```

O `Makefile` tem atalhos para os comandos mais usados, como `make up` e
`make obs-up`.

## Licença

[MIT](LICENSE)

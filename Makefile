# Atalhos do projeto (Linux/macOS — no Windows, rode via Git Bash).
.PHONY: up down index query test-mcp

up:        ## Sobe o Neo4j
	docker compose up -d

down:      ## Para o Neo4j (mantém os dados)
	docker compose down

index:     ## Indexa os PDFs de docs/ no Neo4j
	python rag/index.py

query:     ## Pergunta ao RAG: make query Q="sua pergunta"
	python rag/query.py "$(Q)"

test-mcp:  ## Abre o MCP Inspector para testar o servidor MCP
	npx @modelcontextprotocol/inspector python mcp_server/server.py

.PHONY: obs-up obs-down obs-logs

obs-up:    ## Sobe a observabilidade (Grafana, Prometheus, Loki...)
	docker compose -f docker-compose-obs.yml up -d

obs-down:  ## Para a observabilidade (mantém os dados)
	docker compose -f docker-compose-obs.yml down

obs-logs:  ## Mostra os logs (Ctrl+C para sair)
	docker compose -f docker-compose-obs.yml logs -f --tail 50

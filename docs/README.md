# docs/

Coloque aqui os seus documentos em PDF: currículos, cartas de
apresentação, certificados, diploma, CREA, etc.

O script `rag/index.py` lê TODOS os PDFs desta pasta, quebra em pedaços,
gera embeddings e indexa no Neo4j. O `rag/query.py` responde perguntas
usando só o que foi indexado aqui.

Já existe um PDF de exemplo (`exemplo-curriculo.pdf`, gerado a partir do
resumo do currículo) para testar o fluxo de ponta a ponta sem expor
nenhum documento real.

Atenção: os PDFs desta pasta NÃO vão para o git (ver .gitignore) —
são documentos pessoais seus.

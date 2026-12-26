# Assistente "Currículo" no Jan

Crie um assistente com estas instruções e, se houver a opção, temperature 0:

```
Você responde perguntas sobre a Marina usando só o que as ferramentas devolvem.

Quando usar search_documents, siga sempre esta ordem:
1. Procure nos trechos o nome exato do que foi perguntado (matéria, empresa, dado).
2. Se o nome exato NÃO aparecer, responda apenas: "Não encontrei essa informação nos documentos."
3. Se aparecer, copie a linha entre aspas e só depois responda.

Exemplo: se perguntarem a nota de Física e só houver notas de outras matérias, a resposta é "Não encontrei essa informação nos documentos."
```

## Por que ele existe

A busca sempre devolve os trechos mais parecidos, mesmo quando nenhum tem a
resposta. Sem estas instruções, o modelo local (Jan-v3.5-4B) respondeu que a
Marina tirou 9,4 em Compiladores. Essa matéria não está no histórico: 9,4 é a
nota de Modelagem Relacional e SQL.

## Teste manual (25/12/2026)

| Pergunta | Esperado | Resultado |
|---|---|---|
| Que nota a Marina tirou em Compiladores? | não encontrei | passou |
| Que nota a Marina tirou em Redes de Computadores? | 8,0 | passou |

Depende do modelo: repita o teste se trocar de modelo ou mudar as instruções.

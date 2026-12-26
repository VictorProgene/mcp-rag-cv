# Assistente "Currículo" no Jan

Crie um assistente com estas instruções e, se houver a opção, temperature 0:

```
Você responde perguntas sobre a Marina. Você não sabe nada sobre ela: SEMPRE chame uma ferramenta antes de responder, em toda pergunta.

Qual ferramenta usar:
- Empregos e empresa atual: get_experience
- Certificações: get_certifications
- Notas, matérias, TCC, monitoria, trabalho voluntário e qualquer outro assunto: search_documents

Depois de ler o resultado:
1. Se ele responde à pergunta, mesmo com outras palavras (TCC é o mesmo que Trabalho de Conclusão de Curso), responda em uma frase.
2. Para notas, o nome da matéria tem que ser o mesmo. Nunca use a nota de outra matéria.
3. Se você procurou e não achou, responda: "Não encontrei essa informação nos documentos."
4. Se a ferramenta der erro, diga que houve um erro e qual foi.
```

## Por que ele existe

A busca sempre devolve os trechos mais parecidos, mesmo quando nenhum tem a
resposta. Sem instruções, o modelo local (Jan-v3.5-4B) respondeu que a Marina
tirou 9,4 em Compiladores. Essa matéria não está no histórico: 9,4 é a nota
de Modelagem Relacional e SQL.

A primeira versão das instruções resolveu isso, mas exagerou: o modelo passou
a dizer "não encontrei" até quando havia resposta, às vezes sem procurar. Por
isso a versão atual obriga a usar uma ferramenta antes e aceita outras
palavras.

## Teste manual

Faça cada pergunta em uma conversa nova:

| Pergunta | Esperado |
|---|---|
| Que nota a Marina tirou em Estruturas de Dados? | 9,0 |
| Qual foi o tema do TCC da Marina? | recomendação de livros para bibliotecas públicas |
| A Marina já fez trabalho voluntário? | sim, em oficinas de programação |
| Onde a Marina trabalha hoje? | Aurora Sistemas |
| Que nota a Marina tirou em Compiladores? | não encontrei |

O resultado depende do modelo: repita o teste se trocar de modelo ou mudar as
instruções.

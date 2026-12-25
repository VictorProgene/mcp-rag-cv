"""Teste de qualidade da busca: uma prova com gabarito.

Faz cada pergunta de tests/perguntas.json e confere se o trecho esperado
está entre os chunks devolvidos. Passa se acertar pelo menos 80%.

As perguntas são sobre os PDFs de exemplo. Com outros PDFs em docs/, a
nota pode mudar, porque há mais chunks disputando as vagas.

Pré-requisitos: Neo4j rodando (docker compose up -d) e PDFs indexados
(python rag/index.py --clear).
Uso (na raiz do projeto, com o venv ativo):
    python scripts/test_quality.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rag"))

from common import DatabaseError
from search import TOP_K, hybrid_search

QUESTIONS_PATH = ROOT / "tests" / "perguntas.json"
MIN_PERCENT = 80


def find_position(expected: str, chunks: list[dict]) -> int | None:
    """Posição (a partir de 1) do primeiro chunk com o trecho esperado."""
    for position, chunk in enumerate(chunks, start=1):
        if expected in chunk["text"]:
            return position
    return None


def main() -> None:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    found = first = 0

    for item in questions:
        chunks = hybrid_search(item["pergunta"])
        if not chunks:
            sys.exit("O banco está vazio. Rode: python rag/index.py --clear")
        position = find_position(item["trecho"], chunks)
        if position is None:
            print(f"ERROU      {item['pergunta']}")
            print(f"           faltou: {item['trecho']}")
        else:
            found += 1
            first += position == 1
            print(f"ok ({position}º)    {item['pergunta']}")

    total = len(questions)
    percent = 100 * found / total
    print(f"\nEntre os {TOP_K} primeiros: {found} de {total} ({percent:.0f}%)")
    print(f"Em 1º lugar: {first} de {total}")

    if percent < MIN_PERCENT:
        sys.exit(f"\nTESTE DE QUALIDADE FALHOU (mínimo: {MIN_PERCENT}%)")
    print("\nTESTE DE QUALIDADE PASSOU")


if __name__ == "__main__":
    try:
        main()
    except DatabaseError as exc:
        sys.exit(str(exc))

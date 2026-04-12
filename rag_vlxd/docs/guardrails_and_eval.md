# Prompt Guardrails And Evaluation

## Grounding Rules

Use these rules in generation prompts:

1. Only answer from retrieved context and user question.
2. If context is missing or weak, explicitly say data is insufficient.
3. Prefer concise Vietnamese responses with concrete values (price, supplier, origin).
4. Include source metadata when available (`source_file`, `nha_cung_cap`, `ten_vat_lieu`).
5. Avoid assumptions that are not supported by retrieved records.

## Suggested Prompt Pattern

- System prompt:
  - Role: VLXD assistant.
  - Constraint: no unsupported claims.
  - Output style: clear, short, evidence-based.
- User prompt:
  - Original question.
  - Retrieved context blocks.
  - Instruction to cite metadata fields used.

## Evaluation Dataset

Prepare at least 30 internal test questions:

- 10 questions about price lookup:
  - example: "Gia co VAT cua [ten vat lieu] la bao nhieu?"
- 10 questions about filters:
  - example: "Vat lieu nhom [x] tu nha cung cap [y] co nhung loai nao?"
- 10 questions about comparison:
  - example: "So sanh gia 2 vat lieu [a] va [b] theo nha cung cap."

## Metrics

- Retrieval hit rate@k: expected >= 0.85 for known records.
- Grounded answer rate: >= 0.9 answers with at least one usable citation.
- Hallucination rate: <= 0.1.
- Latency p95:
  - retrieval < 700ms (excluding network variance)
  - full answer < 6s for standard questions

## Manual Review Checklist

- Does the answer mention data that is not in context?
- Are supplier/material names copied correctly?
- Are price fields (`gia_chua_vat`, `gia_co_vat`) interpreted correctly?
- Is missing data clearly flagged?

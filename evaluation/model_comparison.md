# Chat model comparison: qwen2.5:3b and qwen2.5:7b

Same 20 questions (evaluation/rag_questions.json), same retrieval (nomic-embed-text, top 5, similarity threshold 0.6) and same prompt. Only the chat model that writes the answer changed. Run on 13 Dec 2026 on a laptop with an NVIDIA RTX 4050 (6 GB).

| Measure | qwen2.5:3b (default) | qwen2.5:7b |
| --- | --- | --- |
| Retrieval hit rate | 100% | 100% |
| Answer correctness (all 20 questions) | 80% | 95% |
| Answerable questions answered correctly | 12 of 16 | 15 of 16 |
| Unanswerable questions declined | 4 of 4 | 4 of 4 |
| Answerable questions wrongly declined | 2 (Q05, Q07) | 0 |
| Average time per question | 1.3 s | 3.1 s |
| Model download | 1.9 GB | 4.7 GB |
| Where the model ran | 100% GPU | 81% GPU, 19% CPU (5.1 GB does not fit next to Windows on a 6 GB card) |

Full results: rag_results.md (3B) and rag_results_7b.md (7B).

## What this shows

- Retrieval is the same in both runs, so the gain comes only from the model that writes the answer. The 7B model never declined an answerable question and used the expected key terms more often.
- The one 7B miss (Q05) failed the strict keyword check.
- Both models declined all 4 questions the sources cannot answer, so neither invented an answer.
- 3B answers about 2.4 times faster on average (1.3 s against 3.1 s), because it is smaller and fits fully on the GPU.
- The first question includes loading the model into memory (24.8 s for 7B). After that, 7B answered in 1.3 to 6.3 s.

## Decision

qwen2.5:3b stays the default in .env.example. It is a smaller download and runs at a usable speed on a laptop without a GPU, where a reviewer may run the project. With an NVIDIA GPU of 6 GB or more, set OLLAMA_CHAT_MODEL=qwen2.5:7b in .env for better answers. No code change is needed.
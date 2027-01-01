# ADR-0003: Local models with Ollama, and pgvector in PostgreSQL

- Status: Accepted
- Date: 2026-12-12

## Context

The RAG assistant needs an embedding model, a chat model and a vector store. The assignment requires free local models by default, the app must work without any paid key, and the full stack must start on an 8 GB laptop (AC-07). Answers must cite their sources, and questions outside the documents must be declined (AC-12).

## Decision

- **Ollama** runs both models in one container: `qwen2.5:3b` for answers (1.9 GB, supports the tool calling the Diagnosis Agent uses, see ADR-0004) and `nomic-embed-text` for embeddings (274 MB, 768 numbers per text). Both names are settings in `.env`, so a smaller laptop can use `qwen2.5:1.5b` without code changes.
- **pgvector** stores the embeddings in the same PostgreSQL database as the incidents, with an HNSW index and metadata columns for filters.
- Chunks are whole `##` sections (216 chunks of 116 to 574 characters), so citations name an exact section.
- A similarity threshold of 0.6 decides "not found" before the model is asked. On this corpus, relevant chunks score 0.73 to 0.86, and an unrelated question about 0.50.
- The API talks to Ollama over plain HTTP with the Python standard library.
- An optional `docker-compose.gpu.yml` uses an NVIDIA GPU; the default runs on the CPU.

## Alternatives considered

- **A paid hosted API** (OpenAI, Anthropic and others). Better answers, but it needs a key and costs money, which the assignment does not allow as the default.
- **sentence-transformers for embeddings.** Good models, but they bring PyTorch (gigabytes) into the image and use more memory.
- **A separate vector database** (Chroma, Qdrant, FAISS). One more service to run and back up, for only a few hundred chunks.

## Consequences

- Evaluation on 20 questions: retrieval hit rate 100%; answer correctness 80% with qwen2.5:3b and 95% with qwen2.5:7b; both declined all 4 unanswerable questions (evaluation/model_comparison.md). 3B stays the default so the project runs on a laptop without a GPU.
- No paid key, no data leaves the machine, and the same answers are possible on any laptop.
- A 3-billion-parameter model sometimes answers too briefly; the strict prompt, temperature 0 and one retry handle this.
- Answers take about 1 to 2 seconds on a GPU, and longer on a CPU.
- The first start downloads about 2.2 GB of models (excluded from AC-07's 30 minutes).
- Every model reply has a length limit (`num_predict`). Without it, a reply that got stuck repeating itself ran until the 2-minute timeout, and temperature 0 made it happen every time for the same prompt (found by the agent evaluation, see ADR-0004).

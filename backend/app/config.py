"""API settings, read from environment variables (the .env file locally).

Secrets such as JWT_SECRET are never written in the code.
"""

import os

from dotenv import load_dotenv

load_dotenv()

JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.environ.get("ACCESS_TOKEN_MINUTES", "60"))

# Local AI models served by Ollama (no paid key needed). A smaller laptop
# can use OLLAMA_CHAT_MODEL=qwen2.5:1.5b without any code change.
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen2.5:3b")
OLLAMA_EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")

# Retrieval: how many chunks to read, and the lowest cosine similarity (0 to 1)
# a chunk needs to count as relevant. Below it, the answer is "not found".
RAG_TOP_K = int(os.environ.get("RAG_TOP_K", "5"))
# 0.6: on our corpus, relevant chunks score 0.73 to 0.86 and an unrelated
# question ("What is the capital of France?") scores about 0.50.
RAG_MIN_SIMILARITY = float(os.environ.get("RAG_MIN_SIMILARITY", "0.6"))

# Diagnosis Agent: the most tool calls in one run (the step limit), and the
# longest a run may take before it stops as "timed_out".
AGENT_MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "8"))
AGENT_TIMEOUT_SECONDS = float(os.environ.get("AGENT_TIMEOUT_SECONDS", "150"))

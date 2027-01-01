# ADR-0004: A small agent loop on Ollama tool calling, instead of LangGraph

- Status: Accepted
- Date: 2026-12-18

## Context

FR-M07 asks for a Diagnosis Agent that chooses among at least three tools (including a database tool and a retrieval tool), stops at a step limit, and saves a trace of every step (AC-13). Its diagnosis must cite a runbook (AC-03), and any fix it proposes must wait for a person's approval (AC-04). The brief suggests LangGraph, LangChain tool calling or an equivalent.

The model is the local `qwen2.5:3b` (ADR-0003). Small models make mistakes that a strong hosted model rarely makes: they skip steps, misread evidence, and can get stuck repeating themselves. So most of the work is not the loop itself but the guard rails around it.

## Decision

Write the agent as a small loop of our own (`backend/app/agent/`) on Ollama's native tool-calling API (`/api/chat` with `tools`):

- **Four read-only tools**, named as in the brief: `get_incident(id)`, `get_log_samples(template_ids)`, `search_runbooks(query)`, `find_similar_incidents(text)`. They are tied to the incident under investigation, so the model cannot wander to another incident or service. None of them can change anything.
- **Limits:** at most 8 tool calls and 150 seconds per run; every model reply has a length limit.
- **Trace:** every step (model reply, tool call with its arguments and a short result, guard rail, write-up attempt) is saved to `agent_runs.trace` as it happens, so even a failed run shows how far it got.
- **Guard rails:** a reminder if the model skips a search; a search on the strongest log patterns that always runs; the best runbook's Mitigate and Fix sections handed to the write-up.
- **Write-up in a fixed JSON format:** citations can only be IDs the searches returned, the action type only one the best runbook names (or `other`), and every field has an upper limit. An unusable reply is sent back once with what was wrong.
- **The fix goes through the same actions service as a person's fix**, so it starts as pending and the approval gate and audit log apply unchanged.

## Alternatives considered

- **LangGraph.** A good fit for long, branching agents with checkpoints and human-in-the-loop pauses. Here the flow is short and linear, and the parts that matter (the guard rails, the per-step trace in our own table, the JSON write-up) would still be our own code inside LangGraph nodes. It adds several dependencies and a layer of abstraction that is harder to explain line by line in a review.
- **LangChain tool calling (AgentExecutor).** Its classic agent executor is being replaced by LangGraph, and it hides the loop we need to control and trace.
- **Text-based ReAct ("Thought / Action / Observation" parsed from text).** Fragile with a 3B model; native tool calling returns structured calls, and the loop still understands a tool call written as JSON text as a fallback.
- **A fixed pipeline with no model choices.** Reliable, but not an agent: the model would never choose tools or search words.

## Consequences

- About 900 lines of plain Python (half of it docstrings and comments) with no new dependencies, tested with a scripted fake model (no Ollama needed in CI).
- Every behaviour is visible in the trace and in the Diagnosis workspace, which made the evaluation's problems easy to find.
- The evaluation on all 79 incidents (evaluation/agent_results.md) found four real problems, each fixed and kept as evidence: identical retries at temperature 0 repeated the same unusable reply; the model proposed "restart the service" where no runbook says so; stuck replies ran until the 2-minute timeout; a looping JSON list never ended. Final result: 67 of 72 labelled incidents correct, a runbook cited in 78 of 79 runs, and 10 of 10 in the AC-03 repeat test.
- No ready-made checkpointing, parallel branches or streaming. If those are needed later, the same tools can be wrapped as LangGraph nodes.
- The 4 remaining misses cite RB-05 instead of RB-06 on overlapping SSH patterns. A larger model (qwen2.5:7b on a GPU) is the likely fix, at the cost of speed and memory.

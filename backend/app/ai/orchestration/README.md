# app/ai/orchestration

`context.py` builds model context (no hidden simulator data; technician notes delivered with tool results), `orchestrator.py` the committed step loop with budgets, retries, fallback, concurrency protection and finalisation, `runner.py` one background task per session with cancellation and failure marking.

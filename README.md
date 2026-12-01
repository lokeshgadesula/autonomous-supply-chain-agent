# Autonomous supply chain agent
Synthetic inventory planning prototype. CSV → model proposal or deterministic fallback → constraint validation → approval status → local ledger. No real orders are transmitted.

Run `pip install -r requirements-dev.txt`, `python -m pytest -q`, then `python supply.py fixtures/inventory.csv`.

Optional integrations: install requirements-integrations.txt. `supply.graph()` returns a LangGraph wrapper; `postgres_store.persist_postgres` stores a plan in PostgreSQL. Configure ANTHROPIC_URL/MODEL/KEY, DEEPSEEK_URL/MODEL/KEY, VLLM_URL/MODEL/KEY for full provider endpoints. Provider responses are untrusted and validated. OpenTelemetry API spans are emitted; configure an SDK/exporter externally.

Limits: CSV only, blocked suppliers supplied explicitly, no email extraction, forecast ingestion, authenticated approval or external order execution. No token cost or outcome tracking. No live model, LangGraph, PostgreSQL, Docker or hosted CI verification in this environment. The local ledger is not an authorization system. Synthetic data only.

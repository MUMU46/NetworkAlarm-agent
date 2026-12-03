# NetOps Agent development

- Work in this directory. Read `docs/design/README.md` and the v0.3 baseline before changing architecture.
- Run all Python installation, tests, migrations and services in Conda `netops-agent` (Python 3.12). Never install into base.
- Conda owns Python/pip and native runtime libraries; pip owns project packages via `requirements.lock` (base) and `requirements-rag.lock` (verified optional GPU environment). Update the lock when dependencies change. Frontend uses `npm ci` and `web/package-lock.json`.
- Preserve parent knowledge libraries, offline tools and unrelated uncommitted changes. `KNOWLEDGE_ROOT` resolves relative to this project directory.
- Keep the seven-node StateGraph. Official PostgreSQL saver owns execution state. Business tables own messages/jobs/evidence/reports. No custom checkpoints, event replay, HumanTask tables, leases, Redis, Kafka, extra agent frameworks or real device writes.
- Only the Worker advances a graph; API reads state and commits business transactions. Keep lock order Run then Job. Never hold business row locks during model/tool execution.
- `thread_id=run_id`. A human request is checkpointed before publication. Wait node has no side effects before interrupt. Never blindly resend initial input/resume. Ambiguity goes to `RECOVERY_REQUIRED`.
- Do not modify official checkpoint tables. Use public saver APIs. Keep synchronous durability and stable action/request/result keys.
- All simulator tools are read-only. Keep scenario identity / gold causes out of model context. Fake Model is a labeled scripted demo, not measured LLM performance.
- Real mode uses the existing JSON Output adapter with explicit DeepSeek configuration. Never fall back to Fake on missing keys/provider failures. Separate HTTP-stub engineering traces from real-provider effect experiments; log usage/latency without keys or raw reasoning.
- The 2026-12-03 task authorizes Context Engineering (05) and GPU Agentic RAG (unified 04). Keep these incremental; no independent memory system, extra agents, GPU service or other expansion.
- Retain full SOP branches, subflows and cross-SOP identities. Never fixed-length chunk SOP JSON or select another device library silently.
- Local development binds loopback. Never change drivers, CUDA, Docker daemon or system services. Stop only verified processes owned by this project.
- Validate with `scripts/test.sh` (isolated PostgreSQL test database + frontend build). `scripts/browser_smoke.py` tests real UI and restarts project services, so run it only when no one else is using this development instance.
- Initial Alembic revision is a release baseline. Add new revisions for schema changes; do not rely on create_all to alter existing tables.

# Repository Guidelines

## Project Structure & Module Organization
Follow the architecture described in `doc/design-doc.md` and `CLAUDE.md`. Place FastAPI code under `api/app/` with modules such as `main.py`, `risk.py`, `data.py`, `metrics.py`, `rank.py`, and `backtest.py`, and keep reusable datasets in `api/data/` (e.g., `universe.csv`). Next.js sources belong in `web/app/` with route folders (`questionnaire`, `discover`, `recommend`) plus shared utilities in `web/lib`. Large generated artifacts (parquet caches, notebooks) should live in a git-ignored `var/` directory so the repository stays lean.

## Build, Test, and Development Commands
Stand up the backend and frontend locally with the following flow:

```bash
python -m venv .venv
.venv\Scripts\activate           # macOS/Linux: source .venv/bin/activate
pip install -r api/requirements.txt
cd api
uvicorn app.main:app --reload
pytest
cd ../web
npm install
npm run dev
npm run test
```

## Coding Style & Naming Conventions
Python modules use 4-space indentation, snake_case for functions, and explicit type hints; keep calculations pure and surface FastAPI routes via dedicated routers to limit side effects. Prefer `typing.TypedDict` or Pydantic models to untyped dicts, and centralize constants (e.g., trading days) in `metrics.py`. TypeScript must remain in strict mode with no `any`; keep React components in PascalCase, co-locate Zod schemas with API clients, and rely on `npm run lint` before opening a PR.

## Testing Guidelines
Mirror production scenarios in `api/tests/` using `pytest` fixtures for `TestClient` and cached sample NAV series, adding regression cases whenever ranking weights change. Frontend tests belong in `web/__tests__/` or adjacent `*.test.tsx` files with Vitest + Testing Library; cover questionnaire validation, API wiring, and critical renders. Document any new datasets or fixtures in `doc/design-doc.md` so downstream agents can replay scenarios.

## Commit & Pull Request Guidelines
Adopt Conventional Commits (`feat: add risk band scoring`, `fix: guard empty universe`) and keep messages scoped to a single concern. Pull requests need a summary of functional changes, test evidence (commands + results), and screenshots or GIFs for UI updates. Flag new environment variables, data migrations, or cron jobs explicitly so reviewers can plan deployment.

## Security & Configuration Tips
Store credentials in `.env` files loaded through your settings layer, never in version control. Cache Yahoo Finance responses per the design doc to respect rate limits, and document refresh cadences in PR descriptions. Update legal disclaimers alongside questionnaire or recommendation changes, and coordinate compliance reviews before enabling live investor data flows.

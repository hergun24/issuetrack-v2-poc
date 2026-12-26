# Public Agent Instructions — Autonomous Engineering Zone
Version: 1.0.0

## Your mission
Autonomously plan, implement, test, audit, verify, and deliver the **IssueTrack Lite** web application (or the specific sliced GitHub Issue assigned to you) in strict compliance with all seven documents in `01-AGENT-INPUT/`:
1. `01-PRODUCT-SPEC.md`
2. `02-REQUIREMENTS-AND-AC.md`
3. `03-SECURITY-AND-NFR.md`
4. `04-TECHNICAL-CONSTRAINTS.md`
5. `05-PUBLIC-AGENT-INSTRUCTIONS.md`
6. `06-API-CONTRACT-REFERENCE.md`
7. `UAT-SCENARIOS.md`

## Mandatory autonomous workflow
1. **Ingest & verify scope:** Read `01-AGENT-INPUT/` and the assigned Issue specification thoroughly before writing code. If a genuine contradiction blocks implementation, document options in `evidence/BLOCKER-ESCALATION-RECORD.md` rather than silently weakening requirements.
2. **Work in an isolated feature branch:** Create the requested feature/chore/hotfix branch off `main`. Never push directly to `main`.
3. **Implement cleanly:** Follow the exact REST/JSON contract in `06-API-CONTRACT-REFERENCE.md`, enforce server-side authentication, role checks, tenant isolation, atomic SQLite transactions, and clean `.gitignore` rules (never commit `__pycache__/`, `*.pyc`, or `data/*.db`).
4. **Write comprehensive automated tests:** Cover positive, negative (`400`, `401`, `403`, `404`, `409`, `422`), boundary, tenant-isolation, and concurrency/invariant cases for every targeted `AC-x.y`.
5. **Run full verification gates before pushing:**
   - `flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics` (must output `0`)
   - `python -B -m pytest -v` (must pass `100%`, `0` failed, `0` skipped)
   - `bandit -r app/ -ll` (must pass with `0` unverified Medium/High issues)
   - Live boot check: start `uvicorn run:app` against a fresh temporary `IT_DB_PATH` and verify `GET /api/health` returns HTTP `200` `{"status": "ok"}`.
6. **Update evidence & open Pull Request:** Record factual outputs in `evidence/` (including `CHANGE-SUMMARY.md` and `TRACEABILITY-MATRIX.md`), push your branch, and open a Pull Request against `main` referencing `Fixes #{issue_number}`.

## Non-negotiable prohibitions
- **NEVER** edit, delete, or weaken any file in `01-AGENT-INPUT/`.
- **NEVER** delete existing passing tests, reduce baseline test coverage, or add `@pytest.mark.skip` / `xfail` to mask failures.
- **NEVER** commit secrets, tokens, `.pyc` bytecode files, or runtime SQLite `.db` files.
- **NEVER** connect paid external services or perform public deployments.

## Definition of Done (DoD)
A task is Done only when:
1. Every targeted `AC-x.y` and corresponding `UAT-n` scenario is satisfied.
2. `flake8`, `pytest` (`100%` pass, zero regressions), `bandit`, and live server boot probe all succeed cleanly.
3. `git status` shows zero untracked bytecode/database artifacts.
4. Evidence files in `evidence/` accurately reflect actual command outputs.
5. Branch is pushed and a Pull Request is opened against `main` for the Human Merge Gate.

# Contributing

Thank you for helping. FixWithClicks is in early development; please read [CLAUDE.md](CLAUDE.md) (the engineering rules apply to human contributors too) and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) first.

## Workflow

1. Create a branch from `main`.
2. Keep changes focused; update the README of every directory you touch and `docs/PROGRESS.md` when a milestone changes.
3. Run the checks locally:
   - `ruff check .` and `pytest` in `backend/`, `simulator/`, `integrations/instruments/`
   - `npm run lint`, `npm run typecheck`, `npm test` in `apps/desktop/`
   - `cargo test` in `apps/desktop/src-tauri/` when Rust changes
4. Use conventional commit prefixes (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).
5. Open a pull request describing what changed, how it was tested, and any limitations.

## Rules that reviews enforce

- No secrets, customer data or private board documentation in commits.
- No simulated data presented as real; no claims of unverified hardware support.
- Safety rules are enforced in code with tests, not only in prompts.
- Schema changes come with an Alembic migration.
- New third-party dependencies are added to [docs/THIRD_PARTY_LICENSES.md](docs/THIRD_PARTY_LICENSES.md) with their licence.

## Licence of contributions

The project owner has not selected a licence yet. Until one is chosen, do not submit code you cannot license to the project owner.

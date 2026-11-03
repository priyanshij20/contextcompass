# ContextCompass development

Preserve the existing React/FastAPI architecture, public API contracts, and user-controlled context review and repair workflow. Keep deterministic mode available for HCI pilots.

## Validation

- For backend changes: `cd backend && .venv/bin/python -m unittest discover -s tests -v`.
- For frontend changes: `cd frontend && npm run build`.
- Tests must run without live model credentials. Do not send participant data to a provider as part of routine checks.

## GitHub workflow

The user asked to keep their GitHub repository updated with completed code changes. After implementing and validating requested work, commit the relevant project changes and push the current branch to `origin`, unless the user asks to keep that work local or requests a different workflow. Report the commit and any push failure accurately.

Review the diff and staged file list before committing. Include only task-related changes. Never commit API keys, `.env` files, virtual environments, dependencies, build output, or participant data. Do not overwrite unrelated work or force-push history.

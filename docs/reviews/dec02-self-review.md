# Self-review: Versioned finding contract

Intended base: `main`.

Adapted existing unfinished contracts. Added v1 retrieval-compatible citation references and explicit trusted-registry resolution boundary. Findings preserve applicability reasons. JSON schema, identity, exact span and unresolved-reference negatives tested. Optional citation permits construction but resolve is mandatory before classification integration.

Verification: `python -m pytest -q`, `python -m ruff check src tests`, `python -m ruff format --check src tests`, `python -m mypy src`, `git diff --check`. See final delivery ledger for actual outcomes and SHA.

Remote disposition: BLOCKED. Terminal git fetch and gh pr list fail to resolve/connect to GitHub. Current CI, required checks, PR identity and outstanding threads are unverified. No approval or merge claimed. Reconcile the existing PR head/base before pushing; do not force-push.

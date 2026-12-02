.PHONY: test eval journey chat reset

test:  ## Run the test suite (about 20 seconds)
	uv run pytest -q

eval:  ## Run the visible probes on the zero-cost stub model: make eval LABEL="what changed"
	uv run python -m evals.run --label "$(or $(LABEL),run)"

journey:  ## Show every logged eval run side by side
	uv run python -m evals.run --journey

chat:  ## Chat with the system using the stub model
	uv run thinkmoney --provider stub

reset:  ## Clean slate
	./scripts/reset_workspace.sh

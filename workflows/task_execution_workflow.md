# Task Execution Workflow

## Goal
Execute a boss request with the 3-step structure: Workflow -> Agent -> Tool.

## Inputs
- Boss request in plain language
- Existing files in `workflows/` and `tools/`
- Required credentials in `.env`

## Tools to run
- `tools/health_check.py`
- One or more task-specific scripts under `tools/`
- `tools/security_check.py` before deployment

## Steps
1. Read `CLAUDE.md` and identify project rules.
2. Search `tools/` for reusable scripts before writing new code.
3. Run `python tools/health_check.py`.
4. Execute the selected task tool with required inputs.
5. Verify outputs and summarize results in plain language.
6. If failure happens, fix the tool, re-run, and update this workflow with the edge case.
7. Before deployment or sharing, run `python tools/security_check.py`.

## Expected output
- A working result produced by tool scripts
- A short report including what changed, why, and where outputs are stored

## Failure handling
- Read the exact error message first.
- If API billing may occur, ask for approval before re-run.
- Never store secrets outside `.env`.

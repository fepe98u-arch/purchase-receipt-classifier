# Security Precheck Workflow

## Goal
Catch obvious secret leaks and risky files before commit or deployment.

## Inputs
- Repository files
- `.gitignore`

## Tool to run
- `python tools/security_check.py`

## Steps
1. Run the security check script.
2. Review findings by severity.
3. Remove or rotate exposed credentials if found.
4. Ensure `.env`, `credentials.json`, and `token.json` are ignored by git.
5. Re-run until report is clean (or known exceptions are documented).

## Expected output
- PASS: no high-risk patterns found
- FAIL: list of files and lines requiring action

## Failure handling
- Stop deployment when high-risk findings exist.
- Explain issue in plain language and propose direct fix.

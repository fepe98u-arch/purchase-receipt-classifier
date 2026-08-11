# Tools

This folder contains Python scripts that execute concrete actions.

Current tools:
- `health_check.py`: verifies required project structure and security ignore rules.
- `security_check.py`: scans for common secret exposure patterns.

Guidelines:
- Reuse existing tools before creating new ones.
- Keep each tool focused on one responsibility.
- Load secrets from `.env`, never hardcode credentials.

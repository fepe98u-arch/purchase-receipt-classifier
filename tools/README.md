# Tools

This folder contains Python scripts that execute concrete actions.

Current tools:
- `health_check.py`: verifies required project structure and security ignore rules.
- `security_check.py`: scans for common secret exposure patterns.
- `generate_sample_pdfs.py`: 간단한 글자만 있는 샘플 PDF 생성 (data/sample/documents).
- `generate_realistic_samples.py`: 실제 서류 모양(전자세금계산서, 카드매출전표, 거래명세표) 테스트 샘플 생성 (data/sample/realistic, 정답표.txt 포함). 맑은 고딕 글꼴 사용, 모든 값은 가상.

Guidelines:
- Reuse existing tools before creating new ones.
- Keep each tool focused on one responsibility.
- Load secrets from `.env`, never hardcode credentials.

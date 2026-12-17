# Automated E2E Meeting-Minutes Audit Report

- **Generated:** 2026-12-07 10:53:41
- **Input Folder:** `C:\Users\user\Downloads\AI test dummy meeting`
- **Total Files Audited:** 1 (**1 PASS**, **0 FAIL**)
- **Files with Hallucination Flags:** 0
- **Files with Format Issues:** 0
- **Files Exceeding Latency Thresholds:** 0 (Avg LLM latency: 31.73s)

## 1. Summary Table

| Filename | Status (PASS/FAIL) | Hallucination Flags | Format Issues | Latency (s) |
| :--- | :---: | :---: | :---: | :---: |
| `generated_edge_cases\edge_02_contradiction_correction_budget_pic.vtt` | **PASS** | 0 | 0 | 31.86 |

## 2. Flagged Hallucinations & Failures (Exact Evidence)

No hallucinations, format issues, or errors were detected across the entire test suite.

## 3. RAG & Cross-Meeting Isolation Audit

- **Status:** SKIPPED (`--skip-rag`)

## 4. Slack / Webhook & Latency Audit

- **Codebase Webhook Configured:** No (Not yet implemented in `ai-service` or `nextcloud-rag-service`; ran dry-run mock harness)
- **Mock Payload Char Limit (<=3000):** PASS
- **Mock HTTP 500 Handling:** PASS
- **Mock Timeout Handling:** PASS

## 5. Actionable Fixes & Recommendations

- **Optional Webhook Support:** If Slack/Teams notifications are desired, add an optional `SLACK_WEBHOOK_URL` dispatcher in `ai-service/main.py` with 3000-char block truncation and retry/timeout handling.

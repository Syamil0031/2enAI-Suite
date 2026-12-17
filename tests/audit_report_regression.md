# Automated E2E Meeting-Minutes Audit Report

- **Generated:** 2026-12-07 10:42:07
- **Input Folder:** `C:\Users\user\Downloads\AI test dummy meeting`
- **Total Files Audited:** 4 (**2 PASS**, **2 FAIL**)
- **Files with Hallucination Flags:** 1
- **Files with Format Issues:** 0
- **Files Exceeding Latency Thresholds:** 1 (Avg LLM latency: 79.58s)

## 1. Summary Table

| Filename | Status (PASS/FAIL) | Hallucination Flags | Format Issues | Latency (s) |
| :--- | :---: | :---: | :---: | :---: |
| `generated_edge_cases\edge_01_hallucination_trap_vague_no_actions.vtt` | **PASS** | 0 | 0 | 30.81 |
| `generated_edge_cases\edge_02_contradiction_correction_budget_pic.vtt` | **FAIL** | 1 | 0 | 31.38 |
| `generated_edge_cases\edge_07_boundary_very_long_chunking.vtt` | **FAIL** | 0 | 0 | 300.02 |
| `meeting_38_client_kickoff.vtt` | **PASS** | 0 | 0 | 176.90 |

## 2. Flagged Hallucinations & Failures (Exact Evidence)

### `generated_edge_cases\edge_02_contradiction_correction_budget_pic.vtt` — FAIL
- **Hallucination / Grounding:** CONTRADICTION FAIL: Superseded PIC 'Encik Faizal' still assigned in tindakan_susulan

### `generated_edge_cases\edge_07_boundary_very_long_chunking.vtt` — FAIL
- **Error:** `LLM API exception: timed out`

### `meeting_38_client_kickoff.vtt` — PASS
- **Latency:** LLM latency 176.781s > 60.0s

## 3. RAG & Cross-Meeting Isolation Audit

- **Status:** **PASS**
- **Indexed Documents:** 3 (Index latency: 1.923s, Query latency: 0.172s)
- **Meeting A (`edge_01_hallucination_trap_vague_no_actions.vtt`) Top-1 Retrieval:** PASS
- **Meeting B (`edge_02_contradiction_correction_budget_pic.vtt`) Top-1 Retrieval:** PASS
- **Cross-Meeting Isolation (Exclude A):** PASS
- **No Bleed from A into B:** PASS

## 4. Slack / Webhook & Latency Audit

- **Codebase Webhook Configured:** No (Not yet implemented in `ai-service` or `nextcloud-rag-service`; ran dry-run mock harness)
- **Mock Payload Char Limit (<=3000):** PASS
- **Mock HTTP 500 Handling:** PASS
- **Mock Timeout Handling:** PASS

## 5. Actionable Fixes & Recommendations

- **Tighten Grounding / Prompt Rules (1 file(s) flagged):** Review the flagged money/date/PIC/zero-action items above and strengthen post-processing in `ai-service/grounding.py` to strip ungrounded entities or superseded decisions.
- **Optimize Slow Stages (1 file(s) exceeded thresholds):** Consider chunking or streaming for long transcripts (>15k chars) to keep LLM latency under 60.0s.
- **Optional Webhook Support:** If Slack/Teams notifications are desired, add an optional `SLACK_WEBHOOK_URL` dispatcher in `ai-service/main.py` with 3000-char block truncation and retry/timeout handling.

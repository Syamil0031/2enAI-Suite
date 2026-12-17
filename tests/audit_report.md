# Automated E2E Meeting-Minutes Audit Report

- **Generated:** 2026-12-07 10:27:40
- **Input Folder:** `C:\Users\user\Downloads\AI test dummy meeting`
- **Total Files Audited:** 52 (**49 PASS**, **3 FAIL**)
- **Files with Hallucination Flags:** 2
- **Files with Format Issues:** 0
- **Files Exceeding Latency Thresholds:** 11 (Avg LLM latency: 53.1s)

## 1. Summary Table

| Filename | Status (PASS/FAIL) | Hallucination Flags | Format Issues | Latency (s) |
| :--- | :---: | :---: | :---: | :---: |
| `generated_edge_cases\edge_01_hallucination_trap_vague_no_actions.vtt` | **PASS** | 0 | 0 | 50.54 |
| `generated_edge_cases\edge_02_contradiction_correction_budget_pic.vtt` | **FAIL** | 2 | 0 | 42.28 |
| `generated_edge_cases\edge_03_heavy_manglish_rojak_noise.vtt` | **PASS** | 0 | 0 | 27.66 |
| `generated_edge_cases\edge_04_boundary_empty.vtt` | **PASS (Expected Reject)** | 0 | 0 | 0.00 |
| `generated_edge_cases\edge_05_boundary_two_line.txt` | **PASS (Expected Reject)** | 0 | 0 | 0.01 |
| `generated_edge_cases\edge_06_boundary_malformed_timestamps.vtt` | **PASS** | 0 | 0 | 33.33 |
| `generated_edge_cases\edge_07_boundary_very_long_chunking.vtt` | **FAIL** | 0 | 0 | 0.01 |
| `meeting_01_quarterly_roadmap_35min.vtt` | **PASS** | 0 | 0 | 133.83 |
| `meeting_02_marketing_strategy_42min.vtt` | **PASS** | 0 | 0 | 132.71 |
| `meeting_03_enterprise_onboarding_38min.vtt` | **PASS** | 0 | 0 | 118.50 |
| `meeting_04_incident_postmortem_32min.vtt` | **PASS** | 0 | 0 | 92.05 |
| `meeting_05_hr_talent_review_40min.vtt` | **PASS** | 0 | 0 | 80.47 |
| `meeting_06_vendor_negotiation_44min.vtt` | **PASS** | 0 | 0 | 89.22 |
| `meeting_07_financial_budget_review_36min.vtt` | **PASS** | 0 | 0 | 92.35 |
| `meeting_08_cybersecurity_pdpa_audit_39min.vtt` | **PASS** | 0 | 0 | 89.83 |
| `meeting_09_customer_support_ops_43min.vtt` | **PASS** | 0 | 0 | 92.96 |
| `meeting_10_supply_chain_automation_37min.vtt` | **PASS** | 0 | 0 | 42.78 |
| `meeting_11_regional_expansion_localization_41min.vtt` | **PASS** | 0 | 0 | 44.25 |
| `meeting_12_enterprise_sales_pipeline_38min.vtt` | **PASS** | 0 | 0 | 81.28 |
| `meeting_13_mobile_release_readiness_35min.vtt` | **PASS** | 0 | 0 | 39.26 |
| `meeting_14_sustainability_esg_review_41min.vtt` | **PASS** | 0 | 0 | 35.86 |
| `meeting_15_data_migration_governance_39min.vtt` | **PASS** | 0 | 0 | 45.04 |
| `meeting_16_ai_hallucination_eval_36min.vtt` | **PASS** | 0 | 0 | 43.65 |
| `meeting_17_cs_curriculum_advisory_40min.vtt` | **PASS** | 0 | 0 | 39.26 |
| `meeting_18_clinic_queue_rollout_34min.vtt` | **PASS** | 0 | 0 | 41.95 |
| `meeting_19_ecommerce_1212_readiness_42min.vtt` | **PASS** | 0 | 0 | 44.50 |
| `meeting_20_smart_building_iot_38min.vtt` | **PASS** | 0 | 0 | 44.77 |
| `meeting_21_gov_scholarship_al_edgecase_35min.vtt` | **PASS** | 0 | 0 | 60.63 |
| `meeting_21_payment_reconciliation_audit_37min.vtt` | **PASS** | 0 | 0 | 38.24 |
| `meeting_22_manufacturing_lean_qc_41min.vtt` | **PASS** | 0 | 0 | 45.59 |
| `meeting_22_startup_rojak_sprint_32min.vtt` | **PASS** | 0 | 0 | 37.74 |
| `meeting_23_ops_interruptions_topic_shift_40min.vtt` | **PASS** | 0 | 0 | 43.14 |
| `meeting_23_student_affairs_welfare_35min.vtt` | **PASS** | 0 | 0 | 44.40 |
| `meeting_24_cloud_finops_optimization_43min.vtt` | **PASS** | 0 | 0 | 46.62 |
| `meeting_24_townhall_no_actions_28min.vtt` | **PASS** | 0 | 0 | 25.60 |
| `meeting_25_crisis_comms_drill_39min.vtt` | **PASS** | 0 | 0 | 40.15 |
| `meeting_25_long_multi_speaker_merger_52min.vtt` | **PASS** | 0 | 0 | 49.08 |
| `meeting_26_telecom_5g_rollout_36min.vtt` | **PASS** | 0 | 0 | 42.15 |
| `meeting_27_retail_pos_loyalty_40min.vtt` | **PASS** | 0 | 0 | 44.27 |
| `meeting_28_aviation_ground_ops_35min.vtt` | **PASS** | 0 | 0 | 39.70 |
| `meeting_29_agritech_cold_chain_42min.vtt` | **PASS** | 0 | 0 | 38.51 |
| `meeting_30_edtech_assessment_38min.vtt` | **PASS** | 0 | 0 | 36.46 |
| `meeting_31_islamic_fintech_shariah_audit_36min.vtt` | **PASS** | 0 | 0 | 33.05 |
| `meeting_32_construction_bim_coordination_41min.vtt` | **PASS** | 0 | 0 | 44.42 |
| `meeting_33_public_transit_feeder_bus_37min.vtt` | **PASS** | 0 | 0 | 42.57 |
| `meeting_34_insurance_claims_ocr_ai_43min.vtt` | **PASS** | 0 | 0 | 42.44 |
| `meeting_35_ott_streaming_cdn_broadcast_38min.vtt` | **PASS** | 0 | 0 | 42.86 |
| `meeting_36_bajet_it.vtt` | **PASS** | 0 | 0 | 34.60 |
| `meeting_37_sprint_sync.vtt` | **PASS** | 0 | 0 | 45.45 |
| `meeting_38_client_kickoff.vtt` | **FAIL** | 3 | 0 | 41.22 |
| `meeting_39_keselamatan_siber.vtt` | **PASS** | 0 | 0 | 35.32 |
| `meeting_40_post_mortem_pemasaran.vtt` | **PASS** | 0 | 0 | 37.72 |

## 2. Flagged Hallucinations & Failures (Exact Evidence)

### `generated_edge_cases\edge_02_contradiction_correction_budget_pic.vtt` — FAIL
- **Hallucination / Grounding:** CONTRADICTION FAIL: Superseded PIC 'Encik Faizal' still assigned in tindakan_susulan
- **Hallucination / Grounding:** CONTRADICTION FAIL: Superseded PIC 'Encik Faizal' still assigned in tindakan_susulan

### `generated_edge_cases\edge_07_boundary_very_long_chunking.vtt` — FAIL
- **Error:** `Quality gate rejected (422): Transkrip didapati mengandungi ayat berulang secara berlebihan (49% pengulangan). Ini lazimnya berlaku apabila audio mengandungi muzik latar, kesunyian panjang, atau bunyi bising tanpa suara manusia. Sila semak kualiti fail audio dan cuba semula.`

### `meeting_01_quarterly_roadmap_35min.vtt` — PASS
- **Latency:** LLM latency 133.606s > 60.0s

### `meeting_02_marketing_strategy_42min.vtt` — PASS
- **Latency:** LLM latency 132.506s > 60.0s

### `meeting_03_enterprise_onboarding_38min.vtt` — PASS
- **Latency:** LLM latency 118.264s > 60.0s

### `meeting_04_incident_postmortem_32min.vtt` — PASS
- **Latency:** LLM latency 91.835s > 60.0s

### `meeting_05_hr_talent_review_40min.vtt` — PASS
- **Latency:** LLM latency 80.305s > 60.0s

### `meeting_06_vendor_negotiation_44min.vtt` — PASS
- **Latency:** LLM latency 89.019s > 60.0s

### `meeting_07_financial_budget_review_36min.vtt` — PASS
- **Latency:** LLM latency 92.1s > 60.0s

### `meeting_08_cybersecurity_pdpa_audit_39min.vtt` — PASS
- **Latency:** LLM latency 89.569s > 60.0s

### `meeting_09_customer_support_ops_43min.vtt` — PASS
- **Latency:** LLM latency 92.806s > 60.0s

### `meeting_12_enterprise_sales_pipeline_38min.vtt` — PASS
- **Latency:** LLM latency 81.108s > 60.0s

### `meeting_21_gov_scholarship_al_edgecase_35min.vtt` — PASS
- **Latency:** LLM latency 60.502s > 60.0s

### `meeting_38_client_kickoff.vtt` — FAIL
- **Hallucination / Grounding:** POTENTIAL HALLUCINATION (Date): '22 Disember' not found in source transcript
- **Hallucination / Grounding:** POTENTIAL HALLUCINATION (Date): '18 Disember 2026' not found in source transcript
- **Hallucination / Grounding:** POTENTIAL HALLUCINATION (Date): '23 Disember' not found in source transcript

## 3. RAG & Cross-Meeting Isolation Audit

- **Status:** **FAIL** — `Traceback (most recent call last):
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\shutil.py", line 701, in _rmtree_unsafe
    os.unlink(fullname)
    ~~~~~~~~~^^^^^^^^^^
PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: 'C:\\Users\\user\\AppData\\Local\\Temp\\audit_rag__htz3uir\\chroma\\fd3d63dd-f6f8-4028-ab34-162089974f40\\data_level0.bin'

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "<string>", line 8, in <module>
    with tempfile.TemporaryDirectory(prefix="audit_rag_") as tmpdir:
         ~~~~~~~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\tempfile.py", line 972, in __exit__
    self.cleanup()
    ~~~~~~~~~~~~^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\tempfile.py", line 976, in cleanup
    self._rmtree(self.name, ignore_errors=self._ignore_cleanup_errors)
    ~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\tempfile.py", line 956, in _rmtree
    _shutil.rmtree(name, onexc=onexc)
    ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\shutil.py", line 852, in rmtree
    _rmtree_impl(path, dir_fd, onexc)
    ~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\shutil.py", line 705, in _rmtree_unsafe
    onexc(os.unlink, fullname, err)
    ~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "C:\Users\user\AppData\Local\Python\pythoncore-3.14-64\Lib\tempfile.py", line 931, in onexc
    _os.unlink(path)
    ~~~~~~~~~~^^^^^^
PermissionError: [WinError 32] The process cannot access the file because it is being used by another process: 'C:\\Users\\user\\AppData\\Local\\Temp\\audit_rag__htz3uir\\chroma\\fd3d63dd-f6f8-4028-ab34-162089974f40\\data_level0.bin'`

## 4. Slack / Webhook & Latency Audit

- **Codebase Webhook Configured:** No (Not yet implemented in `ai-service` or `nextcloud-rag-service`; ran dry-run mock harness)
- **Mock Payload Char Limit (<=3000):** PASS
- **Mock HTTP 500 Handling:** PASS
- **Mock Timeout Handling:** PASS

## 5. Actionable Fixes & Recommendations

- **Tighten Grounding / Prompt Rules (2 file(s) flagged):** Review the flagged money/date/PIC/zero-action items above and strengthen post-processing in `ai-service/grounding.py` to strip ungrounded entities or superseded decisions.
- **Optimize Slow Stages (11 file(s) exceeded thresholds):** Consider chunking or streaming for long transcripts (>15k chars) to keep LLM latency under 60.0s.
- **Optional Webhook Support:** If Slack/Teams notifications are desired, add an optional `SLACK_WEBHOOK_URL` dispatcher in `ai-service/main.py` with 3000-char block truncation and retry/timeout handling.

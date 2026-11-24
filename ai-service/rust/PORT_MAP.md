# Port map: ai-service

6 of 9 units have a Rust port; **6 changed upstream** since they were recorded: re-record them and run `diff`.

## Ports

| Unit | Crate | In Rust | Kept in the original | Cases | Last diff | Original |
| --- | --- | --- | --- | ---: | ---: | --- |
| `dialogue_pronouns.py` | `rust/dialogue-pronouns-rs` | `clean_speaker_prefix`, `derive_title_from_transcript`, `clean_spoken_dialogue_for_minutes`, `clean_third_person_pronouns`, `convert_to_third_person_minutes`, `repair_truncated_json` | - | 1896 | 1896/1896 | **changed**: `rust-anything record rust/dialogue-pronouns-rs` |
| `doc_text_utils.py` | `rust/doc-text-utils-rs` | `dedup_doc_heading`, `clean_doc_action_task`, `clean_doc_action_deadline`, `clean_doc_decision_text` | - | 919 | 919/919 | **changed**: `rust-anything record rust/doc-text-utils-rs` |
| `minutes_core.py` | `rust/minutes-core-rs` | `extract_explicit_speakers`, `parse_transcript_turns`, `mask_non_deadline_temporal_tokens`, `clean_common_bm_typos`, `format_deadline_text`, `normalize_duration_words`, `collapse_consecutive_duplicate_words`, `trim_dangling_heading_tail`, `title_case_malay_heading`, `normalize_meeting_title_string`, `count_meaningful_title_words`, `sanitize_meeting_title`, `contains_leaked_placeholder`, `fix_numeric_comparator_inversion`, `is_action_placeholder_leak`, `split_sentences`, `is_question_or_transition_sentence`, `strip_trailing_transition_sentences`, `is_invalid_or_bare_action_task`, `normalize_passive_or_actor_action_task`, `is_near_duplicate_text` | - | 6664 | 6664/6664 | **changed**: `rust-anything record rust/minutes-core-rs` |
| `pipeline_helpers.py` | `rust/pipeline-helpers-rs` | `is_placeholder_or_template`, `classify_transcript_turn`, `is_heading_echo`, `is_pending_contradiction`, `polish_sec3_tone_and_tense`, `find_true_speaker_for_task`, `grounded_deadline_for_task` | - | 2196 | 2196/2196 | **changed**: `rust-anything record rust/pipeline-helpers-rs` |
| `topic_actions.py` | `rust/topic-actions-rs` | `strip_ungrounded_status_tags`, `strip_leading_pic_name`, `action_task_richness_key`, `validate_raw_action_items`, `resolve_named_assignee_in_text`, `detect_delegated_target`, `derive_neutral_topic_heading`, `sanitize_topic_heading_framing`, `segment_transcript_into_topics` | - | 2661 | 2661/2661 | **changed**: `rust-anything record rust/topic-actions-rs` |
| `transcript_parsers.py` | `rust/transcript-parsers-rs` | `parse_vtt`, `parse_json_transcript`, `check_transcript_quality`, `escape_xml` | - | 923 | 923/923 | **changed**: `rust-anything record rust/transcript-parsers-rs` |

## Not ported yet

In the order `analyze` suggests.

| Unit | Lines | Exports | Readiness |
| --- | ---: | ---: | ---: |
| `docx_generator.py` | 481 | 5 | 61 |
| `pdf_generator.py` | 419 | 3 | 60 |
| `main.py` | 2902 | 0 | 0 |

Regenerate with `rust-anything map --write`. Commit this file: when the original changes upstream, the next map marks every port whose recording it outdated.

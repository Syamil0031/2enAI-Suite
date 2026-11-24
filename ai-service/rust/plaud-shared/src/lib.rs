//! Pure-Rust shared access to ported `rust-anything` modules so higher-wave crates
//! can call lower-wave Rust ports directly without PyO3 crossing overhead or duplicate `PyInit__native`.

#![forbid(unsafe_code)]

extern crate self as plaud_shared;

#[path = "../../minutes-core-rs/src/port.rs"]
pub mod minutes_core;

#[path = "../../dialogue-pronouns-rs/src/port.rs"]
pub mod dialogue_pronouns;

#[path = "../../topic-actions-rs/src/port.rs"]
pub mod topic_actions;

#[path = "../../transcript-parsers-rs/src/port.rs"]
pub mod transcript_parsers;

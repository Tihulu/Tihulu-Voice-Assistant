// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]
//! Non-shipping, deterministic core fixtures. No OS, network or model effects.

pub mod acp_framing;
pub mod acp_json_guard;
pub mod acp_v1;
pub mod agent_team;
pub mod agent_ui_view;
pub mod approval;
pub mod approval_broker;
pub mod artifact_contract;
pub mod auto_disclosure;
pub mod auto_preset;
pub mod budget;
pub mod chat;
pub mod chat_orchestration;
pub mod citation_review;
pub mod community_market;
pub mod config_recovery;
pub mod config_review;

pub mod deadline;
pub mod harness;
pub mod harness_wave;
pub mod host_pool;
pub mod paper_studio;
pub mod privacy_view;
pub mod session;
pub mod synthetic_transport;
pub mod team_assignment;
pub mod workspace;

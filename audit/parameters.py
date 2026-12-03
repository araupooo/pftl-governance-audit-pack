"""Expected values and source inventory for the governance audit harness.

Every value in EXPECTED was established from the pinned source
(postfiatl1v2 @ ee0d559) or a named published baseline during the
research phase (see research/research-report.md) and is CHECKED
against the source by audit/run_audit.py — the harness counts and
locates the actual values in the code and compares them with this
table, so a drifted source fails the audit instead of silently
agreeing with stale expectations. Counts (e.g. amendment-kind
count) are counted from the code by the harness; the table holds
the research-established value the count must equal.

Usage: imported by audit/run_audit.py and audit/selftest.py.
Stdlib only. No network access.
"""

from __future__ import annotations

REPO = "postfiatorg/postfiatl1v2"
REPO_URL = "https://github.com/postfiatorg/postfiatl1v2"
PIN = "ee0d5592afcc2d0ccf202d84873526342c3700e0"
PIN_SHORT = "ee0d559"
PIN_SUBJECT = "Add the 3 December handoff (#493)"
FIX_COMMIT = "39fcd37942feb67b1881e8b524eea66f8c8d3c9d"
FIX_SUBJECT = ("fix(governance): replay GovernanceState for all "
               "amendment supersession and rollback checks (#489)")
FIX_SUBJECT_FRAGMENT = "replay GovernanceState"

# Provenance of the pin facts above (established 4 Dec 2026, before
# the pack was built, by git commands run once against the pinned
# checkout — HEAD == PIN, subject match, `git merge-base
# --is-ancestor` exit 0 for the fix commit, fix subject match):
# the harness no longer runs git at all. It verifies the pin on
# every run by reading .git/HEAD as plain text (see
# audit/run_audit.py read_head_sha); the subjects and the fix
# ancestry are recorded here as established constants, and the
# fix's presence in the pinned tree is re-confirmed on every run
# by the fix489 content checks (replay call sites + absent
# shortcut list). The pin SHA alone pins the exact commit, so
# the subject checks are redundant once HEAD == PIN.

# The devnet validator count is a doc-sourced fact (SECONDARY):
# docs/validators/overview.md, "All six observed validators".
VALIDATORS_DOC = 6

# Source files the harness reads (relative to the pinned checkout).
# The harness reads ONLY these files; a missing file fails its check.
SOURCE_FILES = [
    "crates/node/src/governance.rs",
    "crates/node/src/execution_actions.rs",
    "crates/node/src/cobalt_handoff.rs",
    "crates/node/src/solana_exit_governance.rs",
    "crates/consensus_cobalt/src/core_types.rs",
    "crates/consensus_cobalt/src/trust_graph_governance.rs",
    "crates/consensus_cobalt/src/dabc_registry.rs",
    "crates/consensus_cobalt/src/internal_validation.rs",
    "crates/consensus_cobalt/src/validator_admission_policy.rs",
    "crates/consensus_cobalt/examples/cobalt_key_compromise_recovery.rs",
    "crates/ordering_fast/src/lib.rs",
    "crates/types/src/core_chain.rs",
    "crates/types/src/shielded_bridge_governance.rs",
    "crates/types/src/external_lane_types.rs",
    "crates/types/src/solana_exit.rs",
    "crates/node/src/tests/governance_amendment_replay_tests.rs",
    "docs/architecture/finality.md",
    "docs/governance/validator-registry.md",
    "docs/governance/verifiable-constitution.md",
    "docs/runbooks/governance-bft-quorum-v1-activation.md",
    "docs/runbooks/public-operator-runbook.md",
    "docs/validators/emergency-key-rotation.md",
    "docs/validators/overview.md",
    "docs/status/master-state.md",
]

EXPECTED = {
    # Quorum arithmetic (computed from the formulas the harness
    # locates in crates/ordering_fast/src/lib.rs).
    "consensus_quorum_n6": 5,
    "consensus_fault_tolerance_n6": 1,
    "quorum_n7": 5,
    "quorum_n10": 7,
    # Amendment-kind inventory (counted by the harness from
    # governance_amendment_current_value).
    "kinds_handled": 32,
    "kinds_total_consts": 39,
    "kinds_not_handled": 7,
    # Replay-test classification table
    # (crates/node/src/tests/governance_amendment_replay_tests.rs):
    # 33 rows = 32 GOVERNANCE_KIND_* entries + 1 PQ rehearsal-family
    # entry (PQ_REHEARSAL_V1, LastWinsPqFamily); the 32 named arms of
    # governance_amendment_current_value plus its
    # is_pq_rehearsal_kind predicate arm handle exactly those rows.
    "table_rows": 33,
    "table_semantics": {"EarliestWins": 16, "LastWins": 13,
                        "LastWinsBinary": 3, "LastWinsPqFamily": 1},
    "table_other_semantics": [],
    # PQ exit freeze (crates/types/src/shielded_bridge_governance.rs).
    "freeze_max_blocks": 604800,
    "freeze_days_at_1s": 7.0,
    # PQ exit freeze quorum is floor(5n/6)+1 capped at n. Integer
    # division floors, so n=7 gives 6 while the ceiling formula
    # would give 7; n=6 gives 6 either way.
    "freeze_quorum_n6": 6,
    "freeze_quorum_n7": 6,
    # Registry operations (crates/consensus_cobalt/src/core_types.rs).
    "registry_ops": ["admit", "remove", "suspend", "reactivate",
                     "rotate_key"],
    # One-way activation kinds named in the #489 commit message
    # (fastpay_fee_v1, nft_scaling_v1, asset_gate_v1,
    # navcoin_vault_safety_v1); the harness classifies them from
    # the per-kind doc comments and compares the SET.
    "one_way_kinds": [
        "GOVERNANCE_KIND_FASTPAY_FEE_V1_ACTIVATION_HEIGHT",
        "GOVERNANCE_KIND_NFT_SCALING_V1_ACTIVATION_HEIGHT",
        "GOVERNANCE_KIND_ASSET_GATE_V1_ACTIVATION_HEIGHT",
        "GOVERNANCE_KIND_NAVCOIN_VAULT_SAFETY_V1_ACTIVATION_HEIGHT",
    ],
    # The #489 commit message asserts eleven earliest-wins kinds.
    # Neither code enumeration reproduces eleven (doc comments: 7;
    # replay-test table: 16) — the harness records all three
    # enumerations and the mismatch; see results.json
    # /earliest_wins/commit_message_assertion.
    "earliest_wins_commit_message": 11,
    # Chain-wide halt patterns: the harness greps these across the
    # three governance crates (excluding tests) and expects ZERO hits.
    "halt_patterns": ["chain_halt", "halt_chain", "emergency_stop",
                      "emergency-stop"],
    # Key-rotation automation patterns: the harness greps these
    # across crates/ (excluding tests) and expects ZERO hits each.
    "auto_rotation_patterns": [
        "auto_rotat",
        "automatic rotation",
        "automatic key rotation",
        "auto-detect",
        "compromise detection",
        "detect_compromise",
    ],
    # Published baselines (SECONDARY — verified live 4 Dec 2026;
    # see research/research-report.md section 6 and CITATIONS.md).
    "baselines": {
        "xrpl_support_pct": 80,
        "xrpl_support_weeks": 2,
        "cosmos_quorum_pct": 40,
        "cosmos_threshold_pct": 50,
        "cosmos_veto_pct": 33.4,
        "cosmos_min_deposit_atom": 500,
        "cosmos_voting_days": 7,
        "cosmos_deposit_days": 14,
    },
}

# Files the no-halt grep covers (relative to the checkout root).
HALT_SCOPE = [
    "crates/node/src",
    "crates/consensus_cobalt/src",
    "crates/types/src",
]

# Files the vote/tally absence check covers.
VOTE_SCOPE = [
    "crates/node/src/governance.rs",
    "crates/consensus_cobalt/src/trust_graph_governance.rs",
    "crates/types/src/shielded_bridge_governance.rs",
]

# Files the proposal-deposit / rate-limit absence check covers.
DEPOSIT_SCOPE = [
    "crates/node/src/governance.rs",
    "crates/consensus_cobalt/src/trust_graph_governance.rs",
]

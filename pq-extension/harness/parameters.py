"""Expected values and source inventory for the post-quantum
governance-audit extension harness.

Every value in EXPECTED was established from the pinned source
(postfiatl1v2 @ 3e0eeaff) during the research phase and is CHECKED
against the source by harness/run_audit.py — the harness counts and
locates the actual values in the code and compares them with this
table, so a drifted source fails the audit instead of silently
agreeing with stale expectations. Values marked SECONDARY are
published facts recorded with their source, not re-measured from
the pinned tree (see the notes below each one).

Usage: imported by harness/run_audit.py. Stdlib only, except for
the optional live-probe import of dilithium-py in run_audit.py.
No network access from this module.
"""

from __future__ import annotations

REPO = "postfiatorg/postfiatl1v2"
REPO_URL = "https://github.com/postfiatorg/postfiatl1v2"
PIN = "3e0eeaffd1edcbb87d14749c0d1d11904a9c031c"
PIN_SHORT = "3e0eeaff"
PIN_SUBJECT = ("CI: cancel a pull request's superseded runs when a "
               "newer commit is pushed (#557)")
PIN_DATE = "2026-12-06T01:50:00Z"
FIX_COMMIT = "39fcd37942feb67b1881e8b524eea66f8c8d3c9d"
FIX_SUBJECT = ("fix(governance): replay GovernanceState for all "
               "amendment supersession and rollback checks (#489)")
FIX_SUBJECT_FRAGMENT = "replay GovernanceState"

# Provenance of the pin facts above: the GitHub API commit record
# and `git ls-remote` HEAD agree with the pin (verified live during
# the research phase and re-fetched by the harness on every run
# into outputs/raw/commit-api.json); the local checkout's .git/HEAD
# is read as plain text by the harness. The fix commit's ancestry
# in the pin is a property of the pin itself, established once via
# `git merge-base --is-ancestor` (exit 0, 4 Dec 2026, at the
# baseline pin). It is NOT re-measured per run: the per-run pin/head
# plus fix489 content checks (the replay call sites and the absent
# shortcut list) prove the fix's content is in the pinned tree, not
# ancestry.

# Published release re-verified by the live probes (GitHub Releases
# API + release assets; see run_audit.py). The manifest was built
# from an older commit than the pinned HEAD — recorded, not an error.
RELEASE_TAG = "v0.5.0-devnet2"
RELEASE_PUBLISHED_AT = "2026-11-28T19:36:29Z"
RELEASE_ASSET_COUNT = 8
MANIFEST_SCHEMA = "postfiat.release_manifest.v3"
KEYSET_SCHEMA = "postfiat.release_keyset.v1"
MANIFEST_GIT_REVISION = "9f04bf2a22c7b0e74ce927d20c91e9d18def6c16"
MANIFEST_RELEASE_SEQUENCE = 3
MANIFEST_PROTOCOL_VERSION = 1
MANIFEST_MIN_COMPATIBLE_PROTOCOL_VERSION = 1
# The published manifest carries exactly 2 signatures (live probes,
# live/manifest-two-signatures) — from these two signers only; the
# third keyset signer (security-custodian-3) has no signature in it.
MANIFEST_SIGNER_IDS = ["release-lead-1", "independent-builder-2"]
KEYSET_ID = "postfiat-release-keyset-devnet2-v1"
KEYSET_ALGORITHM = "ML-DSA-65"
KEYSET_THRESHOLD = 2
KEYSET_TOTAL_SIGNERS = 3
KEYSET_SIGNER_IDS = ["release-lead-1", "independent-builder-2",
                     "security-custodian-3"]
SIGNING_CONTEXT = "postfiat-l1-v2/release-manifest/v3"
KEYSET_ROTATION_CONTEXT = "postfiat-l1-v2/release-keyset-rotation/v1"
GOVERNANCE_AUTH_CONTEXT = "GOVERNANCE_AUTHORIZATION_SIGNATURE_CONTEXT_V2"

# SECONDARY (published fact, recorded with its source, not
# re-measured): the treasury Safe. Source: the test deployment
# record crates/pft-token-contracts/deployments/
# pft-token-base-84532/deployment.json as inventoried in the
# research phase. The harness checks only that the deployment file
# exists; the values below are the published record.
TREASURY_SAFE_SECONDARY = {
    "source": ("crates/pft-token-contracts/deployments/"
               "pft-token-base-84532/deployment.json (test deployment "
               "record, Base Sepolia chain 84532)"),
    "token": "0x18fE4ca51A0cE042688D5A54917319d03B527D92",
    "safe": "0x7424F4F4A620d37CFB54A4558a1Ec7f60b71A0CB",
    "owners": ["0xC75Bf05Ce82d6f4b6139dd9446D6De5F5994a4CB",
               "0x36b554946e43620Cc52CAe1b1A374fD808469A55"],
    "threshold": 2,
    "guard": "zero (no guard)",
    "modules": "none",
}

# Source files the harness reads (relative to the pinned checkout).
# The harness reads ONLY these files for its source checks (plus
# whole-tree text walks for the firmware / Ed25519 counts, which
# skip .git and binary files); a missing file fails its check.
SOURCE_FILES = [
    "crates/node/src/governance.rs",
    "crates/node/src/execution_actions.rs",
    "crates/node/src/cobalt_handoff.rs",
    "crates/node/src/solana_exit_governance.rs",
    "crates/node/src/release_upgrade.rs",
    "crates/node/src/validator_receipt.rs",
    "crates/node/src/storage_commit.rs",
    "crates/node/src/validator_top.rs",
    "crates/node/src/rpc_dispatch.rs",
    "crates/node/src/transport_runtime.rs",
    "crates/node/src/rpc_read_cache.rs",
    "crates/node/src/main_parts/cli_dispatch_parts/group_04.rs",
    "crates/node/src/main_parts/cli_dispatch_parts/group_05.rs",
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
    "crates/crypto_provider/src/signature.rs",
    "crates/crypto_provider/src/signature/tests.rs",
    "crates/crypto_provider/src/lib.rs",
    "crates/crypto_provider/Cargo.toml",
    "crates/arc-conformance/src/lib.rs",
    "crates/execution/src/nav_vault_asset_execution.rs",
    "crates/rpc_sdk/src/main.rs",
    "crates/pft-token-contracts/README.md",
    "crates/pft-token-contracts/deployments/pft-token-base-84532/deployment.json",
    "crates/pft-token-contracts/deployments/pft-lock-base-84532/deployment.json",
    "programs/pfusdc-arc-ingress/src/lib.rs",
    "scripts/verify-release",
    "scripts/generate-validator-receipt-vectors.py",
    "docs/release-process.md",
    "docs/specs/validator-rpc-profiles-v1.md",
    "docs/specs/validator-two-key-receipt-v1.md",
    "docs/validators/emergency-key-rotation.md",
    "docs/validators/overview.md",
    "docs/governance/validator-registry.md",
    "docs/runbooks/public-operator-runbook.md",
    "docs/runbooks/governance-bft-quorum-v1-activation.md",
    "docs/status/master-state.md",
    ".github/workflows/release-build.yml",
]

EXPECTED = {
    # Quorum arithmetic (computed from the formulas the harness
    # locates in crates/ordering_fast/src/lib.rs).
    "consensus_quorum_n6": 5,
    "consensus_fault_tolerance_n6": 1,
    "quorum_n7": 5,
    "quorum_n10": 7,
    # Amendment-kind inventory (counted by the harness from the
    # code). Changed vs the baseline pin ee0d559 (39/32/33): one
    # new kind, GOVERNANCE_KIND_ASSET_ORCHARD_SOUND_CIRCUITS_V1_
    # ACTIVATION_HEIGHT, moved every enumeration by exactly one.
    "kinds_total_consts": 40,
    "kinds_handled": 33,
    "kinds_not_handled": 7,
    "kinds_not_handled_names": [
        "GOVERNANCE_KIND_ASSET_ORCHARD_EGRESS_POLICY_ACTIVATION_HEIGHT",
        "GOVERNANCE_KIND_ASSET_ORCHARD_EGRESS_POLICY_PREFIX_V1",
        "GOVERNANCE_KIND_EXTERNAL_LANE_COMMITTEE_EPOCH_PREFIX_V1",
        "GOVERNANCE_KIND_EXTERNAL_LANE_RELEASE_CAP_PREFIX_V1",
        "GOVERNANCE_KIND_STORAGE_COMMITMENT_ACTIVATION",
        "GOVERNANCE_KIND_STORAGE_COMMITMENT_CANCELLATION",
        "GOVERNANCE_KIND_VAULT_BRIDGE_ROUTE_AUTHORITY_ACTIVATION_HEIGHT",
    ],
    # Replay-test classification table
    # (crates/node/src/tests/governance_amendment_replay_tests.rs):
    # 34 rows = 33 GOVERNANCE_KIND_* entries + 1 PQ rehearsal-family
    # entry (PQ_REHEARSAL_V1, LastWinsPqFamily).
    "table_rows": 34,
    "table_semantics": {"EarliestWins": 17, "LastWins": 13,
                        "LastWinsBinary": 3, "LastWinsPqFamily": 1},
    "table_other_semantics": [],
    # Parameter-update shape: 26 of the 33 handled kinds are
    # *_ACTIVATION_HEIGHT; the other 7 are the scalar/pauses/NAV
    # kinds below.
    "handled_activation_height_kinds": 26,
    "handled_non_height_kinds": [
        "GOVERNANCE_KIND_ASSET_ORCHARD_PRICING_MAX_NAV_AGE_BLOCKS",
        "GOVERNANCE_KIND_ATOMIC_SWAP_PAUSE",
        "GOVERNANCE_KIND_AUTHORITY_MODE",
        "GOVERNANCE_KIND_BRIDGE_WITNESS_EPOCH",
        "GOVERNANCE_KIND_CRYPTO_POLICY",
        "GOVERNANCE_KIND_ORCHARD_POOL_PAUSE",
        "GOVERNANCE_KIND_VALIDATOR_SET",
    ],
    # PQ exit freeze (crates/types/src/shielded_bridge_governance.rs).
    "freeze_max_blocks": 604800,
    "freeze_days_at_1s": 7.0,
    # PQ exit freeze quorum is floor(5n/6)+1 capped at n. Integer
    # division floors, so n=7 gives 6 (the ceiling formula agrees
    # at n=7); n=6 gives 6, where the ceiling formula would give 5.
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
    # Neither code enumeration reproduces eleven (doc comments: 8;
    # replay-test table: 17) — the harness records all three
    # enumerations and the mismatch; see results.json
    # /baseline_carry/earliest_wins.
    "earliest_wins_commit_message": 11,
    "earliest_wins_doc_comments": 8,
    "one_way_const_doc": 5,
    "one_way_accessor_doc": 9,
    # Veto occurrences (crates/, non-test code): 75 total, 0
    # unclassified. Changed vs baseline (72): +3 initializers.
    "veto_total": 75,
    "veto_by_category": {"struct_field": 9, "initializer": 15,
                         "record_field": 10, "cli_flag": 12,
                         "value_pass_through": 20,
                         "rejection_check": 1, "lifecycle_check": 2,
                         "error_format": 3,
                         "supersession_rollback_check": 3},
    # Chain-wide halt patterns: the harness greps these across the
    # three governance crates (excluding tests) and expects ZERO hits.
    "halt_patterns": ["chain_halt", "halt_chain", "emergency_stop",
                      "emergency-stop"],
    # Key-rotation automation patterns: the harness greps these
    # across crates/ (excluding tests) and expects ZERO hits each,
    # except auto-detect, which has 2 hits — both in
    # crates/rpc_sdk/src/main.rs, a CLI test comment about a
    # --validators-file being "auto-detected" as committee-shaped
    # (argument-shape detection, not compromise detection).
    "auto_rotation_patterns": [
        "auto_rotat",
        "automatic rotation",
        "automatic key rotation",
        "compromise detection",
        "detect_compromise",
    ],
    "auto_detect_hits": 2,
    # After-block rule sites in execution_actions.rs (baseline: 14;
    # new site is the sound-circuits kind).
    "after_block_sites": 15,
    # #489 replay call sites in execution_actions.rs.
    "replay_call_lines": [2996, 3521, 3771, 3855, 4019],
    # Release-signing source facts.
    "ed25519_release_path_hits": 0,
    "firmware_tree_hits": 1,
    "firmware_tree_file": ("benchmarks/state-engine/"
                           "pfchk3-quiet-9950x/machine.txt"),
    "firmware_tree_line": 9,
    "firmware_named_files": 0,
    "hybrid_named_files": 0,
    # Ed25519 matching LINES (grep-style, case-insensitive) in
    # text files tree-wide, excluding .git and binary files.
    "ed25519_tree_lines": 639,
    "treasury_governance_hits": 0,
    "compromis_release_files_hits": 0,
    "min_compatible_occurrences": 5,
    "min_compatible_lines": [192, 932, 988, 3637, 4656],
    # Registry-update horizon and one-pending gate.
    "registry_update_horizon_blocks": 100000,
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

# The three release-path files the Ed25519 absence check covers.
RELEASE_PATH_FILES = [
    "crates/node/src/release_upgrade.rs",
    "crates/crypto_provider/src/signature.rs",
    "scripts/verify-release",
]

# The three files the release-key compromise absence check covers.
RELEASE_COMPROMISE_SCOPE = [
    "docs/release-process.md",
    "crates/node/src/release_upgrade.rs",
    "docs/specs/validator-rpc-profiles-v1.md",
]

# Files the treasury absence check covers.
TREASURY_SCOPE = [
    "crates/node/src",
    "crates/consensus_cobalt/src",
    "crates/types/src",
]

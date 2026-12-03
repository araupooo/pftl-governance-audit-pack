# Governance Inventory

The counted inventory of PFTL governance at the pinned source,
postfiatl1v2 @ `ee0d559` ("Add the 3 December handoff (#493)").
Every number below is counted or located by the harness
(`audit/run_audit.py`) and recorded in `outputs/results.json`;
the plain-text form is `outputs/inventory.txt`. All 63 harness
checks PASSED (0 failed, 0 skipped).

## Validator set

The devnet has 6 validators ("All six observed validators",
`docs/validators/overview.md:57`). Genesis membership is fixed by
a frozen Dynamic UNL scoring round (`docs/runbooks/
public-operator-runbook.md:257`); the genesis struct carries
`validator_count` (`crates/types/src/core_chain.rs:353`).

Live changes go through registry updates: 5 operations (admit,
remove, suspend, reactivate, rotate_key —
`crates/consensus_cobalt/src/core_types.rs:1040-1044`), certified
by `certify_validator_registry_update`
(`crates/consensus_cobalt/src/dabc_registry.rs:1458`) when the
listed support are distinct declared validators and
`unique_support.len() >= config.quorum`. Registry-update
validation (`crates/consensus_cobalt/src/internal_validation.rs:
2000`) requires a nonzero activation height, 96-lowercase-hex
roots that must change, and both previous/new validator scopes
when either is present. A validator-set amendment is drafted by
`ratify_validator_set` (`crates/node/src/governance.rs:1`) with
its lifecycle variant at `crates/consensus_cobalt/src/
trust_graph_governance.rs:1067`; applying it sets
`active_validator_count` and clears `active_validators`
(`crates/types/src/shielded_bridge_governance.rs:1595`).

One registry update at a time — once
`governance_bft_quorum_v1` is active: a registry update is refused while
another is pending, a governance batch carries at most one, an
update must be able to activate on the current registry within
100,000 blocks, and a pending update cannot be cancelled
(`docs/status/master-state.md:166-172`; enforced in code at
`crates/node/src/execution_actions.rs:1341-1343` (gate),
`:1710-1721` (refusal branch), `:2298` (100,000-block horizon
const)). Before the activation height the restriction does not
apply. The Solana-exit
interlock (`crates/node/src/solana_exit_governance.rs:480, :547`)
refuses a committee change the frozen Solana payout checker
cannot follow while the Solana exit is registered and not retired.

Admission is evidence-packet based
(`crates/consensus_cobalt/src/validator_admission_policy.rs:33`,
`:49`, `:175`) with admit / hold / reject outcomes. No public
registration path exists: the identity-receipt flow and the
ratification client are specified but not implemented (milestone
C4 open, `docs/runbooks/public-operator-runbook.md:291`).

## Quorum rules

Consensus quorum q(n) = floor(2n/3)+1 and fault tolerance f(n) =
floor((n-1)/3), from `bft_quorum_threshold`
(`crates/ordering_fast/src/lib.rs:345-353`) and
`bft_fault_tolerance` (`:338-343`). For n=6, q=5 and f=1; q(7)=5
and q(10)=7. The governance BFT quorum after activation is the
same floor(2n/3)+1 for every signed governance action
(`crates/node/src/governance.rs:123`,
`crates/types/src/core_chain.rs:437`). Lane amendments use the
same floor(2n/3)+1 "registry threshold"
(`crates/types/src/external_lane_types.rs:207-209`). The PQ exit
freeze quorum is floor(5n/6)+1 capped at n — 6 at n=6, i.e.
unanimous, and 6 at n=7 (the ceiling formula would give 7)
(`crates/types/src/shielded_bridge_governance.rs:135`).
Solana exit decisions are unanimous in the first release and
floor(2n/3)+1 for CLOSE / PAID / MIN_WITHDRAWAL / REFUND in the
second release (`crates/types/src/solana_exit.rs:201-212`).

Before `governance_bft_quorum_v1_activation_height`, a verifying
node accepts any declared quorum — one validator could sign an
amendment declaring quorum 1
(`docs/runbooks/governance-bft-quorum-v1-activation.md:12-13`).
The drafting tool's default is unanimous
(`EssentialSubsetConfig::all_of` sets `quorum =
validators.len()`, `crates/consensus_cobalt/src/core_types.rs:
123`), but a verifying node does not enforce it.

## Amendment kinds

39 `GOVERNANCE_KIND_*` constants are defined; 32 kinds are
handled by `governance_amendment_current_value`
(`crates/node/src/execution_actions.rs:2975`); 7 kinds have no
arm in that function: 3 lane/egress prefixes
(`EXTERNAL_LANE_RELEASE_CAP`, `EXTERNAL_LANE_COMMITTEE_EPOCH`,
`ASSET_ORCHARD_EGRESS_POLICY` `_PREFIX_V1`) and 4 record-type
kinds (`STORAGE_COMMITMENT_ACTIVATION`,
`STORAGE_COMMITMENT_CANCELLATION`,
`VAULT_BRIDGE_ROUTE_AUTHORITY_ACTIVATION_HEIGHT`,
`ASSET_ORCHARD_EGRESS_POLICY_ACTIVATION_HEIGHT`).

The replay-test classification table
(`crates/node/src/tests/governance_amendment_replay_tests.rs:620`)
has 33 rows covering exactly the 32 handled kinds, plus one PQ
rehearsal-family entry (PQ_REHEARSAL_V1, LastWinsPqFamily): 16
EarliestWins, 13 LastWins, 3 LastWinsBinary, 1 LastWinsPqFamily,
no other variants.

Earliest-wins is enumerated three ways and they disagree: 7
kinds in the per-kind doc comments, 16 in the replay-test table,
11 asserted in the #489 commit message. One-way is labelled in
two places that also disagree: the const doc comments mark 4
kinds one-way, the GovernanceState accessor docs mark 8, and the
#489 commit message names 4 — all 4 of the commit-message kinds
are in the accessor-doc set of 8. Both disagreements are
recorded in `outputs/results.json` (`/fix489`) and in the claim
index (C09, C10); neither is resolved by fiat.

## Lifecycle and authorization

Amendment lifecycle rejection is enforced at
`crates/node/src/execution_actions.rs:2546`
(`governance_amendment_rejection_with_genesis`): a paused
amendment is refused (`governance_amendment_paused`, :2830), an
amendment inside its veto window is refused while
`block_height <= veto_until_height`
(`governance_amendment_veto_window`, :2834), and an amendment
before its activation height is refused
(`governance_amendment_activation_pending`, :2843). Activation
heights must be strictly after the amendment block (the
after-block rule appears at 14 sites). Value validation is at
`crates/consensus_cobalt/src/internal_validation.rs:1939` and
lifecycle validation at `:1991`. Direct governance-state
mutation is disabled: `apply_amendment`
(`crates/node/src/governance.rs:332`) returns PermissionDenied.

Governance authorizations are ML-DSA-65 signatures
(`crates/node/src/governance.rs:210`) with context
`GOVERNANCE_AUTHORIZATION_SIGNATURE_CONTEXT_V2`. Authority modes
are FOUNDATION = 0 (default) and COBALT_RATIFIED = 1
(`crates/types/src/shielded_bridge_governance.rs:247-248`); a
Cobalt authority transition is created at
`crates/node/src/governance.rs:340`, signed at `:379`, assembled
at `:448`, and its history is verified by
`verify_cobalt_authority_history`
(`crates/node/src/cobalt_handoff.rs:576`); `verify_governance`
is at `crates/node/src/governance.rs:2967`.

## Key rotation

Rotation is the `rotate_key` registry op
(`crates/consensus_cobalt/src/core_types.rs:1044`): stage a new
key, bind old and new key evidence, then a signed registry
update (`docs/governance/validator-registry.md:57`). There is no
automatic compromise detection, no automatic rotation trigger,
and no standalone revocation list in the governance code (0 hits
for all six auto-rotation patterns). A worked
compromise-recovery example exists
(`crates/consensus_cobalt/examples/
cobalt_key_compromise_recovery.rs`) and an emergency key-rotation
procedure document exists
(`docs/validators/emergency-key-rotation.md`).

## Emergency procedures

No chain-wide halt / emergency-stop / circuit-breaker mechanism
exists in the code: 0 hits for `chain_halt`, `halt_chain`,
`emergency_stop`, `emergency-stop` across the three governance
crates (excluding tests). The emergency toolkit is 2 subsystem
pause kinds (orchard pool pause, atomic swap pause), the PQ exit
freeze, lane-cap zero, and registry `suspend`.

The PQ exit freeze halts `Mode::Exit` through an inclusive height
and is hard-capped at 604,800 blocks = 7.0 days at 1 s blocks
(`MAX_PQ_EXIT_FREEZE_BLOCKS`,
`crates/types/src/shielded_bridge_governance.rs:133`); it
requires the elevated floor(5n/6)+1 quorum, and value 0 lifts an active
freeze early. Enforcement receipts are at
`crates/node/src/execution_actions.rs:1421` (`pq_exit_freeze_
threshold`) and `:1431` (`pq_exit_freeze_exceeds_cap`).

Permanent quorum loss has no recovery path except a successor
testnet: "No override authority exists"
(`docs/runbooks/public-operator-runbook.md:269-272`).

## No vote

There is no on-chain vote of preference: no vote tally mechanism
exists in the governance code (0 `tally` hits in the three
governance files); certificates record only `accept: true` votes
(`crates/consensus_cobalt/src/dabc_registry.rs:1499`,
`crates/consensus_cobalt/src/trust_graph_governance.rs:1238`)
and no `accept: false` exists anywhere in the governance code.

The `veto_until_height` mechanism has no defined veto actor: all
72 occurrences in non-test code are a struct field (9), an
initializer (12), a record/serialization field (10), a lifecycle
check (2), an error-format use (3), a supersession/rollback
check (3), a CLI drafting flag (12), a value pass-through (20),
or the single rejection check (1) — 0 unclassified, no code path
lets any party cast a veto.

No minimum-deposit, spam-resistance, or rate-limit on governance
proposals was found in the governance code (0 hits). The
Foundation-operated pipeline is the initial transition proposer
(`docs/runbooks/public-operator-runbook.md:285`).

## The #489 fix

Commit `39fcd379` ("fix(governance): replay GovernanceState for
all amendment supersession and rollback checks (#489)") is an
ancestor of the pin. Supersession/rollback verification now
replays GovernanceState through
`governance_amendment_current_value` at 5 call sites
(`crates/node/src/execution_actions.rs:2933, :3452, :3702, :3786,
:3950`) — a previous-value lookup during application (:2933), an
activation-record construction (:3452), an activation-record
verification (:3702), and two replay-based supersession/rollback
expectation sites (:3786, :3950) — and the duplicated shortcut list
(`governance_amendment_has_materialized_current_value`,
`recorded_superseded_current_value`) is absent from the code (0
hits).

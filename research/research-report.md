# Governance-Audit Research Report — postfiatl1v2 @ ee0d559

Date: 2026-12-04. Pinned source: `postfiatorg/postfiatl1v2` @
`ee0d5592afcc2d0ccf202d84873526342c3700e0` ("Add the 3 December handoff
(#493)"). Every file:line below was verified with `grep -n` on the
pinned checkout or located by the pack harness
(`audit/run_audit.py`, all 63 checks PASSED). Where the research
phase and the harness disagree on a line number, the harness value
is used here: `validate_validator_registry_update_request` is at
`internal_validation.rs:2000` (not :2003); the C4 milestone line is
at `public-operator-runbook.md:291` (not :288); the
Foundation-proposer line is at `:285` (not :277); the
`validator_set` apply arm is at
`shielded_bridge_governance.rs:1595` (not :1593); the replay-test
classification table starts at
`governance_amendment_replay_tests.rs:620` (not :821); the paused
receipt is at `execution_actions.rs:2830` (the `if` branch is at
:2828); the PQ freeze enforcement receipts are at `:1421` and
`:1431`. Live chain facts: 6 validators on the devnet
(`docs/validators/overview.md:57`, "All six observed validators";
runbook examples use `validator-0..validator-5`). Consensus quorum
for n=6 is therefore q=5 (see §2).

Method: code-first. Docs were used only to corroborate what the code
enforces; where a doc claims more than the code, the report says so.

## 1. Validator-set changes

### 1.1 Genesis membership (how the set is first fixed)

| Mechanism | Source | How it works | Who authorises |
|---|---|---|---|
| Frozen Dynamic UNL scoring round on the PFT Ledger fork; `G0 = Selected ∩ Receipted` — selected by the frozen round's deterministic rules AND a valid identity receipt binding the fork secp256k1 master key to a fresh ML-DSA-65 validator key, before the receipt deadline | `docs/runbooks/public-operator-runbook.md:257` | Off-chain scoring round, then genesis embeds the resulting set | The frozen round + identity receipts; "Nobody can insert, backfill, or waive a slot" (same doc) |
| Genesis struct carries `validator_count` | `crates/types/src/core_chain.rs:353` | Chain is created with a fixed count | Genesis author (foundation pipeline) |

Caveat: the registration tooling **does not exist yet** — "The
identity-receipt flow and the ratification client are specified but not
implemented: milestone item C4 … is open, and no qualifying frozen genesis
round is claimed to exist" (`docs/runbooks/public-operator-runbook.md:291`).
There is no command a stranger can run today to register for l1v2.

### 1.2 Live changes: validator registry updates

| Mechanism | Source | How it works | Who authorises |
|---|---|---|---|
| Registry-update certification | `crates/node/src/governance.rs:961` (`create_validator_registry_update`); `crates/consensus_cobalt/src/dabc_registry.rs:1458` (`certify_validator_registry_update`) | A registry update (previous/new registry roots, previous/new validator lists, operation, subject node id, activation height) is certified only if the listed support are distinct declared validators and `unique_support.len() >= config.quorum`; the certificate records votes, all `accept: true`, plus proposal/certificate/update IDs | Quorum of the declared set (see §2 for which quorum) |
| Registry operations | `crates/consensus_cobalt/src/core_types.rs:1040-1044` | Ops: `admit`, `remove`, `suspend`, `reactivate`, `rotate_key` | Same registry-update certification |
| Registry-update validation | `crates/consensus_cobalt/src/internal_validation.rs:2000` (`validate_validator_registry_update_request`) | Activation height must be nonzero; roots must be 96 lowercase hex chars and must change; previous/new validator scopes must both be present if either is; previous/new registry-entry records must match the subject node id | Code-enforced |
| Validator-set amendment | `crates/node/src/governance.rs:1` (`ratify_validator_set`); `crates/consensus_cobalt/src/trust_graph_governance.rs:1067` (`ratify_validator_set_amendment_with_lifecycle`) | Drafts a `validator_set` amendment whose value is the new validator count, with a lifecycle (activation height, veto window, paused) | Support ≥ quorum; see §2 |
| Amendment application to state | `crates/types/src/shielded_bridge_governance.rs:1595` (`GovernanceState::apply`, validator-set arm) | A `validator_set` amendment sets `active_validator_count` and **clears** `active_validators` (the registry file, not the state list, is then the source of truth for identities/keys) | N/A (state transition) |
| Admission policy (controlled testnet) | `crates/consensus_cobalt/src/validator_admission_policy.rs:33` (`ValidatorAdmissionPolicy`), `:49` (`controlled_testnet_v1`), `:175` (`evaluate_validator_admission`) | Evidence-packet based admission: candidate evidence, control group, deterministic selector; outcomes admit / hold / reject | Deterministic evaluation of evidence packets |
| Transition rules (doc) | `docs/governance/validator-registry.md`, "Transition Rules" | Changes must be (1) proposed as governance state, (2) bound to chain, registry/epoch, operation, proposal slot, activation height, expiry, complete payload, (3) authorized by required distinct keys from the old registry, (4) ordered by consensus and activated at a valid height, (5) replayable from ordered lifecycle records | As stated |
| One-update-at-a-time + 100,000-block window | `docs/runbooks/governance-bft-quorum-v1-activation.md`; `docs/status/master-state.md:166` | From `governance_bft_quorum_v1_activation_height`, a registry update is refused while another one is pending; a governance batch carries at most one; an update must be able to activate on the current registry within 100,000 blocks; **a pending update cannot be cancelled** — a wrong one blocks registry changes until its height (receipt codes `validator_registry_update_pending`, `validator_registry_update_cannot_activate`) | Code-enforced (checked at batch admission and execution) |
| Solana-exit interlock | `docs/governance/validator-registry.md`; `crates/node/src/solana_exit_governance.rs` (`verify_rotation_interlock`, `require_change_allowed`) | Since the Solana withdrawal release, a committee change that the frozen Solana payout checker cannot follow is refused while the Solana exit is registered and not retired (accepted only after burns opened once then closed, no redemption pending, no outstanding custody claim, no route still receiving deposits) | Code-enforced |

### 1.3 No on-chain vote of preference

Ratification is verification, not a vote of preference: "Ratification is
verification, not a vote of preference: clients sign only what deterministic
replay confirms, and equivocation fails the round"
(`docs/runbooks/public-operator-runbook.md:266-268`). The certificate votes
recorded by `certify_validator_registry_update` and
`certify_governance_amendment_with_lifecycle` are all `accept: true` —
**dissent is not recorded in the certificate structure**. There is no
on-chain proposal/voting/tally mechanism for token holders or for
validators to vote no; the only "vote" is a validator signing (or
withholding) an authorization. The harness confirms: 0 `tally` hits in
the three governance files and 0 `accept: false` anywhere in the
governance code.

## 2. Quorum rules

| Rule | Value | Source |
|---|---|---|
| Consensus v2 commit quorum | q = floor(2n/3) + 1; f = floor((n−1)/3) | `docs/architecture/finality.md:9-10`; `crates/ordering_fast/src/lib.rs:345` (`bft_quorum_threshold`: `(2n/3)+1`), `:338` (`bft_fault_tolerance`: `(n−1)/3`) |
| For n=6 | f=1, q=5 (5-of-6) | Arithmetic; runbook examples "5 of 6, 5 of 7, 7 of 10" |
| Governance BFT quorum (post-activation) | ≥ ⌊2n/3⌋ + 1 of n active validators for **every** signed governance action | `docs/runbooks/governance-bft-quorum-v1-activation.md`; `crates/node/src/governance.rs:123` (`governance_bft_draft_quorum`); `crates/types/src/core_chain.rs:437` (`governance_bft_quorum_v1_active`) |
| Default amendment quorum (pre-activation) | **Unanimous** — `EssentialSubsetConfig::all_of` sets `quorum = validators.len()` | `crates/consensus_cobalt/src/core_types.rs:110-125` |
| Before the BFT-quorum height | A node accepts **any declared quorum** — one validator could sign an amendment declaring quorum 1 | `docs/runbooks/governance-bft-quorum-v1-activation.md` ("Before H a node accepted any declared quorum, so one validator could sign an amendment that declared a quorum of 1") |
| Lane amendments (cap / committee move) | ⌊2n/3⌋ + 1 ("registry threshold") | `crates/types/src/external_lane_types.rs:207` (`external_lane_amendment_threshold`); `crates/node/src/governance.rs:31-41` |
| PQ exit freeze | ⌊5n/6⌋ + 1, capped at n: floor(5n/6)+1, i.e. 6 at n=6 and 6 at n=7 (the ceiling formula would give 7 at n=7) | `crates/types/src/shielded_bridge_governance.rs:135` (`pq_exit_freeze_quorum`) |
| Solana exit decisions, first release | Unanimous (validator_count) for every decision kind | `crates/types/src/solana_exit.rs:201-212` (`decision_quorum`); `crates/node/src/governance.rs:143` (`solana_exit_draft_quorum`) |
| Solana exit decisions, second release | CLOSE / PAID / MIN_WITHDRAWAL / REFUND kinds: ⌊2n/3⌋+1; all other kinds still unanimous; a re-opening after a close needs only the close quorum | `crates/types/src/solana_exit.rs:201-224` (`decision_quorum`, `required_quorum`) |
| Amendment support check | Support must be distinct declared validators, count ≥ config.quorum, else "insufficient support: got {}, need {}" | `crates/consensus_cobalt/src/trust_graph_governance.rs:1193` (`certify_governance_amendment_with_lifecycle`) |
| Registry-update support check | Same pattern: "insufficient registry update support: got {}, need {}" | `crates/consensus_cobalt/src/dabc_registry.rs:1458` |

How the quorums relate: consensus quorum (q=5/6) and governance BFT
quorum (⌊2n/3⌋+1 = 5/6) are the **same number** for n=6, but they are
different gates enforced in different places — consensus votes commit
blocks; governance authorizations admit amendments. The governance BFT
quorum is itself behind a governed activation height
(`governance_bft_quorum_v1_activation_height`, set in genesis or by a
`governance_bft_quorum_v1` amendment kind,
`crates/types/src/shielded_bridge_governance.rs:93`); before that height
the default is unanimity in the drafting tool but **any declared quorum
is accepted by a verifying node** — the pre-activation regime trusts the
drafter's declared quorum. The activation amendment itself had to be
drafted unanimously (quorum 6) because the gate was not yet active
(runbook, "Set the height through governance"). An old node that has not
upgraded accepts a below-quorum governance batch after H and forks at the
first such batch (runbook) — a release-coordination risk, not a code bug.

## 3. Upgrade / activation paths

### 3.1 Amendment kinds (inventory)

32 kinds are handled by `governance_amendment_current_value`
(`crates/node/src/execution_actions.rs:2975`). Core state kinds:
`validator_set`, `crypto_policy`, `bridge_witness_epoch`,
`authority_mode`, `orchard_pool_pause`, `atomic_swap_pause`
(`crates/types/src/shielded_bridge_governance.rs:7-10,245-246`). The rest
are activation-height kinds (feature X activates at height H), e.g.
`bridge_verification`, `atomic_swap`, `rejected_tx_fee` (+v2),
`require_memo` (+v2), `recipient_format` (+v2), `replicated_state_v2`,
`fastpay_fee_v1`, `nft_scaling_v1`, `asset_gate_v1`,
`navcoin_vault_safety_v1`, `orchard_ingress_binding_v1`,
`governance_bft_quorum_v1`, `fastpay_committee_rules_v1`,
`fastpay_recovery_v2`, `consensus_v2_timeout_qc_merge`,
`pfusdc_source_series`, `bridge_exit_root`,
`external_lane_export_root`, `yolo_target`, `shielded_atomic_batch`,
`asset_orchard_pricing_enforcement`,
`orchard_aware_bridge_claim`.
`asset_orchard_pricing_max_nav_age_blocks` is not an
activation-height kind: it is a numeric parameter (maximum NAV age
in blocks) read by the pricing-enforcement arm
(`crates/node/src/execution_actions.rs:3091-3094`).
Other kinds exist as constants but are **not** arms of that function:
lane cap/committee kinds (`crates/types/src/external_lane_types.rs:48-50`)
— a release-cap amendment "has no arm and records 0"
(`crates/node/src/execution_actions.rs:2965`, comment above
`same_amendment_family`) — and `storage_commitment_activation` /
`..._cancellation`, `vault_bridge_route_authority`, and
`asset_orchard_egress_policy` kinds, which are handled by their own
record types rather than the current-value replay. The harness counts
39 defined constants, 32 handled, 7 unhandled (see
`outputs/results.json` `/kinds`).

### 3.2 Lifecycle: activation, veto, pause

| Mechanism | Source | Rule |
|---|---|---|
| Lifecycle struct | `crates/consensus_cobalt/src/core_types.rs:1023` | `activation_height`, `veto_until_height`, `paused`; `immediate()` = all zero/false |
| Rejection checks | `crates/node/src/execution_actions.rs:2546` (`governance_amendment_rejection_with_genesis`); enforced at `:2830` (paused → `governance_amendment_paused`; the `if amendment.paused` branch is at `:2828`), `:2834` (veto window → `governance_amendment_veto_window` while `block_height <= veto_until_height`), `:2843` (activation pending → `governance_amendment_activation_pending` while `block_height < activation_height`) | A paused amendment is refused; an amendment inside its veto window is refused; an amendment before its activation height is refused |
| Activation-height values must be strictly after the amendment block for v2 kinds and orchard-ingress-binding | `crates/node/src/execution_actions.rs:2800-2826` | Scheduling an activation at or before the amendment's own block is refused |
| Value validation | `crates/consensus_cobalt/src/internal_validation.rs:1939` (`validate_amendment_value`) | `authority_mode` must be 0/1; pause kinds must be 0/1; other kinds must be nonzero (except PQ rehearsal / exit-freeze kinds); a lane cap of zero halts that lane's releases |
| Lifecycle validation | `crates/consensus_cobalt/src/internal_validation.rs:1991` (`validate_amendment_lifecycle`) | A paused amendment must declare activation or veto metadata |
| Direct mutation disabled | `crates/node/src/governance.rs:332` (`apply_amendment`) | Returns `PermissionDenied`: "direct governance state mutation is disabled; live governance requires signed authorization and consensus admission" |
| Signed authorization | `crates/node/src/governance.rs:210` (`sign_governance_amendment_authorization`) | ML-DSA-65 signature (`ml_dsa_65_sign_with_context`, context `GOVERNANCE_AUTHORIZATION_SIGNATURE_CONTEXT_V2`); proposal slot must equal next block height; expiry must not precede the slot; amendment validator set must match the old active registry; the signing key (algorithm + public key hex) must match the registry record; the validator must hold an accepting vote in the amendment; committee epoch derived from prior registry updates |
| Batch admission + execution | `crates/node/src/execution_actions.rs:2927` (`apply_governance_amendment_with_lifecycle_records`) | Records previous value (replayed, see §3.3), activation, supersession and rollback records, then applies |

### 3.3 Supersession and rollback (#489 fix)

- Amendments of the same kind supersede: each application records the
  previous value, a supersession record and a rollback record
  (`crates/node/src/execution_actions.rs:2927`, `:3482`
  `governance_amendment_supersession_record`, `:3535`
  `governance_amendment_rollback_record`).
- Commit `39fcd379` ("fix(governance): replay GovernanceState for all
  amendment supersession and rollback checks (#489)", 3 Dec 2026) removed
  a duplicated shortcut list and made supersession/rollback checks always
  compute the expected previous value by **replaying GovernanceState**
  through `governance_amendment_current_value`. It fixed verification for
  the four one-way activation kinds (`fastpay_fee_v1`, `nft_scaling_v1`,
  `asset_gate_v1`, `navcoin_vault_safety_v1`) on a 2nd-or-later amendment
  and all eleven earliest-wins activation kinds on a 3rd amendment or
  rollback after a non-improving 2nd amendment.
- One-way / earliest-wins semantics are declared per kind in
  `crates/types/src/shielded_bridge_governance.rs` (e.g. `:69` NAVCoin
  vault safety "one-way, earliest committed height wins", `:76` Orchard
  ingress binding, `:84` governance BFT quorum v1, `:95` FastPay
  committee rules v1 "earliest unpaused height wins; one-way").
  The harness records both label placements: the const doc comments
  mark 4 kinds one-way and the GovernanceState accessor docs mark 8
  (the commit message's four are all in the accessor-doc set); the
  earliest-wins enumeration is 7 (doc comments), 16 (replay-test
  table), 11 (commit message). Both disagreements are recorded, not
  resolved by fiat (claims C09, C10).
- "Rollback" here means replaying a previous value in verification
  records, not an on-chain undo of an activated feature: one-way kinds
  cannot be un-activated by a later amendment (earliest committed height
  wins). There is no general amendment-repeal mechanism; disabling a
  passed feature requires a new amendment of a kind that supports it (or a
  pause kind where one exists).

### 3.4 Authority-mode transition (consensus authority handoff)

| Mechanism | Source | Rule |
|---|---|---|
| Authority modes | `crates/types/src/shielded_bridge_governance.rs:247-248` | `FOUNDATION = 0` (default, `:2400`), `COBALT_RATIFIED = 1` |
| Transition creation/signing | `crates/node/src/governance.rs:340` (`create_cobalt_authority_transition`), `:379` (sign), `:448` (assemble) | Transition requires a future activation height, a Cobalt lock hash and a trust-graph root; built from genesis + governance + registry |
| History verification | `crates/node/src/cobalt_handoff.rs:576` (`verify_cobalt_authority_history`) | COBALT_RATIFIED mode with no versioned handoff record is invalid; Cobalt-authorized validator updates require a protocol decision certificate; a Cobalt-authorized update predating the handoff is invalid |
| `verify_governance` | `crates/node/src/governance.rs:2967` | Verifies Cobalt authority history + the amendment log under the selected Cobalt mode; registry updates checked separately |

## 4. Key rotation

| Mechanism | Source | Rule |
|---|---|---|
| Registry op `rotate_key` | `crates/consensus_cobalt/src/core_types.rs:1044`; `docs/governance/validator-registry.md` lifecycle diagram | "Key rotation: stage new key, bind old and new key evidence, signed registry update"; rotation is authorized by the set **before** the change (runbook) |
| Compromise-recovery example | `crates/consensus_cobalt/examples/cobalt_key_compromise_recovery.rs` | Worked example: suspend/rotate/reactivate lifecycle with trust-graph transition, DABC ratification + lifecycle ratification; rejection scenarios included |
| Emergency rotation procedure | `docs/validators/emergency-key-rotation.md` | Rehearsed operator workflow: detect → freeze/constrain affected authority → generate replacement key → build rotation evidence (old key binding if available, operator manifest, incident scope) → governance gate (Cobalt registry update, safety + quorum checks) → activate new key at governed height → reject old key after activation → retain redaction-safe evidence + replay packet; fail closed (keep old registry or suspend validator) |
| Runbook | `docs/runbooks/validator-emergency-key-rotation.md` (referenced by the doc above) | Operator runbook for the rehearsal |
| Key binding at signing | `crates/node/src/governance.rs:210` | A governance authorization is refused if the signing key (algorithm id + public key hex) does not match the registry record — a rotated key cannot sign under the old identity and vice versa |
| Old-key rejection after activation | Emergency rotation doc (above) | Old key is rejected after the new key activates at the governed height |

What is **not** in the code: no automatic compromise detection, no
automatic rotation trigger, no key-revocation list separate from the
registry update flow. The harness confirms 0 hits for all six
auto-rotation patterns in the governance crates. Rotation is a manual,
operator-driven, governance-gated procedure. If a validator key is
compromised and no rotation is staged, the mitigations are the `suspend`
registry op and the subsystem pauses (§5); there is no code path that
unilaterally ejects a key.

## 5. Emergency procedures

| Mechanism | Source | Rule |
|---|---|---|
| PQ exit freeze | `crates/types/src/shielded_bridge_governance.rs:129-135`; enforced `crates/node/src/execution_actions.rs:1421-1432` (receipts `pq_exit_freeze_threshold` at `:1421`, `pq_exit_freeze_exceeds_cap` at `:1431`) | `pq_exit_freeze_until_v1`: halts `Mode::Exit` through an inclusive height; hard-capped at `MAX_PQ_EXIT_FREEZE_BLOCKS = 604,800` (~7 days at 1 s blocks) past inclusion height — "an indefinite exit freeze is impossible at the protocol layer"; requires the elevated floor(5n/6)+1 quorum; value 0 lifts an active freeze early |
| Orchard pool pause | `GOVERNANCE_KIND_ORCHARD_POOL_PAUSE` (`crates/types/src/shielded_bridge_governance.rs:246`); state flag `orchard_pool_paused` (`:1549`) | Amendment kind, value 0/1; applied in `GovernanceState::apply` |
| Atomic swap pause | `GOVERNANCE_KIND_ATOMIC_SWAP_PAUSE` (`:245`); state flag `atomic_swap_paused` (`:1551`) | Same pattern as Orchard pool pause |
| Vault bridge pause statuses | `crates/types/src/core_chain.rs:153,161` (`VAULT_BRIDGE_RECEIPT_STATUS_PAUSED`, `VAULT_BRIDGE_BUCKET_STATUS_PAUSED`) | Per-bucket/receipt pause states in the vault bridge |
| Amendment `paused` flag | `crates/consensus_cobalt/src/core_types.rs:1023`; enforced `crates/node/src/execution_actions.rs:2828` | A paused amendment is refused at admission; a paused amendment must declare activation or veto metadata |
| Lane cap zero = lane halt | `crates/consensus_cobalt/src/internal_validation.rs:1939` | "A cap of zero halts the lane's releases (design section 5.1)" |
| Declared halt state (no admin fix) | `docs/runbooks/public-operator-runbook.md:269-272` | "No override authority exists. Key loss without a replacement signature, proposer failure, or quorum degradation cannot lower thresholds or edit membership; permanent quorum loss ends in a declared halt state and a successor testnet, not an administrative fix." |

**No chain-wide halt / emergency-stop / circuit-breaker mechanism exists
in the code.** The harness confirms 0 hits for `chain_halt`, `halt_chain`,
`emergency_stop`, `emergency-stop` across `crates/node/src`,
`crates/consensus_cobalt/src`, `crates/types/src` (excluding tests). The
emergency toolkit is: two subsystem pause kinds, the PQ exit freeze,
lane-cap zero, registry `suspend`, and key rotation. A chain that loses
quorum stops producing blocks by BFT arithmetic (fewer than q validators
cannot commit) rather than by an explicit halt command, and recovery from
permanent quorum loss is a successor testnet by design.

## 6. Gap-analysis baselines (published chain-governance practice)

### B1. XRPL amendments — supermajority vote, sustained, then permanent
A rule change needs **more than 80% support from trusted validators,
sustained for two continuous weeks**; if support drops to 80% or below,
the two-week clock restarts. On passing, the ledger records an
`EnableAmendment` pseudo-transaction and the change applies permanently;
disabling a passed amendment requires a new amendment. Validators vote by
configuring their servers; only trusted-validator votes count; code ships
disabled and is switched on by vote, not by release.
Source: https://www.xrpl.build/docs/concepts/networks-and-servers/amendments
(verified live 2026-12-04 via search; XRPL docs state the same rule).
Contrast with PFTL: PFTL has no sustained-support window and no
validator-vote tally — an amendment activates at a fixed height once the
required signatures are collected, with the veto window (a height, not a
vote) and the amendment's own activation height as the delays.

### B2. Cosmos SDK x/gov — token-weighted on-chain voting with veto
Any account can submit a proposal with a deposit (min 500 ATOM on the Hub,
14-day deposit period); once funded it enters a 7-day voting period (3 days
expedited). Pass requires: quorum ≥40% of bonded stake voting; >50% Yes
of non-abstain votes; <33.4% NoWithVeto. Passed proposals execute their
messages automatically via the governance module account.
Sources: https://docs.cosmos.network/hub/latest/governance/process (live
Hub parameters, updated 2026-11-19) and
https://docs.cosmos.network/sdk/v0.50/build/modules/gov/README.
Contrast with PFTL: PFTL governance is validator-signature based, not
token-weighted; there is no deposit, no voting period, no veto vote, and
no automatic execution — execution is a separate consensus-admitted batch.

### B3. CometBFT / Tendermint — >2/3 voting power finality; app-driven validator updates
A block is final once validators holding **more than two-thirds of voting
power** precommit it; if ≥1/3 of voting power goes offline the chain halts
rather than fork. The application communicates validator-set changes to
the consensus engine through ABCI (`FinalizeBlock` validator updates);
CometBFT 0.38+ ABCI 2.0 adds `PrepareProposal` / `ProcessProposal` /
`ExtendVote` / `VerifyVoteExtension` / `FinalizeBlock`.
Source: https://docs.cosmos.network/cometbft/latest/spec/abci/CometBFTs-expected-behavior
and https://docs.cosmos.network/sdk/v0.53/build/architecture/adr-064-abci-2.0.
Contrast with PFTL: PFTL's q = ⌊2n/3⌋+1 matches the >2/3 rule, but
validator-set changes flow through signed governance amendments + registry
updates rather than an ABCI validator-update channel, and PFTL's consensus
v2 is a bespoke prepare/precommit protocol, not CometBFT.

### B4. Ethereum EIP process — no formal vote; rough consensus + fork activation
EIP-1 defines the lifecycle Draft → Review → Last Call (typically 14 days)
→ Final, with editors as procedural gatekeepers, not approvers. Core EIPs
are decided on All Core Devs calls by rough consensus among client teams;
there is **no formal vote**. An EIP becomes Final when client teams have
implemented it and the network activates it at a planned fork block.
Sources: https://eips.ethereum.org/ (EIP index) and
https://ercs.ethereum.org/ERCS/eip-1 (EIP-1 text).
Contrast with PFTL: PFTL activation is also height-based and also has no
token-holder vote, but PFTL requires cryptographic quorum signatures on
each change (a hard gate), whereas Ethereum relies on social consensus +
client adoption with no on-chain authorization at all.

## 7. Gaps (checkable facts, per area)

### Validator-set changes
- G-V1. No public registration path exists: the identity-receipt flow
  and ratification client are specified but unimplemented (C4 open); no
  qualifying frozen genesis round is claimed to exist
  (`docs/runbooks/public-operator-runbook.md:291`). A new validator cannot
  join by running a command today.
- G-V2. The initial transition proposer is the Foundation-operated
  pipeline — "an availability and censorship dependency, not a validation
  authority, with a recorded follow-on milestone to remove it"
  (`docs/runbooks/public-operator-runbook.md:285`).
- G-V3. No dissent channel: certificates record only `accept: true`
  votes; a validator can only withhold a signature, not register a
  recorded "no" (`crates/consensus_cobalt/src/trust_graph_governance.rs:1193`,
  `crates/consensus_cobalt/src/dabc_registry.rs:1458`).
- G-V4. A pending registry update cannot be cancelled and blocks all
  further registry changes until its height (runbook; receipt codes
  `validator_registry_update_pending` / `validator_registry_update_cannot_activate`).
  This holds once `governance_bft_quorum_v1` is active
  (`crates/node/src/execution_actions.rs:1341-1343`); before the
  activation height the restriction does not apply.
- G-V5. `GovernanceState::apply` clears `active_validators` on a
  validator-set amendment (`crates/types/src/shielded_bridge_governance.rs:1595`)
  — the in-state list is not the source of truth after a change; any
  consumer reading `active_validators` instead of the registry file sees an
  empty list. (Design choice, flagged as a sharp edge, not a bug.)

### Quorum rules
- G-Q1. Before `governance_bft_quorum_v1_activation_height`, a verifying
  node accepts any declared quorum — a single validator could sign an
  amendment declaring quorum 1 (runbook). The protection before H is
  social (draft unanimously), not cryptographic.
- G-Q2. The BFT-quorum gate is itself activated by governance, so the
  network must cross a unanimous-then-threshold bootstrap: the activation
  amendment had to be drafted with quorum 6 (runbook).
- G-Q3. Old releases fork: a node that has not upgraded accepts a
  below-quorum governance batch after H and forks at the first such batch
  (runbook). There is no in-protocol version gate that refuses the old
  release before H.
- G-Q4. No minimum-deposit, spam-resistance, or rate-limit on governance
  proposals was found in the code (harness: 0 hits for deposit /
  rate-limit / spam patterns in the governance files). Any validator
  can draft amendments; the only cost is coordination. (Contrast B2's
  deposit + burn.)
- G-Q5. Solana exit first-release decisions are unanimous — a single
  validator can block a Solana exit decision indefinitely
  (`crates/types/src/solana_exit.rs:201-212`).

### Upgrade / activation paths
- G-U1. No sustained-support window: an amendment activates at a fixed
  height as soon as the quorum signs; unlike B1 (XRPL) there is no
  two-week hold to let operators upgrade or object. The delays are the
  optional `veto_until_height` — a height, not a vote, and it is set by
  the drafter, not by the network — and the amendment's own activation
  height, which must be strictly after the amendment block
  (`crates/node/src/execution_actions.rs:2843-2849`).
- G-U2. One-way kinds cannot be rolled back: earliest-committed-height
  wins; there is no general amendment-repeal mechanism (see §3.3).
- G-U3. The `veto_until_height` mechanism has no defined veto *actor*:
  the code refuses an amendment inside its veto window, but no code path
  lets any party *cast* a veto — the harness classifies all 72
  `veto_until_height` occurrences in non-test code (struct field 9,
  initializer 12, record/serialization field 10, lifecycle check 2,
  error-format use 3, supersession/rollback check 3, CLI drafting flag
  12, value pass-through 20, rejection check 1; 0 unclassified) and
  none is a vote-casting path. The window is a delay the drafter sets,
  not a vote the network takes.
- G-U4. The deterministic governance agent (DGA) is evaluation apparatus,
  not live governance: its records are dry-run records, refused in
  governance batches from H on (runbook); the verifiable-constitution
  lane's live decisions are "no-live-effect" by design
  (`docs/governance/verifiable-constitution.md:29`).

### Key rotation
- G-K1. No automatic compromise detection or rotation trigger; rotation
  is manual and operator-driven (§4).
- G-K2. No standalone revocation list: the only way to kill a key is a
  registry update (`suspend` / `rotate_key`) that must itself reach quorum
  — a compromised validator's key remains valid until the quorum acts,
  and the compromised key is itself a member of the authorizing set.
- G-K3. The emergency rotation runbook's rehearsal reports are archived
  outside the repository (`docs/validators/emergency-key-rotation.md`:
  "archived outside this repository") — rehearsal evidence is not in the
  pinned source.

### Emergency procedures
- G-E1. No chain-wide halt / emergency-stop / circuit-breaker in code
  (harness: 0 hits for `chain_halt`, `halt_chain`, `emergency_stop`,
  `emergency-stop` across the three governance crates, excluding
  tests). Emergency response is limited to two subsystem pauses, the PQ
  exit freeze, lane-cap zero, and registry `suspend`.
- G-E2. The PQ exit freeze is hard-capped at ~7 days (604,800 blocks);
  a longer freeze requires a fresh amendment each time — by design, but
  it means sustained-exit-freeze scenarios need repeated quorum rounds.
- G-E3. Permanent quorum loss has no recovery path except a successor
  testnet (`docs/runbooks/public-operator-runbook.md:269-272`).

## 8. Security-relevant failure modes (from the code)

- F1. **Pre-activation quorum-1 amendment.** Before H, any declared
  quorum is accepted; a single compromised validator key could sign an
  amendment declaring quorum 1 (runbook). Severity: critical *before H*,
  mitigated after H — conditional on H being set and all nodes upgraded.
- F2. **Stale-release fork.** An un-upgraded node accepts below-quorum
  governance after H and forks (runbook). Severity: high for liveness
  during the upgrade window.
- F3. **Uncancellable pending registry update.** A wrong or hostile
  registry update, once admitted, blocks all registry changes (including
  key rotation and suspension) until its activation height — up to
  100,000 blocks (runbook; receipt codes
  `validator_registry_update_pending`, `validator_registry_update_cannot_activate`).
  This holds once `governance_bft_quorum_v1` is active
  (`crates/node/src/execution_actions.rs:1341-1343`); before the
  activation height the restriction does not apply.
  Severity: high; the window is bounded but long.
- F4. **Compromised key in the authorizing set.** A compromised validator
  key stays valid until a quorum-gated registry update suspends/rotates
  it, and the compromised key counts toward that quorum (§4, G-K2).
  Severity: medium-high; mitigated by the suspend op and subsystem pauses,
  not eliminated.
- F5. **Unanimous Solana-exit decisions (first release).** One validator
  can veto a Solana exit decision by withholding its signature
  (`crates/types/src/solana_exit.rs:201-212`). Severity: medium; affects
  exit liveness, not safety.
- F6. **Foundation-operated transition proposer.** The initial transition
  proposer is a central availability/censorship dependency (runbook);
  follow-on milestone to remove it is recorded but open. Severity:
  medium (availability/censorship, not validation authority).
- F7. **Supersession/rollback verification bug (fixed in #489).**
  Before commit `39fcd379`, `verify_governance` /
  `verify_governance_amendment_replay_bundle` computed wrong expected
  previous values for 4 one-way kinds on 2nd+ amendments and 11
  earliest-wins kinds on 3rd amendments/rollbacks — verification could
  reject valid history or (worse) accept inconsistent replay. Fixed at the
  pin by replaying GovernanceState; the fix is in the pinned commit, so
  the pack verifies it (5 replay call sites, 0 shortcut hits) rather
  than re-reporting it as live. Only two of the five call sites are
  replay-based supersession/rollback expectation sites
  (`crates/node/src/execution_actions.rs:3786, :3950`); the other three
  are a previous-value lookup during application (:2933), an
  activation-record construction (:3452), and an activation-record
  verification (:3702). Severity: historical (fixed), included
  for completeness.

## 9. Unverified / not found

- U1. Whether the live devnet has actually set
  `governance_bft_quorum_v1_activation_height` (and to what height): no
  live genesis JSON exists in the repo (`devnet/configs/` contains only
  `.gitkeep`); the validator-registry doc says the BFT rule applies "on
  `main` since #386", which implies the gate is set on main, but the
  height value itself is not verifiable from the pinned source.
- U2. The current live validator set identities/keys: not in the repo
  (registry files live in node data dirs). The count (6) is from docs and
  runbook examples, not from a live registry read.
- U3. Whether any registry update / key rotation has ever executed on the
  live devnet: not verifiable from the repo (would need chain data).
- U4. The earliest-wins kind list: the #489 commit message asserts
  eleven; the harness enumerates all three sources (doc comments 7,
  replay-test table 16, commit message 11) and records the mismatch
  rather than trusting any one count. The one-way list is likewise
  enumerated from two label placements (const docs 4, accessor docs 8).
  No single enumeration function exists in the code.
- U5. `docs/runbooks/validator-emergency-key-rotation.md` is referenced by
  `docs/validators/emergency-key-rotation.md` but its contents were not
  re-read line by line for this report (existence confirmed via the
  reference; the procedure summary above follows the validators doc).
- U6. Cobalt (DABC/MVBA) ratification internals: the trust-graph
  transition checker is the stronger target path, but the implemented
  signature boundary is the old-rule registry (validator-registry doc);
  this report inventories the implemented boundary, not the Cobalt
  protocol's full safety argument.
- U7. No on-chain governance participation by non-validators (token
  holders, users) was found anywhere in the code — the absence is stated
  as a finding (G-V3, §1.3), based on searching `crates/node/src/governance.rs`,
  `crates/consensus_cobalt/src/trust_graph_governance.rs`, and
  `crates/types/src/shielded_bridge_governance.rs` for vote/tally/proposal
  mechanisms outside validator signatures; the harness confirms 0
  `tally` hits and 0 `accept: false` in the governance code.

## Sources

Pinned source: postfiatorg/postfiatl1v2 @ ee0d559 (local checkout,
verified by the harness reading `.git/HEAD` as plain text; the harness
never runs git). Key files: `crates/node/src/governance.rs`,
`crates/node/src/execution_actions.rs`,
`crates/node/src/cobalt_handoff.rs`,
`crates/consensus_cobalt/src/core_types.rs`,
`crates/consensus_cobalt/src/trust_graph_governance.rs`,
`crates/consensus_cobalt/src/dabc_registry.rs`,
`crates/consensus_cobalt/src/internal_validation.rs`,
`crates/consensus_cobalt/src/validator_admission_policy.rs`,
`crates/ordering_fast/src/lib.rs`,
`crates/types/src/core_chain.rs`,
`crates/types/src/shielded_bridge_governance.rs`,
`crates/types/src/external_lane_types.rs`,
`crates/types/src/solana_exit.rs`,
`docs/architecture/finality.md`,
`docs/governance/validator-registry.md`,
`docs/governance/verifiable-constitution.md`,
`docs/runbooks/governance-bft-quorum-v1-activation.md`,
`docs/runbooks/public-operator-runbook.md`,
`docs/validators/emergency-key-rotation.md`,
`docs/validators/overview.md`,
`docs/status/master-state.md`.

External baselines (verified live 2026-12-04):
XRPL amendments — https://www.xrpl.build/docs/concepts/networks-and-servers/amendments;
Cosmos Hub governance process — https://docs.cosmos.network/hub/latest/governance/process;
Cosmos SDK x/gov — https://docs.cosmos.network/sdk/v0.50/build/modules/gov/README;
CometBFT expected behavior — https://docs.cosmos.network/cometbft/latest/spec/abci/CometBFTs-expected-behavior;
Ethereum EIPs — https://eips.ethereum.org/ and EIP-1 text at https://ercs.ethereum.org/ERCS/eip-1.

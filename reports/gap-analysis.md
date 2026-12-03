# Gap Analysis

Gaps between PFTL governance at the pinned source (postfiatl1v2 @
`ee0d559`) and published chain-governance practice. Every gap is a
checkable fact located by the harness (`audit/run_audit.py`) or a
stated absence the harness measured (0 hits). Baselines: XRPL
amendments, Cosmos SDK x/gov, CometBFT, Ethereum EIP-1 — see
`research/research-report.md` section 6 and `CITATIONS.md`. Each
gap names its claim in `reports/claim-index.md` and its failure
mode in `reports/failure-modes.md` where one applies.

## 1. Validator-set changes

- **G-V1. No public registration path.** The identity-receipt flow
  and the ratification client are specified but not implemented
  (milestone C4 open, `docs/runbooks/public-operator-runbook.md:
  291`). A new validator cannot join by running a command today.
  Claim C24. Baseline contrast: Cosmos x/gov lets any account
  submit a proposal with a deposit; PFTL has no equivalent
  permissionless entry at all.
- **G-V2. Foundation-operated transition proposer.** The initial
  transition proposer is the Foundation-operated pipeline — "an
  availability and censorship dependency, not a validation
  authority, with a recorded follow-on milestone to remove it"
  (`docs/runbooks/public-operator-runbook.md:285`). Claim C36.
  Failure mode F6.
- **G-V3. No dissent channel.** Certificates record only `accept:
  true` votes; a validator can only withhold a signature, not
  register a recorded "no"
  (`crates/consensus_cobalt/src/trust_graph_governance.rs:1193`,
  `crates/consensus_cobalt/src/dabc_registry.rs:1458`). Claim C33.
  Baseline contrast: Cosmos x/gov records Yes / No / Abstain /
  NoWithVeto per voter; XRPL records each trusted validator's
  vote; PFTL records only acceptance.
- **G-V4. A pending registry update cannot be cancelled.** A wrong
  or hostile registry update, once admitted, blocks all registry
  changes (including key rotation and suspension) until its
  activation height — up to 100,000 blocks
  (`docs/status/master-state.md:166-172`; receipt codes
  `validator_registry_update_pending`,
  `validator_registry_update_cannot_activate`). This holds once
  `governance_bft_quorum_v1` is active
  (`crates/node/src/execution_actions.rs:1341-1343`); before the
  activation height the restriction does not apply. Claim C21.
  Failure mode F3.
- **G-V5. `GovernanceState::apply` clears `active_validators`.**
  On a validator-set amendment the in-state list is cleared
  (`crates/types/src/shielded_bridge_governance.rs:1595`) and the
  registry file becomes the source of truth. Any consumer reading
  `active_validators` instead of the registry file sees an empty
  list. Design choice, flagged as a sharp edge, not a bug. Claim
  C20.

## 2. Quorum rules

- **G-Q1. Pre-activation quorum-1.** Before
  `governance_bft_quorum_v1_activation_height`, a verifying node
  accepts any declared quorum — a single validator could sign an
  amendment declaring quorum 1
  (`docs/runbooks/governance-bft-quorum-v1-activation.md:12-13`).
  The protection before H is social (draft unanimously), not
  cryptographic. Claim C05. Failure mode F1.
- **G-Q2. The BFT-quorum gate is itself activated by governance.**
  The network must cross a unanimous-then-threshold bootstrap:
  the activation amendment had to be drafted with quorum 6
  (runbook). Claim C04.
- **G-Q3. Old releases fork.** A node that has not upgraded accepts
  a below-quorum governance batch after H and forks at the first
  such batch (runbook). There is no in-protocol version gate that
  refuses the old release before H. Failure mode F2.
- **G-Q4. No proposal deposit, spam resistance, or rate limit.** No
  minimum-deposit, spam-resistance, or rate-limit on governance
  proposals was found in the governance code (0 hits for
  deposit / rate-limit / spam patterns). Any validator can draft
  amendments; the only cost is coordination. Claim C35. Baseline
  contrast: Cosmos x/gov requires a 500 ATOM minimum deposit
  (14-day deposit period) and burns part of it on a vetoed
  proposal; XRPL requires sustained 80%+ support for two weeks.
- **G-Q5. Unanimous Solana-exit decisions (first release).** A
  single validator can block a Solana exit decision indefinitely
  by withholding its signature
  (`crates/types/src/solana_exit.rs:201-212`). Claim C04.
  Failure mode F5.

## 3. Upgrade / activation paths

- **G-U1. No sustained-support window.** An amendment activates at
  a fixed height as soon as the quorum signs; unlike XRPL (two
  weeks above 80%) there is no hold to let operators upgrade or
  object. The delays are the optional `veto_until_height` — a
  height, not a vote, and it is set by the drafter, not by the
  network — and the amendment's own activation height, which must
  be strictly after the amendment block
  (`crates/node/src/execution_actions.rs:2843-2849`). Claim C34.
- **G-U2. One-way kinds cannot be rolled back.** Earliest-committed-
  height wins; there is no general amendment-repeal mechanism.
  Disabling a passed feature requires a new amendment of a kind
  that supports it (or a pause kind where one exists). Claim C38.
- **G-U3. The veto has no veto actor.** The code refuses an
  amendment inside its veto window, but no code path lets any party
  *cast* a veto: all 72 `veto_until_height` occurrences in
  non-test code are a struct field (9), an initializer (12), a
  record/serialization field (10), a lifecycle check (2), an
  error-format use (3), a supersession/rollback check (3), a CLI
  drafting flag (12), a value pass-through (20), or the single
  rejection check (1) — 0 unclassified. The window is a delay the
  drafter sets, not a vote the network takes. Claim C34.
- **G-U4. The deterministic governance agent is evaluation
  apparatus, not live governance.** Its records are dry-run
  records, refused in governance batches from H on (runbook); the
  verifiable-constitution lane's live decisions are "no-live-effect"
  by design (`docs/governance/verifiable-constitution.md:29`).

## 4. Key rotation

- **G-K1. No automatic compromise detection or rotation trigger.**
  Rotation is manual and operator-driven. 0 hits for all six
  auto-rotation patterns (`auto-detect`, `auto_rotat`,
  `automatic key rotation`, `automatic rotation`, `compromise
  detection`, `detect_compromise`) in the governance crates.
  Claim C25. Failure mode F4.
- **G-K2. No standalone revocation list.** The only way to kill a
  key is a registry update (`suspend` / `rotate_key`) that must
  itself reach quorum — a compromised validator's key remains valid
  until the quorum acts, and the compromised key is itself a member
  of the authorizing set. Claim C25. Failure mode F4.
- **G-K3. Rehearsal evidence is outside the repo.** The emergency
  rotation runbook's rehearsal reports are archived outside the
  repository (`docs/validators/emergency-key-rotation.md`:
  "archived outside this repository"). Claim C46 (UNTESTABLE).

## 5. Emergency procedures

- **G-E1. No chain-wide halt.** No chain-wide halt /
  emergency-stop / circuit-breaker exists in code (0 hits for
  `chain_halt`, `halt_chain`, `emergency_stop`, `emergency-stop`
  across the three governance crates, excluding tests). Emergency
  response is limited to 2 subsystem pauses, the PQ exit freeze,
  lane-cap zero, and registry `suspend`. Claim C28.
- **G-E2. The PQ exit freeze is hard-capped at ~7 days.** 604,800
  blocks = 7.0 days at 1 s blocks. A longer freeze requires a fresh
  amendment each time — by design, but sustained-exit-freeze
  scenarios need repeated quorum rounds. Claim C30.
- **G-E3. Permanent quorum loss ends in a successor testnet.**
  "No override authority exists. Key loss without a replacement
  signature, proposer failure, or quorum degradation cannot lower
  thresholds or edit membership; permanent quorum loss ends in a
  declared halt state and a successor testnet, not an administrative
  fix" (`docs/runbooks/public-operator-runbook.md:269-272`). Claim
  C32.

## 6. Enumeration disagreements (recorded, not gaps in the code)

- **G-N1. Earliest-wins is enumerated three ways.** Per-kind doc
  comments list 7 earliest-wins kinds, the replay-test table
  classifies 16, and the #489 commit message asserts 11. No single
  enumeration function exists; the pack harness enumerates all
  three and records the mismatch rather than trusting any one
  count. Claim C09.
- **G-N2. One-way is labelled in two places that disagree.** The
  const doc comments mark 4 kinds one-way; the GovernanceState
  accessor docs mark 8; the #489 commit message names 4, all of
  which are in the accessor-doc set. Any consumer that reads only
  one label source gets a different one-way set. Claim C10.

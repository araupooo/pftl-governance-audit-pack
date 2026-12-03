# Failure Modes

Security-relevant failure modes of PFTL governance at the pinned
source (postfiatl1v2 @ `ee0d559`), each with its trigger, its
blast radius, the evidence for it, and its severity. Every mode is
grounded in a harness-measured fact or a located runbook
statement; severities are this pack's assessment, labelled as
such. Remediations are in `reports/remediation-guide.md`.

## F1 — Pre-activation quorum-1 amendment

- **Trigger:** before `governance_bft_quorum_v1_activation_height`
  is set, a single compromised validator key signs an amendment
  declaring quorum 1. A verifying node accepts any declared
  quorum (`docs/runbooks/governance-bft-quorum-v1-activation.md:
  12-13`).
- **Blast radius:** any governance change — validator set, crypto
  policy, authority mode, pause kinds — admitted on one signature.
- **Evidence:** claim C05; the runbook sentence is quoted in
  `research/research-report.md` section 2 ("Before `H` a node
  accepted any declared quorum, so one validator could sign an
  amendment that declared a quorum of 1") and the drafting-tool
  default is located by the harness
  (`outputs/results.json` `/quorum/all_of_quorum_line`).
- **Severity:** CRITICAL before H; mitigated after H — conditional
  on H being set and all nodes upgraded. Remediation R1.

## F2 — Stale-release fork

- **Trigger:** a node that has not upgraded accepts a below-quorum
  governance batch after H and forks at the first such batch
  (runbook). There is no in-protocol version gate that refuses the
  old release before H.
- **Blast radius:** chain split; the stale node follows a fork
  while the upgraded set follows the canonical chain.
- **Evidence:** claim C05 (pre-activation regime) and the runbook;
  gap G-Q3.
- **Severity:** HIGH for liveness during the upgrade window.
  Remediation R1.

## F3 — Uncancellable pending registry update

- **Trigger:** a wrong or hostile registry update is admitted.
  A pending update cannot be cancelled
  (`docs/status/master-state.md:166-172`); it blocks all further
  registry changes — including key rotation and suspension — until
  its activation height, up to 100,000 blocks. This holds once
  `governance_bft_quorum_v1` is active
  (`crates/node/src/execution_actions.rs:1341-1343`); before the
  activation height the restriction does not apply.
- **Blast radius:** the registry is frozen for the pending window;
  a compromised key cannot be suspended or rotated while a hostile
  update is pending.
- **Evidence:** claim C21; receipt codes
  `validator_registry_update_pending`,
  `validator_registry_update_cannot_activate`
  (`outputs/results.json` `/registry/receipt_code_lines`).
- **Severity:** HIGH; the window is bounded but long. Remediation
  R2.

## F4 — Compromised key in the authorizing set

- **Trigger:** a validator key is compromised and no rotation is
  staged. There is no automatic compromise detection and no
  automatic rotation trigger (0 hits for all six auto-rotation
  patterns in the governance crates); the only way to kill the key
  is a registry update (`suspend` / `rotate_key`) that must itself
  reach quorum — and the compromised key counts toward that quorum.
- **Blast radius:** the compromised key stays valid until the
  quorum acts; it can sign governance authorizations and consensus
  votes in the meantime, and can vote against its own suspension.
- **Evidence:** claim C25; gap G-K1, G-K2.
- **Severity:** MEDIUM-HIGH; mitigated by the suspend op and the
  subsystem pauses, not eliminated. Remediation R3.

## F5 — Unanimous Solana-exit decisions (first release)

- **Trigger:** a Solana exit decision is proposed in the first
  release. `decision_quorum` is unanimous
  (`crates/types/src/solana_exit.rs:201-212`): one validator can
  veto the decision by withholding its signature.
- **Blast radius:** exit liveness — a Solana withdrawal release
  can be blocked indefinitely by a single validator. Safety is
  not affected (no funds move without quorum).
- **Evidence:** claim C04; gap G-Q5.
- **Severity:** MEDIUM; affects exit liveness, not safety.
  Remediation R4.

## F6 — Foundation-operated transition proposer

- **Trigger:** the initial transition proposer is the
  Foundation-operated pipeline — "an availability and censorship
  dependency, not a validation authority, with a recorded
  follow-on milestone to remove it"
  (`docs/runbooks/public-operator-runbook.md:285`).
- **Blast radius:** if the pipeline is down or censors, no
  authority transition can be proposed; validation itself is
  unaffected (the pipeline cannot forge validator signatures).
- **Evidence:** claim C36; gap G-V2.
- **Severity:** MEDIUM (availability/censorship, not validation
  authority). Remediation R5.

## F7 — Supersession/rollback verification bug (fixed in #489)

- **Trigger (historical):** before commit `39fcd379`,
  `verify_governance` /
  `verify_governance_amendment_replay_bundle` computed wrong
  expected previous values for 4 one-way kinds on 2nd-or-later
  amendments and 11 earliest-wins kinds on 3rd amendments or
  rollbacks after a non-improving 2nd amendment — verification
  could reject valid history or (worse) accept inconsistent
  replay.
- **Blast radius (historical):** incorrect verification of
  amendment history.
- **Evidence:** the fix is in the pinned commit — supersession /
  rollback verification replays GovernanceState through
  `governance_amendment_current_value` at 5 call sites
  (`crates/node/src/execution_actions.rs:2933, :3452, :3702,
  :3786, :3950`) — a previous-value lookup during application
  (:2933), an activation-record construction (:3452), an
  activation-record verification (:3702), and two replay-based
  supersession/rollback expectation sites (:3786, :3950) — and the
  duplicated shortcut list is absent (0 hits). Claim C37. The pack
  verifies the fix; it does not re-report it as live.
- **Severity:** HISTORICAL (fixed), included for completeness.
  Remediation R10 (verify, do not reintroduce).

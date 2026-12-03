# Severity-Ranked Remediation Guide

Remediations for PFTL governance, ranked by severity of the
failure each one addresses. Every remediation names the failure
mode it fixes (`reports/failure-modes.md`), the evidence for it
(claim + file:line), and what to measure after applying it. The
top remediation (R1) cites its justification as a commit-anchored
permalink, not prose file:line notation.

## R1 — SEVERITY: CRITICAL — Set the BFT-quorum activation height and upgrade every node past it before any live amendment

- **Fixes:** F1 (pre-activation quorum-1 amendment), F2
  (stale-release fork).
- **Action:** set `governance_bft_quorum_v1_activation_height` to a
  height in the near future, publish the height and the upgrade
  deadline to every validator operator, and confirm every node has
  upgraded before the height passes. Do not admit any governance
  amendment (other than the activation amendment itself, drafted
  unanimously) before H. Treat any amendment admitted before H as
  suspect and re-verify it after H.
- **Evidence:** claim C05 (pre-activation any-declared-quorum),
  claim C04 (the BFT quorum after activation). Justification:
  [runbook, "Before `H` a node accepted any declared quorum, so
  one validator could sign an amendment that declared a quorum of
  1"](https://github.com/postfiatorg/postfiatl1v2/blob/ee0d5592afcc2d0ccf202d84873526342c3700e0/docs/runbooks/governance-bft-quorum-v1-activation.md#L12-L13).
- **Measure after:** the live `governance_bft_quorum_v1_activation_
  height` value (currently UNTESTABLE — claim C43, no live genesis
  JSON in the repo); the fraction of validators on a release that
  enforces the BFT quorum; zero governance batches admitted below
  quorum after H.

## R2 — SEVERITY: HIGH — Make a pending registry update cancellable or bound the pending window

- **Fixes:** F3 (uncancellable pending registry update).
- **Action:** add a cancellation path for a pending registry update
  (a superseding update, or an explicit cancel signed by the same
  quorum that admitted it), or cap the pending window well below
  100,000 blocks. Until then, treat every registry update as
  irreversible once admitted: review the full payload (roots,
  validator lists, operation, activation height) before signing,
  and never sign a registry update whose activation height is far
  in the future.
- **Evidence:** claim C21 (one-pending + 100,000-block + cannot be
  cancelled, `docs/status/master-state.md:166-172`); receipt codes
  `validator_registry_update_pending`,
  `validator_registry_update_cannot_activate`
  (`crates/node/src/execution_actions.rs:1716, :1725`).
- **Measure after:** the maximum pending window in blocks; the
  number of registry updates cancelled or superseded; time from
  a bad admission to a corrected registry.

## R3 — SEVERITY: HIGH — Pre-stage key-rotation evidence and add a fast suspension path for compromised keys

- **Fixes:** F4 (compromised key in the authorizing set).
- **Action:** for every validator, pre-stage rotation evidence
  (new key generated, old/new key binding prepared, operator
  manifest drafted) so a compromise triggers a signed registry
  update within minutes, not a fresh key ceremony. Add a
  low-friction emergency suspension that a quorum can sign without
  the full rotation payload, and rehearse it (the emergency
  rotation procedure exists as a document;
  `docs/validators/emergency-key-rotation.md`). Do not rely on
  automatic detection — none exists in the code.
- **Evidence:** claim C25 (no automatic detection/rotation, 0 hits
  for all six patterns), claim C26 (worked recovery example and
  emergency doc exist), claim C27 (key binding at signing).
- **Measure after:** time from compromise detection to a suspended
  key; time from detection to a rotated key; rehearsal frequency
  and whether rehearsal reports are retained in the repo (today
  they are archived outside it — claim C46).

## R4 — SEVERITY: MEDIUM — Remove the unanimous Solana-exit decision rule or add a timeout fallback

- **Fixes:** F5 (unanimous Solana-exit decisions).
- **Action:** move first-release Solana exit decisions from
  unanimous to the governance BFT quorum (floor(2n/3)+1), as the
  second release already does for CLOSE / PAID / MIN_WITHDRAWAL /
  REFUND, or add a timeout after which a decision escalates to the
  BFT quorum. Until then, treat any Solana exit as blockable by a
  single validator and plan exit timelines accordingly.
- **Evidence:** claim C04 (`decision_quorum`,
  `crates/types/src/solana_exit.rs:201-212`).
- **Measure after:** the quorum rule in force for each Solana exit
  decision kind; the longest a Solana exit decision has waited for
  unanimity.

## R5 — SEVERITY: MEDIUM — Remove the Foundation-operated transition proposer

- **Fixes:** F6 (Foundation-operated transition proposer).
- **Action:** complete the recorded follow-on milestone to remove
  the Foundation-operated pipeline as the initial transition
  proposer, replacing it with a validator-proposed transition or a
  rotation among validators. Until then, monitor the pipeline's
  availability and publish its uptime; a proposer outage must be
  visible, not silent.
- **Evidence:** claim C36 (`docs/runbooks/public-operator-runbook.
  md:285`).
- **Measure after:** whether the follow-on milestone is closed;
  pipeline uptime; time from a transition being ready to it being
  proposed.

## R6 — SEVERITY: MEDIUM — Add a proposal deposit or rate limit to governance drafting

- **Fixes:** none directly (hardening, not a failure mode) — it
  addresses gap G-Q4.
- **Action:** add a minimum deposit, a per-validator drafting rate
  limit, or both, to governance amendment drafting. Today any
  validator can draft amendments at zero cost (0 hits for deposit
  / rate-limit / spam patterns in the governance code). A deposit
  also gives the network a burnable stake to slash on a vetoed or
  spam proposal, as Cosmos x/gov does.
- **Evidence:** claim C35; baseline C40 (Cosmos x/gov 500 ATOM
  minimum deposit, 14-day deposit period).
- **Measure after:** the number of drafted amendments per validator
  per epoch; the deposit in force; spam amendments rejected.

## R7 — SEVERITY: MEDIUM — Add a sustained-support window before activation

- **Fixes:** none directly — it addresses gap G-U1.
- **Action:** require an amendment to hold its quorum for a
  sustained window (e.g. XRPL's two weeks above 80%) before its
  activation height, so operators have time to upgrade or object.
  Today an amendment activates at a fixed height as soon as the
  quorum signs; the delays are the optional
  `veto_until_height` — a height set by the drafter, not a vote —
  and the amendment's own activation height, which must be
  strictly after the amendment block.
- **Evidence:** claim C34 (veto has no veto actor); baseline C39
  (XRPL >80% sustained for two weeks).
- **Measure after:** the sustained-support window in force; the
  number of amendments whose activation was delayed by the window.

## R8 — SEVERITY: LOW — Give the veto a veto actor, or rename it a delay

- **Fixes:** none directly — it addresses gap G-U3.
- **Action:** either add a real veto mechanism (a recorded "no"
  that a quorum of validators can cast against an amendment inside
  its window) or rename `veto_until_height` to what it is — a
  drafter-set activation delay — so operators do not mistake it for
  a vote. Today all 72 occurrences are a field, an initializer, a
  copy, a check, a format use, or a drafting argument; no code path
  lets any party cast a veto.
- **Evidence:** claim C34 (72 occurrences classified, 0
  unclassified).
- **Measure after:** whether a veto-cast path exists in the code;
  whether the field is renamed.

## R9 — SEVERITY: LOW — Reconcile the one-way and earliest-wins enumerations

- **Fixes:** none directly — it addresses gaps G-N1 and G-N2.
- **Action:** put the one-way and earliest-wins classifications in
  one place (a single enumeration function or a single table) and
  make the #489 commit-message counts agree with it. Today
  earliest-wins is 7 (doc comments), 16 (replay-test table), and
  11 (commit message); one-way is 4 (const docs), 8 (accessor
  docs), and 4 (commit message, a different four from the const
  docs). Any consumer that reads only one source gets a different
  set.
- **Evidence:** claim C09 (earliest-wins 7 / 16 / 11), claim C10
  (one-way 4 / 8 / 4).
- **Measure after:** a single source of truth for both
  classifications; the three counts agree.

## R10 — SEVERITY: INFORMATIONAL — Keep the #489 fix in place; verify, do not reintroduce

- **Fixes:** F7 (supersession/rollback verification bug, fixed).
- **Action:** do not reintroduce a shortcut list for
  supersession/rollback verification. Any future change to
  `governance_amendment_current_value` or to the replay-test
  classification table must re-run the harness (all 63 checks) and
  the mutation tests (all 8 mutations detected); a change that
  drops the replay-call count below 5 or reintroduces the shortcut
  names must fail the pipeline.
- **Evidence:** claim C37 (5 replay call sites, 0 shortcut hits);
  claim C47 (all 63 checks PASSED, all 8 mutations DETECTED).
- **Measure after:** the replay-call count on every change; the
  mutation-test result on every change.

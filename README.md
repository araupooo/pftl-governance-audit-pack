# PFTL Consolidated Governance-Audit Evidence Pack

What are the governance rules of postfiatl1v2 — validator-set
changes, quorum rules, upgrade/activation paths, key rotation,
emergency procedures — and where are the gaps? This pack answers
with a reproducible, deterministic, stdlib-only harness that
locates every rule in the pinned source (postfiatl1v2 @ `ee0d559`,
"Add the 3 December handoff (#493)") and counts what the code
actually says, against published chain-governance baselines
(XRPL, Cosmos x/gov, CometBFT, Ethereum EIP-1).

Headline findings:

- **Before the BFT-quorum activation height, a verifying node
  accepts any declared quorum — one validator could sign an
  amendment declaring quorum 1** (the activation runbook's
  statement; the harness locates the drafting tool's unanimous
  default and the runbook text). The protection before H is
  social (draft unanimously), not cryptographic. The top
  remediation (R1) is to set the height and upgrade every node
  past it before any live amendment.
- **There is no on-chain vote of preference.** No vote tally
  mechanism exists in the governance code; certificates record
  only `accept: true` votes and no `accept: false` exists. A
  validator can only withhold a signature, not register a
  recorded "no".
- **The veto has no veto actor.** All 72 `veto_until_height`
  occurrences in non-test code are a struct field, an initializer,
  a record field, a lifecycle check, an error-format use, a
  supersession/rollback check, a CLI drafting flag, a value
  pass-through, or the single rejection check — no code path lets
  any party cast a veto. The window is a delay the drafter sets,
  not a vote the network takes.
- **No chain-wide halt exists in code.** The emergency toolkit is
  2 subsystem pauses, the PQ exit freeze (hard-capped at 604,800
  blocks = 7.0 days), lane-cap zero, and registry `suspend`.
  Permanent quorum loss ends in a successor testnet by design.
- **The #489 fix is in the pin and verified, not re-reported as
  live.** Supersession/rollback verification replays
  GovernanceState at 5 call sites and the duplicated shortcut list
  is absent. But two enumerations disagree and are recorded, not
  resolved: earliest-wins is 7 (doc comments), 16 (replay-test
  table), 11 (commit message); one-way is 4 (const docs), 8
  (accessor docs), 4 (commit message, a different four).

Pipeline: all 63 harness checks PASSED (0 failed, 0 skipped);
all 43 audit self-tests PASSED; all 8 mutation tests DETECTED.

## Contents

- `research/research-report.md` — research-first report: the
  validator-set, quorum, upgrade, rotation, and emergency
  findings, the four published baselines, the gaps, the failure
  modes, and the unverified items.
- `audit/` — the runnable pack:
  - `parameters.py` — expected values and the source inventory
    (24 files the harness reads).
  - `run_audit.py` — the governance audit harness (stdlib-only
    Python): 63 fail-closed checks against the pinned checkout.
    It reads the checkout as text and never runs git.
  - `selftest.py` — 43 deterministic self-tests of the harness's
    parsing and arithmetic.
- `outputs/` — unedited logs and results: `results.json`
  (deterministic), `inventory.txt` (deterministic),
  `provenance.json` (deterministic), `selftest.log`
  (deterministic), `audit.log` (deterministic),
  `run_all_console.txt`, `clean_reproduce.log`.
- `reports/` — `inventory.md` (counted inventory in prose),
  `gap-analysis.md` (22 gaps), `failure-modes.md` (7 failure
  modes), `remediation-guide.md` (10 severity-ranked
  remediations), `claim-index.md` (47 claims with
  machine-checked output pointers).
- `scripts/` — `run_all.sh` (full pipeline), `sync_narrative.py`
  (re-syncs the reports' numbers to the fresh outputs),
  `check_narrative.py` (validates the reports against the
  outputs), `check_claims.py` (resolves every claim-index
  pointer), `make_manifests.sh` / `verify_digests.sh` (SHA-256
  manifests), `mutation_tests.py` (8 mutations, all detected),
  `clean_reproduce.sh` (fresh-temp-copy reproducibility proof).

## Reproduce

```sh
bash scripts/run_all.sh          # full pipeline (needs a checkout at the pin)
bash scripts/clean_reproduce.sh  # fresh-copy proof
python3 scripts/mutation_tests.py
sh scripts/verify_digests.sh
```

The harness reads the pinned checkout from `GOV_SOURCE_DIR`, else
`.source/postfiatl1v2`, else `/tmp/pftl1v2`. Obtain the checkout
first (the operator or CI performs the clone; `run_all.sh` never
clones by itself):

```sh
git clone --filter=blob:none https://github.com/postfiatorg/postfiatl1v2.git .source/postfiatl1v2
git -C .source/postfiatl1v2 checkout ee0d5592afcc2d0ccf202d84873526342c3700e0
```

## Labels

MEASURED (located and counted by the harness in the pinned
source), COMPUTED-FROM-PUBLISHED (arithmetic on located formulas
and constants), SECONDARY (published baseline or runbook
statement, not re-measured here), UNTESTABLE (could not be
verified from the pinned source).
There is no UNVERIFIED label: statements whose primary-source
check was not completed are recorded as UNTESTABLE with the reason
stated.

In this pack: MEASURED — C01, C04, C06–C23, C25–C29, C33–C35,
C37, C47 (30 claims); COMPUTED-FROM-PUBLISHED — C03, C30, C31;
SECONDARY — C02, C05, C24, C32, C36, C38–C42 (10 claims);
UNTESTABLE — C43–C46 (4 claims).

## Post-quantum extension

`pq-extension/` extends this pack with a consolidated post-quantum
governance audit of postfiatl1v2 at the new pin
`3e0eeaffd1edcbb87d14749c0d1d11904a9c031c` ("CI: cancel a pull request's
superseded runs when a newer commit is pushed (#557)",
2026-12-06T01:50:00Z): governance parameter / upgrade / treasury /
key-holder controls, release-signing controls, live verification of
the published `v0.5.0-devnet2` release, rollback / downgrade
simulations, and a 15-criterion migration table. It re-verifies this
pack's inventory at the new pin (113 checks: 112 passed, 0 failed,
1 UNTESTABLE) and does not recreate it.

Principal finding: release signing is ML-DSA-65-only and governance
authorizations are ML-DSA-65-only — there is no hybrid Ed25519 +
ML-DSA-65 design and no firmware signing in the pinned source — so
the strongest supported design is ML-DSA-only, hardened
(independent release-key holders, HSM custody, a written 2-of-3
compromise procedure, an enforced minimum-compatibility comparison
plus a protocol-version non-regression policy, branch protection on
`main`); meanwhile the
protocol-version downgrade gap is still open, both compromise
procedures break at the quorum they need, and all three release keys
are held by one person.

See `pq-extension/README.md` for the extension and
`pq-extension/index.html` for the results page.

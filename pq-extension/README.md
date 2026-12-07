# PFTL Governance Audit — Post-Quantum Extension

Deterministic audit harness extending the baseline PFTL governance audit pack
with post-quantum control checks: governance parameter / upgrade / treasury /
key-holder controls, release-signing controls, live verification of the
published `v0.5.0-devnet2` release manifest against its keyset, rollback /
downgrade simulations, and a 15-criterion migration-criteria table.

## Pinned source

- Repository: `postfiatorg/postfiatl1v2`
- Commit: `3e0eeaffd1edcbb87d14749c0d1d11904a9c031c`
- Subject: "CI: cancel a pull request's superseded runs when a newer commit is
  pushed (#557)"
- Date: 2026-12-06T01:50:00Z

The harness verifies the pin three ways: it reads `.git/HEAD` as plain text,
checks the GitHub API commit record, and checks `git ls-remote` output. The
pin never rests on the API alone — the API check is marked UNTESTABLE when the
shared egress IP is rate-limited (HTTP 403), as it was during the reference
run; the HEAD and ls-remote checks passed. In the final run the API check
passed (fresh fetch; `outputs/raw/commit-api.json` — its internal sha,
message, date, and author fields agree with the pin).

## Reproduce

```sh
set -o pipefail
git clone https://github.com/postfiatorg/postfiatl1v2.git
cd postfiatl1v2
git checkout 3e0eeaffd1edcbb87d14749c0d1d11904a9c031c
cd /path/to/pq-extension
python3 -m venv .venv && .venv/bin/pip install "dilithium-py==1.5.1"
mkdir -p outputs-fresh/raw
git ls-remote https://github.com/postfiatorg/postfiatl1v2.git HEAD > outputs-fresh/raw/pinned-head-ls-remote.txt
.venv/bin/python harness/run_audit.py --require-live \
  --source-dir /path/to/postfiatl1v2 --out-dir outputs-fresh 2>&1 | tee outputs-fresh/run.log
harness_exit=${PIPESTATUS[0]}
(cd outputs-fresh && sha256sum run.log >> digests.sha256 && sha256sum -c digests.sha256)
echo "harness exit=$harness_exit"
```

Use a fresh output directory so no stale file from an earlier run
can survive alongside the new one. The harness reads the pinned
checkout as text only; it never runs any code from the checkout and
never invokes git inside it. `--skip-live` skips the network probes
and records them UNTESTABLE; `--require-live` fails the run if any
designated live/pin check is UNTESTABLE (CI uses it). The committed
`outputs/raw/pinned-head-ls-remote.txt` is a frozen capture from the
reference run — do not re-capture it when reproducing the committed
bundle. Exit 0 only if no check fails. NOTE: the published manifest's
validity window ends 2027-02-26T19:32:37Z, so a run after that date
fails `live/validity-window` — the recorded manifest has expired,
not the pack; the committed results are the historical evidence as
of the run date.

CI: `.github/workflows/pq-verify.yml` runs the same harness on a clean
`ubuntu-24.04` runner. GitHub only runs workflows from the repository root,
so at push time this file belongs at `.github/workflows/pq-verify.yml`, not
under `pq-extension/`.

## Reference run

`outputs/` holds the reference run (7 Dec 2026): **113 checks — 112 passed,
0 failed, 1 UNTESTABLE** (exit 0). `digests.sha256` lists full 64-character
SHA-256 values for every output file, including `run.log`. The 78 MB node
binary is not committed; only its hash is recorded.

Measured live (fresh, this run — not copied from any earlier figure):
ML-DSA-65 verify mean **24,313.9 µs** over 200 runs (two sequential
verifies ≈ 48.63 ms — an estimate, not an observed quorum
operation); keygen mean 19,515.7 µs, sign mean 84,723.8 µs (20 runs each).
Published manifest signatures verify for both `release-lead-1` and
`independent-builder-2`; the binary hashes to
`318a18b32195913e3b8ef477b4a30aa1043fe31ae6ad75bcf41224fb7c418e89`
(78,323,408 bytes), matching the manifest and SHA256SUMS.

The 1 UNTESTABLE check is `mig/M-3` (FIPS 204 status is a standards fact, not present in the pinned tree). An earlier reference run had 3 UNTESTABLE (`pin/api` and `live/release-meta` — the GitHub API was rate-limited from the shared egress IP); the final run re-fetched both successfully. `outputs/raw/commit-api.json` was fetched fresh in the final run — its internal sha, message, date, and author fields agree with the pin.

## Principal finding

At the new pin the release path is ML-DSA-65-only and the governance
controls still carry the baseline's structural gaps: no chain-wide halt,
no vote tally, no accept:false vote, and a veto that no party can cast
(75 occurrences, 0 casting paths); the sequence gate refuses downgrades
but `min_compatible_protocol_version` is carried, never enforced, so a
higher-sequence release that lowers the protocol version is not stopped;
all three release keys are held by one person today, there is no
release-key compromise procedure, and main has no branch protection. The
baseline headline counts moved with the pin: kind constants 39 → 40
(new: `ASSET_ORCHARD_SOUND_CIRCUITS_V1`), handled kinds 32 → 33,
replay-test table 33 → 34 rows, earliest-wins table 16 → 17, veto 72 → 75,
after-block rule sites 14 → 15. The earliest-wins count mismatch persists
(doc 8 / table 17 / commit message 11) and the one-way count mismatch
persists (const docs 5 / accessor docs 9 / commit message 4).

## Related

- Baseline audit pack: https://github.com/araupooo/pftl-governance-audit-pack
- Release-signing evidence pack: https://github.com/araupooo/pftl-release-signing-evidence-pack

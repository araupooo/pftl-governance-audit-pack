# Findings memo — PFTL post-quantum governance audit (extension)

**Pinned source:** `postfiatorg/postfiatl1v2` @
`3e0eeaffd1edcbb87d14749c0d1d11904a9c031c` ("CI: cancel a pull request's
superseded runs when a newer commit is pushed (#557)",
2026-12-06T01:50:00Z). **Harness:** `pq-extension/harness/run_audit.py`,
reference run 7 Dec 2026 — **113 checks: 112 passed, 0 failed,
1 UNTESTABLE** (exit 0). **Published release probed:**
`v0.5.0-devnet2` (sequence 3, git revision `9f04bf2a…`, published
2026-11-28T19:36:29Z — older than the pinned HEAD; recorded, not an
error). Every line citation below was verified with `grep -n` on a
local checkout of the pinned commit, or is a harness measurement from
`outputs/results.json` / `outputs/run.log`. Labels: [FAKTA] = sourced
from the pinned tree or a named primary source, with file:line.
[ESTIMASI] = a modelled/reported number, never a measured fact.
[ANALISIS] = interpretation of sourced facts. UNTESTABLE = could not
be verified from the available sources, with the reason stated.

## Principal recommendation

[ANALISIS] **Adopt ML-DSA-only, hardened — do not claim a
"hybrid Ed25519 + ML-DSA-65" governance or release-signing design:
no such design exists in the pinned source.** A hybrid is a design
change to be specified, implemented, and tested before it can be
claimed; the evidence supports the documented design, hardened, now.
Release signing is ML-DSA-65-only end to end (0 Ed25519 hits in the
three release-path files, no `ed25519` dependency, keyset rules
enforce ML-DSA-65), and governance authorizations are ML-DSA-65-only
(the crypto provider refuses Ed25519 as a scheme). There is no
firmware artifact and no firmware signing path at all (1 incidental
mention tree-wide). The strongest supported design is the documented
one, hardened:

1. genuinely independent holders for the three release-signer roles
   (today one person holds all three keys);
2. HSM custody for release keys;
3. a written, rehearsed release-key compromise procedure covering
   2-of-3 compromise (today none exists);
4. an enforced `min_compatible_protocol_version` comparison in the
   upgrade path, plus a protocol-version non-regression policy (a
   candidate whose own protocol version is lower than the installed
   binary's must be refused even if its sequence is higher;
   minimum-compatibility enforcement alone does not establish that)
   (today the field is carried, never enforced);
5. branch protection on `main` (today a pull request can be merged by
   its author without review);
6. set the BFT-quorum activation height and upgrade every node past
   it before any live amendment (baseline R1, carried over — before
   that height a verifying node accepts any declared quorum).

The evidence for each criterion is in the migration table below
(M-1…M-15). Every criterion that currently fails (M-5, M-7, M-9,
M-10, M-11, M-15) fails identically under a hybrid, while a hybrid
adds a second scheme's implementation and key-management surface
(M-4) without fixing any of them, and the only criterion where a
hybrid helps (M-3, hedging future ML-DSA cryptanalysis) is
untestable from the pinned source. The prior hybrid pack's
recommendation (build a hybrid) is a design proposal for what should
be built, not a description of what exists; this audit assesses what
exists.

## What the harness measured

[FAKTA] Baseline carry, re-counted at the new pin: 40
`GOVERNANCE_KIND_*` constants (was 39), 33 handled by
`governance_amendment_current_value` (was 32), 7 with no arm (same
names), replay-test table 34 rows (17 EarliestWins / 13 LastWins /
3 LastWinsBinary / 1 LastWinsPqFamily), veto 75 occurrences (was 72;
+3 initializers, 0 unclassified), after-block rule at 15 sites (was
14). Between the baseline pin and this pin, the pin-to-pin inventory
comparison found one new kind,
`GOVERNANCE_KIND_ASSET_ORCHARD_SOUND_CIRCUITS_V1_ACTIVATION_HEIGHT`,
which moved every enumeration by exactly one. (The comparison is in
the research mapping; the harness checks inventory the new pin only
— they do not compare both revisions.)

[FAKTA] Live probes of the published release: the `v0.5.0-devnet2`
manifest verifies against its keyset — exactly 2 ML-DSA-65
signatures (`release-lead-1`, `independent-builder-2`), both under
keyset-pinned keys, threshold 2 met. The published x86_64 binary
matches the manifest: 78,323,408 bytes, SHA-256
`318a18b32195913e3b8ef477b4a30aa1043fe31ae6ad75bcf41224fb7c418e89`,
ELF x86-64, SHA256SUMS entry matches. All six negative cases fail as
they must (one signature, tampered artifact hash, replaced keyset
key, duplicate signature, expired manifest, wrong signing context).

[FAKTA] Timing, freshly measured by this run (not copied from any
earlier figure): ML-DSA-65 verify mean **24,313.9 µs** over 200 runs
(41 verifies/sec); keygen mean 19,515.7 µs, sign mean 84,723.8 µs
(20 runs each); two sequential verifications cost ≈ 48.63 ms (an
estimate, not an observed quorum operation). These supersede
the release-signing pack's figures (verify 14,185.6 µs, keygen
12,333.0 µs, sign 83,317.3 µs, 2-of-3 ≈ 28.37 ms) and this extension's
earlier runs — the reference run (verify 13,966.4 µs, keygen
11,704.4 µs, sign 91,092.5 µs, 2-of-3 ≈ 27.933 ms), the first final
run (verify 14,847.6 µs, keygen 11,907.2 µs, sign 77,785.6 µs, two
sequential verifies ≈ 29.70 ms), and the second final run (verify
14,484.9 µs, keygen 12,646.7 µs, sign 89,017.3 µs, two sequential
verifies ≈ 28.97 ms) — see "Conflicts" below. [ANALISIS] Verification cost is not the binding constraint:
the findings that matter are ceremonial (F-2, F-3, F-4), not
computational.

## Findings

### F-1 (HIGH) — Protocol-version downgrade is not stopped

[FAKTA] `min_compatible_protocol_version` is carried in the manifest
but never enforced: 5 occurrences in `release_upgrade.rs`
(`:192`, `:932`, `:988`, `:3637`, `:4656`), all field declarations,
struct-init copies, or test literals — no comparison against the
installed binary's protocol version anywhere in the file. The
sequence gate (`:2330-2369`) stops *older* releases (lower sequence
→ `release_downgrade`, exit 3; equal sequence + different id →
`release_sequence_conflict`; equal + same id → `up_to_date`), and
simulation S5 demonstrates that the documented sequence-only gate
cannot reject a protocol regression: a candidate with sequence 4 and
protocol version 0 (lower than installed 1) is accepted by the
documented gate. S5 is sequence-gate-only evidence: it models the
documented gate, not the full upgrade path. **Consequence:** a
newer-sequence release that speaks an older, weaker protocol passes
every located control. **Fix:** two comparisons in the upgrade path
plus tests: a minimum-compatibility comparison (the candidate's
`min_compatible_protocol_version` against the installed protocol)
and a protocol-version non-regression policy (refuse a candidate
whose own `protocol_version` is lower than the installed binary's,
whatever its sequence). Enforcing one does not establish the other.
(Release-signing F-4, carried over and re-verified at this pin.)

### F-2 (HIGH) — Both compromise procedures break at the quorum they need

[FAKTA] Release keys: no procedure exists — 0 `compromis` hits in
`docs/release-process.md`, `crates/node/src/release_upgrade.rs`, and
`docs/specs/validator-rpc-profiles-v1.md`. Rotation needs two
signers of the current keyset whose keys are still trusted
(`release_upgrade.rs:725-755`, context
`postfiat-l1-v2/release-keyset-rotation/v1`), so if 2 of 3 release
keys are compromised, the documented mechanism cannot produce a
trustworthy rotation — the new keyset would be signed with
compromised keys — and no fallback is documented. With one person
holding all three keys (F-3), "2 of 3 keys compromised" can be one
event: a compromise of that person's key material can destroy 2 of
3 keys at once (whether the three keys share one machine is not
established by the source — one holder is established, co-location
is not).

[FAKTA] Validator keys: a written procedure exists
(`docs/validators/emergency-key-rotation.md`) with a worked
suspend → rotate → reactivate example
(`crates/consensus_cobalt/examples/cobalt_key_compromise_recovery.rs`),
but the recovery is certified by the pre-change set's quorum
(floor(2n/3)+1 after activation; unanimous before), and there is no
override authority by design (runbook:307: "No override authority
exists"). With n=6, q=5: if 2 of 6 validator keys are compromised and
refuse to sign, only 4 signers remain — below quorum — so the
governance gate the recovery itself needs cannot pass, and the
documented fallback is "fail closed (keep old registry or suspend
validator)" — i.e. freeze, not recover. **Consequence:** a 2-of-6
validator-key compromise in which the compromised keys refuse to
sign or are unavailable is a liveness halt requiring the
successor-testnet path, not a recoverable incident; a 2-of-3
release-key compromise has no documented trustworthy recovery path
at all. **Fix:** a written release-key procedure including a
pre-signed emergency rotation or an out-of-band keyset bootstrap,
and a validator-recovery path that does not depend on the quorum the
compromise has destroyed.

### F-3 (HIGH) — The 2-of-3 release quorum is one person

[FAKTA] `docs/release-process.md:55-60`: "Post Fiat is one developer
today, and all three keys are held by that one person. The two
signatures on a devnet release therefore show that the release came
from the key holder and was not altered; they do not show that two
people checked it." **Consequence:** the threshold is a
tamper-evidence mechanism, not a separation-of-duties control. A
single point of compromise controls all three keys, and with F-2
there is no trustworthy rotation out of a compromise of that point.
**Fix:** independent holders for the release-lead, independent-builder,
and security-custodian roles (ideally different organisations).

### F-4 (HIGH) — No branch protection on `main`

[FAKTA] `docs/release-process.md:220-226`: a pull request can be
merged by its author without review. **Consequence:** the release
gates are procedural, not enforced by GitHub. A malicious or mistaken
merge into the tree the release is built from is not blocked by any
control the repo itself enforces — and a malicious merge can change
every control this audit measures. **Fix:** branch protection on
`main` (required review, no self-merge).

### F-5 (MEDIUM) — `halt_if_missed` is unenforced at runtime

[FAKTA] `halt_if_missed` is a manifest field validated at manifest
creation (`group_05.rs:3478-3484`: `activation_height` rollout sets
it true, `rolling` sets it false) and at manifest verification
(`release_upgrade.rs:1148-1169`), but no runtime enforcement site
was found: outside `release_upgrade.rs` (manifest
validation/reporting) and `group_05.rs` (manifest creation), the only
other occurrence in `crates/node/src` is a test fixture
(`crates/node/src/validator_top.rs:1639`). No node-startup code halts
a node that missed an activation height. **Consequence:** a node that
never runs `upgrade` keeps validating with its old binary; whether
the chain forks or the node falls behind depends on consensus
compatibility of the old binary, which no located control decides.
Marked UNTESTABLE for enforcement — not proven absent from every
code path (search covered `crates/node/src`; the upgrade path was not
executed).

### F-6 (MEDIUM) — Pre-activation quorum-1 gap is still open

[FAKTA] Before `governance_bft_quorum_v1_activation_height`, a
verifying node accepts any declared quorum: "Before `H` a node
accepted any quorum, so one validator could sign an amendment that
declared a quorum of 1"
(`docs/runbooks/governance-bft-quorum-v1-activation.md:12-13`). The
drafting default is unanimous (`EssentialSubsetConfig::all_of` sets
`quorum = validators.len()`, `core_types.rs:116-123`), but a
verifying node does not enforce it. The runbook states the first
activation is unanimous in practice ("six live validators must sign
it", `:92`). **Consequence:** before H, one validator could activate
a feature or height the rest of the network did not agree to, and
combined with F-5 (no forced upgrade) nodes on the old release and
nodes on the new amendment can diverge with no in-protocol mechanism
to reconcile them. **Fix (baseline R1, carried over):** set H and
upgrade every node past it before any live amendment.

### F-7 (MEDIUM) — No treasury control in PFTL governance

[FAKTA] 0 hits for `treasury` (case-insensitive) across
`crates/node/src`, `crates/types/src`, and
`crates/consensus_cobalt/src` (including tests), and no
`GOVERNANCE_KIND_*` names a treasury, fund, mint, or burn. No
on-chain governance action can move, mint, or burn treasury funds.
The treasury that exists lives in the ERC-20 token contracts: the
whole supply is minted once, in the
constructor, to a Gnosis Safe (`0x7424F4F4A620d37CFB54A4558a1Ec7f60b71A0CB`),
with 2 owners and threshold 2 (unanimous), no guard, no modules —
a test deployment record on Base Sepolia (chain 84532), not mainnet
(SECONDARY, from the deployment record). The token contract has no
privileged role (no owner, admin, pause, blacklist, hook, or upgrade
path), and the lock contract has no privileged role either — only
`release` lowers its balance. **Consequence:** treasury control is
entirely off-chain from PFTL governance. The 2-of-2 threshold is
stronger than the release 2-of-3 in one sense (two distinct owner
addresses are recorded — which does not establish distinct human
controllers) and weaker in another: 2-of-2 has no fault tolerance —
one lost owner key freezes the treasury — and no owner-replacement
procedure was located in the mapped files. The L1 chain cannot audit,
veto, or move these funds.

### F-8 (MEDIUM) — No release-key revocation; key storage at rest unconfirmed

[FAKTA] No release-key revocation list, no expiry-driven retirement,
and no per-key disable was located: 0 `revok` hits in
`release_upgrade.rs` and `release-process.md`. The only retirement
mechanism is a full keyset rotation (which replaces the whole
keyset) — and a rotation needs two trusted signers (F-2). A single
compromised release key cannot be individually revoked without
rotating the keyset. Generation itself is well-formed
(`release-key-create`, `group_05.rs:3394-3440`: `ml_dsa_65_keygen()`,
private half owner-only mode `0o600`, never printed, never
overwritten). HSM custody is a production-promotion requirement, not
part of this process (`release-process.md:43-45`), and no passphrase,
encryption, or HSM protection for release key files was found in the
mapped files — at-rest protection is unconfirmed, not disproven
(UNTESTABLE). The keyset is installed at
`/etc/postfiat/release-keyset.json`, mode 0644, root-owned
(`validator-rpc-profiles-v1.md:50`). **Consequence:** revocation is
the weak phase of the release-key lifecycle in both directions — no
per-key removal, and the whole-set replacement it requires depends on
the keys a compromise may have destroyed.

### F-9 (MEDIUM) — No vote of preference, no veto actor, no proposal cost

[FAKTA] There is no on-chain vote of preference: 0 `tally` hits in
the three governance files; certificates record only `accept: true`
votes (`dabc_registry.rs:1499`, `trust_graph_governance.rs:1238`) and
no `accept: false` exists. A validator can only withhold a signature,
not register a recorded "no". The `veto_until_height` mechanism has
no defined veto actor: all 75 occurrences in non-test code are a
struct field (9), an initializer (15), a record/serialization field
(10), a lifecycle check (2), an error-format use (3), a
supersession/rollback check (3), a CLI drafting flag (12), a value
pass-through (20), or the single rejection check (1) — 0
unclassified, no code path lets any party cast a veto. [FAKTA,
baseline-carried] No minimum-deposit, spam-resistance, or rate-limit
on governance proposals was found in the baseline governance code (0
hits); this harness does not re-measure it (no deposit check in this
run — see "Conflicts" below). **Consequence:** governance expresses
agreement only; dissent and veto are not recordable acts, and
proposals cost only coordination.

### F-10 (MEDIUM) — No chain-wide halt; the emergency toolkit is narrow

[FAKTA] 0 hits for `chain_halt`, `halt_chain`, `emergency_stop`,
`emergency-stop` across the three governance crates (excluding
tests). The emergency toolkit is unchanged: 2 subsystem pause kinds
(orchard pool, atomic swap,
`shielded_bridge_governance.rs:254-255`), the PQ exit freeze, lane-cap
zero, and registry `suspend` (`core_types.rs:1042`). The PQ exit
freeze is hard-capped at 604,800 blocks = 7.0 days at 1 s blocks
([ESTIMASI] on the 1 s block assumption; the cap itself is MEASURED),
requires the elevated floor(5n/6)+1 quorum (n=6 → 6, unanimous;
n=7 → 6), and is enforced by threshold and cap rejection receipts
(`execution_actions.rs:1427`, `:1437`). **Consequence:** there is no
way to stop the chain in an emergency; the strongest available
responses are per-subsystem pauses and a 7-day exit freeze. Permanent
quorum loss ends in a successor testnet by design (runbook:307-310).

### F-11 (LOW) — Enumeration mismatches persist

[FAKTA] Earliest-wins is enumerated three ways and they still
disagree: 8 (per-kind doc comments), 17 (replay-test table), 11 (#489
commit message). One-way is labelled in two places that also
disagree: 5 (const doc comments), 9 (accessor docs), 4 (commit
message, a different four). The four kinds named in the #489 commit
message are all marked one-way in the accessor docs. [ANALISIS] Both
disagreements are documentation hygiene, not a live safety defect —
but they are exactly the kind of ambiguity an auditor must not
resolve by fiat, and they moved by one with the new kind, so any
future kind addition will move them again. Recorded, not resolved.

### F-12 (LOW) — The "hybrid Ed25519 + ML-DSA-65 firmware" premise is unsupported

[FAKTA] Release signing is ML-DSA-65-only: 0 Ed25519 hits in
`release_upgrade.rs`, `crypto_provider/src/signature.rs`, and
`scripts/verify-release`; no `ed25519` dependency in
`crates/crypto_provider/Cargo.toml`; the algorithm constant is
`ML_DSA_65_ALGORITHM = "ML-DSA-65"` (`crypto_provider/src/lib.rs:25`);
the manifest context is `postfiat-l1-v2/release-manifest/v3`
(`release_upgrade.rs:25`); the first-install verifier requires
ML-DSA-65 (`scripts/verify-release:14, :43, :71`). No firmware
signing anywhere: exactly 1 `firmware` hit in the whole tree — a
benchmark machine's disk firmware version
(`benchmarks/state-engine/pfchk3-quiet-9950x/machine.txt:9`) — 0
files named `*firmware*`, 0 files named `*hybrid*`. Ed25519 does
exist in the tree (639 matching lines, text files, excluding `.git`
and binaries) but none of it is in any governance or release-signing
path; the only governance-adjacent use is the offline two-key
receipt (`validator_receipt.rs:9`, `:217–218`), which parses (:217)
and verifies (:218) a legacy Ed25519/secp256k1 old-master signature
to bind a new ML-DSA-65 key and explicitly "grants no admission". The crypto provider refuses
Ed25519 as a scheme (`signature/tests.rs:83`, `:152`); supported
schemes are ML-DSA-65/87 and SLH-DSA-256s. **Consequence:** any claim
that this release path is hybrid, or that firmware signing exists
here, is false at the pinned commit. The only real Ed25519 touchpoint
near governance is a *migration* artifact — a bridge from the old
identity world, not a hybrid signing design.

### F-13 (LOW) — The probed release predates the pin; the reference run's API fetch failed

[FAKTA] The published manifest's `git_revision` is
`9f04bf2a22c7b0e74ce927d20c91e9d18def6c16` (2026-11-28), older than the
pinned HEAD `3e0eeaff` (2026-12-06). The live probes therefore show a
published release conforms to the documented process and verifies
cryptographically; they do not execute the pinned commit's code.
[FAKTA] The GitHub Releases API fetch failed during the reference run
(`URLError`), and the pin's own API check failed then too
(`RemoteDisconnected`, marked UNTESTABLE); the final run re-fetched
both successfully (`outputs/raw/release-api.json` and
`outputs/raw/commit-api.json` are fresh — the commit record's
internal sha, message, date, and author fields agree with the pin).
The reference run's API record was carried over byte-identical from
an earlier run while the API was reachable; the final run no longer
depends on that carry-over.

## Migration criteria M-1…M-15

Status at the pinned commit. "Fails" means the criterion is not met
by the actual design; "scheme-independent" means a hybrid changes
nothing about it.

| # | Criterion | Status |
|---|---|---|
| M-1 | Release-path algorithm reality | ML-DSA-65-only established; hybrid and Ed25519-only not built |
| M-2 | Governance authorization algorithm | ML-DSA-65-only |
| M-3 | Quantum resistance of the signature layer | UNTESTABLE from pinned source; SECONDARY: ML-DSA-65 is FIPS 204, Ed25519 is classical (not quantum-resistant). A hybrid hedges ML-DSA cryptanalysis risk; Ed25519-only fails this criterion outright |
| M-4 | Implementation & audit surface | ML-DSA-only has one scheme, one keyset format, one context per operation; a hybrid adds a second scheme's manifest schema, keyset, and verification paths (no such code exists at this pin) |
| M-5 | Key-holder separation (release) | FAILS today under every design: one person holds all three release keys |
| M-6 | Key-holder separation (treasury) | 2 owners, threshold 2 (unanimous), Base Sepolia test deployment (SECONDARY); independent of the signing design |
| M-7 | Compromise recovery (release keys) | None under any design at this pin |
| M-8 | Compromise recovery (validator keys) | Procedure + worked example exist, but no override authority; 2-of-6 compromised keys can block the quorum the recovery itself needs |
| M-9 | Downgrade / rollback protection | Sequence gate enforced; protocol-version gate NOT enforced; pre-activation quorum-1 gap open |
| M-10 | Veto / vote expressiveness | No: 0 tally, no accept:false, veto has no actor (75 occurrences, 0 casting paths) |
| M-11 | Emergency authority | No halt; PQ freeze capped at 604,800 blocks / 7.0 days; 2 pauses + lane-cap zero + suspend |
| M-12 | Performance cost of verification | ML-DSA-65 verify mean 24,313.9 µs (measured this run, 200 runs); two sequential verifies ≈ 48.63 ms |
| M-13 | Legacy identity bridging | Only via the offline two-key receipt, which verifies a legacy Ed25519/secp256k1 old-master signature to bind a new ML-DSA-65 key; grants no admission |
| M-14 | Firmware signing | Vacuous: no firmware artifact and no firmware signing path exist at this pin (1 incidental mention) |
| M-15 | Branch / merge protection | No branch protection on main |

## Trade-offs and counterclaims

- **"ML-DSA-only is risky because ML-DSA is new."** ML-DSA is FIPS 204,
  a published NIST standard; the repo vendors NIST ACVP vectors and
  the FIPS 204 reference code. Standardisation and test vectors
  address implementation correctness; they do not eliminate
  algorithmic risk (future cryptanalysis is untestable here). The
  risks this audit *demonstrates* are operational — the ceremony
  around the algorithm (F-2, F-3, F-8) — not a measured algorithmic
  failure. A hybrid would add a second algorithm's implementation and
  key-management surface without fixing any of those.
- **"A hybrid would hedge against ML-DSA breaking."** True in
  principle, and the repo already carries ML-DSA-87 and SLH-DSA-256s
  names for other paths. But a hedge that exists nowhere in the
  release path cannot be claimed as a property of the release path. If
  a hybrid is wanted, it is a design change (new manifest schema
  version, dual signatures, dual keysets), not a description of the
  current one — and it should be specified, implemented, and tested
  before it is claimed.
- **"The single-developer quorum is fine for devnet."** Agreed — for
  devnet. The process doc itself says so. The finding matters because
  the same ceremony, unchanged, is the candidate for mainnet
  promotion, where the process doc already requires external review
  plus HSM custody. The gap is between the devnet ceremony and the
  mainnet bar, and it should be closed deliberately, not by drift.
- **"Sequence numbers are enough; protocol versions don't need a
  gate."** The sequence gate stops *older* releases. It does not stop
  a *newer* release that speaks an older, weaker protocol. The
  `min_compatible_protocol_version` field — present in the manifest
  schema and carried in the manifest — is the field that expresses the
  minimum compatible protocol version, but the evidence shows it is
  carried, not whether the upgrade path enforces it (F-1). Minimum-
  compatibility enforcement is also not the same as a
  protocol-version non-regression policy; the evidence establishes
  neither. Carrying the field without demonstrated enforcement risks
  operators assuming it is enforced.
- **"Verification cost argues against ML-DSA."** No: 24,313.9 µs per
  verify on the slow pure-Python stack, ≈ 48.63 ms for two sequential
  verifications (an estimate, not an observed quorum operation), is
  small in absolute terms, and the prior hybrid pack reports ~291 µs
  under OpenSSL EVP on a different stack (not directly comparable —
  no ordering claim is made from the comparison). The binding
  constraints are ceremonial, not computational.

## What would change this memo's recommendation

1. A manifest schema version with dual signatures and a second keyset
   (i.e. a real hybrid, implemented and tested) would make "hybrid" an
   accurate description.
2. Independent key holders for the three signer roles, plus HSM
   custody, would retire F-3 and the custody half of F-8 (at-rest
   protection unconfirmed); F-8's revocation gap needs a per-key
   revocation mechanism, which custody does not add.
3. A written, rehearsed compromise-response procedure covering 2-of-3
   release-key compromise would retire F-2 (release half).
4. An enforced minimum-compatibility comparison plus a
   protocol-version non-regression policy in the upgrade path would
   retire F-1.
5. Branch protection on `main` would retire F-4.
6. Setting the BFT-quorum activation height and upgrading every node
   past it would retire F-6 (and F-5's fork risk, once a runtime
   `halt_if_missed` enforcement exists).

## Untestable gaps (labelled, not papered over)

- **Live chain state.** Whether
  `governance_bft_quorum_v1_activation_height` is set on the live
  devnet and to what height; the live validator set identities/keys;
  whether any registry update or rotation ever executed on the live
  devnet. Reason: no live genesis JSON or registry in the repo
  (`devnet/configs/` contains only `.gitkeep` per the baseline pack);
  needs chain data.
- **Rehearsal evidence.** The emergency key-rotation rehearsal
  reports are archived outside the repository (stated in
  `docs/validators/emergency-key-rotation.md:34`). Whether a rehearsal
  actually ran, and with what result, cannot be verified from the
  pinned source.
- **`min_compatible_protocol_version` enforcement.** No comparison
  found in `release_upgrade.rs`; cannot be confirmed without executing
  the upgrade path. The upgrade path was not executed.
- **`halt_if_missed` runtime enforcement.** No enforcement site found
  outside manifest validation and a test fixture. Not proven absent
  everywhere (search covered `crates/node/src`).
- **Release-key storage at rest.** The `release-key-create`
  implementation was located (mode 0600, never overwrite) but
  passphrase/encryption/HSM protection for release key files was not
  found in the mapped files. Unconfirmed, not disproven.
- **Real key-compromise response.** Cannot be executed without real
  keys. The procedure's *design* is mapped (F-2); its execution is not
  tested.
- **Per-line diff of the veto-initializer +3.** The total moved 72 →
  75 (initializers 12 → 15) using the baseline harness's own counting
  method, but which three initializer lines are new was not
  determined: no `ee0d559` checkout is available in this workspace to
  diff against. The count change is measured; the identity of the new
  lines is not.
- **Firmware signing.** There is no firmware path in the tree, so there
  is nothing to test.
- **Deposit / rate-limit on proposals.** Carried over from the baseline
  pack (0 hits); not re-measured by this harness (see "Conflicts").

## Prior work

- **Baseline governance audit pack** (public repo):
  https://github.com/araupooo/pftl-governance-audit-pack — HEAD
  `664e89bc9a1653137f6aceb32d972928aa565084` (verified via `git
  rev-parse HEAD` in the local clone). Pinned source
  `postfiatl1v2 @ ee0d559` ("Add the 3 December handoff (#493)"),
  63 harness checks, 47 claims, covering validator-set, quorum,
  amendments, lifecycle, key rotation, emergency, no-vote, and the
  #489 fix. This extension re-verifies its inventory at the new pin
  `3e0eeaff` and does not recreate it; the changed counts are in
  "What the harness measured" above.
- **Release-signing evidence pack** (public repo):
  https://github.com/araupooo/pftl-release-signing-evidence-pack —
  HEAD `09864ffdfa1d13f0d040d89bcd8ecae8b84bbd7a` (recorded in the
  pack's push-sync record; an earlier sync at `ed3311ee…` covered the
  full pack including outputs). Same pin `3e0eeaff`. Its findings are
  reused here and re-verified where the harness re-measures them:
  ML-DSA-65-only release signing, no firmware signing, one person
  holding all three release keys, no release-key compromise
  procedure, protocol-version gate unverified, no branch protection.
  Its timing figures are superseded by this run's fresh measurements
  (see "Conflicts"). Its CI run:
  https://github.com/araupooo/pftl-release-signing-evidence-pack/actions/runs/47718018806
  (verify-pack #3, success).
- **Hybrid release-signing pack** (public repo):
  https://github.com/araupooo/pftl-hybrid-release-signing-evidence-pack
  — HEAD `2a141f4e397ffdabcce15ebbd2557fccc3ace0f7`. OpenSSL 3.5.9
  benchmarks (17 algorithms × 3 ops), a runnable hybrid Ed25519 +
  ML-DSA-65 manifest demo, a downgrade simulation, a key-compromise
  drill, a key-compromise playbook, and a claim-to-evidence index —
  against `postfiatd` (commit `0085a1ff`) and a *proposed* hybrid
  design. Its recommendation (build a hybrid) is a design proposal,
  not a description of what exists at `3e0eeaff`.
- **Earlier PQC assessment** (14 Nov 2026, public repo):
  https://github.com/araupooo/postfiat-release-signing-pqc-assessment
  — HEAD `aef7ab057c076dd745e26120f71bc7e598aa2324`.

**What is new here:** a consolidated audit of the *actual*
postfiatl1v2 governance and release-signing controls at a pinned
commit — parameter updates, upgrade authorization, treasury and
key-holder controls, emergency/rollback authority, key lifecycle,
compromise response, rollback protection, and downgrade attacks —
plus live verification of a published release and a 15-criterion
migration table. Nothing from the prior packs is recreated.

## Conflicts between the research mapping and the harness outputs

These are recorded exactly; neither side was silently picked. All
numbers in this memo and in `index.md` follow the harness outputs.

1. **Timing figures.** Five independent measurements of the same
   operations on the same stack: the release-signing pack's P8
   (verify 14,185.6 µs, keygen 12,333.0 µs, sign 83,317.3 µs, 2-of-3
   quorum ≈ 28.37 ms, 7 Dec 2026); this harness's reference run
   (verify 13,966.4 µs, keygen 11,704.4 µs, sign 91,092.5 µs, 2-of-3
   quorum ≈ 27.933 ms); this harness's first final run, after a
   one-line check-wording change and a clean re-run (verify
   14,847.6 µs (200 runs), keygen 11,907.2 µs, sign 77,785.6 µs
   (20 runs each), two sequential verifies ≈ 29.70 ms); this
   harness's second final run, after further harness fixes and a
   clean re-run (verify 14,484.9 µs (200 runs), keygen 12,646.7 µs,
   sign 89,017.3 µs (20 runs each), two sequential verifies
   ≈ 28.97 ms); and this harness's third final run, after further
   harness fixes and a clean re-run on a loaded VM (verify
   **24,313.9 µs** (200 runs), keygen **19,515.7 µs**, sign
   **84,723.8 µs** (20 runs each), two sequential verifies
   ≈ **48.63 ms**). The figures differ because they are independent
   measurements of a timing-sensitive operation, not because any is
   wrong; the latest re-measurement is the authoritative one for
   this pack, and the older figures appear in this pack only as
   labelled history (the supersede sentences and this note), never
   as current-run claims. The earlier runs' raw outputs are not
   retained in this bundle — their figures are recorded here with
   their sources (the release-signing pack's published figures;
   this harness's reference, first-final, and second-final runs).
2. **After-block site membership.** The research mapping (§3) names
   `execution_actions.rs:2713` (egress policy) among its 15
   after-block sites, but line 2713 reads "Asset-Orchard egress
   policy activation and records must take effect strictly after the
   amendment block" — different wording, not matched by the harness's
   exact pattern `"must be scheduled strictly after the amendment
   block"`. The harness's 15 sites instead include the format-string
   site at `:2827` (`"{rule} v2 activation must be scheduled strictly
   after the amendment block"`), which the research mapping does not
   name. The count agrees (15); the membership differs by one line.
   The union of the two lists is 16 distinct sites expressing the
   rule. This pack uses the harness list
   (2623, 2644, 2653, 2663, 2672, 2690, 2699, 2740, 2749, 2758, 2767,
   2827, 2838, 2848, 2857).
3. **Deposit / rate-limit on proposals.** The research mapping (§2)
   records the baseline's 0-hit finding as carried over, not
   re-grepped in this pass. The extension harness has no deposit
   check at all (0 hits for "deposit" in `outputs/results.json` and
   `outputs/run.log`). The finding is therefore baseline-carried,
   not re-measured by this pack — stated as such in F-9 and in the
   untestable gaps, and it has no claim row of its own in `index.md`.

## How to verify

- Reproduce: see `README.md` (clone, checkout `3e0eeaff…`, venv with
  `dilithium-py`, `python3 harness/run_audit.py --source-dir
  <checkout> --out-dir outputs`). Exit 0 only if no check fails.
- Every claim in `index.md` (Q-01…Q-54) carries a results.json
  JSON-pointer and/or a run.log line, plus the pinned source
  file:line. Digests for every output file (full 64-character
  SHA-256) are in `outputs/digests.sha256`; the 78 MB node binary is
  not committed — only its hash is recorded.

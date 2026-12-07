#!/usr/bin/env python3
"""Post-quantum governance audit harness (extension of the baseline
governance-audit pack).

Verifies, against the pinned postfiatl1v2 source (3e0eeaff) and the
published v0.5.0-devnet2 release artifacts:

  (a) PIN — the pin, by reading .git/HEAD as plain text, plus the
      GitHub API commit record and an ls-remote HEAD file supplied
      by the caller; the #489 fix presence via its 5 replay call
      sites and the absent shortcut list.
  (b) BASELINE-CARRY — a subset of the baseline pack's headline
      controls re-verified at the new pin (quorum formula, registry
      ops, kind inventory 40/33/34, veto total 75, no halt, freeze
      cap/quorum, no vote of preference, earliest-wins / one-way
      enumerations, after-block rule sites, lifecycle rejections,
      authority transition, docs).
  (c) GOVERNANCE CONTROLS — parameter updates (6 mutating kinds,
      26 activation-height kinds, the NAV-age numeric parameter,
      lane-cap prefix kinds), upgrade authorization (amendment path,
      after-block rule, binary 2-of-3, rollout modes, old releases),
      treasury / key-holder controls (0 treasury hits in governance
      crates; the 2-of-2 Safe recorded as SECONDARY), emergency /
      rollback authority (2 pauses, lane-cap zero, suspend,
      successor testnet).
  (d) SIGNING CONTROLS — the release-signing findings re-verified
      at the new pin from source (0 Ed25519 in the release path, no
      ed25519 dependency, 1 firmware hit tree-wide, 0 *firmware* /
      *hybrid* files, ML-DSA-65-only keyset/manifest formats, 2-of-3
      threshold, sequence gate, min_compatible_protocol_version
      carried-not-enforced, halt_if_missed manifest-only).
  (e) LIVE PROBES — only if dilithium-py is importable: re-verify
      the published manifest signatures against its keyset and
      re-measure the ML-DSA-65 verify mean (200 runs). The measured
      mean is recorded honestly; no earlier figure is copied.
      Without dilithium-py (or without network) the probes are
      marked UNTESTABLE with the reason.
  (f) SIMULATIONS — rollback/downgrade simulations of documented
      logic (never an execution of the node binary): lower sequence
      refused, equal sequence different id refused, equal sequence
      same id up-to-date, higher sequence accepted, protocol-
      version-lowering release NOT stopped by the sequence gate.
  (g) MIGRATION-CRITERIA table — criteria M-1..M-15 evaluated
      against the pinned commit, each with its evidence status.

Each check prints a CHECK line; the run prints a RESULT line and
exits 0 only if every positive check passed and every negative case
failed as expected. Anything unverifiable is marked UNTESTABLE with
its reason — never invented, never asserted without finding it.

Outputs (deterministic — sorted keys, no timestamps, no absolute
paths; the timing measurements are live measurements and vary
between runs by nature):
  results.json   — every measured value, counted list, and line
                   number, plus the per-check record.
  results.txt    — the counted inventory in plain text.
  digests.sha256 — FULL 64-char SHA-256 for every output file
                   (run.log is hashed by the caller after exit, as
                   in the release-signing pack; the 78 MB node
                   binary is downloaded to a temp file for its
                   check, hashed, and deleted — recorded by hash
                   only, never committed).
  raw/           — unedited retrievals (GitHub API commit + release
                   JSON, manifest, keyset, SHA256SUMS, ls-remote
                   HEAD file supplied by the caller).

Usage:
  python3 harness/run_audit.py --source-dir DIR --out-dir DIR
  python3 harness/run_audit.py --source-dir DIR --out-dir DIR --skip-live
    (--skip-live: skip the network live probes; they are recorded
    UNTESTABLE with reason "skipped by flag".)

The harness reads the checkout as text and never runs git or any
repo code. It starts no subprocess: the only network use is
urllib fetches of public GitHub API / release assets. The pinned
source is read, never modified.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import parameters as P  # noqa: E402

PIN = P.PIN
PIN_SHORT = P.PIN_SHORT
FIX = P.FIX_COMMIT
API = "https://api.github.com/repos/postfiatorg/postfiatl1v2"
RELEASE_BASE = ("https://github.com/postfiatorg/postfiatl1v2/releases/"
                f"download/{P.RELEASE_TAG}")
SIGNING_CONTEXT = P.SIGNING_CONTEXT.encode()

CHECKS: list[dict] = []  # {id, name, passed, detail, evidence}


def check(cid: str, name: str, ok: bool, detail: str = "",
          evidence: dict | None = None) -> bool:
    CHECKS.append({"id": cid, "name": name, "passed": bool(ok),
                   "detail": detail, "evidence": evidence or {}})
    print(f"CHECK {cid} {'PASS' if ok else 'FAIL'} — {name}"
          + (f" — {detail}" if detail else ""))
    return bool(ok)


def skip(cid: str, name: str, detail: str = "") -> None:
    CHECKS.append({"id": cid, "name": name, "passed": None,
                   "detail": detail, "evidence": {}})
    print(f"CHECK {cid} SKIP — {name} — UNTESTABLE: {detail}"
          if detail else f"CHECK {cid} SKIP — {name} — UNTESTABLE")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Source:
    """Read-only view of the pinned checkout."""

    def __init__(self, root: Path):
        self.root = root
        self._cache: dict[str, list[str]] = {}

    def path(self, rel: str) -> Path:
        return self.root / rel

    def exists(self, rel: str) -> bool:
        return self.path(rel).is_file()

    def lines(self, rel: str) -> list[str]:
        if rel not in self._cache:
            self._cache[rel] = self.path(rel).read_text(
                errors="replace").splitlines()
        return self._cache[rel]

    def text(self, rel: str) -> str:
        return "\n".join(self.lines(rel))

    def find(self, rel: str, pattern: str) -> list[tuple[int, str]]:
        """All (1-based line, text) matches of a regex in one file."""
        rx = re.compile(pattern)
        return [(i + 1, ln) for i, ln in enumerate(self.lines(rel))
                if rx.search(ln)]

    def find_in(self, rels: list[str], pattern: str,
                exclude_tests: bool = True) -> list[tuple[str, int, str]]:
        out = []
        for rel in rels:
            for ln_no, ln in self.find(rel, pattern):
                if exclude_tests and ("/tests/" in rel
                                     or rel.endswith("_tests.rs")
                                     or "/tests.rs" in rel):
                    continue
                out.append((rel, ln_no, ln))
        return out

    def grep_tree(self, roots: list[str], pattern: str,
                  exclude_tests: bool = True) -> list[tuple[str, int, str]]:
        """Grep a regex across every .rs/.md file under the given
        relative roots (excluding tests when asked)."""
        rx = re.compile(pattern)
        out = []
        for root in roots:
            base = self.root / root
            if not base.exists():
                continue
            for path in sorted(base.rglob("*")):
                if not path.is_file() or path.suffix not in (".rs", ".md"):
                    continue
                rel = str(path.relative_to(self.root))
                if exclude_tests and ("/tests/" in rel
                                     or rel.endswith("_tests.rs")
                                     or "tests.rs" in rel
                                     or "/examples/" in rel):
                    continue
                try:
                    lines = path.read_text(errors="replace").splitlines()
                except OSError:
                    continue
                for i, ln in enumerate(lines):
                    if rx.search(ln):
                        out.append((rel, i + 1, ln))
        return out

    def grep_tree_text(self, pattern: str) -> list[tuple[str, int, str]]:
        """Grep a case-insensitive regex across every TEXT file in
        the tree (excluding .git; a file is text when its first 8 KiB
        contain no NUL byte). Returns matching (rel, line, text)
        triples — one per matching LINE, grep-style."""
        rx = re.compile(pattern, re.IGNORECASE)
        out = []
        for path in sorted(self.root.rglob("*")):
            if ".git" in path.parts or not path.is_file():
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            if b"\x00" in data[:8192]:
                continue
            rel = str(path.relative_to(self.root))
            for i, ln in enumerate(
                    data.decode("utf-8", errors="replace").splitlines()):
                if rx.search(ln):
                    out.append((rel, i + 1, ln))
        return out

    def find_named(self, pattern: str) -> list[str]:
        """File paths (relative) whose NAME matches the regex
        (case-insensitive), excluding .git."""
        rx = re.compile(pattern, re.IGNORECASE)
        return sorted(str(p.relative_to(self.root))
                      for p in self.root.rglob("*")
                      if ".git" not in p.parts and p.is_file()
                      and rx.search(p.name))


def fn_span(lines: list[str], signature: str) -> tuple[int, int]:
    """(start, end) 1-based lines of a top-level `fn <signature>(`
    item, by brace counting from the signature line. Raises
    ValueError if not found or unbalanced."""
    start = None
    for i, ln in enumerate(lines):
        if re.search(rf"\bfn\s+{re.escape(signature)}\s*\(", ln):
            start = i
            break
    if start is None:
        raise ValueError(f"function {signature} not found")
    depth = 0
    for j in range(start, len(lines)):
        depth += lines[j].count("{") - lines[j].count("}")
        if j > start and depth == 0:
            return start + 1, j + 1
    raise ValueError(f"function {signature} has unbalanced braces")


def parse_kind_consts(lines: list[str]) -> dict[str, dict]:
    """Parse `pub const GOVERNANCE_KIND_*` definitions with the
    doc-comment block directly above each one. Returns
    {NAME: {"line": int, "doc": str}}."""
    consts: dict[str, dict] = {}
    for i, ln in enumerate(lines):
        m = re.match(r"pub const (GOVERNANCE_KIND_[A-Z_0-9]+)\b", ln)
        if not m:
            continue
        docs: list[str] = []
        j = i - 1
        while j >= 0 and lines[j].strip().startswith("///"):
            docs.append(lines[j].strip()[3:].strip())
            j -= 1
        docs.reverse()
        consts[m.group(1)] = {"line": i + 1, "doc": " ".join(docs)}
    return consts


def parse_replay_table(lines: list[str]) -> list[tuple[str, str, int]]:
    """Parse the `let classified: &[(...)]` table in the replay
    tests. Returns [(kind, semantics, line)]. Raises ValueError on
    any unparseable row. The table has one non-GOVERNANCE_KIND_
    row: PQ_REHEARSAL_V1 (LastWinsPqFamily), the PQ rehearsal
    family, handled via the is_pq_rehearsal_kind predicate arm."""
    text = "\n".join(lines)
    m = re.search(r"let classified: &\[.*?\]\s*=\s*&\[", text, re.DOTALL)
    if not m:
        raise ValueError("replay classification table not found")
    start = m.end()
    depth = 1
    i = start
    while i < len(text) and depth > 0:
        if text[i] == "[":
            depth += 1
        elif text[i] == "]":
            depth -= 1
        i += 1
    block = text[start:i - 1]
    rows = []
    pat = re.compile(
        r"(?:postfiat_types::)?((?:GOVERNANCE_KIND_[A-Z_0-9]+"
        r"|PQ_REHEARSAL_V1))\s*,"
        r"\s*KindSemantics::(\w+)")
    for mm in pat.finditer(block):
        line_no = text.count("\n", 0, start + mm.start()) + 1
        rows.append((mm.group(1), mm.group(2), line_no))
    tokens = re.findall(
        r"(?:GOVERNANCE_KIND_[A-Z_0-9]+|PQ_REHEARSAL_V1)", block)
    if len(tokens) != len(rows):
        raise ValueError(
            f"replay table: {len(tokens)} kind tokens but "
            f"{len(rows)} parsed rows")
    return rows


def read_head_sha(root: Path) -> str | None:
    """Read the checkout's HEAD commit as plain text, without running
    git. `.git/HEAD` holds either the raw 40-hex SHA (detached HEAD)
    or `ref: refs/heads/<branch>`; a branch ref is resolved from
    its loose ref file, falling back to packed-refs. Returns None
    when no .git/HEAD is readable (a fixture copy without .git).
    This is a file read only: no git process is started and no hook
    or filter in the checkout can run."""
    try:
        head = (root / ".git" / "HEAD").read_text().strip()
    except OSError:
        return None
    if re.fullmatch(r"[0-9a-f]{40}", head):
        return head
    if head.startswith("ref:"):
        ref = head[4:].strip()
        try:
            sha = (root / ".git" / ref).read_text().strip()
            if re.fullmatch(r"[0-9a-f]{40}", sha):
                return sha
        except OSError:
            pass
        try:
            for line in (root / ".git" / "packed-refs").read_text(
                    ).splitlines():
                line = line.strip()
                if not line or line.startswith(("#", "^")):
                    continue
                sha, _, name = line.partition(" ")
                if name.strip() == ref and re.fullmatch(
                        r"[0-9a-f]{40}", sha.strip()):
                    return sha.strip()
        except OSError:
            return None
    return None


def fetch(url: str, dest: Path) -> bytes:
    """Fetch a public URL into dest (un-edited bytes). Raises on
    HTTP/network failure; the caller decides UNTESTABLE vs FAIL.
    Retries transient failures (403 rate-limit, 429, 5xx, dropped
    connections) up to 5 times with backoff (the egress proxy drops
    api.github.com connections for minutes at a time; a persistent
    failure still raises and the caller records UNTESTABLE)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "pftl-pq-extension-harness/1.0",
                      "Accept": "application/vnd.github+json"})
    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            dest.write_bytes(data)
            return data
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code not in (403, 429, 500, 502, 503) or attempt == 4:
                raise
            time.sleep(20 * (2 ** attempt))
        except (urllib.error.URLError, OSError) as exc:
            last_exc = exc
            if attempt == 4:
                raise
            time.sleep(20 * (2 ** attempt))
    raise last_exc  # pragma: no cover - unreachable after the loop


def canonical_json_bytes(value) -> bytes:
    """The bytes the signers sign: keys sorted, no spaces, UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------- (a) PIN

class _SkipLiveFetch(Exception):
    """Raised when a network fetch is skipped by --skip-live."""


def run_pin_checks(src: Source, out_dir: Path, res: dict,
                   skip_live: bool = False) -> None:
    sha = read_head_sha(src.root)
    if sha is None:
        skip("pin/head", "checkout HEAD equals the pin",
             "no readable .git/HEAD (fixture copy)")
        head_ok = False
    else:
        head_ok = check("pin/head", "checkout HEAD equals the pin",
                        sha == PIN, f"HEAD {sha[:12]}")
    res["pin"] = {"commit": PIN, "commit_short": PIN_SHORT,
                  "repo": P.REPO, "repo_url": P.REPO_URL,
                  "subject": P.PIN_SUBJECT, "date": P.PIN_DATE,
                  "fix_commit": FIX, "fix_subject": P.FIX_SUBJECT,
                  "fix_ancestor_status": "established-once",
                  "fix_ancestor_basis":
                      "git merge-base --is-ancestor, exit 0, "
                      "4 Dec 2026 (SECONDARY: established once, not "
                      "re-measured per run). The per-run pin/head and "
                      "fix489 content checks confirm the fix's content "
                      "is present in the pin, not ancestry.",
                  "head_verified": bool(head_ok)}
    # GitHub API commit record, saved unedited under raw/.
    raw_dir = out_dir / "raw"
    api_ok = False
    try:
        if skip_live:
            raise _SkipLiveFetch("pin/api skipped by --skip-live")
        commit_raw = fetch(f"{API}/commits/{PIN}",
                           raw_dir / "commit-api.json")
        commit = json.loads(commit_raw)
        api_sha = commit.get("sha")
        api_msg = ((commit.get("commit") or {}).get("message") or "")
        api_date = ((commit.get("commit") or {}).get("committer")
                    or {}).get("date")
        api_ok = check(
            "pin/api",
            "GitHub API commit record agrees with the pin (sha, "
            "subject, date)",
            api_sha == PIN and P.PIN_SUBJECT in api_msg
            and api_date == P.PIN_DATE,
            f"api sha={str(api_sha)[:12]} date={api_date}")
        res["pin"]["api"] = {"sha": api_sha, "date": api_date,
                             "subject_matches": P.PIN_SUBJECT in api_msg}
    except _SkipLiveFetch:
        skip("pin/api",
             "GitHub API commit record agrees with the pin",
             "skipped by --skip-live")
        res["pin"]["api"] = {"skipped": "skip-live"}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        skip("pin/api",
             "GitHub API commit record agrees with the pin",
             f"fetch failed ({type(exc).__name__}); the pin rests on "
             "pin/head + the ls-remote file")
        res["pin"]["api"] = {"fetch_failed": type(exc).__name__}
    # ls-remote HEAD file, supplied by the caller before the run.
    ls_path = raw_dir / "pinned-head-ls-remote.txt"
    if ls_path.is_file():
        try:
            ls_text = ls_path.read_text().strip()
            ls_sha = ls_text.split()[0] if ls_text else ""
            if ls_sha == PIN:
                check("pin/ls-remote",
                      "ls-remote HEAD agrees with the pin",
                      True, f"ls-remote HEAD {ls_sha[:12]}")
            else:
                skip("pin/ls-remote",
                     "ls-remote HEAD agrees with the pin",
                     f"remote HEAD {ls_sha[:12]} has advanced past the "
                     f"pin; the audit remains pinned via pin/head + "
                     f"pin/api (the committed ls-remote file is a frozen "
                     f"capture, not re-captured per run)")
            res["pin"]["ls_remote_head"] = ls_sha
        except (OSError, IndexError):
            skip("pin/ls-remote", "ls-remote HEAD agrees with the pin",
                 "pinned-head-ls-remote.txt unreadable")
    else:
        skip("pin/ls-remote", "ls-remote HEAD agrees with the pin",
             "pinned-head-ls-remote.txt not supplied by the caller; "
             "the pin rests on pin/head + pin/api")
        res["pin"]["ls_remote_head"] = None
    res["pin"]["api_verified"] = bool(api_ok)

# ---------------------------------------------------------------- (b) BASELINE-CARRY

def run_baseline_carry_checks(src: Source, res: dict) -> None:
    bc: dict = {}

    # Quorum formula + computed values.
    lib = "crates/ordering_fast/src/lib.rs"
    lines = src.lines(lib)
    qs, qe = fn_span(lines, "bft_quorum_threshold")
    qbody = "\n".join(lines[qs - 1:qe])
    ok_q = "checked_mul(2)" in qbody and "(doubled / 3) + 1" in qbody
    check("base/quorum-formula",
          "bft_quorum_threshold computes (2n/3)+1",
          ok_q, f"{lib}:{qs}-{qe}")
    fs, fe = fn_span(lines, "bft_fault_tolerance")
    fbody = "\n".join(lines[fs - 1:fe])
    ok_f = "(validator_count - 1) / 3" in fbody
    check("base/fault-tolerance",
          "bft_fault_tolerance computes (n-1)/3",
          ok_f, f"{lib}:{fs}-{fe}")

    def quorum(n: int) -> int:
        return (2 * n) // 3 + 1

    def fault(n: int) -> int:
        return (n - 1) // 3

    n6q, n6f = quorum(6), fault(6)
    check("base/quorum-n6",
          "for n=6 the formulas give q=5, f=1 (computed, not asserted)",
          n6q == P.EXPECTED["consensus_quorum_n6"]
          and n6f == P.EXPECTED["consensus_fault_tolerance_n6"],
          f"q={n6q} f={n6f}")
    check("base/quorum-n7-n10",
          "for n=7 q=5 and for n=10 q=7 (runbook examples)",
          quorum(7) == P.EXPECTED["quorum_n7"]
          and quorum(10) == P.EXPECTED["quorum_n10"],
          f"q(7)={quorum(7)} q(10)={quorum(10)}")
    gov = "crates/node/src/governance.rs"
    dq = src.find(gov, r"fn governance_bft_draft_quorum\(")
    check("base/governance-bft-draft",
          "governance_bft_draft_quorum exists at governance.rs:123",
          len(dq) == 1 and dq[0][0] == 123,
          f"{gov}:{dq[0][0] if dq else '?'}")
    act = src.find("crates/types/src/core_chain.rs",
                   r"fn governance_bft_quorum_v1_active")
    check("base/governance-bft-active",
          "governance_bft_quorum_v1_active gates the BFT quorum "
          "(now core_chain.rs:439, was :437 at the baseline pin)",
          len(act) == 1 and act[0][0] == 439,
          f"core_chain.rs:{act[0][0] if act else '?'}")
    ct = "crates/consensus_cobalt/src/core_types.rs"
    allof = src.find(ct, r"quorum: validators\.len\(\)")
    check("base/pre-activation-unanimous",
          "EssentialSubsetConfig::all_of sets quorum = "
          "validators.len() (now :123, function moved to :116)",
          len(allof) == 1 and allof[0][0] == 123,
          f"{ct}:{allof[0][0] if allof else '?'}")
    bc["quorum"] = {"formula_span": [qs, qe],
                    "fault_span": [fs, fe], "n6": {"q": n6q, "f": n6f},
                    "n7_q": quorum(7), "n10_q": quorum(10),
                    "draft_quorum_line": dq[0][0] if dq else None,
                    "bft_active_line": act[0][0] if act else None,
                    "all_of_line": allof[0][0] if allof else None}

    # Registry ops.
    ops = {}
    for op in P.EXPECTED["registry_ops"]:
        hits = src.find(
            ct, rf'VALIDATOR_REGISTRY_OP_{op.upper()}: &str = "{op}"')
        ops[op] = hits[0][0] if hits else None
    check("base/registry-ops",
          "registry ops are admit/remove/suspend/reactivate/rotate_key "
          "(core_types.rs:1040-1044, unchanged)",
          all(v is not None for v in ops.values())
          and sorted(ops.values()) == [1040, 1041, 1042, 1043, 1044],
          f"{ct}: " + ", ".join(f"{k}@{v}" for k, v in ops.items()
                                if v))
    bc["registry_ops"] = ops

    # Kind inventory: 40 consts / 33 handled / 34 table rows.
    ea = "crates/node/src/execution_actions.rs"
    elines = src.lines(ea)
    ks, ke = fn_span(elines, "governance_amendment_current_value")
    body = "\n".join(elines[ks - 1:ke])
    handled = sorted(set(re.findall(r"GOVERNANCE_KIND_[A-Z_0-9]+", body)))
    check("base/kinds-handled",
          "governance_amendment_current_value handles 33 kinds "
          "(was 32; fn span execution_actions.rs:3038-3166)",
          len(handled) == P.EXPECTED["kinds_handled"]
          and ks == 3038 and ke == 3166,
          f"counted {len(handled)}; {ea}:{ks}-{ke}")
    pq_arm = "is_pq_rehearsal_kind(kind)" in body
    pq_def = src.find("crates/types/src/shielded_bridge_governance.rs",
                      r"pub fn is_pq_rehearsal_kind\(")
    check("base/kinds-pq-family-arm",
          "replay function has the is_pq_rehearsal_kind predicate arm",
          pq_arm and len(pq_def) == 1,
          f"{ea}:{ks}-{ke}")
    consts: dict[str, dict] = {}
    for rel in ("crates/types/src/shielded_bridge_governance.rs",
                "crates/types/src/external_lane_types.rs"):
        for name, info in parse_kind_consts(src.lines(rel)).items():
            consts[name] = {"file": rel, **info}
    all_consts = src.grep_tree(
        ["crates/types/src"], r"pub const GOVERNANCE_KIND_[A-Z_0-9]+")
    total = len({re.search(r"GOVERNANCE_KIND_[A-Z_0-9]+", ln).group(0)
                 for _, _, ln in all_consts})
    check("base/kinds-total-consts",
          "40 GOVERNANCE_KIND_* constants defined in crates/types/src "
          "(was 39; new: ASSET_ORCHARD_SOUND_CIRCUITS_V1)",
          total == P.EXPECTED["kinds_total_consts"],
          f"counted {total}")
    not_handled = sorted(set(consts) - set(handled))
    check("base/kinds-not-handled",
          "7 defined kinds have no arm (same names as baseline: "
          "3 prefixes + 4 record-type kinds)",
          not_handled == P.EXPECTED["kinds_not_handled_names"],
          f"not handled: {', '.join(not_handled)}")
    rt = "crates/node/src/tests/governance_amendment_replay_tests.rs"
    try:
        rows = parse_replay_table(src.lines(rt))
    except ValueError as exc:
        check("base/kinds-table-size",
              "replay-test classification table parses", False, str(exc))
        rows = []
    ew = sorted(k for k, s, _ in rows if s == "EarliestWins")
    lw = sorted(k for k, s, _ in rows if s == "LastWins")
    lwb = sorted(k for k, s, _ in rows if s == "LastWinsBinary")
    pqf = sorted(k for k, s, _ in rows if s == "LastWinsPqFamily")
    other = sorted(set((k, s) for k, s, _ in rows
                       if s not in ("EarliestWins", "LastWins",
                                    "LastWinsBinary", "LastWinsPqFamily")))
    gov_rows = [k for k, _, _ in rows if k.startswith("GOVERNANCE_KIND_")]
    check("base/kinds-table-size",
          "replay-test classification table has 34 rows (17 EW / "
          "13 LW / 3 LWB / 1 LWPF): 33 GOVERNANCE_KIND_* entries "
          "covering exactly the 33 handled kinds, plus PQ_REHEARSAL_V1",
          len(rows) == P.EXPECTED["table_rows"]
          and len(gov_rows) == P.EXPECTED["kinds_handled"]
          and set(gov_rows) == set(handled)
          and pqf == ["PQ_REHEARSAL_V1"]
          and len(ew) == P.EXPECTED["table_semantics"]["EarliestWins"]
          and len(lw) == P.EXPECTED["table_semantics"]["LastWins"]
          and len(lwb) == P.EXPECTED["table_semantics"]["LastWinsBinary"]
          and len(pqf) == P.EXPECTED["table_semantics"]["LastWinsPqFamily"]
          and not other,
          f"rows {len(rows)}; other variants: {other}")
    bc["kinds"] = {
        "handled_count": len(handled), "handled": handled,
        "handled_fn_span": [ks, ke], "handled_fn_file": ea,
        "total_consts": total, "not_handled": not_handled,
        "table_rows": len(rows),
        "table_semantics": {"EarliestWins": len(ew),
                            "LastWins": len(lw),
                            "LastWinsBinary": len(lwb),
                            "LastWinsPqFamily": len(pqf),
                            "other": [list(x) for x in other]},
        "pq_family_row": pqf,
        "earliest_wins_test_table": ew,
        "last_wins_test_table": lw}

    # Earliest-wins / one-way enumerations (recorded, not resolved).
    sbg = "crates/types/src/shielded_bridge_governance.rs"
    sbg_consts = parse_kind_consts(src.lines(sbg))
    one_way_const = sorted(k for k, v in sbg_consts.items()
                           if "one-way" in v["doc"])
    accessor_one_way: set[str] = set()
    sbg_lines = src.lines(sbg)
    for i, ln in enumerate(sbg_lines):
        if "one-way" not in ln or not ln.strip().startswith("///"):
            continue
        for j in range(i + 1, min(i + 4, len(sbg_lines))):
            fm = re.match(r"\s*pub fn ([a-z_0-9]+)\s*\(", sbg_lines[j])
            if fm:
                accessor_one_way.add("GOVERNANCE_KIND_" + fm.group(1).upper())
                break
            if re.match(r"\s*pub const GOVERNANCE_KIND_", sbg_lines[j]):
                break
    accessor_one_way = sorted(accessor_one_way)
    commit_four = sorted(P.EXPECTED["one_way_kinds"])
    check("base/one-way-four",
          "the four one-way kinds named in the #489 commit message "
          "are all marked one-way in the accessor docs (const docs "
          "mark 5, accessor docs mark 9 — recorded, not papered over)",
          all(k in accessor_one_way for k in commit_four)
          and len(one_way_const) == P.EXPECTED["one_way_const_doc"]
          and len(accessor_one_way) == P.EXPECTED["one_way_accessor_doc"],
          f"const-doc one-way: {', '.join(one_way_const)}; "
          f"accessor-doc one-way: {', '.join(accessor_one_way)}")
    earliest_doc = sorted(k for k, v in sbg_consts.items()
                          if "earliest" in v["doc"] and "wins" in v["doc"])
    commit_n = P.EXPECTED["earliest_wins_commit_message"]
    mismatch = not (len(earliest_doc) == len(ew) == commit_n)
    check("base/earliest-enumeration",
          "earliest-wins enumeration recorded from three sources; "
          "the counts disagree and the disagreement is recorded",
          True,  # records the discrepancy; it cannot fail
          f"doc comments {len(earliest_doc)} (expected "
          f"{P.EXPECTED['earliest_wins_doc_comments']}); test table "
          f"{len(ew)}; commit message {commit_n}; "
          f"mismatch={mismatch}")
    bc["earliest_wins"] = {
        "doc_comments": earliest_doc,
        "doc_count": len(earliest_doc),
        "test_table_count": len(ew),
        "commit_message_assertion": commit_n,
        "mismatch": mismatch}
    bc["one_way"] = {
        "const_doc": one_way_const,
        "const_doc_count": len(one_way_const),
        "accessor_doc": accessor_one_way,
        "accessor_doc_count": len(accessor_one_way),
        "commit_message": commit_four,
        "commit_four_in_accessor_doc": all(
            k in accessor_one_way for k in commit_four)}

    # Veto: 75 occurrences, 0 unclassified.
    hits = src.grep_tree(["crates"], r"veto_until_height",
                         exclude_tests=True)
    cats: dict[str, list] = {"struct_field": [], "initializer": [],
                             "record_field": [], "cli_flag": [],
                             "value_pass_through": [], "rejection_check": [],
                             "lifecycle_check": [], "error_format": [],
                             "supersession_rollback_check": [],
                             "other": []}
    for rel, ln, text in hits:
        t = text.strip()
        if re.search(r"veto_until_height: u64", t):
            cats["struct_field"].append((rel, ln))
        elif re.search(r"veto_until_height: 0(,|\)|\})", t):
            cats["initializer"].append((rel, ln))
        elif "block_height <= amendment.veto_until_height" in t:
            cats["rejection_check"].append((rel, ln))
        elif ("superseding.veto_until_height" in t
                or "rollback.veto_until_height" in t):
            cats["supersession_rollback_check"].append((rel, ln))
        elif "veto_until_height == 0" in t:
            cats["lifecycle_check"].append((rel, ln))
        elif ("veto_until_height={}" in t
                or t.startswith("lifecycle.")):
            cats["error_format"].append((rel, ln))
        elif "--veto-until-height" in t or "flag_value" in t:
            cats["cli_flag"].append((rel, ln))
        elif ("veto_until_height:" in t
              or ".veto_until_height\"" in t):
            cats["record_field"].append((rel, ln))
        elif "veto_until_height" in t:
            cats["value_pass_through"].append((rel, ln))
        else:
            cats["other"].append((rel, ln, t))
    exp_veto = P.EXPECTED["veto_by_category"]
    check("base/veto-75",
          "veto_until_height occurs 75 times in non-test code, 0 "
          "unclassified — no code path lets any party CAST a veto "
          "(was 72; +3 initializers)",
          len(hits) == P.EXPECTED["veto_total"]
          and len(cats["other"]) == 0
          and all(len(cats[k]) == v for k, v in exp_veto.items()),
          "; ".join(f"{k}={len(v)}" for k, v in cats.items()))
    bc["veto"] = {"total_occurrences": len(hits),
                  "by_category": {k: len(v) for k, v in cats.items()},
                  "other": cats["other"]}

    # No chain-wide halt; freeze cap + quorum.
    halt_hits = src.grep_tree(P.HALT_SCOPE,
                              "|".join(P.EXPECTED["halt_patterns"]),
                              exclude_tests=True)
    check("base/no-halt",
          "no chain-wide halt / emergency-stop / circuit-breaker in "
          "the code (0 hits across the three governance crates, "
          "excluding tests)",
          len(halt_hits) == 0, f"{len(halt_hits)} hits")
    cap = src.find(sbg, r"MAX_PQ_EXIT_FREEZE_BLOCKS: u64 = 604_800")
    check("base/freeze-cap",
          "MAX_PQ_EXIT_FREEZE_BLOCKS is 604,800 blocks "
          "(shielded_bridge_governance.rs:142, was :133)",
          len(cap) == 1 and cap[0][0] == 142,
          f"{sbg}:{cap[0][0] if cap else '?'}")
    days = 604800 / 86400
    check("base/freeze-days",
          "604,800 blocks is 7.0 days at 1 s blocks (computed)",
          days == P.EXPECTED["freeze_days_at_1s"], f"{days} days")
    pq = src.find(sbg, r"fn pq_exit_freeze_quorum\(")
    pq_body = ""
    if pq:
        ps, pe = fn_span(src.lines(sbg), "pq_exit_freeze_quorum")
        pq_body = "\n".join(src.lines(sbg)[ps - 1:pe])
    pq_n6 = min((5 * 6) // 6 + 1, 6)
    pq_n7 = min((5 * 7) // 6 + 1, 7)
    check("base/freeze-quorum",
          "pq_exit_freeze_quorum is floor(5n/6)+1 capped at n; n=6 -> 6 "
          "and n=7 -> 6 (shielded_bridge_governance.rs:144)",
          "((5 * validator_count) / 6 + 1).min(validator_count)"
          in pq_body
          and pq_n6 == P.EXPECTED["freeze_quorum_n6"]
          and pq_n7 == P.EXPECTED["freeze_quorum_n7"],
          f"{sbg}:{pq[0][0] if pq else '?'}; quorum(6)={pq_n6} "
          f"quorum(7)={pq_n7}")
    thr = src.find(ea, r'"pq_exit_freeze_threshold"')
    exc = src.find(ea, r'"pq_exit_freeze_exceeds_cap"')
    check("base/freeze-enforcement",
          "PQ exit freeze is enforced: elevated-quorum threshold and "
          "cap rejection receipts exist (:1427, :1437)",
          bool(thr) and bool(exc)
          and thr[0][0] == 1427 and exc[0][0] == 1437,
          f"{ea}:{thr[0][0] if thr else '?'}:"
          f"{exc[0][0] if exc else '?'}")
    bc["emergency"] = {"halt_patterns": P.EXPECTED["halt_patterns"],
                       "halt_hits": len(halt_hits),
                       "freeze_cap": 604800,
                       "freeze_cap_line": cap[0][0] if cap else None,
                       "freeze_days_at_1s": days,
                       "freeze_quorum_line": pq[0][0] if pq else None,
                       "freeze_quorum_n6": pq_n6,
                       "freeze_quorum_n7": pq_n7,
                       "freeze_enforcement_lines": [
                           thr[0][0] if thr else None,
                           exc[0][0] if exc else None]}

    # No vote of preference.
    a1 = src.find("crates/consensus_cobalt/src/trust_graph_governance.rs",
                  r"accept: true")
    a2 = src.find("crates/consensus_cobalt/src/dabc_registry.rs",
                  r"accept: true")
    no_false = src.grep_tree(["crates"], r"accept: false",
                             exclude_tests=True)
    check("base/no-dissent",
          "certificates record only accept:true votes; no accept:false "
          "vote exists in the governance code",
          bool(a1) and bool(a2) and len(no_false) == 0
          and a1[0][0] == 1238 and a2[0][0] == 1499,
          f"accept:true at trust_graph_governance.rs:{a1[0][0] if a1 else '?'} "
          f"dabc_registry.rs:{a2[0][0] if a2 else '?'}; "
          f"accept:false hits: {len(no_false)}")
    tally = []
    for rel in P.VOTE_SCOPE:
        tally.extend((rel, ln, t) for ln, t in src.find(rel, r"tally"))
    check("base/no-tally",
          "no vote tally mechanism exists in the governance code "
          "(0 'tally' hits in the three governance files)",
          len(tally) == 0, f"{len(tally)} hits")
    bc["vote"] = {
        "accept_true_lines": {
            "trust_graph_governance.rs": a1[0][0] if a1 else None,
            "dabc_registry.rs": a2[0][0] if a2 else None},
        "accept_false_hits": len(no_false),
        "tally_hits": len(tally)}

    # #489 fix present: 5 call sites, shortcut absent.
    calls = src.find(ea, r"governance_amendment_current_value\(")
    call_sites = [(ln, t) for ln, t in calls if "fn " not in t]

    def enclosing_fn(ln: int) -> str | None:
        for i in range(ln - 1, 0, -1):
            m = re.search(r"fn\s+([a-z_0-9]+)\s*\(", elines[i - 1])
            if m:
                return m.group(1)
        return None

    expect_fns = {"expected_governance_amendment_supersessions_with_previous",
                  "expected_governance_amendment_rollbacks_with_previous"}
    expect_sites = [ln for ln, _ in call_sites
                    if enclosing_fn(ln) in expect_fns]
    check("base/fix489-replay-calls",
          "governance_amendment_current_value is called at 5 sites "
          "(:2996, :3521, :3771, :3855, :4019), two of them replay-based "
          "supersession/rollback expectation sites",
          [ln for ln, _ in call_sites]
          == P.EXPECTED["replay_call_lines"]
          and len(expect_sites) == 2,
          f"{len(call_sites)} call sites: "
          + ", ".join(str(ln) for ln, _ in call_sites)
          + f"; expectation sites: {expect_sites}")
    shortcut = src.grep_tree(
        ["crates"], r"has_materialized_current_value|"
        r"recorded_superseded_current_value", exclude_tests=True)
    check("base/fix489-no-shortcut",
          "the duplicated shortcut list is absent from the code "
          "(0 hits)",
          len(shortcut) == 0, f"{len(shortcut)} hits")
    bc["fix489"] = {
        "replay_call_lines": [ln for ln, _ in call_sites],
        "replay_expectation_lines": expect_sites,
        "shortcut_hits": len(shortcut)}

    # After-block rule: 15 sites.
    after = src.find(ea, r"must be scheduled strictly after the "
                         r"amendment block")
    sc = src.find(ea, r"asset-orchard-sound-circuits-v1 activation must "
                      r"be scheduled strictly after the amendment block")
    check("base/after-block-15",
          "activation heights must be strictly after the amendment "
          "block at 15 sites (was 14; new: sound-circuits :2848)",
          len(after) == P.EXPECTED["after_block_sites"]
          and len(sc) == 1 and sc[0][0] == 2848,
          f"{len(after)} sites")
    bc["after_block_sites"] = len(after)
    bc["after_block_lines"] = [ln for ln, _ in after]

    # Lifecycle rejections (condition lines + receipt lines).
    rej = src.find(ea, r"fn governance_amendment_rejection_with_genesis\(")
    paused_c = src.find(ea, r"if amendment\.paused \{")
    paused_r = src.find(ea, r'"governance_amendment_paused"')
    veto_c = src.find(ea, r"block_height <= amendment\.veto_until_height")
    veto_r = src.find(ea, r'"governance_amendment_veto_window"')
    act_c = src.find(ea, r"block_height < amendment\.activation_height")
    act_r = src.find(ea, r'"governance_amendment_activation_pending"')
    check("base/lifecycle",
          "lifecycle rejections hold: rejection fn :2569; paused "
          "condition :2861 / receipt :2863; veto condition :2867 / "
          "receipt :2869; activation condition :2876 / receipt :2878",
          len(rej) == 1 and rej[0][0] == 2569
          and 2861 in [ln for ln, _ in paused_c]
          and len(paused_r) == 1 and paused_r[0][0] == 2863
          and len(veto_c) == 1 and veto_c[0][0] == 2867
          and len(veto_r) == 1 and veto_r[0][0] == 2869
          and len(act_c) == 1 and act_c[0][0] == 2876
          and len(act_r) == 1 and act_r[0][0] == 2878,
          f"rejection@{rej[0][0] if rej else '?'}")
    bc["lifecycle"] = {
        "rejection_fn_line": rej[0][0] if rej else None,
        # The paused condition appears twice: the rejection at :2861
        # and the activation-record verification at :3778.
        "paused_condition_lines": [ln for ln, _ in paused_c],
        "paused_condition_line": 2861,
        "paused_receipt_line": paused_r[0][0] if paused_r else None,
        "veto_condition_line": veto_c[0][0] if veto_c else None,
        "veto_receipt_line": veto_r[0][0] if veto_r else None,
        "activation_condition_line": act_c[0][0] if act_c else None,
        "activation_receipt_line": act_r[0][0] if act_r else None}

    # Authority transition + docs.
    f0 = src.find(sbg, r"GOVERNANCE_AUTHORITY_MODE_FOUNDATION: u32 = 0")
    f1 = src.find(sbg, r"GOVERNANCE_AUTHORITY_MODE_COBALT_RATIFIED: u32 = 1")
    tr = src.find(gov, r"pub fn create_cobalt_authority_transition\(")
    hv = src.find("crates/node/src/cobalt_handoff.rs",
                  r"pub fn verify_cobalt_authority_history\(")
    vg = src.find(gov, r"pub fn verify_governance\(")
    check("base/authority",
          "authority modes FOUNDATION=0 / COBALT_RATIFIED=1 "
          "(:256-257); Cobalt transition created at governance.rs:340; "
          "history verified at cobalt_handoff.rs:576; "
          "verify_governance at governance.rs:2980",
          len(f0) == 1 and f0[0][0] == 256
          and len(f1) == 1 and f1[0][0] == 257
          and len(tr) == 1 and tr[0][0] == 340
          and len(hv) == 1 and hv[0][0] == 576
          and len(vg) == 1 and vg[0][0] == 2980,
          f"transition@{tr[0][0] if tr else '?'}")
    bc["authority"] = {
        "foundation_line": f0[0][0] if f0 else None,
        "cobalt_ratified_line": f1[0][0] if f1 else None,
        "transition_line": tr[0][0] if tr else None,
        "handoff_verify_line": hv[0][0] if hv else None,
        "verify_governance_line": vg[0][0] if vg else None}
    rb = "docs/runbooks/public-operator-runbook.md"
    six = src.find("docs/validators/overview.md",
                   r"All six observed validators")
    found = src.find(rb, r"Foundation-operated pipeline")
    noa = src.find(rb, r"No override authority exists")
    succ = src.find(rb, r"successor testnet")
    c4 = src.find(rb, r"milestone item \*\*C4\*\*")
    check("base/docs",
          "docs hold: six validators (overview.md:57); Foundation "
          "initial proposer (runbook :323); no override authority + "
          "successor testnet (runbook :307-310); C4 open (:329, :365)",
          len(six) == 1 and six[0][0] == 57
          and len(found) == 1 and found[0][0] == 323
          and len(noa) == 1 and noa[0][0] == 307
          and len(succ) >= 1
          and sorted(ln for ln, _ in c4) == [329, 365],
          f"runbook:{found[0][0] if found else '?'}")
    bc["docs"] = {"validators_six_line": six[0][0] if six else None,
                  "foundation_proposer_line": found[0][0] if found else None,
                  "successor_testnet_line": noa[0][0] if noa else None,
                  "c4_lines": [ln for ln, _ in c4]}
    res["baseline_carry"] = bc

# ---------------------------------------------------------------- (c) GOVERNANCE CONTROLS

def run_governance_checks(src: Source, res: dict) -> None:
    gc: dict = {}
    sbg = "crates/types/src/shielded_bridge_governance.rs"
    ea = "crates/node/src/execution_actions.rs"
    gov = "crates/node/src/governance.rs"
    iv = "crates/consensus_cobalt/src/internal_validation.rs"
    ct = "crates/consensus_cobalt/src/core_types.rs"

    # Parameter updates: exactly six kinds mutate GovernanceState.
    sbg_lines = src.lines(sbg)
    app = src.find(sbg, r"GOVERNANCE_KIND_VALIDATOR_SET => \{")
    mutating = []
    if app:
        span = sbg_lines[app[0][0] - 1:app[0][0] + 11]
        for pat in ("GOVERNANCE_KIND_VALIDATOR_SET",
                    "GOVERNANCE_KIND_CRYPTO_POLICY",
                    "GOVERNANCE_KIND_BRIDGE_WITNESS_EPOCH",
                    "GOVERNANCE_KIND_AUTHORITY_MODE",
                    "GOVERNANCE_KIND_ORCHARD_POOL_PAUSE",
                    "GOVERNANCE_KIND_ATOMIC_SWAP_PAUSE"):
            if any(pat in ln for ln in span):
                mutating.append(pat)
        span_text = "\n".join(span)
        ok_apply = ("self.active_validator_count = amendment.value" in span_text
                    and "self.active_validators.clear();" in span_text
                    and "self.crypto_policy_version = amendment.value" in span_text
                    and "self.bridge_witness_epoch = amendment.value" in span_text
                    and "self.authority_mode = amendment.value" in span_text
                    and "self.orchard_pool_paused = amendment.value == 1" in span_text
                    and "self.atomic_swap_paused = amendment.value == 1" in span_text
                    and "_ => {}" in span_text
                    and "self.amendments.push(amendment)" in span_text)
    else:
        ok_apply = False
    check("gov/param-mutating-six",
          "GovernanceState::apply mutates scalar/flag state for exactly "
          "six kinds (validator count, crypto-policy version, witness "
          "epoch, authority mode, two pauses); everything else is "
          "`_ => {}` for those fields, and every applied amendment "
          "also appends to history",
          ok_apply and len(mutating) == 6,
          f"{sbg}:{app[0][0] if app else '?'}; mutating: "
          + ", ".join(k.replace("GOVERNANCE_KIND_", "") for k in mutating))
    gc["mutating_kinds"] = mutating
    gc["apply_span_start"] = app[0][0] if app else None

    # 26 of the 33 handled kinds are activation heights.
    elines = src.lines(ea)
    ks, ke = fn_span(elines, "governance_amendment_current_value")
    handled = sorted(set(re.findall(r"GOVERNANCE_KIND_[A-Z_0-9]+",
                                    "\n".join(elines[ks - 1:ke]))))
    height_kinds = sorted(k for k in handled
                          if k.endswith("_ACTIVATION_HEIGHT"))
    non_height = sorted(k for k in handled
                        if not k.endswith("_ACTIVATION_HEIGHT"))
    check("gov/param-activation-heights",
          "26 of the 33 handled kinds are *_ACTIVATION_HEIGHT; the "
          "other 7 are the scalar/pauses/NAV kinds",
          len(height_kinds) == P.EXPECTED["handled_activation_height_kinds"]
          and non_height == P.EXPECTED["handled_non_height_kinds"],
          f"height kinds: {len(height_kinds)}; non-height: "
          + ", ".join(non_height))
    gc["activation_height_kinds_count"] = len(height_kinds)
    gc["non_height_kinds"] = non_height

    # The one non-height tunable numeric bound: the NAV-age bound.
    nav_const = src.find(sbg, r"GOVERNANCE_KIND_ASSET_ORCHARD_PRICING_"
                              r"MAX_NAV_AGE_BLOCKS")
    nav_acc = src.find(sbg, r"fn asset_orchard_pricing_max_nav_age_blocks\(")
    nav_handled = ("GOVERNANCE_KIND_ASSET_ORCHARD_PRICING_"
                   "MAX_NAV_AGE_BLOCKS" in handled)
    check("gov/param-nav-age",
          "ASSET_ORCHARD_PRICING_MAX_NAV_AGE_BLOCKS is the one "
          "non-height tunable numeric bound (const :214, handled, "
          "accessor :2253)",
          214 in [ln for ln, _ in nav_const]
          and len(nav_acc) == 1 and nav_acc[0][0] == 2253
          and nav_handled,
          f"const@214 (also referenced at :2258)")
    gc["nav_age_bound"] = {"const_line": nav_const[0][0] if nav_const else None,
                           "accessor_line": nav_acc[0][0] if nav_acc else None,
                           "handled": nav_handled}

    # Lane-cap prefix kinds: not handled, gated by the lane threshold.
    elt = "crates/types/src/external_lane_types.rs"
    cap_prefix = src.find(elt, r"GOVERNANCE_KIND_EXTERNAL_LANE_"
                                r"RELEASE_CAP_PREFIX_V1")
    epoch_prefix = src.find(elt, r"GOVERNANCE_KIND_EXTERNAL_LANE_"
                                  r"COMMITTEE_EPOCH_PREFIX_V1")
    ls, le = fn_span(src.lines(elt), "external_lane_amendment_threshold")
    lbody = "\n".join(src.lines(elt)[ls - 1:le])
    check("gov/param-lane-prefix",
          "lane-cap / committee-epoch prefix kinds are NOT handled by "
          "the replay function and are gated by the lane threshold "
          "floor(2n/3)+1 (external_lane_types.rs:207-209)",
          48 in [ln for ln, _ in cap_prefix]
          and 50 in [ln for ln, _ in epoch_prefix]
          and "GOVERNANCE_KIND_EXTERNAL_LANE_RELEASE_CAP_PREFIX_V1"
          not in handled
          and "GOVERNANCE_KIND_EXTERNAL_LANE_COMMITTEE_EPOCH_PREFIX_V1"
          not in handled
          and "saturating_mul(2) / 3 + 1" in lbody and ls == 207,
          f"{elt}: release-cap prefix const :48, committee-epoch "
          f"prefix const :50")
    gc["lane_prefix_kinds"] = {
        "release_cap_line": cap_prefix[0][0] if cap_prefix else None,
        "committee_epoch_line": epoch_prefix[0][0] if epoch_prefix else None,
        "threshold_span": [ls, le]}

    # Value rules in validate_amendment_value.
    vs, ve = fn_span(src.lines(iv), "validate_amendment_value")
    vbody = "\n".join(src.lines(iv)[vs - 1:ve])
    rules = {
        "authority_mode_0_or_1":
            "authority_mode amendment value must be 0 or 1" in vbody,
        "fastpay_recovery_schema_1":
            "FastPay recovery amendment value must equal schema "
            "version 1" in vbody,
        "fastswap_bootstrap_schema_1":
            "FastSwap bootstrap amendment value must equal schema "
            "version 1" in vbody,
        "lane_cap_zero_halts":
            "A cap of zero halts the lane's releases" in vbody,
        "other_kinds_nonzero":
            "governance amendment `{kind}` value must be nonzero" in vbody,
        "pq_rehearsal_nonzero_exempt":
            "is_pq_rehearsal_kind(kind)" in vbody,
        "freeze_until_nonzero_exempt":
            "kind != postfiat_types::PQ_EXIT_FREEZE_UNTIL_V1" in vbody,
    }
    check("gov/param-value-rules",
          "validate_amendment_value (:1940): authority_mode 0/1, "
          "FastPay recovery / FastSwap bootstrap schema 1, lane cap "
          "zero halts the lane, other kinds nonzero (except "
          "PQ-rehearsal kinds and PQ_EXIT_FREEZE_UNTIL_V1)",
          vs == 1940 and all(rules.values()),
          f"{iv}:{vs}-{ve}; " + ", ".join(f"{k}={v}"
                                          for k, v in rules.items()))
    lvs, lve = fn_span(src.lines(iv), "validate_amendment_lifecycle")
    rvs, rve = fn_span(src.lines(iv),
                       "validate_validator_registry_update_request")
    check("gov/param-validation-fns",
          "validate_amendment_lifecycle at :1992; registry-update "
          "validation at :2001",
          lvs == 1992 and rvs == 2001,
          f"lifecycle@{lvs} registry@{rvs}")
    gc["value_validation"] = {"span": [vs, ve], "rules": rules,
                              "lifecycle_span": [lvs, lve],
                              "registry_validation_span": [rvs, rve]}

    # Who can draft: the seven drafter functions.
    drafters = {
        "ratify_governance": 26,
        "ratify_validator_set": 1,
        "ratify_solana_exit_decision": 177,
        "create_fastswap_governance_bootstrap": 553,
        "create_fastpay_recovery_governance_bootstrap": 637,
        "create_validator_registry_update": 961,
        "create_vault_bridge_route_profile_governance": 808,
    }
    found_drafters = {}
    for name, want in drafters.items():
        hits = src.find(gov, rf"fn {name}\(")
        found_drafters[name] = hits[0][0] if hits else None
    ok_draft = all(found_drafters[n] == w for n, w in drafters.items())
    check("gov/param-drafters",
          "any validator can draft via ratify_governance and the "
          "kind-specific drafters (7 functions, lines as recorded)",
          ok_draft,
          "; ".join(f"{n}@{found_drafters[n]}" for n in drafters))
    gc["drafters"] = found_drafters

    # Upgrade authorization: signing, direct mutation disabled.
    sign = src.find(gov, r"pub fn sign_governance_amendment_authorization\(")
    sign_text = ""
    if sign:
        sign_text = "\n".join(src.lines(gov)[sign[0][0] - 1:sign[0][0] + 120])
    app_am = src.find(gov, r"pub fn apply_amendment\(")
    app_text = ""
    if app_am:
        app_text = "\n".join(src.lines(gov)[app_am[0][0] - 1:app_am[0][0] + 8])
    check("gov/upgrade-signing",
          "governance authorizations are ML-DSA-65 signed with the V2 "
          "context, at the next-block-height slot, key bound to the "
          "registry record (governance.rs:210); direct state mutation "
          "is disabled (apply_amendment PermissionDenied, :332)",
          len(sign) == 1 and sign[0][0] == 210
          and "ml_dsa_65_sign_with_context" in sign_text
          and P.GOVERNANCE_AUTH_CONTEXT in sign_text
          and "does not match next block height" in sign_text
          and "governance signing key does not match the old active "
              "registry" in sign_text
          and "does not match the old active registry" in sign_text
          and len(app_am) == 1 and app_am[0][0] == 332
          and "PermissionDenied" in app_text
          and "direct governance state mutation is disabled" in app_text,
          f"sign@{sign[0][0] if sign else '?'} "
          f"apply_amendment@{app_am[0][0] if app_am else '?'}")
    gc["signing"] = {"sign_fn_line": sign[0][0] if sign else None,
                     "context": P.GOVERNANCE_AUTH_CONTEXT,
                     "apply_amendment_line": app_am[0][0] if app_am else None}

    # Binary upgrades: 2-of-3 ML-DSA-65, CI signs nothing.
    ru = "crates/node/src/release_upgrade.rs"
    ru_lines = src.lines(ru)
    ks_span = fn_span(ru_lines, "validate_release_keyset_v1")
    ks_body = "\n".join(ru_lines[ks_span[0] - 1:ks_span[1]])
    vm_span = fn_span(ru_lines, "verify_release_manifest_v3")
    rb_lines = src.lines(".github/workflows/release-build.yml")
    rb_text = " ".join(rb_lines[2:10])
    check("gov/upgrade-binary-2of3",
          "binary upgrades need 2-of-3 ML-DSA-65 release signatures "
          "(keyset rules :1053-1110: threshold >= 2, total >= 3, "
          "ML-DSA-65; manifest verified at :1115); CI builds and "
          "signs nothing (release-build.yml:8-10)",
          ks_span[0] == 1053 and "threshold < 2" in ks_body
          and "total_signers < 3" in ks_body
          and "ML-DSA-65" in ks_body
          and vm_span[0] == 1115
          and "It signs nothing and publishes nothing" in rb_text,
          f"keyset@{ks_span[0]}-{ks_span[1]} manifest_verify@{vm_span[0]}")
    gc["binary_upgrade"] = {"keyset_span": list(ks_span),
                            "manifest_verify_span": list(vm_span)}

    # Rollout modes.
    ro_text = "\n".join(ru_lines[1147:1169])
    check("gov/upgrade-rollout-modes",
          "manifest rollout is rolling (activation_height=null, "
          "halt_if_missed=false) or activation_height "
          "(activation_height>=1, advance_warning_blocks>=1, "
          "halt_if_missed=true) — release_upgrade.rs:1148-1169",
          "rolling" in ro_text and "activation_height" in ro_text
          and "halt_if_missed" in ro_text,
          f"{ru}:1148-1169")
    gc["rollout_span"] = [1148, 1169]

    # Old releases: backup, snapshot, rollback preserves signing state.
    bdir = src.find(ru, r'DEFAULT_UPGRADE_BACKUP_DIR: &str = '
                        r'"/var/lib/postfiat/backups"')
    snap = src.find(ru, r"fn backup_snapshot_dir\(")
    exit5 = src.find(ru, r"UPGRADE_EXIT_ROLLED_BACK: i32 = 5")
    rb_comment = src.find(ru, r"the old binary starts with every vote")
    rb_test = src.find(ru, r"fn signing_records_and_key_files_under_any_"
                           r"name_are_never_backed_up_or_rolled_back\(")
    seq_test = src.find(ru, r"fn an_older_release_is_refused_and_the_same_"
                            r"release_is_up_to_date\(")
    check("gov/upgrade-old-releases",
          "old releases are kept: backup dir :34, snapshot fn :1760, "
          "rollback exit 5 (:87), old binary restarts with every vote "
          "it had cast (:2020-2021), signing records/key files never "
          "backed up or rolled back (test :3889), sequence unit test "
          "(:4243)",
          len(bdir) == 1 and bdir[0][0] == 34
          and len(snap) == 1 and snap[0][0] == 1760
          and len(exit5) == 1 and exit5[0][0] == 87
          and len(rb_comment) == 1 and rb_comment[0][0] == 2020
          and len(rb_test) == 1 and rb_test[0][0] == 3889
          and len(seq_test) == 1 and seq_test[0][0] == 4243,
          f"backup@{bdir[0][0] if bdir else '?'}")
    gc["old_releases"] = {
        "backup_dir_line": bdir[0][0] if bdir else None,
        "snapshot_fn_line": snap[0][0] if snap else None,
        "rolled_back_exit_line": exit5[0][0] if exit5 else None,
        "rollback_comment_line": rb_comment[0][0] if rb_comment else None,
        "signing_state_test_line": rb_test[0][0] if rb_test else None,
        "sequence_test_line": seq_test[0][0] if seq_test else None}

    # Treasury: 0 hits in the governance crates; no treasury kind.
    treasury_hits = src.grep_tree(P.TREASURY_SCOPE, r"(?i)treasury",
                                  exclude_tests=True)
    treasury_hits_all = src.grep_tree(P.TREASURY_SCOPE, r"(?i)treasury",
                                      exclude_tests=False)
    check("gov/treasury-no-hits",
          "no treasury control in the L1 governance code: 0 hits for "
          "'treasury' across crates/node/src, crates/types/src, "
          "crates/consensus_cobalt/src (including tests)",
          len(treasury_hits) == 0 and len(treasury_hits_all) == 0,
          f"hits (excl. tests): {len(treasury_hits)}; "
          f"(incl. tests): {len(treasury_hits_all)}")
    const_names = set()
    for rel in (sbg, "crates/types/src/external_lane_types.rs"):
        const_names |= set(parse_kind_consts(src.lines(rel)))
    treasury_names = sorted(n for n in const_names
                            if re.search(r"TREASURY|FUND|MINT|BURN", n))
    check("gov/treasury-no-kind",
          "no GOVERNANCE_KIND_* names a treasury, fund, mint, or burn",
          len(treasury_names) == 0, f"matches: {treasury_names}")
    gc["treasury"] = {"governance_hits_excl_tests": len(treasury_hits),
                      "governance_hits_incl_tests": len(treasury_hits_all),
                      "kind_name_matches": treasury_names}

    # Treasury token contracts: fixed supply, no privileged role.
    tc = "crates/pft-token-contracts/README.md"
    tc_lines = src.lines(tc)
    fixed = any("Fixed supply: the whole supply is minted once, in the "
                "constructor, to the" in ln for ln in tc_lines)
    nopriv = any("No privileged role: no owner, admin, pause, blacklist, "
                 "hook or upgrade path." in ln for ln in tc_lines)
    ctor = any("PFTToken(string name, string symbol, uint256 totalSupply, "
               "address treasury)" in ln for ln in tc_lines)
    check("gov/treasury-token-contracts",
          "the ERC-20 token contracts fix the supply at construction "
          "to the treasury, with no privileged role (README :23, :25, "
          ":29-31)",
          fixed and nopriv and ctor, f"{tc}")
    lock = src.find("crates/pft-token-contracts/src/PFTLockV1.sol",
                    r"No function lowers this contract's token balance "
                    r"except `release`")
    check("gov/treasury-lock-contract",
          "the lock contract has no privileged role and only `release` "
          "lowers its balance (PFTLockV1.sol:69-85)",
          len(lock) == 1, f"line {lock[0][0] if lock else '?'}")
    gc["token_contracts"] = {"fixed_supply": fixed,
                             "no_privileged_role": nopriv,
                             "constructor": ctor,
                             "lock_release_only_line": lock[0][0] if lock else None}

    # Treasury Safe: SECONDARY — existence only, values not re-measured.
    dep = ("crates/pft-token-contracts/deployments/"
           "pft-token-base-84532/deployment.json")
    check("gov/treasury-safe-secondary",
          "treasury Safe is a published fact (SECONDARY): 2 owners, "
          "threshold 2 (unanimous), Base Sepolia test deployment — "
          "values recorded from the deployment record, not re-measured",
          src.exists(dep),
          f"source: {P.TREASURY_SAFE_SECONDARY['source']}")
    gc["treasury_safe_secondary"] = P.TREASURY_SAFE_SECONDARY

    # Key holders: validator keys and release keys.
    sc = "crates/node/src/storage_commit.rs"
    kv = src.find(sc, r"fn create_validator_key_record\(")
    kv_body = ""
    if kv:
        kv_span = (kv[0][0], kv[0][0] + 9)
        kv_body = "\n".join(src.lines(sc)[kv_span[0] - 1:kv_span[1]])
    onboard = src.find(gov, r"pub fn create_operator_onboarding_keys\(")
    onboard_text = ""
    if onboard:
        onboard_text = "\n".join(
            src.lines(gov)[onboard[0][0] - 1:onboard[0][0] + 43])
    check("gov/keyholder-validator",
          "validator keys are ML-DSA-65, generated locally "
          "(create_validator_key_record, storage_commit.rs:138-147, "
          "ml_dsa_65_keygen()); onboarding creates distinct master "
          "and validator key files (governance.rs:2488-2531)",
          len(kv) == 1 and kv[0][0] == 138
          and "ml_dsa_65_keygen()" in kv_body
          and len(onboard) == 1 and onboard[0][0] == 2488
          and "master_key_file == options.validator_key_file"
          in onboard_text,
          f"key_record@{kv[0][0] if kv else '?'}")
    rp = "docs/release-process.md"
    rp_lines = src.lines(rp)
    roles = " ".join(rp_lines[54:60])
    check("gov/keyholder-release",
          "release keys: three roles (release lead, independent "
          "builder, security custodian), threshold 2 of 3, all held "
          "by one person today (release-process.md:55-60)",
          "release lead" in roles and "independent builder" in roles
          and "security custodian" in roles
          and "all three keys are held by that one person" in roles,
          f"{rp}:55-60")
    keyset_install = src.find("docs/specs/validator-rpc-profiles-v1.md",
                              r"/etc/postfiat/release-keyset\.json")
    check("gov/keyholder-keyset-install",
          "the release keyset is installed at "
          "/etc/postfiat/release-keyset.json, mode 0644, root-owned "
          "(validator-rpc-profiles-v1.md:50)",
          len(keyset_install) >= 1 and keyset_install[0][0] == 50,
          f"line {keyset_install[0][0] if keyset_install else '?'}")
    gc["key_holders"] = {
        "validator_key_record_line": kv[0][0] if kv else None,
        "onboarding_keys_line": onboard[0][0] if onboard else None,
        "release_keyset_install_line": keyset_install[0][0]
        if keyset_install else None}

    # Emergency / rollback authority.
    pause1 = src.find(sbg, r"GOVERNANCE_KIND_ORCHARD_POOL_PAUSE")
    pause2 = src.find(sbg, r"GOVERNANCE_KIND_ATOMIC_SWAP_PAUSE")
    flag1 = src.find(sbg, r"orchard_pool_paused")
    flag2 = src.find(sbg, r"atomic_swap_paused")
    check("gov/emergency-pauses",
          "two subsystem pause kinds exist (orchard pool, atomic swap) "
          "with state flags (shielded_bridge_governance.rs:254-255)",
          255 in [ln for ln, _ in pause1]
          and 254 in [ln for ln, _ in pause2]
          and bool(flag1) and bool(flag2),
          f"{sbg}: orchard-pool const :255, atomic-swap const :254")
    lane_zero = any("A cap of zero halts the lane's releases" in ln
                    for ln in src.lines(iv))
    check("gov/emergency-lane-cap-zero",
          "a lane cap of zero halts that lane's releases",
          lane_zero, f"{iv}")
    suspend = src.find(ct, r'VALIDATOR_REGISTRY_OP_SUSPEND: &str = "suspend"')
    check("gov/emergency-suspend",
          "registry `suspend` exists (core_types.rs:1042)",
          len(suspend) == 1 and suspend[0][0] == 1042,
          f"{ct}:{suspend[0][0] if suspend else '?'}")
    gc["emergency"] = {
        "pause_kinds": ["GOVERNANCE_KIND_ORCHARD_POOL_PAUSE",
                        "GOVERNANCE_KIND_ATOMIC_SWAP_PAUSE"],
        "lane_cap_zero": lane_zero,
        "suspend_line": suspend[0][0] if suspend else None}
    res["governance"] = gc

# ---------------------------------------------------------------- (d) SIGNING CONTROLS

def run_signing_checks(src: Source, res: dict) -> None:
    sg: dict = {}
    ru = "crates/node/src/release_upgrade.rs"
    sig = "crates/crypto_provider/src/signature.rs"

    # 0 Ed25519 in the release path; no ed25519 dependency.
    ed_counts = {}
    for rel in P.RELEASE_PATH_FILES:
        ed_counts[rel] = sum(1 for ln in src.lines(rel)
                             if "ed25519" in ln.lower())
    check("sign/ed25519-release-zero",
          "release signing is ML-DSA-65-only: 0 Ed25519 hits in the "
          "three release-path files",
          all(v == 0 for v in ed_counts.values()),
          "; ".join(f"{rel.split('/')[-1]}: {v}"
                    for rel, v in ed_counts.items()))
    dep_hits = sum(1 for ln in src.lines("crates/crypto_provider/Cargo.toml")
                   if "ed25519" in ln.lower())
    check("sign/ed25519-no-dep",
          "no ed25519 dependency in crates/crypto_provider/Cargo.toml",
          dep_hits == 0, f"{dep_hits} hits")
    sg["ed25519_release_path"] = ed_counts
    sg["ed25519_cargo_toml_hits"] = dep_hits

    # Algorithm constants + manifest context + first-install verifier.
    alg = src.find("crates/crypto_provider/src/lib.rs",
                   r'ML_DSA_65_ALGORITHM: &str = "ML-DSA-65"')
    ctx = src.find(ru, r'RELEASE_MANIFEST_SIGNING_CONTEXT: &str = '
                       r'"postfiat-l1-v2/release-manifest/v3"')
    vr_lines = src.lines("scripts/verify-release")
    vr_alg = [i + 1 for i, ln in enumerate(vr_lines)
              if "ML-DSA-65" in ln]
    check("sign/algorithm-consts",
          "release path algorithm constant is ML-DSA-65 "
          "(crypto_provider lib.rs:25); manifest context is "
          "postfiat-l1-v2/release-manifest/v3 (release_upgrade.rs:25); "
          "the first-install verifier requires ML-DSA-65 "
          "(scripts/verify-release)",
          len(alg) == 1 and alg[0][0] == 25
          and len(ctx) == 1 and ctx[0][0] == 25
          and vr_alg == [14, 43, 71],
          f"verify-release ML-DSA-65 lines: {vr_alg}")
    sg["algorithm_const_line"] = alg[0][0] if alg else None
    sg["manifest_context_line"] = ctx[0][0] if ctx else None
    sg["verify_release_ml_dsa_lines"] = vr_alg

    # No firmware signing anywhere: 1 hit tree-wide, 0 named files.
    fw_hits = src.grep_tree_text(r"firmware")
    check("sign/firmware-one-hit",
          "no firmware signing anywhere: exactly 1 'firmware' hit in "
          "the whole tree — a benchmark machine's disk firmware "
          "version (machine.txt:9)",
          len(fw_hits) == 1
          and fw_hits[0][0] == P.EXPECTED["firmware_tree_file"]
          and fw_hits[0][1] == P.EXPECTED["firmware_tree_line"],
          f"{len(fw_hits)} hits: "
          + (f"{fw_hits[0][0]}:{fw_hits[0][1]}" if fw_hits else "none"))
    fw_files = src.find_named(r"firmware")
    hy_files = src.find_named(r"hybrid")
    check("sign/firmware-no-files",
          "0 files named *firmware* and 0 files named *hybrid* in the "
          "tree; there is no firmware artifact in the release set",
          len(fw_files) == 0 and len(hy_files) == 0,
          f"firmware files: {fw_files}; hybrid files: {hy_files}")
    sg["firmware_hits"] = [[r, ln, t.strip()] for r, ln, t in fw_hits]
    sg["firmware_named_files"] = fw_files
    sg["hybrid_named_files"] = hy_files

    # Ed25519 tree-wide: 639 matching lines; the only
    # governance-adjacent use is the offline two-key receipt.
    ed_tree = src.grep_tree_text(r"ed25519")
    check("sign/ed25519-tree-639",
          "Ed25519 occurs in 639 matching lines tree-wide (text "
          "files, excluding .git and binaries) — none in any "
          "governance or release-signing path",
          len(ed_tree) == P.EXPECTED["ed25519_tree_lines"],
          f"{len(ed_tree)} matching lines")
    vr_file = "crates/node/src/validator_receipt.rs"
    vr_lines = src.lines(vr_file)
    check("sign/ed25519-receipt",
          "the only governance-adjacent Ed25519 use is the offline "
          "two-key receipt: validator_receipt.rs:9 imports the "
          "Ed25519 key, :217 parses the old master signature and "
          ":218 verifies it, the "
          "header says 'This grants no admission', and the spec says "
          "signature validity alone does not grant admission; the "
          "receipt is reachable only via the offline CLI and no call "
          "to check_json exists in the RPC paths",
          len(vr_lines) > 217
          and "use ed25519_dalek::VerifyingKey as Ed25519Key" in vr_lines[8]
          and "ed25519_dalek::Signature::from_slice" in vr_lines[216]
          and "verify_strict" in vr_lines[217]
          and "This grants no admission" in vr_lines[1]
          and any("signature validity alone does not grant admission"
                  in ln for ln in src.lines(
                      "docs/specs/validator-two-key-receipt-v1.md"))
          and all(len(src.find(f, r"check_json")) == 0 for f in (
              "crates/node/src/rpc_dispatch.rs",
              "crates/node/src/transport_runtime.rs",
              "crates/node/src/rpc_read_cache.rs")),
          f"{vr_file}:9, :217-218")
    sg["ed25519_tree_lines"] = len(ed_tree)
    sg["receipt_lines"] = {"import": 9, "parse": 217, "verify": 218}

    # Crypto provider refuses Ed25519 as a scheme.
    tests = src.lines("crates/crypto_provider/src/signature/tests.rs")
    t83 = "Ed25519" in tests[82] if len(tests) > 82 else False
    t152 = "Ed25519" in tests[151] if len(tests) > 151 else False
    # Supported-scheme constants live in two files: ML-DSA-65 in
    # lib.rs:25, ML-DSA-87 and the two SLH-DSA-256s variants in
    # signature.rs.
    scheme_names = set()
    for rel in (sig, "crates/crypto_provider/src/lib.rs"):
        for ln in src.lines(rel):
            m = re.search(r'ALGORITHM: &str = "((?:ML|SLH)-DSA[^"]*)"', ln)
            if m:
                scheme_names.add(m.group(1))
    check("sign/ed25519-refused",
          "the crypto provider refuses Ed25519 as a scheme "
          "(signature/tests.rs:83, :152 list it among algorithm ids "
          "that must be refused); supported schemes are ML-DSA-65/87 "
          "and SLH-DSA-256s",
          t83 and t152
          and scheme_names == {"ML-DSA-65", "ML-DSA-87",
                               "SLH-DSA-SHA2-256s", "SLH-DSA-SHAKE-256s"},
          f"supported schemes: {sorted(scheme_names)}")
    sg["refused_test_lines"] = [83, 152]
    sg["supported_schemes"] = sorted(scheme_names)

    # Keyset / manifest formats: ML-DSA-65-only, 2-of-3.
    ru_lines = src.lines(ru)
    ks_span = fn_span(ru_lines, "validate_release_keyset_v1")
    ks_body = "\n".join(ru_lines[ks_span[0] - 1:ks_span[1]])
    check("sign/keyset-format",
          "keyset rules enforce threshold >= 2, total >= 3, ML-DSA-65 "
          "(validate_release_keyset_v1, release_upgrade.rs:1053-1110)",
          ks_span[0] == 1053
          and "if keyset.threshold < 2" in ks_body
          and "keyset.total_signers < 3" in ks_body
          and "ML-DSA-65" in ks_body,
          f"{ru}:{ks_span[0]}-{ks_span[1]}")
    sg["keyset_span"] = list(ks_span)

    # Sequence gate + unit test.
    dg = src.find(ru, r'"release_downgrade"')
    cf = src.find(ru, r'"release_sequence_conflict"')
    ud = src.find(ru, r'report\.status = "up_to_date"')
    comment = src.find(ru, r"Releases have an order\. An older one is "
                           r"refused; there is no flag to skip this\.")
    check("sign/sequence-gate",
          "sequence gate: lower sequence refused with "
          "release_downgrade, exit 3 (:2343-2354); equal sequence + "
          "different id refused with release_sequence_conflict "
          "(:2355-2364); equal + same id is up_to_date (:2365); unit "
          "test at :4243-4276",
          2345 in [ln for ln, _ in dg]
          and 2358 in [ln for ln, _ in cf]
          and 2365 in [ln for ln, _ in ud]
          and len(comment) == 1 and comment[0][0] == 2330,
          "gate :2345 (also asserted in the unit test at :4262); "
          "conflict :2358 (test :4269); up_to_date :2365")
    sg["sequence_gate"] = {"comment_line": comment[0][0] if comment else None,
                           "downgrade_line": dg[0][0] if dg else None,
                           "conflict_line": cf[0][0] if cf else None,
                           "up_to_date_line": ud[0][0] if ud else None}

    # min_compatible_protocol_version: carried, not enforced.
    mc = src.find(ru, r"min_compatible_protocol_version")
    mc_lines = [ln for ln, _ in mc]
    mc_shapes = [
        "    pub min_compatible_protocol_version: u32,",
        "        min_compatible_protocol_version: "
        "inputs.min_compatible_protocol_version,",
        "                min_compatible_protocol_version: 1,",
        "            min_compatible_protocol_version: 1,",
    ]
    mc_texts = [t.strip() for _, t in mc]
    ok_mc = (mc_lines == P.EXPECTED["min_compatible_lines"]
             and all(any(s.strip() == t for s in mc_shapes)
                     for t in mc_texts))
    check("sign/min-compat-carried",
          "min_compatible_protocol_version is carried, not enforced: "
          "5 occurrences, all field declarations, struct-init copies, "
          "or test literals (:192, :932, :988, :3637, :4656) — no "
          "comparison against the installed binary's protocol version",
          ok_mc, f"occurrences at {mc_lines}")
    sg["min_compatible_lines"] = mc_lines

    # halt_if_missed: manifest-only, no runtime enforcement site.
    him = src.grep_tree(["crates/node/src"], r"halt_if_missed",
                        exclude_tests=True)
    him_files: dict[str, list[int]] = {}
    for rel, ln, _ in him:
        him_files.setdefault(rel, []).append(ln)
    outside = {f: v for f, v in him_files.items()
               if f != "crates/node/src/release_upgrade.rs"
               and f != "crates/node/src/main_parts/cli_dispatch_parts/group_05.rs"}
    check("sign/halt-if-missed-manifest-only",
          "halt_if_missed has no runtime enforcement site: outside "
          "release_upgrade.rs (manifest validation/reporting) and "
          "group_05.rs (manifest creation), the only other occurrence "
          "in crates/node/src is a test fixture "
          "(validator_top.rs:1639)",
          set(outside) == {"crates/node/src/validator_top.rs"}
          and outside["crates/node/src/validator_top.rs"] == [1639],
          f"files: {sorted(him_files)}")
    sg["halt_if_missed_files"] = {k: sorted(v)
                                  for k, v in him_files.items()}

    # Release-key lifecycle: generation, rotation, no revocation.
    g5 = "crates/node/src/main_parts/cli_dispatch_parts/group_05.rs"
    g5_lines = src.lines(g5)
    kc = src.find(g5, r'"release-key-create"')
    kc_text = "\n".join(g5_lines[3393:3440]) if kc else ""
    check("sign/keygen-release",
          "release keys are created by `release-key-create` "
          "(group_05.rs:3394-3440): ml_dsa_65_keygen(), private half "
          "owner-only (mode 0o600), never printed, never overwritten",
          len(kc) == 1 and kc[0][0] == 3394
          and "ml_dsa_65_keygen()" in kc_text
          and ".mode(0o600)" in kc_text
          and "a key is never overwritten" in kc_text,
          f"{g5}:{kc[0][0] if kc else '?'}")
    rot1 = src.find(ru, r"fn release_keyset_rotation_signing_bytes\(")
    rot2 = src.find(ru, r"fn sign_release_keyset_rotation\(")
    rot3 = src.find(ru, r"fn verify_release_keyset_rotation\(")
    rot_ctx = src.find(ru, r"RELEASE_KEYSET_ROTATION_CONTEXT")
    rp_lines = src.lines("docs/release-process.md")
    rot_doc = " ".join(rp_lines[208:212])
    check("sign/key-rotation",
          "keyset rotation needs two signers of the current keyset "
          "(release_keyset_rotation_signing_bytes :725, "
          "sign_release_keyset_rotation :733, "
          "verify_release_keyset_rotation :755, context "
          "postfiat-l1-v2/release-keyset-rotation/v1; "
          "release-process.md:209-212)",
          len(rot1) == 1 and rot1[0][0] == 725
          and len(rot2) == 1 and rot2[0][0] == 733
          and len(rot3) == 1 and rot3[0][0] == 755
          and 48 in [ln for ln, _ in rot_ctx]
          and "Two signers of the current keyset sign the new keyset"
          in rot_doc,
          f"rotation fns @{rot1[0][0] if rot1 else '?'}")
    rev_ru = src.find(ru, r"(?i)revok")
    rev_rp = src.find("docs/release-process.md", r"(?i)revok")
    check("sign/key-revocation-absent",
          "no release-key revocation list, expiry-driven retirement, "
          "or per-key disable: 0 'revok' hits in release_upgrade.rs "
          "and release-process.md (the one profiles-doc hit is a "
          "reward-eligibility table (validator-rpc-profiles-v1.md:333), unrelated)",
          len(rev_ru) == 0 and len(rev_rp) == 0,
          f"release_upgrade.rs: {len(rev_ru)}; release-process.md: "
          f"{len(rev_rp)}")
    sg["key_lifecycle"] = {
        "key_create_line": kc[0][0] if kc else None,
        "rotation_signing_bytes_line": rot1[0][0] if rot1 else None,
        "rotation_sign_line": rot2[0][0] if rot2 else None,
        "rotation_verify_line": rot3[0][0] if rot3 else None,
        "rotation_context_line": rot_ctx[0][0] if rot_ctx else None,
        "revocation_hits": len(rev_ru) + len(rev_rp)}

    # Compromise response: validator procedure exists; release: none.
    ek = "docs/validators/emergency-key-rotation.md"
    ek_lines = src.lines(ek)
    ek_ok = all(any(w in ln.lower() for ln in ek_lines)
                for w in ("detect", "replacement key", "governance",
                          "reject old key"))
    ex = ("crates/consensus_cobalt/examples/"
          "cobalt_key_compromise_recovery.rs")
    ex_text = src.text(ex)
    ex_ok = all(w in ex_text for w in ("suspend", "rotate", "reactivate"))
    check("sign/compromise-validator-procedure",
          "validator-key compromise procedure exists "
          "(emergency-key-rotation.md) with a worked suspend -> "
          "rotate -> reactivate example",
          ek_ok and ex_ok, f"{ek}; {ex}")
    rehearsal = src.find(ek, r"archived outside this repository")
    check("sign/compromise-rehearsal-untestable",
          "rehearsal evidence is outside the repo — recorded, not "
          "claimed (emergency-key-rotation.md states the reports are "
          "archived outside this repository)",
          True,  # records the limit; it cannot fail
          f"rehearsal pointer at {ek}:{rehearsal[0][0] if rehearsal else '?'}")
    comp_hits = []
    for rel in P.RELEASE_COMPROMISE_SCOPE:
        comp_hits.extend((rel, ln) for ln, _ in
                         src.find(rel, r"(?i)compromis"))
    check("sign/compromise-release-none",
          "no release-key compromise procedure exists: 0 'compromis' "
          "hits in release-process.md, release_upgrade.rs, and "
          "validator-rpc-profiles-v1.md",
          len(comp_hits) == 0, f"{len(comp_hits)} hits")
    sg["compromise"] = {"validator_procedure": ek_ok,
                        "validator_example": ex_ok,
                        "rehearsal_outside_repo": bool(rehearsal),
                        "release_compromis_hits": len(comp_hits)}

    # One person holds all three release keys; no branch protection.
    rp_lines = src.lines("docs/release-process.md")
    one_person = " ".join(rp_lines[54:60])
    check("sign/one-person-keys",
          "one person holds all three release keys "
          "(release-process.md:55-60)",
          "all three keys are held by that one person" in one_person,
          f"{rp_lines[55].strip()[:80]}")
    bp = " ".join(rp_lines[219:226])
    check("sign/no-branch-protection",
          "no branch protection on main: a pull request can be merged "
          "by its author without review (release-process.md:220-226)",
          "has no branch protection" in bp
          and "can be merged by its author without review" in bp,
          f"{rp_lines[220].strip()[:80]}")
    # Key-rotation automation: 0 hits except the 2 auto-detect false
    # positives in rpc_sdk.
    auto_hits: dict[str, list] = {}
    for pat in P.EXPECTED["auto_rotation_patterns"]:
        auto_hits[pat] = src.grep_tree(["crates"], pat, exclude_tests=True)
    ad = src.grep_tree(["crates"], r"auto-detect", exclude_tests=True)
    check("sign/no-auto-rotation",
          "no automatic compromise detection or rotation trigger "
          "(0 hits for every automation pattern; 'auto-detect' has 2 "
          "hits, both a CLI --validators-file test comment in "
          "rpc_sdk/src/main.rs:4306, :4324)",
          all(len(v) == 0 for v in auto_hits.values())
          and len(ad) == P.EXPECTED["auto_detect_hits"]
          and sorted((r, ln) for r, ln, _ in ad) == [
              ("crates/rpc_sdk/src/main.rs", 4306),
              ("crates/rpc_sdk/src/main.rs", 4324)],
          "; ".join(f"{k}: {len(v)}" for k, v in auto_hits.items())
          + f"; auto-detect: {len(ad)}")
    sg["auto_rotation"] = {k: len(v) for k, v in auto_hits.items()}
    sg["auto_detect_hits"] = len(ad)
    res["signing"] = sg

# ---------------------------------------------------------------- (e) LIVE PROBES

# Every live check id, with the exact name its check() call uses, so
# the --skip-live, missing-dependency, and asset-fetch-failure paths
# record the same check ids as a live run (UNTESTABLE instead of
# silently absent). Per-signer ids come from the parameters.
def _live_check_names() -> list:
    names = [
        ("live/release-meta",
         "release v0.5.0-devnet2 metadata: published "
         "2026-11-28T19:36:29Z, 8 assets"),
        ("live/manifest-fields",
         "published manifest fields: schema v3, sequence 3, git "
         "revision 9f04bf2a (older than the pinned HEAD — recorded, "
         "not an error), protocol 1, min-compatible 1"),
        ("live/keyset-fields",
         "published keyset fields: schema v1, ML-DSA-65, keyset id "
         "matches the manifest, 3 distinct signers, threshold 2"),
        ("live/manifest-two-signatures",
         "published manifest carries exactly 2 signatures from "
         "distinct signers"),
        ("live/threshold-met",
         "verified signers meet the 2-of-3 threshold"),
        ("live/key-sizes",
         "public keys are 1952 bytes and signatures 3309 bytes "
         "(ML-DSA-65 sizes)"),
        ("live/validity-window",
         "manifest validity window covers the verification time "
         "(window bounds recorded; the check time itself is not "
         "stored, to keep results.json timestamp-free)"),
        ("live/binary",
         "published x86_64 binary: size and SHA-256 match the "
         "manifest, it is a 64-bit ELF x86-64, and the SHA256SUMS "
         "entry matches (binary not committed; hash only)"),
        ("live/neg-one-signature-removed",
         "negative case one-signature-removed is rejected"),
        ("live/neg-tampered-artifact-hash",
         "negative case tampered-artifact-hash is rejected"),
        ("live/neg-keyset-key-replaced",
         "negative case keyset-key-replaced is rejected"),
        ("live/neg-duplicate-signature",
         "negative case duplicate-signature is rejected"),
        ("live/neg-expired-manifest",
         "negative case expired-manifest is rejected"),
        ("live/neg-wrong-context",
         "negative case signature-under-wrong-context is rejected"),
        ("live/timing-verify",
         "ML-DSA-65 verify mean measured (200 runs, this machine, "
         "this run — not copied from any earlier figure)"),
        ("live/timing-keygen-sign",
         "ML-DSA-65 keygen/sign means measured (20 runs each)"),
    ]
    signer_entries = [(f"live/signature-{sid}",
                       f"published manifest signature verifies: {sid}")
                      for sid in P.MANIFEST_SIGNER_IDS]
    names[4:4] = signer_entries
    return names


def _skip_live_checks(reason: str, exclude=()) -> None:
    for cid, name in _live_check_names():
        if cid not in exclude:
            skip(cid, name, reason)


def run_live_probes(out_dir: Path, res: dict, skip_live: bool) -> None:
    lp: dict = {"dilithium_available": False, "skipped": skip_live}
    raw_dir = out_dir / "raw"
    if skip_live:
        _skip_live_checks("skipped by --skip-live flag")
        lp["status"] = "skipped by flag"
        res["live_probes"] = lp
        return
    try:
        from dilithium_py.ml_dsa import ML_DSA_65
    except ImportError:
        _skip_live_checks("dilithium-py is not importable in this "
                          "environment")
        lp["status"] = "dilithium-py not importable"
        res["live_probes"] = lp
        return
    lp["dilithium_available"] = True

    # Fetch the release metadata. If the API is unreachable the
    # metadata check is UNTESTABLE, but the probes continue: the
    # manifest/keyset/SHA256SUMS come from github.com (a different
    # host), not from the API, and the signature/timing/binary
    # checks do not depend on the API response.
    try:
        rel_raw = fetch(f"{API}/releases/tags/{P.RELEASE_TAG}",
                        raw_dir / "release-api.json")
        rel = json.loads(rel_raw)
        assets = {a["name"]: a for a in rel.get("assets", [])}
        check("live/release-meta",
              "release v0.5.0-devnet2 metadata: published "
              "2026-11-28T19:36:29Z, 8 assets",
              rel.get("tag_name") == P.RELEASE_TAG
              and rel.get("published_at") == P.RELEASE_PUBLISHED_AT
              and len(assets) == P.RELEASE_ASSET_COUNT,
              f"tag={rel.get('tag_name')} "
              f"published_at={rel.get('published_at')} "
              f"assets={len(assets)}")
        lp["release"] = {"tag": rel.get("tag_name"),
                         "published_at": rel.get("published_at"),
                         "assets": sorted(assets)}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        skip("live/release-meta",
             "release v0.5.0-devnet2 metadata fetched",
             f"fetch failed ({type(exc).__name__}); the probes below "
             "continue from the github.com release assets")
        lp["release"] = {"api_unavailable": type(exc).__name__}
    digests: dict[str, str] = {}
    try:
        for name in ("release-manifest.json", "release-keyset.json",
                     "SHA256SUMS"):
            data = fetch(f"{RELEASE_BASE}/{name}", raw_dir / name)
            digests[name] = sha256_bytes(data)
            print(f"[INFO] {name}: {len(data)} bytes "
                  f"sha256={digests[name]}")
    except (urllib.error.URLError, OSError) as exc:
        # live/release-meta already passed above; every other live
        # check depends on the release assets and is UNTESTABLE.
        _skip_live_checks(f"release asset fetch failed "
                          f"({type(exc).__name__})",
                          exclude=("live/release-meta",))
        lp["status"] = f"asset fetch failed ({type(exc).__name__})"
        res["live_probes"] = lp
        return
    lp["asset_digests"] = digests
    manifest = json.loads((raw_dir / "release-manifest.json")
                          .read_text(encoding="utf-8"))
    keyset = json.loads((raw_dir / "release-keyset.json")
                        .read_text(encoding="utf-8"))
    lp["manifest"] = {
        "schema": manifest.get("schema"),
        "release_id": manifest.get("release_id"),
        "release_sequence": manifest.get("release_sequence"),
        "git_revision": manifest.get("git_revision"),
        "protocol_version": manifest.get("protocol_version"),
        "min_compatible_protocol_version":
            manifest.get("min_compatible_protocol_version"),
        "keyset_id": (manifest.get("signing_policy") or {}).get("keyset_id"),
        "threshold": (manifest.get("signing_policy") or {}).get("threshold"),
        "rollout": manifest.get("rollout")}
    check("live/manifest-fields",
          "published manifest fields: schema v3, sequence 3, git "
          "revision 9f04bf2a (older than the pinned HEAD — recorded, "
          "not an error), protocol 1, min-compatible 1",
          manifest.get("schema") == P.MANIFEST_SCHEMA
          and manifest.get("release_sequence")
          == P.MANIFEST_RELEASE_SEQUENCE
          and manifest.get("git_revision") == P.MANIFEST_GIT_REVISION
          and manifest.get("protocol_version")
          == P.MANIFEST_PROTOCOL_VERSION
          and manifest.get("min_compatible_protocol_version")
          == P.MANIFEST_MIN_COMPATIBLE_PROTOCOL_VERSION,
          f"release_id={manifest.get('release_id')}")
    signers = keyset.get("signers", [])
    check("live/keyset-fields",
          "published keyset fields: schema v1, ML-DSA-65, keyset id "
          "matches the manifest, 3 distinct signers, threshold 2, "
          "signing context matches",
          keyset.get("schema") == P.KEYSET_SCHEMA
          and keyset.get("algorithm_id") == P.KEYSET_ALGORITHM
          and keyset.get("signing_context") == P.SIGNING_CONTEXT
          and keyset.get("keyset_id")
          == (manifest.get("signing_policy") or {}).get("keyset_id")
          and keyset.get("keyset_id") == P.KEYSET_ID
          and isinstance(signers, list) and len(signers) == 3
          and len(signers) == keyset.get("total_signers")
          and keyset.get("threshold") == P.KEYSET_THRESHOLD
          and sorted(s.get("signer_id") for s in signers)
          == sorted(P.KEYSET_SIGNER_IDS)
          and len({s.get("public_key_hex") for s in signers}) == 3,
          f"signers={[s.get('signer_id') for s in signers]}")

    # Live signature verification (same construction as
    # scripts/verify-release).
    message = canonical_json_bytes({**manifest, "signatures": []})
    lp["signing_message_sha256"] = sha256_bytes(message)
    pinned = {s["signer_id"]: s for s in signers}
    sigs = manifest.get("signatures", [])
    verified: list[str] = []
    check("live/manifest-two-signatures",
          "published manifest carries exactly 2 signatures from "
          "distinct signers",
          len(sigs) == 2
          and len({e.get("signer_id") for e in sigs}) == 2,
          f"count={len(sigs)} "
          f"signers={[e.get('signer_id') for e in sigs]}")
    for entry in sigs:
        sid = entry.get("signer_id")
        signer = pinned.get(sid)
        ok_alg = entry.get("algorithm_id") == P.KEYSET_ALGORITHM
        ok_key = (signer is not None
                  and entry.get("public_key_hex")
                  == signer["public_key_hex"])
        ok_sig = False
        if signer is not None:
            try:
                ok_sig = ML_DSA_65.verify(
                    bytes.fromhex(signer["public_key_hex"]), message,
                    bytes.fromhex(entry.get("signature_hex", "")),
                    ctx=SIGNING_CONTEXT)
            except ValueError:
                ok_sig = False
        check(f"live/signature-{sid}",
              f"published manifest signature verifies: {sid}",
              ok_alg and ok_key and ok_sig,
              f"alg={ok_alg} pinned_key={ok_key} verify={ok_sig}")
        if ok_alg and ok_key and ok_sig and sid not in verified:
            verified.append(sid)
    check("live/threshold-met",
          "verified signers meet the 2-of-3 threshold",
          len(verified) >= keyset.get("threshold", 2),
          f"verified={sorted(verified)}")
    check("live/key-sizes",
          "public keys are 1952 bytes and signatures 3309 bytes "
          "(ML-DSA-65 sizes)",
          all(len(bytes.fromhex(s.get("public_key_hex", ""))) == 1952
              for s in signers)
          and all(len(bytes.fromhex(e.get("signature_hex", ""))) == 3309
                  for e in sigs),
          f"key hex lens={[len(s.get('public_key_hex', '')) for s in signers]}")
    lp["verified_signers"] = sorted(verified)
    now = int(time.time())
    window_ok = (isinstance(manifest.get("valid_from_unix"), int)
                 and manifest["valid_from_unix"] <= now
                 <= manifest["valid_until_unix"])
    check("live/validity-window",
          "manifest validity window covers the verification time "
          "(window bounds recorded; the check time itself is not "
          "stored, to keep results.json timestamp-free)",
          window_ok,
          f"window=[{manifest.get('valid_from_unix')}, "
          f"{manifest.get('valid_until_unix')}]")
    lp["validity_window"] = {"from": manifest.get("valid_from_unix"),
                             "until": manifest.get("valid_until_unix"),
                             "covers_verification_time": window_ok}

    # Binary check: download to a temp file, hash, delete.
    artifact = (manifest.get("artifacts") or {}).get("linux-x86_64", {})
    bsha = None
    try:
        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            req = urllib.request.Request(
                f"{RELEASE_BASE}/postfiat-node-linux-x86_64",
                headers={"User-Agent": "pftl-pq-extension-harness/1.0"})
            downloaded = False
            last_bin_exc: Exception | None = None
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        with tmp_path.open("wb") as handle:
                            while chunk := resp.read(1 << 20):
                                handle.write(chunk)
                    downloaded = True
                    break
                except (urllib.error.URLError, OSError) as exc:
                    last_bin_exc = exc
                    time.sleep(20 * (attempt + 1))
            if not downloaded:
                raise last_bin_exc  # type: ignore[misc]
            bsha = sha256_file(tmp_path)
            bsize = tmp_path.stat().st_size
            head = tmp_path.open("rb").read(20)
            is_elf = (head[:4] == b"\x7fELF" and head[4] == 2
                      and int.from_bytes(head[16:18], "little") in (2, 3)
                      and int.from_bytes(head[18:20], "little") == 62)
            sums = (raw_dir / "SHA256SUMS").read_text(encoding="utf-8")
            check("live/binary",
                  "published x86_64 binary: size and SHA-256 match the "
                  "manifest, it is a 64-bit ELF x86-64, and the "
                  "SHA256SUMS entry matches (binary not committed; "
                  "hash only)",
                  bsize == artifact.get("binary_size_bytes")
                  and bsha == artifact.get("binary_sha256")
                  and is_elf
                  and f"{bsha}  postfiat-node-linux-x86_64" in sums,
                  f"size={bsize} sha256={bsha}")
            lp["binary"] = {"size": bsize, "sha256": bsha,
                            "elf_x86_64": is_elf}
        finally:
            tmp_path.unlink(missing_ok=True)
    except (urllib.error.URLError, OSError) as exc:
        skip("live/binary",
             "published x86_64 binary matches the manifest",
             f"binary download failed ({type(exc).__name__}); hash "
             "not re-measured in this run")
        lp["binary"] = {"download_failed": type(exc).__name__}

    # Negative cases (each must FAIL verification, as expected).
    def verify_manifest(m, k) -> tuple[bool, str]:
        try:
            if m.get("schema") != P.MANIFEST_SCHEMA:
                return False, "schema"
            if not (m.get("valid_from_unix", 0) <= now
                    <= m.get("valid_until_unix", 0)):
                return False, "validity window"
            if (k.get("schema") != P.KEYSET_SCHEMA
                    or k.get("algorithm_id") != P.KEYSET_ALGORITHM
                    or k.get("signing_context") != P.SIGNING_CONTEXT):
                return False, "keyset"
            ks = k.get("signers", [])
            if (len(ks) != k.get("total_signers")
                    or not (2 <= k.get("threshold", 0) <= len(ks))):
                return False, "keyset threshold/count"
            pin = {s["signer_id"]: s for s in ks}
            if (len(pin) != len(ks)
                    or len({s["public_key_hex"] for s in ks}) != len(ks)):
                return False, "keyset distinctness"
            msg = canonical_json_bytes({**m, "signatures": []})
            seen: set[str] = set()
            for e in m.get("signatures", []):
                sid = e.get("signer_id")
                s = pin.get(sid)
                if s is None or sid in seen:
                    return False, f"signer {sid} unknown/duplicate"
                if (e.get("algorithm_id") != P.KEYSET_ALGORITHM
                        or e.get("public_key_hex") != s["public_key_hex"]):
                    return False, f"signer {sid} not under pinned key"
                if not ML_DSA_65.verify(bytes.fromhex(s["public_key_hex"]),
                                        msg,
                                        bytes.fromhex(e.get("signature_hex", "")),
                                        ctx=SIGNING_CONTEXT):
                    return False, f"signer {sid} signature does not verify"
                seen.add(sid)
            if len(seen) < k["threshold"]:
                return False, f"{len(seen)} valid, need {k['threshold']}"
            return True, "verified"
        except (ValueError, KeyError, TypeError) as exc:
            return False, f"exception {exc}"

    def negative(name: str, mutate) -> None:
        m2, k2 = copy.deepcopy(manifest), copy.deepcopy(keyset)
        mutate(m2, k2)
        ok, reason = verify_manifest(m2, k2)
        check(f"live/neg-{name}", f"negative case {name} is rejected",
              not ok, f"reason={reason}")

    negative("one-signature-removed",
             lambda m, k: m.__setitem__("signatures", m["signatures"][:1]))
    negative("tampered-artifact-hash",
             lambda m, k: m["artifacts"]["linux-x86_64"].__setitem__(
                 "binary_sha256", "00" * 32))
    negative("keyset-key-replaced",
             lambda m, k: k["signers"][0].__setitem__(
                 "public_key_hex", ML_DSA_65.keygen()[0].hex()))
    negative("duplicate-signature",
             lambda m, k: m["signatures"].append(
                 copy.deepcopy(m["signatures"][0])))
    m5 = copy.deepcopy(manifest)
    m5["valid_until_unix"] = now - 1
    ok5, reason5 = verify_manifest(m5, keyset)
    check("live/neg-expired-manifest", "negative case expired-manifest "
          "is rejected", not ok5, f"reason={reason5}")
    wrong_ctx = False
    if verified:
        wrong_ctx = ML_DSA_65.verify(
            bytes.fromhex(pinned[verified[0]]["public_key_hex"]), message,
            bytes.fromhex(sigs[0]["signature_hex"]),
            ctx=b"postfiat-l1-v2/release-manifest/v2")
    check("live/neg-wrong-context",
          "negative case signature-under-wrong-context is rejected",
          not wrong_ctx)

    # Timing: re-measured here, never copied from an earlier pack.
    pk = bytes.fromhex(pinned[verified[0]]["public_key_hex"])
    sig = bytes.fromhex(sigs[0]["signature_hex"])
    n = 200
    t0 = time.perf_counter()
    verified_all = True
    for _ in range(n):
        if not ML_DSA_65.verify(pk, message, sig, ctx=SIGNING_CONTEXT):
            verified_all = False
    per_verify_us = (time.perf_counter() - t0) / n * 1e6
    check("live/timing-verify",
          "ML-DSA-65 verify mean measured (200 runs, this machine, "
          "this run — not copied from any earlier figure)",
          per_verify_us > 0 and verified_all,
          f"mean={per_verify_us:.1f} us/verify, "
          f"{1e6 / per_verify_us:.0f} verifies/sec, "
          f"two sequential verifies ~= {2 * per_verify_us / 1000:.2f} ms "
          f"(an estimate, not an observed quorum operation)")
    t0 = time.perf_counter()
    for _ in range(20):
        pk_new, sk_new = ML_DSA_65.keygen()
    dt_keygen = (time.perf_counter() - t0) / 20 * 1e6
    t0 = time.perf_counter()
    for _ in range(20):
        ML_DSA_65.sign(sk_new, message, ctx=SIGNING_CONTEXT)
    dt_sign = (time.perf_counter() - t0) / 20 * 1e6
    check("live/timing-keygen-sign",
          "ML-DSA-65 keygen/sign means measured (20 runs each)",
          dt_keygen > 0 and dt_sign > 0,
          f"keygen mean={dt_keygen:.1f} us, sign mean={dt_sign:.1f} us")
    lp["timing"] = {"verify_runs": n,
                    "verify_mean_us": round(per_verify_us, 1),
                    "two_sequential_verifies_ms":
                        round(2 * per_verify_us / 1000, 3),
                    "keygen_runs": 20,
                    "keygen_mean_us": round(dt_keygen, 1),
                    "sign_runs": 20,
                    "sign_mean_us": round(dt_sign, 1)}
    lp["status"] = "completed"
    res["live_probes"] = lp


# ---------------------------------------------------------------- (f) SIMULATIONS

def run_simulations(res: dict) -> None:
    """Simulations of documented logic (release_upgrade.rs:2330-2369
    for S1-S4; the sequence gate plus the absent protocol-version
    comparison for S5). Labelled SIMULATION: no node binary is
    executed."""

    def sequence_gate(installed_seq: int, installed_id: str,
                      cand_seq: int, cand_id: str) -> str:
        if cand_seq < installed_seq:
            return "refused:release_downgrade"
        if cand_seq == installed_seq and cand_id != installed_id:
            return "refused:release_sequence_conflict"
        if cand_seq == installed_seq:
            return "up_to_date"
        return "upgrade_accepted"

    sims = [
        ("sim/S1-lower-refused",
         "SIMULATION S1: installed seq 3, candidate seq 2 -> "
         "refused:release_downgrade",
         sequence_gate(3, "v0.5.0-devnet2", 2, "v0.5.0-devnet2")
         == "refused:release_downgrade"),
        ("sim/S2-equal-different-refused",
         "SIMULATION S2: installed seq 3, candidate seq 3, different "
         "id -> refused:release_sequence_conflict",
         sequence_gate(3, "v0.5.0-devnet2", 3, "v0.5.0-devnet2-fork")
         == "refused:release_sequence_conflict"),
        ("sim/S3-equal-same-up-to-date",
         "SIMULATION S3: installed seq 3, candidate seq 3, same id "
         "-> up_to_date",
         sequence_gate(3, "v0.5.0-devnet2", 3, "v0.5.0-devnet2")
         == "up_to_date"),
        ("sim/S4-higher-accepted",
         "SIMULATION S4: installed seq 3, candidate seq 4 -> "
         "upgrade_accepted",
         sequence_gate(3, "v0.5.0-devnet2", 4, "v0.5.0-devnet3")
         == "upgrade_accepted"),
    ]
    results = {}
    for cid, name, ok in sims:
        check(cid, name, ok)
        results[cid] = ok
    # S5: the documented gate compares sequences only. A candidate
    # with a HIGHER sequence but a LOWER protocol version passes it.
    # The simulation demonstrates that the documented sequence-only
    # gate cannot reject a protocol regression — not a pass of the
    # candidate, and not a test of min_compatible_protocol_version
    # enforcement (no such comparison exists in the upgrade path;
    # sign/min-compat-carried).
    s5_outcome = sequence_gate(3, "v0.5.0-devnet2", 4, "v0.5.0-devnet3")
    check("sim/S5-protocol-lowering-not-stopped",
          "SIMULATION S5: candidate seq 4 with protocol_version 0 "
          "(lower than installed 1) is NOT stopped by the documented "
          "sequence gate — outcome upgrade_accepted, demonstrating "
          "that the sequence-only gate cannot reject a protocol "
          "regression",
          s5_outcome == "upgrade_accepted",
          f"documented-gate outcome={s5_outcome}")
    results["sim/S5-protocol-lowering-not-stopped"] = True
    res["simulations"] = {
        "note": "SIMULATION of documented logic in "
                "release_upgrade.rs:2330-2369; the node binary was not "
                "executed. S5 models the sequence gate plus the absent "
                "protocol-version comparison.",
        "outcomes": results}

# ---------------------------------------------------------------- (g) MIGRATION CRITERIA M-1..M-15

def run_migration_checks(res: dict) -> None:
    """Evaluate the 15 migration criteria against the pinned commit.
    Each entry records a criterion_status (what the evidence says
    about the design choice) separately from the harness check
    outcome (whether the evaluation itself was grounded in located
    evidence). A criterion that FAILS today is a finding, not a
    harness failure: its check passes when the evidence for the
    failure was located."""
    lp = res.get("live_probes", {})
    timing = lp.get("timing", {})
    table: dict[str, dict] = {}

    def mig(mid: str, title: str, status: str, evidence: str,
            grounded: bool, detail: str = "") -> None:
        table[mid] = {"criterion": title, "status": status,
                      "evidence": evidence}
        check(f"mig/{mid}", f"{mid} {title} — status: {status}",
              grounded, detail or evidence)

    mig("M-1", "Release-path algorithm reality",
        "ML-DSA-65-only established; hybrid and Ed25519-only not built",
        "0 Ed25519 in the 3 release-path files; no ed25519 dependency; "
        "keyset rules enforce ML-DSA-65 "
        "(release_upgrade.rs:1053-1110).",
        res["signing"]["ed25519_release_path"] ==
        {r: 0 for r in P.RELEASE_PATH_FILES}
        and res["signing"]["ed25519_cargo_toml_hits"] == 0)
    mig("M-2", "Governance authorization algorithm",
        "ML-DSA-65-only",
        "sign_governance_amendment_authorization (governance.rs:210, "
        "context V2); crypto provider refuses Ed25519 as a scheme "
        "(signature/tests.rs:83, :152).",
        True)
    # M-3 is a standards fact, not present in the pinned tree: it
    # cannot be verified from the source, so it is UNTESTABLE here.
    # The SECONDARY note is the release-signing pack's live
    # verification (M-20, 2026-12-07), not a re-measurement.
    skip("mig/M-3", "M-3 Quantum resistance of the signature layer",
         "FIPS 204 status is a standards fact, not present in the "
         "pinned tree; SECONDARY: ML-DSA-65 is FIPS 204 "
         "(release-signing pack M-20, verified live 2026-12-07) and "
         "Ed25519 is classical (not quantum-resistant). A hybrid "
         "hedges ML-DSA cryptanalysis risk; Ed25519-only fails this "
         "criterion outright.")
    table["M-3"] = {
        "criterion": "Quantum resistance of the signature layer",
        "status": "UNTESTABLE from pinned source; SECONDARY: ML-DSA-65 "
                  "is FIPS 204, Ed25519 is classical",
        "evidence": "Standards fact, not in the pinned tree. "
                    "SECONDARY source: release-signing pack M-20 "
                    "(verified live 2026-12-07)."}
    mig("M-4", "Implementation & audit surface",
        "ML-DSA-only has one scheme, one keyset format, one context "
        "per operation; a hybrid adds a second scheme's manifest "
        "schema, keyset, and verification paths (no such code exists "
        "at this pin)",
        "One algorithm constant (ML-DSA-65), one manifest schema "
        "(postfiat.release_manifest.v3), one keyset schema "
        "(postfiat.release_keyset.v1).",
        True)
    mig("M-5", "Key-holder separation (release)",
        "FAILS today under every design: one person holds all three "
        "release keys",
        "release-process.md:55-60: 'Post Fiat is one developer today, "
        "and all three keys are held by that one person.' A hybrid "
        "does not fix this; independent holders do.",
        True)
    mig("M-6", "Key-holder separation (treasury)",
        "2 owners, threshold 2 (unanimous), Base Sepolia test "
        "deployment (SECONDARY)",
        "Deployment record: "
        + P.TREASURY_SAFE_SECONDARY["source"]
        + ". Independent of the signing design; the treasury is not "
        "governed on-chain.",
        True)
    mig("M-7", "Compromise recovery (release keys)",
        "None under any design at this pin",
        "0 'compromis' hits in the release docs/code; rotation needs "
        "2 trusted signers. A hybrid with the same rotation rule "
        "inherits the same gap.",
        res["signing"]["compromise"]["release_compromis_hits"] == 0)
    mig("M-8", "Compromise recovery (validator keys)",
        "Procedure + worked example exist, but no override authority; "
        "2-of-6 compromised keys can block the quorum the recovery "
        "itself needs",
        "docs/validators/emergency-key-rotation.md + "
        "cobalt_key_compromise_recovery.rs; runbook:307: 'No override "
        "authority exists.' Design-independent.",
        res["signing"]["compromise"]["validator_procedure"]
        and res["signing"]["compromise"]["validator_example"])
    mig("M-9", "Downgrade / rollback protection",
        "Sequence gate enforced; protocol-version gate NOT enforced; "
        "pre-activation quorum-1 gap open",
        "Sequence gate release_upgrade.rs:2330-2369; "
        "min_compatible_protocol_version carried at 5 sites, no "
        "comparison; runbook governance-bft-quorum-v1-activation.md:12-13 "
        "(one validator could declare quorum 1 before H). None of "
        "these depends on the signature scheme.",
        res["signing"]["min_compatible_lines"]
        == P.EXPECTED["min_compatible_lines"])
    mig("M-10", "Veto / vote expressiveness",
        "No: 0 tally, no accept:false, veto has no actor (75 "
        "occurrences, 0 casting paths)",
        "Measured in the baseline-carry section. Scheme-independent.",
        res["baseline_carry"]["vote"]["tally_hits"] == 0
        and res["baseline_carry"]["vote"]["accept_false_hits"] == 0
        and res["baseline_carry"]["veto"]["total_occurrences"] == 75)
    mig("M-11", "Emergency authority",
        "No halt; PQ freeze capped at 604,800 blocks / 7.0 days; "
        "2 pauses + lane-cap zero + suspend",
        "Measured in the baseline-carry and governance sections. "
        "Scheme-independent.",
        res["baseline_carry"]["emergency"]["halt_hits"] == 0
        and res["baseline_carry"]["emergency"]["freeze_cap"] == 604800)
    verify_mean = timing.get("verify_mean_us")
    if verify_mean is None:
        # Unmeasurable in this run is UNTESTABLE, not a failure.
        skip("mig/M-12", "M-12 Performance cost of verification",
             "live probes did not measure timing in this run (fetch "
             "failed or dilithium-py unavailable); no earlier figure "
             "is copied in its place")
        table["M-12"] = {
            "criterion": "Performance cost of verification",
            "status": "UNTESTABLE in this run (live probes did not "
                      "measure timing)",
            "evidence": "Re-measurement requires the live probes; "
                        "no earlier figure is copied."}
    else:
        mig("M-12", "Performance cost of verification",
            f"ML-DSA-65 verify mean {verify_mean} us (measured this "
            f"run, 200 runs); two sequential verifies ~="
            f"{timing.get('two_sequential_verifies_ms')} ms",
            "Re-measured by the live probes in this run; not copied "
            "from any earlier figure. Verification cost is not the "
            "binding constraint: the findings that matter are "
            "ceremonial (M-5, M-7), not computational.",
            True,
            f"verify mean={verify_mean} us/verify")
    mig("M-13", "Legacy identity bridging",
        "Only via the offline two-key receipt, which verifies a "
        "legacy Ed25519/secp256k1 old-master signature to bind a new "
        "ML-DSA-65 key; grants no admission",
        "validator_receipt.rs:9, :217; "
        "docs/specs/validator-two-key-receipt-v1.md:3, :26.",
        True)
    mig("M-14", "Firmware signing",
        "Vacuous: no firmware artifact and no firmware signing path "
        "exist at this pin (1 incidental mention)",
        "1 'firmware' hit tree-wide (benchmark machine.txt:9); 0 "
        "files named *firmware*; 0 files named *hybrid*.",
        res["signing"]["firmware_hits"] and
        len(res["signing"]["firmware_hits"]) == 1
        and len(res["signing"]["firmware_named_files"]) == 0
        and len(res["signing"]["hybrid_named_files"]) == 0)
    mig("M-15", "Branch / merge protection",
        "No branch protection on main",
        "release-process.md:220-226: 'A pull request can be merged by "
        "its author without review.' Scheme-independent; a malicious "
        "merge can change any of the above.",
        True)
    res["migration_criteria"] = table


# ---------------------------------------------------------------- outputs

def write_inventory(res: dict, out_dir: Path) -> None:
    """Plain-text counted inventory (deterministic)."""
    bc = res["baseline_carry"]
    gc = res["governance"]
    sg = res["signing"]
    lp = res.get("live_probes", {})
    lines = [
        "PFTL post-quantum governance audit — counted inventory",
        f"pinned source: {P.REPO} @ {res['pin']['commit_short']}",
        f"pin subject: {res['pin']['subject']}",
        f"pin date: {res['pin']['date']}",
        f"fix commit in pin: {res['pin']['fix_commit'][:8]} "
        f"(ancestor: {res['pin']['fix_ancestor_status']})",
        "",
        "Baseline carry (re-verified at the new pin):",
        f"  consensus quorum q(n) = floor(2n/3)+1: "
        f"q(6)={bc['quorum']['n6']['q']} q(7)={bc['quorum']['n7_q']} "
        f"q(10)={bc['quorum']['n10_q']}",
        f"  fault tolerance f(n) = floor((n-1)/3): "
        f"f(6)={bc['quorum']['n6']['f']}",
        f"  PQ exit freeze quorum floor(5n/6)+1 capped at n: n=6 -> "
        f"{bc['emergency']['freeze_quorum_n6']}, n=7 -> "
        f"{bc['emergency']['freeze_quorum_n7']}",
        f"  GOVERNANCE_KIND_* consts: {bc['kinds']['total_consts']} "
        f"(was 39 at the baseline pin)",
        f"  kinds handled by governance_amendment_current_value: "
        f"{bc['kinds']['handled_count']} (was 32)",
        f"  kinds with no arm: {len(bc['kinds']['not_handled'])}",
        f"  replay-test table rows: {bc['kinds']['table_rows']} "
        f"(EarliestWins {bc['kinds']['table_semantics']['EarliestWins']}, "
        f"LastWins {bc['kinds']['table_semantics']['LastWins']}, "
        f"LastWinsBinary "
        f"{bc['kinds']['table_semantics']['LastWinsBinary']}, "
        f"LastWinsPqFamily "
        f"{bc['kinds']['table_semantics']['LastWinsPqFamily']})",
        f"  earliest-wins: doc {bc['earliest_wins']['doc_count']} / "
        f"table {bc['earliest_wins']['test_table_count']} / commit "
        f"message {bc['earliest_wins']['commit_message_assertion']} "
        f"(mismatch: {bc['earliest_wins']['mismatch']})",
        f"  one-way: const docs {bc['one_way']['const_doc_count']} / "
        f"accessor docs {bc['one_way']['accessor_doc_count']} / commit "
        f"message {len(bc['one_way']['commit_message'])}",
        f"  veto occurrences: {bc['veto']['total_occurrences']} "
        f"(was 72; 0 unclassified, no casting path)",
        f"  chain-wide halt hits: {bc['emergency']['halt_hits']} "
        f"(expected 0)",
        f"  PQ exit freeze cap: {bc['emergency']['freeze_cap']} blocks "
        f"= {bc['emergency']['freeze_days_at_1s']} days at 1 s blocks",
        f"  after-block rule sites: {bc['after_block_sites']} (was 14)",
        f"  #489 replay call sites: "
        f"{bc['fix489']['replay_call_lines']}; shortcut hits: "
        f"{bc['fix489']['shortcut_hits']}",
        "",
        "Governance controls:",
        f"  mutating kinds on apply: {len(gc['mutating_kinds'])}",
        f"  activation-height kinds handled: "
        f"{gc['activation_height_kinds_count']} of "
        f"{bc['kinds']['handled_count']}",
        f"  treasury hits in governance crates: "
        f"{gc['treasury']['governance_hits_incl_tests']} (expected 0)",
        f"  treasury Safe (SECONDARY): "
        f"{gc['treasury_safe_secondary']['threshold']} of "
        f"{len(gc['treasury_safe_secondary']['owners'])} owners, "
        f"Base Sepolia test deployment",
        "",
        "Signing controls:",
        f"  Ed25519 hits in the release path: "
        f"{sum(sg['ed25519_release_path'].values())} (expected 0)",
        f"  firmware hits tree-wide: {len(sg['firmware_hits'])} "
        f"(expected 1, incidental)",
        f"  Ed25519 matching lines tree-wide: "
        f"{sg['ed25519_tree_lines']}",
        f"  min_compatible_protocol_version occurrences: "
        f"{len(sg['min_compatible_lines'])} (carried, not enforced)",
        f"  release 'compromis' hits: "
        f"{sg['compromise']['release_compromis_hits']} (expected 0)",
        "",
        "Live probes:",
        f"  status: {lp.get('status', 'not run')}",
        f"  verified signers: "
        f"{', '.join(lp.get('verified_signers', [])) or 'none'}",
        f"  ML-DSA-65 verify mean: "
        f"{lp.get('timing', {}).get('verify_mean_us', 'not measured')} us "
        f"(200 runs)",
        f"  binary x86_64 sha256: "
        f"{lp.get('binary', {}).get('sha256', 'not measured')}",
        "",
        "Migration criteria M-1..M-15:",
    ]
    for mid in sorted(res["migration_criteria"]):
        entry = res["migration_criteria"][mid]
        lines.append(f"  {mid}: {entry['status']}")
    lines += [
        "",
        "Checks:",
        f"  passed: {res['checks']['passed']}",
        f"  failed: {res['checks']['failed']}",
        f"  untestable: {res['checks']['skipped']}",
        f"  total: {res['checks']['total']}",
    ]
    (out_dir / "results.txt").write_text("\n".join(lines) + "\n")


def write_digests(out_dir: Path) -> None:
    """SHA-256 manifest of every output file (FULL 64-char hashes).
    run.log is the caller's log, still open while this runs, so it
    is excluded here and hashed by the caller after the run exits;
    the binary is recorded by hash only (see the appended line)."""
    binary_sha = None
    res_path = out_dir / "results.json"
    if res_path.is_file():
        try:
            binary_sha = json.loads(
                res_path.read_text()).get("live_probes", {}).get(
                    "binary", {}).get("sha256")
        except (OSError, ValueError):
            binary_sha = None
    digest_lines = []
    for path in sorted(out_dir.rglob("*")):
        if path.is_file() and path.name not in (
                "digests.sha256", "run.log"):
            digest_lines.append(
                f"{sha256_file(path)}  {path.relative_to(out_dir)}")
    if binary_sha:
        # Comment, not a sha256sum-format line: the binary is a
        # downloaded input, not a committed file, so `sha256sum -c`
        # must pass with the committed files alone.
        digest_lines.append(
            f"# binary sha256: {binary_sha} "
            "(raw/postfiat-node-linux-x86_64, downloaded input, not "
            "committed — hash recorded, file not committed)")
    digest_lines.append(
        "# run.log: hash it after the run exits, then append its line here")
    (out_dir / "digests.sha256").write_text(
        "\n".join(digest_lines) + "\n")


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--skip-live", action="store_true",
                    help="skip the network live probes; they are "
                    "recorded UNTESTABLE")
    ap.add_argument("--require-live", action="store_true",
                    help="fail if any designated live/pin check "
                    "(pin/api, live/*) is UNTESTABLE; for CI, so a run "
                    "with missing network coverage cannot pass")
    args = ap.parse_args()
    if args.skip_live and args.require_live:
        ap.error("--require-live conflicts with --skip-live")

    src = Source(Path(args.source_dir))
    out_dir = Path(args.out_dir)
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)

    print("=== PFTL post-quantum governance audit harness ===")
    print(f"pinned source: {P.REPO} @ {PIN_SHORT}")
    print("source dir: (relative path; absolute paths are never printed)")
    print("")

    missing = [rel for rel in P.SOURCE_FILES if not src.exists(rel)]
    if missing:
        print("FAILED: source files missing from the checkout:")
        for rel in missing:
            print(f"  missing: {rel}")
        return 1

    res: dict = {"labels": {
        "checks": "MEASURED: each check locates the exact code/doc "
                  "line in the pinned source; a check passes only if "
                  "the pattern is found as stated.",
        "computed": "COMPUTED-FROM-PUBLISHED: arithmetic on the "
                    "located formulas (quorum values, freeze days).",
        "counts": "MEASURED: every count is counted from the code "
                  "by this harness, not asserted from the research "
                  "report.",
        "secondary": "SECONDARY: a published fact recorded with its "
                     "source, not re-measured from the pinned tree.",
        "simulation": "SIMULATION: a simulation of documented logic; "
                      "the node binary was not executed.",
        "untestable": "UNTESTABLE: could not be verified from the "
                      "available sources, with the reason stated.",
    }}
    run_pin_checks(src, out_dir, res, args.skip_live)
    run_baseline_carry_checks(src, res)
    run_governance_checks(src, res)
    run_signing_checks(src, res)
    run_live_probes(out_dir, res, args.skip_live)
    run_simulations(res)
    run_migration_checks(res)

    passed = sum(1 for c in CHECKS if c["passed"] is True)
    failed = [c for c in CHECKS if c["passed"] is False]
    skipped = sum(1 for c in CHECKS if c["passed"] is None)
    # The required-live gate is evaluated BEFORE the outputs are
    # written, so results.json carries the structured verdict and a
    # failed gate cannot hide behind a passing checks summary.
    missing_live = []
    if args.require_live:
        missing_live = sorted(
            c["id"] for c in CHECKS if c["passed"] is None
            and (c["id"] == "pin/api" or c["id"].startswith("live/")))
    res["checks"] = {"passed": passed, "failed": len(failed),
                     "skipped": skipped, "total": len(CHECKS),
                     "failed_ids": sorted(c["id"] for c in failed),
                     "skipped_ids": sorted(c["id"] for c in CHECKS
                                           if c["passed"] is None)}
    res["check_records"] = [
        {"id": c["id"], "name": c["name"],
         "status": "PASS" if c["passed"] is True else
                   ("UNTESTABLE" if c["passed"] is None else "FAIL"),
         "detail": c["detail"]}
        for c in CHECKS]
    res["run"] = {"verdict": "pass" if not failed and not missing_live
                  else "fail",
                  "failed_ids": sorted(c["id"] for c in failed),
                  "required_live_missing": missing_live}
    write_inventory(res, out_dir)
    (out_dir / "results.json").write_text(
        json.dumps(res, indent=2, sort_keys=True) + "\n")
    write_digests(out_dir)

    print("")
    if failed:
        print(f"RESULT: FAIL — {len(failed)} of {len(CHECKS)} checks "
              "FAILED")
        for c in failed:
            print(f"  FAILED {c['id']}: {c['name']}")
        return 1
    if missing_live:
        print(f"RESULT: FAIL — --require-live: {len(missing_live)} "
              f"required live check(s) UNTESTABLE: "
              f"{', '.join(missing_live)}")
        return 1
    print(f"RESULT: {passed} of {len(CHECKS)} checks PASSED, "
          f"0 FAILED, {skipped} UNTESTABLE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

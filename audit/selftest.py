#!/usr/bin/env python3
"""Self-tests for the governance audit harness (pure functions only).

Tests the parsing and arithmetic the harness depends on, against
small fixtures — not against the pinned source (that is what the
harness itself does). Deterministic: prints PASS/FAIL lines and a
RESULT line; the log is byte-compared across runs.

Usage: python3 audit/selftest.py   (run from the pack directory)
Writes nothing. Exit 0 iff every self-test passes.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_audit as H  # noqa: E402

PASSED = 0
FAILED: list[str] = []


def test(name: str, ok: bool, detail: str = "") -> None:
    global PASSED
    print(f"  {'PASS' if ok else 'FAIL'} {name}"
          + (f" — {detail}" if detail else ""))
    if ok:
        PASSED += 1
    else:
        FAILED.append(name)


def main() -> int:
    print("=== governance audit harness self-tests ===")

    # --- quorum arithmetic ---
    def quorum(n: int) -> int:
        return (2 * n) // 3 + 1

    def fault(n: int) -> int:
        return (n - 1) // 3

    for n, q, f in ((1, 1, 0), (2, 2, 0), (3, 3, 0), (4, 3, 1),
                    (5, 4, 1), (6, 5, 1), (7, 5, 2), (10, 7, 3)):
        test(f"quorum/fault n={n} -> q={q} f={f}",
             quorum(n) == q and fault(n) == f)
    test("pq freeze quorum n=6 is 6",
         min((5 * 6) // 6 + 1, 6) == 6)
    # Integer division floors: n=7 gives 6. The ceiling formula
    # would give 7 at n=7 — that is the wrong value.
    test("pq freeze quorum n=7 is 6 (floor, not ceiling)",
         min((5 * 7) // 6 + 1, 7) == 6
         and min(-(-5 * 7 // 6) + 1, 7) == 7)
    test("freeze days 604800/86400 is 7.0",
         604800 / 86400 == 7.0)

    # --- fn_span: finds a top-level fn and its closing brace ---
    sample = [
        "pub fn alpha(x: usize) -> usize {",
        "    let y = x + 1;",
        "    y",
        "}",
        "",
        "pub fn beta() {",
        '    println!("}");',
        "}",
    ]
    s, e = H.fn_span(sample, "alpha")
    test("fn_span finds alpha at lines 1-4", (s, e) == (1, 4))
    s, e = H.fn_span(sample, "beta")
    # A naive brace counter would stop at the "}" inside the string
    # on line 7; the column-0 rule must land on line 8.
    test("fn_span survives a brace inside a string literal",
         (s, e) == (6, 8))
    try:
        H.fn_span(sample, "gamma")
        test("fn_span raises for a missing function", False)
    except ValueError:
        test("fn_span raises for a missing function", True)

    # --- parse_kind_consts: doc comments attach to the const ---
    kind_lines = [
        "/// One-way gate; earliest committed height wins.",
        "pub const GOVERNANCE_KIND_A: &str = \"a\";",
        "/// Plain activation gate.",
        "pub const GOVERNANCE_KIND_B: &str = \"b\";",
        "pub const GOVERNANCE_KIND_C: &str = \"c\";",
    ]
    consts = H.parse_kind_consts(kind_lines)
    test("parse_kind_consts finds 3 consts", len(consts) == 3)
    test("parse_kind_consts attaches the doc comment",
         consts["GOVERNANCE_KIND_A"]["doc"].startswith("One-way gate"))
    test("parse_kind_consts records the line number",
         consts["GOVERNANCE_KIND_B"]["line"] == 4)
    test("parse_kind_consts gives an empty doc without comments",
         consts["GOVERNANCE_KIND_C"]["doc"] == "")

    # --- parse_replay_table: multi-line tuples, prefixed kinds ---
    table_lines = [
        "    let classified: &[(&str, KindSemantics)] = &[",
        "        (GOVERNANCE_KIND_A, KindSemantics::LastWins),",
        "        (",
        "            postfiat_types::GOVERNANCE_KIND_B,",
        "            KindSemantics::EarliestWins,",
        "        ),",
        "        (GOVERNANCE_KIND_C, KindSemantics::LastWinsBinary),",
        "    ];",
    ]
    rows = H.parse_replay_table(table_lines)
    test("parse_replay_table finds 3 rows", len(rows) == 3)
    test("parse_replay_table strips the postfiat_types:: prefix",
         rows[1][0] == "GOVERNANCE_KIND_B"
         and rows[1][1] == "EarliestWins")
    test("parse_replay_table keeps the semantics variants",
         [r[1] for r in rows] == ["LastWins", "EarliestWins",
                                  "LastWinsBinary"])
    # The PQ rehearsal-family row is not a GOVERNANCE_KIND_* entry
    # and must still parse and count.
    pq_table_lines = [
        "    let classified: &[(&str, KindSemantics)] = &[",
        "        (GOVERNANCE_KIND_A, KindSemantics::LastWins),",
        "        (",
        "            postfiat_types::PQ_REHEARSAL_V1,",
        "            KindSemantics::LastWinsPqFamily,",
        "        ),",
        "    ];",
    ]
    pq_rows = H.parse_replay_table(pq_table_lines)
    test("parse_replay_table counts the PQ rehearsal-family row",
         len(pq_rows) == 2
         and pq_rows[1][0] == "PQ_REHEARSAL_V1"
         and pq_rows[1][1] == "LastWinsPqFamily")

    # --- veto classification shapes (unit-level, mirrors the
    # harness categories) ---
    def classify(t: str) -> str:
        import re
        if re.search(r"veto_until_height: u64", t):
            return "struct_field"
        if re.search(r"veto_until_height: 0(,|\)|\})", t):
            return "initializer"
        if "block_height <= amendment.veto_until_height" in t:
            return "rejection_check"
        if ("superseding.veto_until_height" in t
                or "rollback.veto_until_height" in t):
            return "supersession_rollback_check"
        if "veto_until_height == 0" in t:
            return "lifecycle_check"
        if ("veto_until_height={}" in t
                or t.strip().startswith("lifecycle.")):
            return "error_format"
        if "--veto-until-height" in t or "flag_value" in t:
            return "cli_flag"
        if ("veto_until_height:" in t
                or ".veto_until_height\"" in t):
            return "record_field"
        if "veto_until_height" in t:
            return "value_pass_through"
        return "other"

    cases = [
        ("    pub veto_until_height: u64,", "struct_field"),
        ("    veto_until_height: u64,", "struct_field"),
        ("        veto_until_height: 0,", "initializer"),
        ("    if amendment.veto_until_height > 0 && block_height "
         "<= amendment.veto_until_height {", "rejection_check"),
        ('        let veto_until_height = flag_value(flags, '
         '"--veto-until-height")', "cli_flag"),
        ("                    veto_until_height,", "value_pass_through"),
        ("        options.veto_until_height,", "value_pass_through"),
        ("        || record.veto_until_height != amendment.veto_until_height",
         "value_pass_through"),
        ("            veto_until_height: amendment.veto_until_height,",
         "record_field"),
        ("        &format!(\"{prefix}.veto_until_height\"),",
         "record_field"),
        ("        if superseding.veto_until_height > 0",
         "supersession_rollback_check"),
        ("        if rollback.veto_until_height > 0 && record.rollback_height "
         "<= rollback.veto_until_height {", "supersession_rollback_check"),
        ("        self.activation_height == 0 && self.veto_until_height == 0 "
         "&& !self.paused", "lifecycle_check"),
        ('        "activation_height={}\\nveto_until_height={}\\npaused={}'
         '\\n",', "error_format"),
        ("        lifecycle.activation_height, lifecycle.veto_until_height, "
         "lifecycle.paused", "error_format"),
        ("        veto.cast_veto()", "other"),
    ]
    for text, want in cases:
        test(f"veto classify {want}", classify(text) == want, text[:40])

    # --- read_head_sha (plain text read of .git/HEAD; no git) ---
    import tempfile
    sha = "ee0d5592afcc2d0ccf202d84873526342c3700e0"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        test("read_head_sha missing .git -> None",
             H.read_head_sha(root) is None)
        (root / ".git").mkdir()
        (root / ".git" / "HEAD").write_text(sha + "\n")
        test("read_head_sha detached HEAD",
             H.read_head_sha(root) == sha)
        (root / ".git" / "refs").mkdir()
        (root / ".git" / "refs" / "heads").mkdir(parents=True)
        (root / ".git" / "refs" / "heads" / "main").write_text(
            sha + "\n")
        (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        test("read_head_sha branch ref (loose)",
             H.read_head_sha(root) == sha)
        (root / ".git" / "refs" / "heads" / "main").unlink()
        (root / ".git" / "packed-refs").write_text(
            "# pack-refs with: peeled fully-peeled sorted \n"
            f"{sha} refs/heads/main\n")
        test("read_head_sha branch ref (packed-refs)",
             H.read_head_sha(root) == sha)
        (root / ".git" / "HEAD").write_text(
            "0123456789abcdef0123456789abcdef01234567\n")
        test("read_head_sha other SHA is returned as-is",
             H.read_head_sha(root)
             == "0123456789abcdef0123456789abcdef01234567")

    print("")
    if FAILED:
        print(f"RESULT: FAIL — {len(FAILED)} self-test(s) failed: "
              + ", ".join(FAILED))
        return 1
    print(f"RESULT: all {PASSED} self-tests PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

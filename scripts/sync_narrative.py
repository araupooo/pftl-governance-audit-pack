#!/usr/bin/env python3
"""Re-sync the narrative numbers to the CURRENT run.

Reads outputs/results.json, outputs/selftest.log and
outputs/run_all_console.txt, then updates the volatile numbers in
reports/claim-index.md, reports/inventory.md,
reports/gap-analysis.md, reports/failure-modes.md,
reports/remediation-guide.md, README.md and index.html:

  * the pipeline RESULT counts (checks / self-tests / mutations);
  * kind counts (39 defined / 32 handled / 7 unhandled, the 3+4
    split, the replay-table row/semantics counts);
  * quorum values (q(6)=5, f(6)=1, q(7)=5, q(10)=7, PQ freeze
    quorum 6 at n=6 and 6 at n=7);
  * the earliest-wins / one-way enumeration triples (7 / 16 / 11
    and 4 / 8 / 4);
  * the veto breakdown (72 occurrences in 9 categories);
  * the freeze cap (604,800 blocks = 7.0 days) and the zero-hit
    counts (halt, tally, deposit/rate-limit/spam, auto-rotation);
  * the replay-call count (5) and shortcut hits (0);
  * the structural counts (47 claims, 22 gaps, 7 failure modes,
    10 remediations, 4 UNTESTABLE claims C43-C46).

IDEMPOTENCY (the F8 fix, carried over from the ML-DSA pack):
every substitution is a REGEX match on the sentence shape, not a
one-shot {{TOKEN}} replacement. The old token scheme was
destructive -- after one sync the tokens were gone, so a second
sync after a fresh run_all.sh could not update the prose and the
narrative went stale. Here each pattern must match EXACTLY ONCE
in its file; if a pattern is missing (because the prose was
reworded without updating this script), sync fails loudly instead
of silently leaving stale numbers. Only the capturing-group spans
(the numbers themselves) are replaced; all other matched text --
including line breaks -- is preserved byte-for-byte, so a sync
with unchanged numbers is a no-op. Patterns are written as
literal sentence templates and converted by _ws(), so a space in
the template matches any whitespace run (a line wrap in the
prose is fine). Run AFTER scripts/run_all.sh produces fresh
outputs; scripts/run_all.sh runs this script itself, before
regenerating the manifests and running the narrative check.

research/research-report.md is NOT sync-managed: it is the dated
research-first report, written once from the harness run; if the
harness ever changes, a human updates it. scripts/check_narrative.py
still asserts its headline numbers against the outputs.

Usage: python3 scripts/sync_narrative.py   (run from the pack directory)
Writes the patched files (only files whose content changes).
Exit 0 iff every pattern resolved.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent

FAILURES: list[str] = []


def _ws(template: str) -> str:
    """Turn a literal sentence template into a wrap-proof regex.

    Every whitespace run in the template becomes \\s+, so the
    pattern matches whether the prose puts the words on one line
    or wraps them. Regex escapes already in the template (\\(, \\),
    \\., character classes) are untouched: they contain no
    whitespace.
    """
    return re.sub(r"\s+", r"\\s+", template)


def _sub_groups(text: str, template: str, values: list[str],
                where: str) -> str:
    """Replace exactly one regex match's capturing groups.

    The template (via _ws) must contain exactly len(values)
    capturing groups, each matching one synced number. Only the
    group spans are replaced (right to left, so offsets stay
    valid); every other matched character -- including line breaks
    -- is preserved. Fails closed unless the template matches
    exactly once.
    """
    pattern = _ws(template)
    ms = list(re.finditer(pattern, text))
    if len(ms) != 1:
        FAILURES.append(
            f"{where}: pattern matched {len(ms)}x (expected 1): "
            f"{template}")
        return text
    m = ms[0]
    if m.lastindex != len(values):
        FAILURES.append(
            f"{where}: pattern has {m.lastindex} groups, "
            f"got {len(values)} values: {template}")
        return text
    out = text
    for gi, val in reversed(list(enumerate(values, start=1))):
        s, e = m.span(gi)
        out = out[:s] + val + out[e:]
    return out


def _norm(n: int) -> str:
    return str(n)


def _comma(n: int) -> str:
    return f"{n:,}"


def _days(x: float) -> str:
    return f"{x:.1f}"


# The veto breakdown sentence. The token `veto_until_height` is
# present in gap-analysis.md (backticked) and index.html (plain)
# but absent in claim-index.md and inventory.md, where the
# mechanism name already appears earlier in the sentence -- hence
# the optional non-capturing group.
VETO_TEMPLATE = (
    "all (\\d+) (?:`?veto_until_height`? )?occurrences in non-test "
    "code are a struct field "
    "\\((\\d+)\\), an initializer \\((\\d+)\\), a record/serialization "
    "field \\((\\d+)\\), a lifecycle check \\((\\d+)\\), an error-format "
    "use \\((\\d+)\\), a supersession/rollback check \\((\\d+)\\), a CLI "
    "drafting flag \\((\\d+)\\), a value pass-through \\((\\d+)\\), or "
    "the single rejection check \\((\\d+)\\) — (\\d+) unclassified")

# "all N harness checks PASSED (F failed, S skipped); all N audit
# self-tests PASSED; all N mutation tests DETECTED" -- claim-index
# C47, README, index.html.
PIPELINE_TEMPLATE = (
    "[Aa]ll (\\d+) harness checks PASSED \\((\\d+) failed, (\\d+) "
    "skipped\\); all (\\d+) audit self-tests PASSED; all (\\d+) "
    "mutation tests DETECTED")

# "hard-capped at 604,800 blocks = 7.0 days" -- claim-index C30,
# inventory.md, README, index.html.
FREEZE_TEMPLATE = "hard-capped at ([\\d,]+) blocks = ([\\d.]+) days"

# "For n=6, q=5 and f=1; q(7)=5 and q(10)=7." -- claim-index C03,
# inventory.md, index.html. (No trailing period: the claim-index
# cell ends with "(the runbook examples)", not a period.)
QUORUM_TEMPLATE = (r"[Ff]or n=6, q=(\d+) and f=(\d+); q\(7\)=(\d+) "
                   r"and q\(10\)=(\d+)")

# "The replay-test classification table has 33 rows covering
# exactly the 32 handled kinds, plus one PQ rehearsal-family entry
# (PQ_REHEARSAL_V1, LastWinsPqFamily): 16 EarliestWins, 13 LastWins,
# 3 LastWinsBinary, 1 LastWinsPqFamily, no other variants." --
# claim-index C08, inventory.md. (No trailing period: the
# claim-index cell ends without one.) index.html uses a shorter
# sentence; see HTML_TABLE_TEMPLATE below.
TABLE_TEMPLATE = (
    "has (\\d+) rows covering exactly the (\\d+) handled kinds, "
    "plus one PQ rehearsal-family entry \\(PQ_REHEARSAL_V1, "
    "LastWinsPqFamily\\): (\\d+) EarliestWins, (\\d+) LastWins, "
    "(\\d+) LastWinsBinary, (\\d+) LastWinsPqFamily, "
    "no other variants")

# index.html: "The replay-test classification table has 33 rows:
# 16 EarliestWins, 13 LastWins, 3 LastWinsBinary, 1 LastWinsPqFamily."
HTML_TABLE_TEMPLATE = (
    "has (\\d+) rows: (\\d+) EarliestWins, (\\d+) LastWins, "
    "(\\d+) LastWinsBinary, (\\d+) LastWinsPqFamily\\.")

# "0 hits for `chain_halt`, `halt_chain`, `emergency_stop`,
# `emergency-stop` ..." -- claim-index C28, inventory.md.
HALT_TEMPLATE = (
    "(\\d+) hits for `chain_halt`, `halt_chain`, "
    "`emergency_stop`, `emergency-stop`")


def main() -> int:
    results = json.loads((PACK / "outputs" / "results.json").read_text())
    selftest_log = (PACK / "outputs" / "selftest.log").read_text()
    console = (PACK / "outputs" / "run_all_console.txt").read_text()

    chk = results["checks"]
    kinds = results["kinds"]
    fix489 = results["fix489"]
    veto = results["veto"]
    cats = veto["by_category"]
    emergency = results["emergency"]
    quorum = results["quorum"]

    m = re.search(r"RESULT: all (\d+) self-tests PASSED", selftest_log)
    if not m:
        print("FAIL: selftest.log has no self-test RESULT line")
        return 1
    selftest_n = int(m.group(1))
    m = re.search(r"RESULT: all (\d+) mutations DETECTED", console)
    if not m:
        print("FAIL: run_all_console.txt has no mutation RESULT line")
        return 1
    mutation_n = int(m.group(1))

    veto_values = [_norm(veto["total_occurrences"]),
                   _norm(cats["struct_field"]),
                   _norm(cats["initializer"]),
                   _norm(cats["record_field"]),
                   _norm(cats["lifecycle_check"]),
                   _norm(cats["error_format"]),
                   _norm(cats["supersession_rollback_check"]),
                   _norm(cats["cli_flag"]),
                   _norm(cats["value_pass_through"]),
                   _norm(cats["rejection_check"]),
                   _norm(cats["other"])]
    pipeline_values = [_norm(chk["passed"]), _norm(chk["failed"]),
                       _norm(chk["skipped"]), _norm(selftest_n),
                       _norm(mutation_n)]
    freeze_values = [_comma(emergency["freeze_cap"]),
                     _days(emergency["freeze_days_at_1s"])]
    quorum_values = [_norm(quorum["n6"]["q"]), _norm(quorum["n6"]["f"]),
                     _norm(quorum["n7_q"]), _norm(quorum["n10_q"])]
    table_values = [_norm(kinds["table_rows"]),
                    _norm(kinds["handled_count"]),
                    _norm(kinds["table_semantics"]["EarliestWins"]),
                    _norm(kinds["table_semantics"]["LastWins"]),
                    _norm(kinds["table_semantics"]["LastWinsBinary"]),
                    _norm(kinds["table_semantics"]["LastWinsPqFamily"])]
    ew_values = [_norm(fix489["earliest_wins_doc_count"]),
                 _norm(fix489["earliest_wins_test_table_count"]),
                 _norm(fix489["earliest_wins_commit_message"])]
    ow_values = [str(len(fix489["one_way_kinds_const_doc"])),
                 str(len(fix489["one_way_kinds_accessor_doc"])),
                 str(len(fix489["one_way_kinds_commit_message"]))]
    replay_n = str(len(fix489["replay_call_lines"]))
    shortcut_hits = _norm(fix489["shortcut_hits"])
    halt_hits = _norm(emergency["halt_hits"])
    pause_n = str(len(emergency["pause_kinds"]))
    tally_hits = _norm(results["vote"]["tally_hits"])
    search_hits = _norm(results["search"]["deposit_rate_limit_spam_hits"])
    auto_max = _norm(max(
        results["rotation"]["auto_rotation_searches"].values()))
    after_block = _norm(results["lifecycle"]["after_block_sites"])
    pq_n6 = _norm(quorum["pq_freeze_quorum_n6"])
    pq_n7 = _norm(quorum["pq_freeze_quorum_n7"])
    ops_n = str(len(results["registry"]["ops"]))
    kinds_values = [_norm(kinds["total_consts"]),
                    _norm(kinds["handled_count"]),
                    _norm(len(kinds["not_handled"]))]
    lane_prefix_n = len([n for n in kinds["not_handled"]
                         if "EXTERNAL_LANE" in n
                         or n.endswith("_PREFIX_V1")])
    record_n = len(kinds["not_handled"]) - lane_prefix_n

    # --- structural counts, counted from the narrative files ---
    index = (PACK / "reports" / "claim-index.md").read_text()
    gap = (PACK / "reports" / "gap-analysis.md").read_text()
    failmodes = (PACK / "reports" / "failure-modes.md").read_text()
    remediation = (PACK / "reports" / "remediation-guide.md").read_text()

    claim_ids = re.findall(r"^\| (C\d\d) \|", index, re.M)
    claim_n = len(claim_ids)
    untestable_ids = sorted(set(
        re.findall(r"^\| (C\d\d) \|[^|]*\| UNTESTABLE \|", index, re.M)))
    gap_ids = sorted(set(re.findall(r"\bG-[A-Z]\d+\b", gap)))
    fail_ids = sorted(set(re.findall(r"^## (F\d+) ", failmodes, re.M)))
    rem_ids = sorted(set(re.findall(r"^## (R\d+) ", remediation, re.M)))

    files: dict[str, str] = {
        "reports/claim-index.md": index,
        "reports/inventory.md":
            (PACK / "reports" / "inventory.md").read_text(),
        "reports/gap-analysis.md": gap,
        "reports/failure-modes.md": failmodes,
        "reports/remediation-guide.md": remediation,
        "README.md": (PACK / "README.md").read_text(),
        "index.html": (PACK / "index.html").read_text(),
    }

    def patch(fname: str, template: str, values: list[str]) -> None:
        files[fname] = _sub_groups(files[fname], template, values, fname)

    # --- claim-index.md ---
    patch("reports/claim-index.md",
          r"There are (\d+) claims: C01–C47\.",
          [str(claim_n)])
    patch("reports/claim-index.md", PIPELINE_TEMPLATE, pipeline_values)
    # C47's Output cell cites the log RESULT lines verbatim; keep
    # those tokens synced too (the PIPELINE_TEMPLATE above only
    # patches the claim text).
    patch("reports/claim-index.md",
          r"RESULT: all (\d+) self-tests PASSED", [str(selftest_n)])
    patch("reports/claim-index.md",
          r"RESULT: all (\d+) checks PASSED", [_norm(chk["total"])])
    patch("reports/claim-index.md", VETO_TEMPLATE, veto_values)
    patch("reports/claim-index.md", QUORUM_TEMPLATE, quorum_values)
    patch("reports/claim-index.md",
          r"(\d+) `GOVERNANCE_KIND_\*` constants are defined; (\d+) "
          r"kinds are handled by `governance_amendment_current_value` "
          r"\(crates/node/src/execution_actions\.rs:2975\); (\d+) "
          r"kinds have no arm in that function",
          kinds_values)
    patch("reports/claim-index.md",
          r"The (\d+) unhandled kinds are (\d+) lane/egress prefixes "
          r"\(EXTERNAL_LANE_RELEASE_CAP, EXTERNAL_LANE_COMMITTEE_EPOCH, "
          r"ASSET_ORCHARD_EGRESS_POLICY `_PREFIX_V1`\) and (\d+) "
          r"record-type kinds",
          [_norm(len(kinds["not_handled"])), str(lane_prefix_n),
           str(record_n)])
    patch("reports/claim-index.md", TABLE_TEMPLATE, table_values)
    patch("reports/claim-index.md",
          r"per-kind doc comments list (\d+), the replay-test table "
          r"classifies (\d+), and the #489 commit message asserts "
          r"(\d+)\.",
          ew_values)
    patch("reports/claim-index.md",
          r"The (\d+) one-way kinds named in the #489 commit message "
          r"\(FASTPAY_FEE_V1, NFT_SCALING_V1, ASSET_GATE_V1, "
          r"NAVCOIN_VAULT_SAFETY_V1\) are all marked one-way in the "
          r"GovernanceState accessor docs \(which mark (\d+) kinds "
          r"one-way in total\); the const doc comments mark a "
          r"different (\d+) \(FASTPAY_COMMITTEE_RULES_V1, "
          r"GOVERNANCE_BFT_QUORUM_V1, NAVCOIN_VAULT_SAFETY_V1, "
          r"ORCHARD_INGRESS_BINDING_V1\)",
          [ow_values[2], ow_values[1], ow_values[0]])
    patch("reports/claim-index.md",
          r"after-block rule appears at (\d+) sites", [after_block])
    patch("reports/claim-index.md",
          r"\((\d+) hits for all six auto-rotation patterns\)",
          [auto_max])
    patch("reports/claim-index.md", HALT_TEMPLATE, [halt_hits])
    patch("reports/claim-index.md", FREEZE_TEMPLATE, freeze_values)
    patch("reports/claim-index.md",
          r"for n=6 it is (\d+) \(unanimous\)", [pq_n6])
    patch("reports/claim-index.md",
          r"and for n=7 it is (\d+) \(the ceiling formula would "
          r"give 7\)", [pq_n7])
    patch("reports/claim-index.md",
          r"\((\d+) `tally` hits in the three governance files\)",
          [tally_hits])
    patch("reports/claim-index.md",
          r"was found in the governance code \((\d+) hits\)",
          [search_hits])
    patch("reports/claim-index.md",
          r"at (\d+) call sites \(execution_actions\.rs:2933, :3452, "
          r":3702, :3786, :3950\)", [replay_n])
    patch("reports/claim-index.md",
          r"is absent from the code \((\d+) hits\)", [shortcut_hits])

    # --- inventory.md ---
    patch("reports/inventory.md",
          r"All (\d+) harness checks PASSED \((\d+) failed, (\d+) "
          r"skipped\)\.",
          [_norm(chk["passed"]), _norm(chk["failed"]),
           _norm(chk["skipped"])])
    patch("reports/inventory.md",
          r"registry updates: (\d+) operations \(admit, remove, "
          r"suspend, reactivate, rotate_key — "
          r"`crates/consensus_cobalt/src/core_types\.rs:1040-1044`\)",
          [ops_n])
    patch("reports/inventory.md", QUORUM_TEMPLATE, quorum_values)
    patch("reports/inventory.md",
          r"freeze quorum is floor\(5n/6\)\+1 capped at n — (\d+) at "
          r"n=6, i\.e\. unanimous, and (\d+) at n=7 \(the ceiling "
          r"formula would give 7\)", [pq_n6, pq_n7])
    patch("reports/inventory.md",
          r"(\d+) `GOVERNANCE_KIND_\*` constants are defined; (\d+) "
          r"kinds are handled by `governance_amendment_current_value` "
          r"\(`crates/node/src/execution_actions\.rs:2975`\); (\d+) "
          r"kinds have no arm in that function: (\d+) lane/egress "
          r"prefixes \(`EXTERNAL_LANE_RELEASE_CAP`, "
          r"`EXTERNAL_LANE_COMMITTEE_EPOCH`, "
          r"`ASSET_ORCHARD_EGRESS_POLICY` `_PREFIX_V1`\) and (\d+) "
          r"record-type kinds",
          kinds_values + [str(lane_prefix_n), str(record_n)])
    patch("reports/inventory.md", TABLE_TEMPLATE, table_values)
    patch("reports/inventory.md",
          r"Earliest-wins is enumerated three ways and they disagree: "
          r"(\d+) kinds in the per-kind doc comments, (\d+) in the "
          r"replay-test table, (\d+) asserted in the #489 commit "
          r"message\.",
          ew_values)
    patch("reports/inventory.md",
          r"the const doc comments mark (\d+) kinds one-way, the "
          r"GovernanceState accessor docs mark (\d+), and the #489 "
          r"commit message names (\d+) — all (\d+) of the "
          r"commit-message kinds are in the accessor-doc set of "
          r"(\d+)\.",
          [ow_values[0], ow_values[1], ow_values[2], ow_values[2],
           ow_values[1]])
    patch("reports/inventory.md",
          r"after-block rule appears at (\d+) sites", [after_block])
    patch("reports/inventory.md", HALT_TEMPLATE, [halt_hits])
    patch("reports/inventory.md", FREEZE_TEMPLATE, freeze_values)
    patch("reports/inventory.md",
          r"The emergency toolkit is (\d+) subsystem pause kinds",
          [pause_n])
    patch("reports/inventory.md",
          r"governance_amendment_current_value` at (\d+) call sites",
          [replay_n])
    patch("reports/inventory.md",
          r"is absent from the code \((\d+) hits\)", [shortcut_hits])
    patch("reports/inventory.md",
          r"\((\d+) `tally` hits in the three governance files\)",
          [tally_hits])
    patch("reports/inventory.md", VETO_TEMPLATE, veto_values)
    patch("reports/inventory.md",
          r"\((\d+) hits for all six auto-rotation patterns\)",
          [auto_max])

    # --- gap-analysis.md ---
    patch("reports/gap-analysis.md",
          r"\((\d+) hits for deposit / rate-limit / spam patterns\)",
          [search_hits])
    patch("reports/gap-analysis.md", VETO_TEMPLATE, veto_values)
    patch("reports/gap-analysis.md",
          r"operator-driven\. (\d+) hits for all six auto-rotation "
          r"patterns", [auto_max])
    patch("reports/gap-analysis.md",
          r"\((\d+) hits for `chain_halt`, `halt_chain`, "
          r"`emergency_stop`, `emergency-stop` across the three "
          r"governance crates, excluding tests\)", [halt_hits])
    patch("reports/gap-analysis.md",
          r"limited to (\d+) subsystem pauses", [pause_n])
    patch("reports/gap-analysis.md",
          r"([\d,]+) blocks = ([\d.]+) days at 1 s blocks",
          freeze_values)
    patch("reports/gap-analysis.md",
          r"comments list (\d+) earliest-wins kinds, the replay-test "
          r"table classifies (\d+), and the #489 commit message "
          r"asserts (\d+)\.",
          ew_values)
    patch("reports/gap-analysis.md",
          r"mark (\d+) kinds one-way; the GovernanceState accessor "
          r"docs mark (\d+); the #489 commit message names (\d+), "
          r"all of which are in the accessor-doc set",
          ow_values)

    # --- failure-modes.md ---
    patch("reports/failure-modes.md",
          r"\((\d+) hits for all six auto-rotation patterns in the "
          r"governance crates\)", [auto_max])
    patch("reports/failure-modes.md",
          r"for (\d+) one-way kinds on 2nd-or-later amendments and "
          r"(\d+) earliest-wins kinds on 3rd amendments or rollbacks "
          r"after a non-improving 2nd amendment",
          [ow_values[2], ew_values[2]])
    patch("reports/failure-modes.md",
          r"at (\d+) call sites \(`crates/node/src/"
          r"execution_actions\.rs:2933, :3452, :3702, :3786, :3950`\) "
          r"— a previous-value lookup during application \(:2933\), "
          r"an activation-record construction \(:3452\), an "
          r"activation-record verification \(:3702\), and two "
          r"replay-based supersession/rollback expectation sites "
          r"\(:3786, :3950\) — and the duplicated shortcut list is "
          r"absent \((\d+) hits\)",
          [replay_n, shortcut_hits])

    # --- remediation-guide.md ---
    patch("reports/remediation-guide.md",
          r"claim C25 \(no automatic detection/rotation, (\d+) hits "
          r"for all six patterns\)", [auto_max])
    patch("reports/remediation-guide.md",
          r"\((\d+) hits for deposit / rate-limit / spam patterns in "
          r"the governance code\)", [search_hits])
    patch("reports/remediation-guide.md",
          r"Today all (\d+) occurrences are a field, an initializer, "
          r"a copy, a check, a format use, or a drafting argument",
          [_norm(veto["total_occurrences"])])
    patch("reports/remediation-guide.md",
          r"earliest-wins is (\d+) \(doc comments\), (\d+) "
          r"\(replay-test table\), and (\d+) \(commit message\); "
          r"one-way is (\d+) \(const docs\), (\d+) \(accessor docs\), "
          r"and (\d+) \(commit message, a different four from the "
          r"const docs\)",
          ew_values + ow_values)
    patch("reports/remediation-guide.md",
          r"must re-run the harness \(all (\d+) checks\) and the "
          r"mutation tests \(all (\d+) mutations detected\); a change "
          r"that drops the replay-call count below (\d+)",
          [_norm(chk["total"]), str(mutation_n), replay_n])
    patch("reports/remediation-guide.md",
          r"claim C47 \(all (\d+) checks PASSED, all (\d+) mutations "
          r"DETECTED\)",
          [_norm(chk["passed"]), str(mutation_n)])

    # --- README.md ---
    patch("README.md", PIPELINE_TEMPLATE, pipeline_values)
    patch("README.md",
          r"All (\d+) `veto_until_height` occurrences in non-test "
          r"code are a struct field",
          [_norm(veto["total_occurrences"])])
    patch("README.md", FREEZE_TEMPLATE, freeze_values)
    patch("README.md",
          r"The emergency toolkit is (\d+) subsystem pauses",
          [pause_n])
    patch("README.md",
          r"GovernanceState at (\d+) call sites", [replay_n])
    patch("README.md",
          r"earliest-wins is (\d+) \(doc comments\), (\d+) "
          r"\(replay-test table\), (\d+) \(commit message\); one-way "
          r"is (\d+) \(const docs\), (\d+) \(accessor docs\), (\d+) "
          r"\(commit message, a different four\)",
          ew_values + ow_values)
    patch("README.md",
          r"(\d+) fail-closed checks against the pinned checkout",
          [_norm(chk["total"])])
    patch("README.md",
          r"(\d+) deterministic self-tests of the harness's",
          [str(selftest_n)])
    patch("README.md",
          r"\((\d+) mutations, all detected\)", [str(mutation_n)])
    patch("README.md",
          r"gap-analysis\.md` \((\d+) gaps\), `failure-modes\.md` "
          r"\((\d+) failure modes\), `remediation-guide\.md` \((\d+) "
          r"severity-ranked remediations\), `claim-index\.md` \((\d+) "
          r"claims",
          [str(len(gap_ids)), str(len(fail_ids)), str(len(rem_ids)),
           str(claim_n)])

    # --- index.html ---
    patch("index.html", PIPELINE_TEMPLATE, pipeline_values)
    patch("index.html",
          r"run_audit\.py</code> \(the (\d+)-check harness\), "
          r"<code>selftest\.py</code> \((\d+) self-tests\)",
          [_norm(chk["total"]), str(selftest_n)])
    patch("index.html",
          r"(\d+) GOVERNANCE_KIND_\* constants are defined; (\d+) "
          r"kinds are handled by governance_amendment_current_value; "
          r"(\d+) kinds have no arm in that function \((\d+) "
          r"lane/egress prefixes \+ (\d+) record-type kinds\)",
          kinds_values + [str(lane_prefix_n), str(record_n)])
    patch("index.html", HTML_TABLE_TEMPLATE,
          [_norm(kinds["table_rows"]),
           _norm(kinds["table_semantics"]["EarliestWins"]),
           _norm(kinds["table_semantics"]["LastWins"]),
           _norm(kinds["table_semantics"]["LastWinsBinary"]),
           _norm(kinds["table_semantics"]["LastWinsPqFamily"])])
    patch("index.html", QUORUM_TEMPLATE, quorum_values)
    patch("index.html",
          r"capped at n — (\d+) at n=6, i\.e\. unanimous, and (\d+) "
          r"at n=7 \(the ceiling formula would give 7\)",
          [pq_n6, pq_n7])
    patch("index.html",
          r"Earliest-wins is enumerated three ways and they disagree: "
          r"(\d+) \(doc comments\), (\d+) \(replay-test table\), (\d+) "
          r"\(#489 commit message\)\. One-way is labelled in two "
          r"places that also disagree: (\d+) \(const doc comments\), "
          r"(\d+) \(accessor docs\), (\d+) \(commit message, a "
          r"different four\)\.",
          ew_values + ow_values)
    patch("index.html", VETO_TEMPLATE, veto_values)
    patch("index.html",
          r"No chain-wide halt exists in code \((\d+) hits for "
          r"chain_halt, halt_chain, emergency_stop, emergency-stop\)",
          [halt_hits])
    patch("index.html", FREEZE_TEMPLATE, freeze_values)
    patch("index.html",
          r"is (\d+) subsystem pauses", [pause_n])
    patch("index.html",
          r"replays GovernanceState at (\d+) call sites — a "
          r"previous-value lookup during application, an "
          r"activation-record construction, an activation-record "
          r"verification, and two replay-based supersession/rollback "
          r"expectation sites — and the duplicated shortcut list is "
          r"absent \((\d+) hits\)",
          [replay_n, shortcut_hits])
    patch("index.html",
          r"(\d+) UNTESTABLE claims \((C\d\d(?:, C\d\d)*)\)",
          [str(len(untestable_ids)), ", ".join(untestable_ids)])
    patch("index.html",
          r"gap-analysis\.md</code> \((\d+) gaps\), "
          r"<code>failure-modes\.md</code> \((\d+) failure modes\), "
          r"<code>remediation-guide\.md</code> \((\d+) "
          r"severity-ranked remediations\), "
          r"<code>claim-index\.md</code> \((\d+) claims",
          [str(len(gap_ids)), str(len(fail_ids)), str(len(rem_ids)),
           str(claim_n)])

    if FAILURES:
        print("FAIL: sync_narrative.py could not resolve every pattern:")
        for f in FAILURES:
            print(f"  {f}")
        return 1

    for fname, text in files.items():
        path = PACK / fname
        if path.read_text() != text:
            path.write_text(text)
            print(f"  synced {fname}")
    print("OK: narrative synced to the current run "
          f"({chk['passed']}/{chk['total']} checks, "
          f"{selftest_n} self-tests, {mutation_n} mutations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

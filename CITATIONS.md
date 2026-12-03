# Citations

Every measured or specification-derived claim in this pack traces
to one of the sources below. All sources were read or verified live
on 2026-12-04 (WIB), or located in the pinned source checkout by the
harness. Labels in `reports/claim-index.md`: SECONDARY (figure from
the source, not re-measured), COMPUTED-FROM-PUBLISHED (arithmetic
on located formulas and constants), MEASURED (located and counted
by this pack's harness in the pinned source), UNTESTABLE (could not
be verified from the pinned source).

## Pinned source

1. postfiatl1v2, commit `ee0d5592afcc2d0ccf202d84873526342c3700e0`
   ("Add the 3 December handoff (#493)") —
   https://github.com/postfiatorg/postfiatl1v2
   — The pinned source for every MEASURED claim. The harness
   verifies the pin on every run by reading `.git/HEAD` as plain
   text (see `audit/run_audit.py` `read_head_sha`); it never runs
   git. Claims C01–C37, C47 (pipeline results).
2. Commit `39fcd37942feb67b1881e8b524eea66f8c8d3c9d`
   ("fix(governance): replay GovernanceState for all amendment
   supersession and rollback checks (#489)") —
   https://github.com/postfiatorg/postfiatl1v2/commit/39fcd37942feb67b1881e8b524eea66f8c8d3c9d
   — An ancestor of the pin (established via merge-base, exit 0,
   4 Dec 2026). Claims C01, C09, C10, C37, C38.

## Published baselines (SECONDARY)

3. XRPL amendments documentation —
   https://www.xrpl.build/docs/concepts/networks-and-servers/amendments
   — A rule change needs more than 80% support from trusted
   validators sustained for two continuous weeks; on passing, the
   change applies permanently and disabling it requires a new
   amendment. Verified live 2026-12-04. Claim C39.
4. Cosmos Hub governance process —
   https://docs.cosmos.network/hub/latest/governance/process
   — Live Hub parameters (updated 2026-11-19): min 500 ATOM
   deposit, 14-day deposit period, 7-day voting period (3 days
   expedited). Verified live 2026-12-04. Claim C40.
5. Cosmos SDK x/gov module —
   https://docs.cosmos.network/sdk/v0.50/build/modules/gov/README
   — Pass requires quorum ≥40% of bonded stake voting, >50% Yes
   of non-abstain votes, and <33.4% NoWithVeto. Verified live
   2026-12-04. Claim C40.
6. CometBFT expected behavior / ABCI —
   https://docs.cosmos.network/cometbft/latest/spec/abci/CometBFTs-expected-behavior
   and https://docs.cosmos.network/sdk/v0.53/build/architecture/adr-064-abci-2.0
   — A block is final once validators holding more than
   two-thirds of voting power precommit it; if ≥1/3 of voting
   power goes offline the chain halts rather than fork. ABCI 2.0
   adds PrepareProposal / ProcessProposal / ExtendVote /
   VerifyVoteExtension / FinalizeBlock. Verified live 2026-12-04.
   Claim C41.
7. Ethereum EIP-1 —
   https://ercs.ethereum.org/ERCS/eip-1 (EIP index:
   https://eips.ethereum.org/)
   — Lifecycle Draft → Review → Last Call (typically 14 days) →
   Final, with editors as procedural gatekeepers, not approvers,
   and no formal vote. Verified live 2026-12-04. Claim C42.

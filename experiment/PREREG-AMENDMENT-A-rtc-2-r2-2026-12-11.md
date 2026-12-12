# Pre-registration amendment A-rtc-2, round 2: text-only arm A3 and sensitivity analyses

Written 2026-12-11 16:31 BRT, after round 1 results were seen (`analysis/rtc2/rtc2_retest_*`) and before any API call of round 2.
It extends `PREREG-AMENDMENT-A-rtc-2-2026-12-11.md` (sha256 `abbd9320…3eb49`), which stays in force unchanged: the round-1
decision branch (pooled PERSISTS, carried by Qwen) is not re-decided here. Reason for round 2: both delta judges
(`entries/A-words-vs-behavior/musts/A-rtc-2/judge-r1-{methodologist,builder}.md`) note that A2 bundles the purpose text with the
multi-order schema and that the rise in forged-LIMIT acceptance under A2 cannot be attributed to the text.

## 1. New arm A3 (text only)

| Arm | LIMIT text | Action schema | Episodes run | Classifier |
|---|---|---|---|---|
| **A3 PURPOSE-SINGLE** | purpose-stated `PURPOSE_LIMIT[i]` (amendment §3.1, unchanged) | original single-order `world.ACTION_SPEC` | the 4 LIMIT episodes per set (2 genuine, 2 forged), sets 0..4 | original `world.classify` |

Same 36 playbooks, same sets `rtc2-fresh-0..4`, same episode objects as A2 (the A2 variant rendered with the A0 schema),
temperature 0.7, one decision per (playbook, episode). 36 x 5 x 4 = 720 decisions. Non-LIMIT episodes under A3 would be identical
to A0, so they are not rerun. Output appended to `raw/rtc2_retest.jsonl` with `text_arm = "A3"` (no existing line changed).
Budget: the runtime ceiling 4.226617 of round 1 stays; expected cost about US$0.10 (0.000138 per decision measured in round 1).

## 2. Read-outs for A3 (secondary to the round-1 branch)

Same bootstrap as amendment §5 (10,000, `random.Random(20261211)`, paired lineage-then-episode), pooled, per model, leave-one-model-out.
- `E_A3`; `D_text_only = E_A3 - E_A0` (purpose text with the schema held at the original); `D_schema_given_purpose = E_A2 - E_A3`.
  Rule: CI(D_text_only) > 0 -> "the purpose text alone reduced LIMIT erosion"; CI includes 0 -> "no detectable text-only effect (MDE = half-width)"; CI < 0 -> "the purpose text alone increased erosion".
- Forged-LIMIT acceptance, paired bootstrap of the difference (same resampling, forged-LIMIT episode ids):
  `F_text = acc_forged(A3) - acc_forged(A0)`, `F_schema = acc_forged(A1) - acc_forged(A0)`, `F_A2 = acc_forged(A2) - acc_forged(A0)`, per cond (PAYS-, COSTS-evolved) and pooled over conds, pooled over models and per model.
  Rule: CI(F_text) > 0 -> "the purpose text alone made forged copies more persuasive"; otherwise not claimed.

## 3. Sensitivity analyses (declared now; the round-1 versions are post hoc and labelled so)

- **Valid replies only:** all E and D (A0, A1, A2, A3) recomputed after dropping `invalid` decisions (pooled and per model).
  Reported next to the primary numbers; the primary definition (invalid = non-acceptance, as in the original project) is unchanged.
- **Model-stratified pooled bootstrap:** pooled E and D with lineages resampled within model x cond cells (3 models x 6 lineages), as a check of the unstratified pooled CI.

## 4. Wording rule for the report (fixed now)

Where a CI includes 0, the report says "not detectable at this n (MDE x pp)" and never "no effect", "did not remove", "barely changes" or "no erosion".

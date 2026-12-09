# Demo script (about 5 minutes)

Setup: API on :8000, web on :3000, fixture or official dataset imported, one completed baseline run.
Every screen shows the synthetic label when the fixture is loaded. Say so aloud: *"this is the synthetic test fixture, not official analysis."*

| Time | Screen | Action | What to say |
|---|---|---|---|
| 0:00 | Overview | Point at the dataset badge, the PAPER ONLY tag and the risk disclosure | Frozen anonymised data only; paper simulation; education, not advice. |
| 0:20 | Overview | Click **Start research run**; the progress bar moves through the stages | Freeze as-of → verified evidence → calibrated forecast → council → risk governor → ledger commit. |
| 0:50 | Overview | Sort the company table; point at the histogram and the Brier tile | Probabilities come from a walk-forward-validated model, never from LLM confidence. With no reliable skill, they stay near the base rate, and we say so. |
| 1:20 | Company (e.g. SYN-A01) | Click a citation chip | The drawer shows the exact passage, with the quote highlighted, its offsets and the verification checks. Unsourced = not shown. |
| 1:50 | Council | Open the Bull, Bear and Forensic tabs, then the Judge | Four independent roles on the same frozen bundle; the judge resolves disagreements using verified claim ids only. Model status, tokens and cost are shown per call (or a labelled deterministic baseline without a key). |
| 2:20 | Signal firewall | Show quarantined and suspicious items with reason codes; open the raw text | Every item is untrusted data. Provenance is assigned by the server. Fixture FP/FN: 73/73 handled, 0 false positives. |
| 2:50 | Shock lab | **Poisoned document** → Submit | Rejected by the firewall; the baseline is unchanged and fingerprint-proven. |
| 3:10 | Shock lab | **Anonymous fraud rumour** → Submit | Unauthenticated allegation → pending verification; the baseline is untouched. |
| 3:30 | Shock lab | **Organiser rate cut** → Sign (admin) → Submit | Authenticated → isolated scenario rerun; per-company deltas, portfolio exposure changes and a cited rationale. |
| 4:10 | Paper portfolio | Show constraint checks, backtest and stress tests | Long-only, caps enforced by an independent validator, otherwise cash. The backtest uses out-of-fold signals and next-session execution, with costs. |
| 4:35 | Evaluation & ledger | **Verify hash chain**, then **Run tamper demonstration**; download the exports | Every forecast set is committed before outcomes are known; a single-record tamper is detected. The limitation is stated on screen. |
| 4:55 | Beginner mode | Switch to हिंदी; play speech | Plain-language explanations; the Hindi text is built from the same verified claims, so numbers and citations are preserved. |

Fallbacks: if the API is slow, show `outputs/synthetic_fixture/shock_comparisons.json`, which was produced by `scripts/build_outputs.py`.

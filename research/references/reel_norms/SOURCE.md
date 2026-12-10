# Reel norms: where the numbers come from

Two sets of measured reference reels feed `library/pace_norms.json` (built by `python tools/pace_norms.py`):

| File | What | Source | License |
|---|---|---|---|
| `mmx_digest.csv` | 54 studio showreels: cuts, real cuts/min (flicker runs removed), shot lengths, picture changes/min, edit-grid and hit lock, BPM, loudness (LUFS, LRA, true peak), spectrum, palette, drops, silences | MotionMaxxing X kit, version 2026-11-03, `MotionMaxxing/library/_digest/digest.csv` | MIT (c) 2026 MotionMaxxing contributors |
| `mmx_motion_norms.csv` | the same reels: travel, motion mean, still share, hold s/min, stutters/min | same kit, `_digest/motion_norms.csv` | MIT |
| `mmx_catalogue.csv` | category, realism (0 flat vector … 5 photoreal), lock and words per minute per reel | parsed from the same kit's `references/style-library.md` catalogue table | MIT |
| `research/style_map/catalog.json` | our own 20 references, measured with `tools/style_research` | Motion DNA | ours |

Only numbers are kept. The reels themselves are other studios' work and are not in the repo.
Their numbers were measured with their tool; `tools/pace_check.py` measures our renders with ours. Cut counts and
shot lengths and loudness agree closely across methods; picture changes, holds, freezes, still share and hit lift
were found by other detectors, so the scorecard marks those rows as a rough guide, not a verdict.
The CSV files are copies of MotionMaxxing X data: its MIT licence travels with them in `LICENSE.MotionMaxxing`.

# JRC reference-emulation experiments

Experiment code for **Sequential reference preservation for label-efficient set-valued prediction**. The manuscript, editable LaTeX source and submission documents are supplied separately through the journal submission system.

Reproducible finite-pool label-acquisition experiments: 354 classifier cases on seven wearable datasets and 45 additional HHAR cases. This repository contains experiment code, locked protocols, data provenance, frozen summaries and verification scripts.

Current version: [reproducibility-2026-09-26](https://github.com/Cyrano666/jrc-reference-emulation/releases/tag/reproducibility-2026-09-26). Download `frozen_artifacts.zip` (318.6 MB) using the checksum-verifying installer below.

The older `submission-ready-2026-09-17` data release is retained only to keep existing manuscript citations working; use the current release for new reproductions.

## Quick start

Use Python 3.12:

```text
git clone https://github.com/Cyrano666/jrc-reference-emulation.git
cd jrc-reference-emulation
python -m pip install -r requirements.txt
python get_artifacts.py
python boundary_demo.py --pool-size 240
python reproduce.py --smoke
python confirmation_hhar/reproduce.py --smoke
```

The checksum-verified download supplies frozen predictions and evaluation records. Acquisition replay runs on CPU and does not refit classifiers. Smoke runs compare complete paired acquisition cases against stored results.

## Replay all frozen-prediction cases

```text
python reproduce.py
python confirmation_hhar/reproduce.py
python revision7/prior_audit.py --full
python visualization/rebuild_figures.py
```

Main and HHAR replays create timestamped directories. The prior diagnostic writes its declared outputs; use an isolated copy to preserve distributed summaries. Quantitative plots are regenerated into figures/.

These commands replay acquisition from saved classifier predictions and regenerate quantitative Figures 2–7. They do not retrain the classifiers or generate the conceptual architecture diagram (Figure 1). For raw-data preparation and model refitting, see [Refitting](docs/REPRODUCTION.md#refitting); the original datasets and additional training dependencies are required.

| Path | Role |
|---|---|
| revision6/ | JRC bounds, acquisition loop, evaluation, tests and protocol locks |
| confirmation_hhar/ | Additional HHAR preprocessing, training, replay and verification |
| revision7/ | Four-prior diagnostic and quantitative plotting code |
| revision5/ | Shared classifiers, required training configuration and preparation |
| revision/ | Score utilities and first-four-dataset preprocessing dependencies |
| visualization/ | Plot regeneration entry points |
| audits/ | One-look and window-weighted metric checks |
| docs/ | Reproduction instructions and data provenance |

Scientific directory names preserve imports, recorded data paths and locked-file hashes. The original core implementation and protocols are unchanged. See [reproduction](docs/REPRODUCTION.md), [method](docs/METHOD.md) and [data](docs/DATA.md).

## Rank-bound ablation

This retrospective comparison uses the archived LAC predictions from USC-HAD and HHAR. All three methods share the calibration sample, query order, checks every 20 labels, running intersection, stopping rule and upper-endpoint output. The settings are alpha = 0.10, risk limit = 0.05 and mean allowance = 0.5 additional classes per window.

- **HG** divides the risk limit equally among all nonfinal checks and both tails.
- **Summed tails** uses the exact hypergeometric tail probabilities at those checks. This accounts for discreteness and counts repeated crossings separately.
- **JRC** computes the probability of at least one crossing on the entire query order. Each order contributes once.

After the quick start, run the [ablation](audits/mechanism.py) from the repository root.

```sh
python audits/mechanism.py
```

The script checks both original methods against the recorded campaigns and verifies all six rows in the [summary](audits/mechanism.csv). Use `--out replay.csv` to save a fresh copy. The script uses the existing numerical release and requires no new classifier fits.

| Dataset | Method | Labels saved (%) | Cutoff below reference (% of runs) | Mean increase above 0.5 (% of runs) |
|:--|:--|--:|--:|--:|
| USC-HAD | HG | 17.91 | 0.45 | 0.21 |
| USC-HAD | Summed tails | 20.80 | 1.07 | 0.48 |
| USC-HAD | JRC | 23.67 | 2.04 | 0.72 |
| HHAR | HG | 28.58 | 0.39 | 0.00 |
| HHAR | Summed tails | 31.56 | 0.67 | 0.22 |
| HHAR | JRC | 34.03 | 1.33 | 0.28 |

USC-HAD contributes 16,800 paired records under the four planned pool ceilings. The last two ceilings yield the same 480 windows and retain their original weights. HHAR contributes 1,800 records at a pool size of 240. Each row averages over the same records for that dataset. The crossing probability printed by the script covers all scheduled checks. The last two columns describe the output at the stopping time.

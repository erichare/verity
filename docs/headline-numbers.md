# Verity — canonical headline numbers

**One place for every number we quote.** Each figure is labeled with the *exact
protocol* it came from, because the same reference produces different numbers under
different evaluation protocols and quoting them unlabeled looks like a contradiction.
When a surface (README, whitepaper, web, slides) quotes a validation number, it must
match a row here or carry the same scope label.

Sources are all committed and recomputable:
- **In-sample (deployed reference)** — the `diagnostics` block of each
  `services/api/verity_api/references/*.provenance.json`; this is the whole-reference
  fit the live API embeds in a report's `reference` block. *Optimistic by construction*
  (train = test); it is **not** a validation claim.
- **Source-disjoint (whitepaper)** — `docs/whitepaper/data/cmr_table.json`, recomputed
  from the committed reference under a leave-source-out path.
- **Frozen benchmark** — `services/catalog/benchmarks/<split>/provenance.json`
  `verity_baseline`; the **published, externally-reproducible** protocol (frozen pairs,
  `test_frac=0.4`, `seed=0`, repeated source-disjoint folds). Numbers are the mean over
  folds unless marked *pooled*.
- **Single study / specialist baselines** — whitepaper Table + `baselines.json`.

`Cllr < 1` = informative; `Cllr − Cllr_min` = calibration loss; lower Cllr is better.

## Codec validity-mask change (2026-10-07)

The unreleased codec now honors an X3P `ValidPointsLink` packed mask and its
checksum. Previous versions ignored separately stored masks. A finite height
marked invalid is now excluded and represented as NaN, so affected scans can
change preprocessing, extracted scores, calibration, and validation figures.

The figures below remain historical results from their recorded pipelines and
artifacts. They have **not** been revalidated with this decoder change. No numeric
table or bundled calibration reference was regenerated in this sweep.

Local impact checks covered the existing `csafe-logo.x3p`, which declares no mask,
and synthetic non-square I/L/F/D files with known packed masks. The real fixture's
decoded height and mask hashes are unchanged. The full scientific source datasets
were unavailable locally (`~/.cache/verity` absent and no catalog source blobs),
so this check cannot establish that any complete validation dataset is unaffected.

Before claiming these figures apply to the updated decoder, inventory the exact
source archives for `ValidPointsLink`, resolve and verify each declared mask, and
compare decoded heights and validity against the historical decoder. Recompute
affected preprocessing, scores, reference provenance and validation artifacts
using the same labeled protocols. For a pre-registered external test, retain the
original result and document the decoder correction separately rather than
silently replacing the registered outcome. Update this registry and downstream
claims together with the resulting evidence.

## Striae orientation change (2026-12-16)

The default bullet orientation is now the striae lean search, under scorer config
`188ce389910bca6cecf36abd57b50a5045f0a02ca7d18e08a72068de35221a2c`. The old spectral
step rotated each land the wrong way and read the angle in FFT index units, so it
roughly doubled the lean of the striae. Every bullet figure below was recomputed
under the new config. The figures it replaces were computed under `ea4ddd51…`.

| Bullet figure | Before (`ea4ddd51…`) | Now (`188ce389…`) |
|---|---|---|
| In-sample Cllr (deployed reference) | 0.193 | 0.076 |
| Source-disjoint pooled Cllr | 0.186 ± 0.126 | 0.095 ± 0.092 |
| Frozen benchmark `bullets-v1` Cllr (fold mean) | 0.205 ± 0.125 | 0.106 ± 0.110 |
| Hamby-252 barrel-disjoint Cllr | 0.113 ± 0.066 | 0.114 ± 0.084 |
| PGPD Beretta barrel-disjoint Cllr | 0.273 | 0.078 |
| Phoenix Ruger barrel-disjoint Cllr | 0.354 | 0.118 |
| Hamby-173 barrel-disjoint Cllr | 0.338 | 0.287 |

Cartridge and toolmark scores never pass through this step, so their figures did not
change. Their references keep their scores and record the new config hash. The
`cartridge-v1` and `toolmark-v1` splits and the Weller pre-registered record keep
`ea4ddd51…`, the config they were run under. Setting `orientation="spectral"`
reproduces the old bullet figures. These rebuilds used the decoder that honors
`ValidPointsLink`, and under the spectral orientation it reproduced the committed
bullet figures, so the codec change above did not move them on these four studies.

---

## Bullet lands — striated (`bullet_pooled.npz`; Hamby-252 & 173, PGPD Beretta, Phoenix)

`n_km = 146`, `n_knm = 1755`.

| Protocol | Cllr | Cllr_min | AUC |
|---|---|---|---|
| In-sample (deployed reference) | 0.076 | 0.042 | 0.999 |
| Source-disjoint (whitepaper / cmr_table) | 0.095 ± 0.092 | — | 0.999 |
| **Frozen benchmark `bullets-v1`** (fold mean) | **0.106 ± 0.110** | 0.050 | 0.986 |
| Frozen benchmark `bullets-v1` (pooled) | 0.128 | 0.087 | 0.982 |
| Single study — Hamby-252 alone, barrel-disjoint | **0.114 ± 0.084** | — | 1.000 |
| Specialist `bulletxtrctr`, Hamby-252 (same protocol) | 0.064 ± 0.015 | — | ≈1.000 |

**Read this as:** the in-sample fit (0.076) sits below the source-disjoint figure (0.095)
because train equals test there. The frozen benchmark (0.106) is the number an outside
party reproduces. Hamby-252 alone (0.114) is now close to the pooled figures, so it is no
longer the best single study. Quote it with its own label and never as the pooled figure.
On Hamby-252 the trained `bulletxtrctr` specialist still leads (0.064). Verity's bullet
contribution is the calibrated, bounded, deployable LR layer, not a better matcher.

## Cartridge breech faces — impressed (`cartridge_fadul.npz`; Fadul 10 slides)

`n_km = 10`, `n_knm = 180`.

| Protocol | Cllr | Cllr_min | AUC |
|---|---|---|---|
| In-sample (deployed reference) | — | 0.070 | 0.997 |
| Source-disjoint (whitepaper / cmr_table) | 0.385 ± 0.187 | — | 0.991 |
| **Frozen benchmark `cartridge-v1`** (fold mean) | **0.398 ± 0.202** | 0.282 | 0.922 |
| Frozen benchmark `cartridge-v1` (pooled) | 0.343 | 0.284 | 0.941 |
| Specialist `cmcR` (slide-disjoint) | 0.194 | — | ≈1.000 |

> **Known cross-protocol gap — flag before the meeting.** Source-disjoint AUC reads
> **0.991** (cmr_table) but the frozen benchmark reads **0.922** fold-mean / **0.941**
> pooled. With only **10 same-source pairs**, per-fold AUC is extremely unstable and the
> fold rules differ (leave-out fraction). This is a small-n artifact, not two
> contradictory claims — but quote the **frozen benchmark** as primary for cartridge and
> say so. `cmcR` (the field specialist) still leads on Fadul; CMR-2D → CMC parity is open
> roadmap.

### Independent external validation — Weller cartridge cases (pre-registered)

Pre-registered on OSF (<https://osf.io/prjs9>, 2026-07-01, **before any Weller data
access**; protocol `docs/weller-preregistration.md`) and run **once** as registered on the
independent Weller et al. (2012) set — `wellerMasked`, 95 breech-face scans across 11 Ruger
P95 slides (TW01–TW11), **370 same-source pairs**. The frozen impressed pipeline
(scorer-config `ea4ddd…`, Fadul calibration `cartridge_fadul.npz`) was applied with **zero
refitting**; 95/95 scans evaluable, **no exclusions**.

| Protocol | Cllr | Cllr_min | AUC |
|---|---|---|---|
| **Weller external, frozen Fadul calibration** (pooled; the registered H1 metric) | **0.163** [0.147, 0.189] | 0.032 | 0.9995 |
| **Frozen benchmark `cartridge-v2`** (Weller, within-study LOSO; fold mean) | **0.045 ± 0.024** | 0.031 | 0.996 |
| Frozen benchmark `cartridge-v2` (pooled) | 0.042 | 0.034 | 0.997 |

**Read this as:** the confirmatory hypothesis (**pooled Cllr ≤ 0.45**) is **supported** —
the frozen, Fadul-calibrated pipeline transferred to an independent study at **0.163** (95%
cluster-bootstrap CI entirely below the threshold), *better* than the within-Fadul benchmark
(0.398 fold-mean) because Weller supplies 37× more same-source pairs and the scores separate
near-perfectly (AUC 0.9995). The discrimination transfers almost completely (Cllr_min 0.032);
the residual 0.132 is *calibration-transfer* cost — the price of using Fadul's calibration
rather than Weller's own, which the within-study `cartridge-v2` number (0.045) isolates.
**Scope (registered §5.7):** weight of evidence on the *named Fadul reference*, not a field
error rate; both studies are Ruger P95 / NanoFocus µsurf, so this is a two-**study** external
validation, **not** a cross-manufacturer or cross-instrument claim. 94% of pair LRs are
empirically bound-limited (the Fadul cap is |log₁₀ LR| ≤ 1), i.e. deliberately conservative.

### Quoting policy (cartridge)

The rules every public surface (README, web, whitepaper, slides, press) follows for
cartridge numbers:

1. **The frozen benchmark leads.** Any public cartridge claim quotes the frozen
   `cartridge-v1` benchmark first — Cllr **0.398 ± 0.202**, AUC **0.922** fold-mean
   (**0.941** pooled) — because it is the published, externally-reproducible protocol.
2. **0.991 never appears unlabeled.** The source-disjoint AUC **0.991** may only appear
   *after* the benchmark figure, with its explicit protocol label
   (internal source-disjoint / cmr_table) *and* the one-sentence explanation: with only
   10 same-source pairs, per-fold AUC is unstable across protocols — a small-n artifact,
   not a contradiction.
3. **Press-facing materials use bullets-only numbers.** Releases, quotes, and summary
   decks quote the bullet figures (this table, above) and omit cartridge numbers
   entirely; cartridge results are referenced qualitatively with a pointer here.

## Screwdriver toolmarks — striated-toolmark (`toolmark_tmaRks.npz`; tmaRks 56 tool-edges)

`n_km ≈ 3537`, `n_knm ≈ 164k` (benchmark drops a few duplicate/degenerate pairs →
3530 / 163802).

| Protocol | Cllr | Cllr_min | AUC |
|---|---|---|---|
| In-sample (cmr_table) | — | 0.289 | 0.964 |
| Source-disjoint (whitepaper / cmr_table) | 0.328 ± 0.050 | — | 0.957 |
| **Frozen benchmark `toolmark-v1`** (fold mean) | **0.330 ± 0.047** | 0.309 | 0.943 |
| Frozen benchmark `toolmark-v1` (pooled) | 0.301 | 0.287 | 0.951 |

**Read this as:** the largest, most stable set (3.5k same-source pairs). Source-disjoint
(0.328) and frozen benchmark (0.330) agree tightly — the cleanest of the three.

## Head-to-head vs specialist baselines (the /why table)

The docs-site /why page ("Measured against the specialists") quotes per-study
head-to-head comparisons. The data ships in `services/web/lib/benchmark-data.json`
(generator `services/engine/verity/examples/build_benchmark_data.py`); specialist
figures are the measured baselines in `docs/whitepaper/data/baselines.json`. Every
Verity-side figure carries a scorer label, and all splits are source-disjoint
(barrel-, slide-, or tool/edge-disjoint; 10 folds, fold means).

| Study (split) | Verity scorer (as labeled) | Verity Cllr | Verity AUC | Specialist | Specialist Cllr | Specialist AUC |
|---|---|---|---|---|---|---|
| Hamby-252 (barrel-disjoint) | production CMR-1D `diag_contrast` | 0.114 | 1.000 | `bulletxtrctr` | 0.064 ± 0.015 | ≈1.000 |
| PGPD Beretta (barrel-disjoint) | production CMR-1D `diag_contrast` | 0.078 | 1.000 | `bulletxtrctr` | 0.171 ± 0.088 | ≈1.000 |
| Fadul 10-slide (source-disjoint) | deployed CMR-2D — frozen benchmark `cartridge-v1` (fold mean) | 0.398 ± 0.202 | 0.922 | `cmcR` (slide-disjoint) | 0.194 | ≈1.000 |
| tmaRks 56 tool-edges (edge-disjoint) | deployed CMR-1D — frozen benchmark `toolmark-v1` (fold mean) | 0.330 ± 0.047 | 0.943 | — (no Chumbley run on tmaRks) | — | — |
| Ames Lab screwdrivers (tool-disjoint) | **naive global 1-D CCF — proof scorer, not deployed** | 0.813 ± 0.191 | 0.807 | Chumbley U (`toolmaRk`) | 0.957 ± 0.050 | 0.608 |

Bullet validation breadth (production `diag_contrast`, barrel-disjoint fold means;
whitepaper per-study table — no specialist baseline was run on these here):

| Study | Cllr | Cllr_min | AUC |
|---|---|---|---|
| Phoenix PD Ruger P-95 (NBTRD) | 0.118 | 0.000 | 1.000 |
| Hamby-173, full (NBTRD) | 0.287 | 0.037 | 0.996 |

### Quoting policy (head-to-head)

1. **Every Verity-side head-to-head figure carries its scorer label.** An unlabeled
   "Verity" number means the deployed pipeline under one of the protocols in the
   sections above — never a proof scorer.
2. **Ames Lab ≠ tmaRks.** Two toolmark numbers exist and must never be conflated: the
   deployed CMR-1D on tmaRks (Cllr 0.330 ± 0.047 — the primary toolmark figure) and
   the naive global 1-D CCF on the 7-tool Ames Lab proof set (0.813). The whitepaper
   calls Ames Lab a weak benchmark for *any* method; its figures appear only with the
   proof-scorer label, after the tmaRks figure.
3. **Cartridge head-to-head follows the cartridge quoting policy above** — the frozen
   `cartridge-v1` benchmark leads.
4. **Say plainly where the specialists lead.** `bulletxtrctr` leads on Hamby-252 and
   `cmcR` leads on Fadul. On PGPD Beretta both bullet scorers separate the barrels
   completely and Verity's calibrated Cllr is the lower of the two, so say that too.
   Verity's contribution is the calibrated, bounded, deployable LR layer, not a better
   matcher.

---

## The one-line generalization claim

One algorithm (CMR), one frozen scorer config (hash
`188ce389910bca6cecf36abd57b50a5045f0a02ca7d18e08a72068de35221a2c`), reduced to three
mark families and validated source-disjoint in each. The cartridge and toolmark splits
were run under `ea4ddd51…`, and their scores are the same under both configs.

| Mark family | Reduction | Frozen-benchmark Cllr (fold mean) |
|---|---|---|
| Bullet lands (striated) | consecutive matching striae (1-D) | 0.106 ± 0.110 |
| Cartridge breech faces (impressed) | congruent matching cells / CMC (2-D) | 0.398 ± 0.202 |
| Screwdriver toolmarks (striated) | Chumbley striae (1-D) | 0.330 ± 0.047 |

These characterize **weight of evidence on the named references**, not field error rates.

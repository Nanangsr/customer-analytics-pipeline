# Customer Analytics Pipeline: CLV & Churn

**dbt + DuckDB + GitHub Actions + Pareto/NBD + survival analysis · Rp0 / $0 to run**

**Live dashboard:** https://customer-analytics-pipeline-nfebpcz5fghtpicdbnkyw7.streamlit.app/ · **dbt docs & lineage:** https://nanangsr.github.io/customer-analytics-pipeline/

[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

![Retention priority dashboard](docs/images/01_retention_priority.png)

---

## English

### What this project does

A retail team wants to know **which customers deserve the retention budget**. This repository answers that with a small but complete data platform:

1. **Ingest.** The public [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) file (1,067,371 invoice lines, Dec 2009 to Dec 2011) is downloaded from UCI and verified by sha256 and row count.
2. **Replay.** The history is fed in as if it arrived over time: the first batch holds the first year, then every pipeline run adds the next 7 days.
3. **Model in SQL with dbt on DuckDB.** Staging, intermediate and mart layers, an incremental fact table, an SCD2 snapshot, enforced model contracts, 64 data tests and 3 unit tests.
4. **Score customers.** Pareto/NBD (how often and whether they keep buying) and Gamma-Gamma (how much) give a 6-month value and a chance of buying again. Survival analysis shows how fast customers churn.
5. **Serve.** A Streamlit dashboard and a dbt documentation site with lineage, both refreshed by each GitHub Actions pipeline run.

```mermaid
flowchart LR
  A[UCI Online Retail II<br/>xlsx, sha256 checked] --> B[Replay<br/>batch per run]
  B --> C[(DuckDB)]
  subgraph dbt
    C --> D[staging<br/>typed, flagged, deduped]
    D --> E[intermediate<br/>valid sales, customer attributes]
    E --> F[snapshot<br/>SCD2 country history]
    E --> G[marts<br/>incremental facts, RFM, CLV input,<br/>survival input, cohorts]
  end
  G --> H[Python models<br/>Pareto/NBD, Gamma-Gamma,<br/>Kaplan-Meier, Cox]
  H --> I[mart_retention_priority]
  I --> J[Streamlit dashboard]
  G --> K[dbt docs + lineage<br/>GitHub Pages]
```

### How it differs from a one-off notebook

| | One-off notebook | This pipeline |
| --- | --- | --- |
| New data | Re-run everything by hand | One click adds a batch; `fct_order_lines` is incremental |
| Bad data | Noticed late, if at all | dbt tests stop the run before scores or dashboard change |
| Definitions | Hidden in cells | SQL models with descriptions, contracts and a lineage graph |
| History | Overwritten | SCD2 snapshot keeps each customer's country history |

### Results (replay complete, cutoff 2011-12-09)

All numbers below come from `reports/*.json`, produced by `python -m pipeline.run --until 2011-12-09`.

**Data platform**

- 1,067,371 raw lines → 34,335 exact duplicates removed in staging → 1,003,340 valid product sales lines in 39,516 orders from 5,852 registered customers (plus guest orders). Cancellations (17,586 lines) are kept in `fct_returns`.
- Each run: 1 seed, 1 snapshot, 14 models, 64 data tests and 3 unit tests pass. A full rebuild takes about 10 seconds on a laptop.
- The SCD2 snapshot recorded 11 customers who started buying from a different country during the replay.
- `tests/test_warehouse.py` loads one batch twice on a copy of the warehouse and checks that the build fails on `source_unique_landing_invoice_lines_source_row` and skips everything downstream.

**Who will buy again?** Holdout check: calibrate up to 2011-06-09, predict the next 183 days for 4,944 customers (52% bought again).

![Model AUC](reports/figures/clv_model_auc.png)

| Model | MAE purchases | AUC "buys again" | Notes |
| --- | --- | --- | --- |
| Baseline: own past rate | 1.090 | n/a | |
| BG/NBD | 1.042 | 0.439 (P alive) | One-time buyers always get P(alive) = 1, so ranking fails |
| MBG/NBD | 1.045 | 0.735 (P alive) | |
| **Pareto/NBD** | 1.057 | **0.809** (P buy) | Brier 0.178 vs 0.250 for a constant rate; well calibrated by decile |
| Baseline: days since last purchase | n/a | 0.768 | |

Pareto/NBD is used for scoring. It ranks customers better than BG/NBD and gives a calibrated probability of buying in a given window, but its edge over the simple "days since last purchase" rule is modest (0.809 vs 0.768).

![Calibration](reports/figures/clv_calibration.png)

**How much will they spend?** For revenue per customer in the holdout, the model (Pareto/NBD × Gamma-Gamma) is **not better** than each customer's own past revenue rate: MAE £608 vs £602, Spearman 0.62 vs 0.59, and the top 10% of customers by prediction hold 61.1% vs 60.8% of holdout revenue. Total holdout revenue was under-predicted (£3.87M vs £4.52M actual), most likely because the models have no seasonality and the holdout contains the autumn peak. Frequency and spend are only weakly correlated among repeat buyers (r = 0.08), which the Gamma-Gamma model assumes.

**Retention priority (6-month horizon, 5,852 customers)**

| Action | Rule | Customers | Predicted 6-month value |
| --- | --- | --- | --- |
| Keep and reward | value ≥ median, P(buy) ≥ 50% | 2,488 | £3,994,286 |
| Win back now | value ≥ median, P(buy) < 50% | 438 | £223,193 |
| Grow | value < median, P(buy) ≥ 50% | 480 | £97,856 |
| Low priority | value < median, P(buy) < 50% | 2,446 | £272,756 |

The median predicted value is £291. The thresholds are a starting point for a team to tune, not an optimised policy.

**How fast do customers churn?** Churn = 150 days without a purchase (close to the 90th percentile of the gap between two purchase days, 147 days).

![Kaplan-Meier](reports/figures/km_by_first_order_value.png)

- 2,564 of 5,852 customers churned under this rule; 3,288 are censored (still active at the cutoff). Overall median time to churn: 553 days; 62% are still active one year after their first purchase.
- Customers whose first order is larger stay longer: median 354 days for the lowest quartile, 553 and 604 days for the middle quartiles, not reached for the top quartile (log-rank χ² = 179, p < 0.001).
- UK vs non-UK customers do not differ (log-rank p = 0.55).
- Cox model, stratified by "acquired in Q4" because that variable broke proportional hazards (Schoenfeld test, KM time transform, p < 0.001). In the stratified model no covariate fails the test (p = 0.09 to 0.92). Each log-unit of first-order value lowers the churn hazard by about 22% (HR 0.78, 95% CI 0.74–0.82); number of products and UK vs non-UK are not significant. Concordance is only 0.59, so first-order facts explain little of who churns.

### Limitations

- The data is historical (2009–2011). A "new batch" means replaying the next invoice dates, not live data.
- The data starts in Dec 2009, so customers who first appear then may be older customers (left truncation). Their cohort and survival numbers look better than a true new-customer cohort.
- About 23% of lines have no customer id (guest checkouts). They count in revenue totals but not in customer models.
- Online Retail II is a UK gift wholesaler with many business buyers; the results describe this shop, not retail in general.
- The value model ignores seasonality and returns. Thresholds for the action matrix are illustrative.

### Run it

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pipeline.run --until 2011-12-09   # full local backfill, about 7 minutes
python -m pytest                            # unit + warehouse checks
streamlit run app/streamlit_app.py
```

Same modes as the GitHub button: `python -m pipeline.manual_run --mode tambah-hari --days 30`, `--mode sampai-tanggal --until 2011-06-30`, `--mode mulai-ulang`, `--mode uji-saja`.

### Automation (GitHub Actions)

- `.github/workflows/pipeline.yml` runs on demand: Actions tab → **Pipeline run** → **Run workflow**, with four modes: add N days, replay up to a date, restart, or test only. Step-by-step guide (Indonesian): [docs/PANDUAN_UJI_PIPELINE.md](docs/PANDUAN_UJI_PIPELINE.md). There is no schedule on purpose; the same workflow can be scheduled by adding a `schedule:` trigger. Each run restores the DuckDB file from the Actions cache, adds one batch, runs `dbt source freshness`, `dbt build` with all tests, scores customers, commits `state/` and `app/data/`, and publishes the dbt docs to GitHub Pages. If the cache is gone, the run rebuilds from the replay state. When the replay reaches 2011-12-09 it starts a new cycle, so the demo keeps running.
- `.github/workflows/ci.yml` runs on pull requests: build, SQLFluff lint, pytest.

### Cost: Rp0

- GitHub Actions on standard runners is free for public repositories. Keep this repository public.
- GitHub Pages and Streamlit Community Cloud are free for public repositories. No database server, no API keys, no credit card.
- Runs are manual, so nothing runs (or costs anything) unless you click **Run workflow**.

### One-time setup after pushing

1. **Pages:** Settings → Pages → Source: *GitHub Actions*.
2. **Actions write access:** Settings → Actions → General → Workflow permissions: *Read and write*.
3. **Dashboard:** [share.streamlit.io](https://share.streamlit.io) → New app → this repo, branch `main`, main file `app/streamlit_app.py`.

### Project layout

```
pipeline/            download, replay, run (orchestrator), scoring, survival, validation, export
dbt/                 dbt project: models/{staging,intermediate,marts}, snapshots, seeds, tests, macros
app/                 Streamlit dashboard + the small data files it reads
reports/             results JSON + figures from the full backfill
state/               replay progress (committed by each pipeline run)
tests/               pytest: replay logic, SQL vs library CLV inputs, bad-batch failure
```

### Data and licence

Data: *Online Retail II*, UCI Machine Learning Repository, dataset 502 (https://archive.ics.uci.edu/dataset/502/online+retail+ii), licensed **CC BY 4.0**. The file is downloaded at run time and not stored in this repository. Code: MIT.

---

## Bahasa Indonesia

### Ringkasan

Proyek ini menjawab pertanyaan tim ritel: **pelanggan mana yang paling layak mendapat anggaran retensi?** Jawabannya dibangun sebagai pipeline data kecil yang lengkap:

1. **Ingest:** file Online Retail II (1.067.371 baris faktur, Des 2009–Des 2011) diunduh dari UCI lalu dicek sha256 dan jumlah barisnya.
2. **Replay:** data historis dimasukkan bertahap. Batch pertama berisi tahun pertama, lalu setiap run pipeline menambah 7 hari berikutnya.
3. **Pemodelan SQL dengan dbt di DuckDB:** lapisan staging, intermediate, dan mart; tabel fakta inkremental; snapshot SCD2; kontrak model; 64 tes data dan 3 unit test.
4. **Skor pelanggan:** Pareto/NBD + Gamma-Gamma untuk nilai 6 bulan dan peluang membeli lagi; analisis survival untuk kecepatan churn.
5. **Penyajian:** dashboard Streamlit dan situs dokumentasi dbt dengan lineage, diperbarui oleh setiap run GitHub Actions. Run dijalankan manual dari tab Actions → **Pipeline run** → **Run workflow**.

### Hasil utama (replay selesai, cutoff 9 Des 2011)

- **Platform data:** 34.335 baris duplikat persis dibuang di staging; 1.003.340 baris penjualan valid, 39.516 pesanan, 5.852 pelanggan terdaftar. Setiap run meluluskan 64 tes data dan 3 unit test. Snapshot SCD2 mencatat 11 pelanggan yang pindah negara selama replay. Satu tes otomatis sengaja memuat batch yang sama dua kali dan memastikan pipeline berhenti.
- **Siapa yang akan membeli lagi:** pada uji holdout 183 hari, Pareto/NBD mencapai AUC 0,809, lebih baik dari BG/NBD (0,439) dan aturan sederhana "hari sejak pembelian terakhir" (0,768), dengan probabilitas yang terkalibrasi baik.
- **Berapa nilainya:** untuk nilai belanja per pelanggan, model **tidak lebih baik** dari laju belanja masa lalu tiap pelanggan (MAE £608 vs £602). Total pendapatan holdout diprediksi terlalu rendah (£3,87 juta vs £4,52 juta), kemungkinan karena model tidak memperhitungkan musim dan holdout memuat puncak musim gugur.
- **Matriks prioritas:** 2.488 pelanggan "Keep and reward", 438 "Win back now", 480 "Grow", 2.446 "Low priority".
- **Churn:** churn = 150 hari tanpa pembelian. Median waktu sampai churn 553 hari. Pelanggan dengan pesanan pertama lebih besar bertahan lebih lama (log-rank p < 0,001; HR 0,78 per log-unit nilai pesanan pertama). Pelanggan UK dan luar UK tidak berbeda (p = 0,55).

### Keterbatasan

Data bersifat historis; batch baru berarti replay tanggal faktur berikutnya. Data dimulai Des 2009 sehingga sebagian pelanggan sebenarnya sudah lama (left truncation). Sekitar 23% baris tanpa ID pelanggan. Model nilai belum memasukkan musim dan retur. Ambang matriks aksi bersifat ilustratif.

### Menjalankan

Panduan langkah demi langkah untuk menjalankan dan menguji pipeline, termasuk mengatur rentang tanggal: [docs/PANDUAN_UJI_PIPELINE.md](docs/PANDUAN_UJI_PIPELINE.md). Perintah lokal ada di bagian [Run it](#run-it). Untuk setelan pertama setelah push (Pages, izin Actions, Streamlit), lihat [One-time setup](#one-time-setup-after-pushing). Biaya Rp0 selama repo publik.

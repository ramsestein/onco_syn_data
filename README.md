# onco_syn_data

**A synthetic sarcoma dataset built from the full text of open-access literature**

This repository contains the code, configuration and aggregate results behind a dataset of **350,495 sarcoma diagnoses** generated from **10,063 published articles**. Each article generates its own patients from what it reports: tables, survival curves, hazard ratios and correlations. No relationship is borrowed from another article, and every row can be traced to its source.

> **Status: first part.** The dataset has been checked against the articles it comes from. It has **not** been compared with real patient data, and its usefulness for clinical modeling has not been shown. It is not a patient registry and must not be used to guide treatment.

## Contents

- [Why this dataset](#why-this-dataset)
- [The dataset](#the-dataset)
- [Methods in brief](#methods-in-brief)
- [Agreement with the source articles](#agreement-with-the-source-articles)
- [Limitations](#limitations)
- [Using the data](#using-the-data)
- [Repository layout](#repository-layout)
- [Installation and tests](#installation-and-tests)
- [Running the pipeline](#running-the-pipeline)
- [Data availability, ethics and licenses](#data-availability-ethics-and-licenses)
- [Citation](#citation)
- [References](#references)

## Why this dataset

Sarcomas are rare and highly heterogeneous [1]. Few centers see enough patients with each subtype, and patient-level data are hard to share. The literature describes many thousands of these patients, but they are scattered across case reports and summary tables.

Two earlier projects are the starting point:

- **[anaesthesia_syn_dataset](https://github.com/ramsestein/anaesthesia_syn_dataset)** turned published anesthesia studies into synthetic patients. Most of its variables were generated independently of one another.
- **Reichenpfader et al.** [2] extracted data elements from the abstracts of sarcoma case reports. Case reports favor the unusual, and abstracts omit most of the detail. That work does not generate patients.

Here, 95% of the rows come from studies rather than case reports, the full text and tables are read, and the relationships each study reports are kept.

## The dataset

One row is one diagnosis. There are 475 columns: 454 clinical variables, plus 21 for outcome, provenance and quality flags.

| Row type (`record_type`) | Rows | Source |
|---|---:|---|
| `synthetic_from_study` | 332,995 | 3,740 studies |
| `published_case` | 8,261 | Real patients described in case reports and series |
| `synthetic_from_case` | 9,239 | Variants of those cases with small numeric changes |
| **Total** | **350,495** | **10,063 articles** |

| Tumor group | Rows | Articles | Median age (IQR) | Male | With overall survival |
|---|---:|---:|---:|---:|---:|
| Mixed (studies covering several groups) | 98,801 | 1,205 | 48 (29–63) | 53% | 33% |
| Soft tissue | 80,823 | 2,052 | 55 (42–67) | 54% | 47% |
| Bone | 51,230 | 853 | 23 (14–42) | 58% | 40% |
| Other | 51,204 | 3,746 | 53 (38–66) | 51% | 43% |
| Kaposi | 17,156 | 394 | 40 (31–55) | 71% | 24% |
| Uterine | 16,724 | 497 | 53 (43–63) | 0% | 50% |
| Ewing | 14,914 | 561 | 18 (12–27) | 58% | 49% |
| Rhabdomyosarcoma | 12,585 | 452 | 8 (4–16) | 60% | 61% |
| GIST | 3,656 | 79 | 60 (50–70) | 57% | 31% |
| Breast | 3,402 | 224 | 50 (41–62) | 2% | 27% |

Age is at diagnosis or, if not reported, at another time point. The percentage of males is among rows with a recorded sex. These figures describe what has been published, not the population.

**Empty cells are intentional.** An empty cell means that the article does not report that item, not that the answer is "no". The median row has 8 clinical variables filled in (IQR 4–12).

## Methods in brief

![Article selection: 24,172 articles downloaded, 16,868 with a recognizable ethics statement, 13,471 whose license allows derivatives, 10,320 with sarcoma patients and 10,063 with rows in the dataset](results/figuras/flow_en.png)

1. **Scope.** Clinicians set the population, study types, search terms and an initial variable dictionary before any data were extracted.
2. **Selection.** Articles needed a recognizable ethics statement and a license that allows derivative works.
3. **Choice of language model.** Six configurations of five models read the same 20 articles. DeepSeek 4.1 Flash at low reasoning effort was chosen and then read all 13,471 eligible articles in full.
4. **Variables.** Names were unified with an explicit table. Variables reported with data in at least 20 articles were kept.
5. **Generation.** Categorical variables use iterative proportional fitting [3], numeric variables use normal or log-normal distributions, and survival uses proportional hazards [4]. Published correlations are applied by rank reordering, an approximation to a two-variable Gaussian copula [5].

[docs/METHODS.md](docs/METHODS.md) gives the full rules, equations and model comparison.

## Agreement with the source articles

For one in five studies, 2,000 patients were generated and the published figures were recalculated. 698 studies had figures to compare. The control is the same generator without the article's relationships: every subgroup receives the overall value.

| Published figure | Mean error | Mean error, control | Median error | Correlation |
|---|---:|---:|---:|---:|
| Percentages by group | 2.1 points | 6.6 points | 0.8 points | 0.98 |
| Numeric values by group | 10% | 21% | 1.3% | – |
| Survival by group | 5.4 points | 11.6 points | 2.3 points | 0.90 |
| Hazard ratios (log scale) | 0.33 | 0.73 | 0.19 | 0.81 |

Mean errors cover only the figures for which the control can be calculated: 8,784 percentages, 653 numeric values, 1,008 survival figures and 307 hazard ratios. Median errors and correlations cover all figures checked: 16,498, 1,283, 1,928 and 307. Errors in numeric values are relative to the published value.

![Published against generated values for percentages, survival and hazard ratios](results/figuras/coherence_en.png)

*Each point is one published figure and the same figure recalculated in the generated patients. Six hazard ratios fall outside the axes.*

**Hazard ratios are reproduced least well.** 85% keep the published direction, but only about 70% of the effect size is retained (307 hazard ratios from 73 studies).

This check measures agreement with the sources, not similarity to real patients. The figures can be recalculated from [`comprobacion_generador.csv`](results/comprobacion_generador.csv).

## Limitations

- **Usefulness has not been shown.** Comparison with a population registry (SEER) and with hospital data is pending.
- **The model's reading error has not been measured.** The model comparison shows what models miss, not whether they are right. A clinical review of 355 data points from 60 articles is under way.
- **Prognostic factors are weaker than in the literature** when all rows are analyzed together, because many articles report a factor without its effect on survival and none was added. For example, metastasis at diagnosis multiplies the risk of death by 1.5 in the dataset and by 2.9 when the articles that report it are combined.
- **Treatments cannot be compared.** Differences also reflect who receives each treatment.
- **Publication bias.** Referral centers, high-publishing countries and recent articles are over-represented. Patients who appear in more than one article have not been removed.
- **Mixed histologies.** In 88,016 rows the article combines several histologies without separating their results, so histology is not linked to the other variables.
- **Ethics statements were detected with text rules** checked on small samples. Errors are possible in both directions.
- **71 variable-name merges** still need clinical confirmation. None decides whether a variable is kept.

## Using the data

- Split training and test sets by article (`pmcid`), never by row. A case and its variants share the same article.
- Before comparing groups, filter by tumor group, age, `histology_linked` and `os_start`. Overall survival starts at diagnosis in only 35% of the rows that have it.
- Check `own_relationships` and `assumptions`. They state which relationships the article reports and what had to be assumed.
- Do not merge these rows with a real registry or use them to validate a clinical model.
- For commercial use, keep only the rows marked `commercial` (287,537 rows, 82%).
- Do not attempt to identify anyone described in the published cases.

## Repository layout

```text
config/     Search strategy, variable dictionary, name unification and English labels
docs/       Methods
results/    Aggregate results, figures and the list of source articles
scripts/    Pipeline steps, numbered in order
src/        Shared modules: article parser, model clients, extraction schema and generator
tests/      Unit tests
```

| File | Content |
|---|---|
| [`results/source_articles.csv`](results/source_articles.csv) | The 10,063 source articles, with license and number of rows |
| [`results/embudo.json`](results/embudo.json) | Article counts at each selection step |
| [`results/comparacion_modelos.json`](results/comparacion_modelos.json), `results/resumen_modelos*.json` | Language model comparison |
| [`results/composicion.json`](results/composicion.json) | Dataset composition and completeness |
| [`results/comprobacion_generador.csv`](results/comprobacion_generador.csv) | Published and generated value for each figure checked |
| [`config/variables_finales.csv`](config/variables_finales.csv) | The 454 variables and 10 outcomes, with article counts |
| [`config/variables_en.txt`](config/variables_en.txt) | English name and description of each column |

Code comments, internal variable names and some result files are in Spanish. The distributed dataset is in English.

## Installation and tests

The pipeline was developed with Python 3.12 on Windows.

```bash
git clone https://github.com/ramsestein/onco_syn_data.git
cd onco_syn_data
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -X utf8 -m unittest discover -s tests
```

The tests need no API key and make no paid requests. The few checks that need the downloaded corpus are skipped without it.

## Running the pipeline

The numbered scripts run from the repository root. Gaps in the numbering are internal steps that are not needed to build the dataset.

| Step | Scripts | Result |
|---|---|---|
| Search and download | `01`, `02` | Article list and full-text XML (about 1.7 GB) |
| Ethics and license | `03` | Eligible articles |
| Model comparison and clinical review sheets | `04`–`09` | Comparison tables and spreadsheets |
| Extraction | `10` | One JSON file per article |
| Variable selection | `11`, `12` | Final variable list |
| Relationships | `13`–`16` | Relationships of each article; pooled estimates, used only for checking |
| Generation | `17`, `20` | Study rows, case rows and the complete dataset |
| Checks | `18`, `19` | Agreement with the articles and plausibility |
| Export | `22`, `24`, `26` | English spreadsheets (run `26` first) |
| Figures and tables | `27`–`29` | Files in `results/` |

Extraction calls a paid API. Without `--ejecutar`, the script sends nothing and only reports what it would do. `--tope` sets the spending limit in US dollars:

```bash
python -X utf8 scripts/10_corpus.py --tope 210
python -X utf8 scripts/10_corpus.py --tope 210 --clave-de .env --ejecutar
```

The `.env` file holds `DEEPSEEK_API_KEY=...` and is excluded from version control. Full extraction cost about US$180 in December 2026.

**Reproducibility.** Repeating the extraction will not give an identical dataset, because language model output varies and PubMed Central changes over time.

## Data availability, ethics and licenses

**The dataset and a frozen copy of the code (version 1) are deposited in Zenodo:** [10.5281/zenodo.25591180](https://doi.org/10.5281/zenodo.25591180). This repository holds the code under development, the source list and the aggregate results. It does not include the dataset or the full text of the source articles.

No new patient data were collected. All rows derive from open-access articles with a recognizable ethics statement. For published cases, the center was removed and dates were reduced to the year.

- **Code:** [MIT License](LICENSE).
- **Data derived from articles:** the terms of each source article apply. [`source_articles.csv`](results/source_articles.csv) lists the license of every article and must accompany any copy of the dataset. Articles with a no-derivatives or unknown license were excluded.

## Citation

Please cite the Zenodo record ([10.5281/zenodo.25591180](https://doi.org/10.5281/zenodo.25591180)), together with the source articles relevant to your work. Citation metadata are in [CITATION.cff](CITATION.cff). A manuscript is in preparation.

## References

1. Stiller CA, et al. Descriptive epidemiology of sarcomas in Europe: report from the RARECARE project. *Eur J Cancer*. 2013;49:684–695.
2. Reichenpfader D, et al. Agentic induction of common data elements and information extraction from sarcoma case report abstracts. Preprint, [arXiv:2611.18506](https://arxiv.org/abs/2611.18506). 2026.
3. Deming WE, Stephan FF. On a least squares adjustment of a sampled frequency table when the expected marginal totals are known. *Ann Math Stat*. 1940;11:427–444.
4. Bender R, Augustin T, Blettner M. Generating survival times to simulate Cox proportional hazards models. *Stat Med*. 2005;24:1713–1723.
5. Iman RL, Conover WJ. A distribution-free approach to inducing rank correlation among input variables. *Commun Stat Simul Comput*. 1982;11:311–334.

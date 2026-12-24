# Methods

This document describes how the dataset was built. The [README](../README.md) covers its content, limitations and use.

## 1. Scope

A clinical team wrote a protocol before extraction. It defined the population, study types, search terms, selection criteria and a dictionary of about 290 variables. The dictionary was tried by hand on nine published cases, which are not part of the data.

| Aspect | Decision |
|---|---|
| Core population | Adults with histologically confirmed soft tissue sarcoma, any stage |
| Uterine and breast sarcomas | Included as separate strata |
| GIST, bone, Ewing and rhabdomyosarcoma | Included under their own label, not mixed with soft tissue |
| Excluded | Benign lesions, including benign phyllodes tumors |
| Study types | Case reports and series, observational studies and clinical trials |
| Share of case reports | 5% of rows, so that unusual cases do not look common |
| Unit and main outcome | One row per diagnosis; overall survival |

## 2. Search

The search combined 13 MeSH descriptors and 18 free-text terms, restricted to PubMed records with open-access full text. There was no language or date limit. The exact queries are in [`config/busqueda.json`](../config/busqueda.json).

## 3. Ethics and license

Both checks use fixed text rules, not a language model (`scripts/03_elegibilidad.py`).

**Ethics.** Sections on ethics, consent or the Declaration of Helsinki are examined first. If there are none, sentences mentioning them are used. A mention is not enough: the text must say that approval or consent was obtained, waived or not required, or that the standard was met. Unclear statements, articles with no statement and retracted articles were excluded.

**License.** It is read from the article and from the PubMed Central record. If they disagree, the more restrictive one applies.

| License | Articles | Rows | Decision |
|---|---:|---:|---|
| Commercial use allowed (CC BY, CC BY-SA, CC0, public domain) | 10,439 | 287,537 | Included, `commercial` |
| Non-commercial only (CC BY-NC, CC BY-NC-SA) | 3,032 | 62,958 | Included, `non_commercial` |
| No derivatives (ND) | 3,295 | 0 | Excluded |
| Unknown | 102 | 0 | Excluded |

The table covers the 16,868 articles that passed the ethics check.

These rules shift the dataset toward recent work. None of the 194 articles published before 2000 states its ethics approval, and three in four eligible articles date from 2020 or later.

## 4. Choice of language model

Five models, one of them at two reasoning levels, read the same 20 articles (12 studies and 8 case reports) with identical instructions.

| | Opus 5.6 | Sonnet 5.6 | DeepSeek 4.1 Flash, high | DeepSeek 4.1 Flash, low | Haiku 5.5 | GPT-6 Luna |
|---|---:|---:|---:|---:|---:|---:|
| Data points extracted | 2,292 | 2,136 | 2,567 | **2,270** | 1,351 | 2,235 |
| From case reports | 859 | 766 | 806 | **789** | 392 | 742 |
| Survival and effects | 290 | 336 | 311 | **278** | 222 | 288 |
| Table figures captured | 85% | 80% | 89% | **84%** | 75% | 80% |
| Quotes or figures not found verbatim | 1 | 0 | 110 | **63** | 13 | 189 |
| Assigned to a different patient group | ref. | ref. | 27 | **0** | 30 | 26 |
| Projected cost of the full corpus (US$) | 2,279 | 1,130 | 280 | **203** | 53 | 39 |

"Assigned to a different patient group" counts disagreements with Opus and Sonnet where those two agree, over 591 data points from studies. The 26 for GPT-6 Luna come from one repeated error.

DeepSeek 4.1 Flash at low effort captured nearly as much as Opus at about one eleventh of the cost, with no group disagreements. After the instructions were refined, quotes or figures not found in the same articles fell from 63 to 2.

This comparison measures omissions and agreement, not accuracy.

**Abstract against full text.** In 2,000 random case reports, 136,703 extracted data points were searched for in the title and abstract. The supporting quote appeared for 5%. Under a broad criterion that accepts any match of the value, category or a number with two or more digits, the figure was 17%. A text search does not recognize paraphrases, so these are orders of magnitude.

## 5. Extraction

The model received the full article, with tables rebuilt cell by cell, and a closed output format (`src/formato.py`). The main rules were:

- **Copy, do not infer.** No calculations or unit conversions. What is not reported stays empty.
- **Quote.** Each data point carries the literal text that supports it and its location.
- **Respect the group.** A result belongs to the patients it was calculated on.
- **Keep similar concepts apart,** such as age at diagnosis and age at surgery.
- **State when survival time starts,** or record that the article does not say.

All 13,471 eligible articles were processed. Of these, 10,320 had data on sarcoma patients: 3,862 studies and 6,458 case reports.

## 6. Variables

Names with the same meaning were unified with an explicit table ([`config/unificacion.txt`](../config/unificacion.txt)); the original name is kept. Variables with data in at least 20 articles were retained: 454 variables and 10 outcomes. Of the 454 variables, 224 reach 20 studies. The other 230 depend mainly on case reports and are less reliable.

## 7. Generation

**Each article generates its patients only from what it reports.** Imposing an average relationship on every study would turn the dataset into a clinical decision model instead of a reflection of the literature. A variable the article does not measure stays empty. Variables it reports without relating them are generated without an added relationship, and this is flagged.

### 7.1 Groups

Patients are assigned to the article's groups (arms, subtypes, margins) in the published proportions. Mutually exclusive groups are treated as partitions.

### 7.2 Categorical variables

A patient can belong to several groups, each with its own percentages. Iterative proportional fitting reconciles them. The probability $p_{ik}$ that patient $i$ has category $k$ is corrected group by group, for 25 rounds:

```math
p_{ik} \leftarrow p_{ik}\,\frac{N_g\,\pi_{gk}}{\sum_{i \in g} p_{ik}}, \qquad \sum_k p_{ik} = 1
```

where $N_g$ is the size of group $g$ and $\pi_{gk}$ the published percentage.

### 7.3 Numeric variables

Values follow a normal distribution, or a log-normal one if the data are skewed:

```math
x_i = \mu_i + \sigma_i z_i \qquad \text{or} \qquad x_i = \exp(\mu_i + \sigma_i z_i)
```

The mean is adjusted over 12 rounds so that each group matches its own. The spread is the published standard deviation or, if missing, the interquartile range divided by 1.349 or the range divided by 4.5. If the article gives none of these, the relative spread of its other groups is used or, as a last resort, 35% of the mean. This is recorded in `assumptions`.

### 7.4 Published correlations

A full Gaussian copula needs the correlation matrix. Only 50 of the 3,862 studies publish usable correlations, 146 in total, so a copula is not the general method here. For a pair with a published correlation $r$:

```math
z_b = r\,z_a + \sqrt{1-r^2}\;\varepsilon, \qquad \varepsilon \sim N(0,1)
```

The values already generated for $b$ are reordered by $z_b$, as in the Iman–Conover method, so their distribution does not change. This is an approximation: $z_a$ is the standardized rank of $a$, not its exact normal transform.

### 7.5 Overall survival

Survival combines the group's curve with the patient's risk factors:

```math
S_i(t) = \exp\left[-H_g(t)\,\exp(\eta_i + \alpha_g)\right], \qquad \eta_i = \sum_j \log(\mathrm{HR}_j)\,x_{ij}
```

$H_g$ is the group's cumulative hazard, drawn through the published medians and rates, with a Weibull shape outside those points. Hazard ratios are the article's own, adjusted if available. $\alpha_g$ is set so that the group keeps its published survival. If curves and hazard ratios conflict, the curves take priority. Times are obtained by inverting the curve:

```math
T_i = H_g^{-1}\left(E_i\,\exp(-\eta_i - \alpha_g)\right), \qquad E_i \sim \mathrm{Exponential}(1)
```

A follow-up time is then simulated from the article's median. If it ends before $T_i$, the patient is recorded as alive at last contact.

### 7.6 Studies with individual patients

In 437 studies a table describes each patient. Complete patients are resampled, which keeps their real relationships.

### 7.7 Size and case reports

A study contributes at most 214 rows and never more patients than it had. Each published case is kept and produces one variant, or two for the histologies with fewest cases. Variants keep the tumor, location, treatment and outcome. Only age, sizes, times and laboratory values change slightly. **A variant gives more weight to a rare case but adds no new information.**

## 8. Checks

- Healthy controls and tumors that are not sarcomas are removed.
- No male patient has a gynecological tumor.
- Ages, sizes and times stay within possible limits, and survival never rises over time.
- Every assumption is written in the row that uses it.

Agreement with the source articles is reported in the [README](../README.md#agreement-with-the-source-articles). The acceptance criterion is that each study agrees with its own article. The generator was not adjusted afterward to bring the pooled dataset closer to the general literature.

# Methodology note

[🇫🇷 Version française](methodologie.md)

## 1. Frequency × average cost

- **Frequency**: Poisson GLM, log link, `offset = log(exposure)`. The reference level is the most exposed one.
  Estimation runs on data **aggregated by rating cell**: the sums of claims and exposures are sufficient statistics,
  so the estimates are identical to a row-by-row GLM.
- **Average cost**: Gamma GLM, log link, at claim level, on claims **capped** at the 99.5% quantile. The amount above
  the cap is pooled through a multiplicative loading (`(1 + loading)` in the pure premium). Claims are **indexed as-if**
  to the latest year with a configurable claims inflation.
- **Validation**: out-of-time on the simulated book (train up to 2023, test 2024-2025); 20% hold-out by policy on
  freMTPL2. Criteria: deviance, Gini (ordered Lorenz curve), lift, GLM / GBM double lift and predicted / observed ratio.

## 2. Penalized GLM (Akur8-style approach)

Ordered variables use a "thermometer" encoding: each column's coefficient measures the step between two neighbouring
levels. An L1 penalty on these steps (**fused lasso**) automatically merges neighbouring levels and smooths the curve.
Nominal variables are one-hot encoded with an L1 penalty, which pulls low-credibility levels towards the mean.

- **Adaptive lasso** (Zou, 2006): penalty weights `1/|β_GLM|`. True jumps are barely biased and null steps fall
  exactly to zero (tested: two bands with the same risk are merged and the relativity of 3 is recovered).
- **Optimisation**: FISTA with line search and adaptive restart, written in numpy.
- **Choice of λ**: cross-validation along a warm-started regularisation path, then the "one standard error" rule
  **paired by fold**.

## 3. GAM and GBM

- **GAM**: cubic splines (knots at quantiles) inside a Poisson / Gamma GLM. Used to see the shape of continuous
  effects (bonus-malus, age, building age) and to choose bands.
- **GBM**: LightGBM Poisson / Gamma, SHAP importance. Mainly used to **detect interactions** missing from the GLM:
  for each pair (a, b), we compute the share of the variance of `log(GBM/GLM)` explained by the crossed cells beyond
  the additive effects.

## 4. Geographic zoning

1. Fit a GLM without geographic variables and compute observed / expected by municipality (by region on freMTPL2).
2. Apply Bühlmann-Straub credibility `Z = E / (E + k)`.
3. Smooth with a Gaussian kernel on haversine distance, weighted by expected claims.
4. Form classes from weighted quantiles.

On the simulated book, the zoning recovers the hidden spatial field with a 0.84 correlation.

## 5. Large losses (EVT)

Peaks-over-threshold: a GPD is fitted above a threshold chosen with the mean excess function (increasing and linear,
the sign of a Pareto tail) and the stability of ξ. A bootstrap gives the interval on ξ. We derive:

- the return level `u + GPD⁻¹(1 − 1/(T·λ_u))`;
- the capping loading `E[(X−c)+] / E[min(X,c)]`, both empirical and GPD-based.

## 6. Climate

- **Cat Nat (real)**: decrees are classified by peril (flood, drought, coastal flooding, landslide). They are grouped
  into events by proximity of start dates, then we compute the return periods of an event hitting at least N
  municipalities. Municipal frequency is credibility-weighted towards the department and gives a flood zoning.
- **Windstorms (real)**: annual maximum gust by station, GEV fit (10, 50 and 100-year levels). A storm day is a day
  when at least 5% of stations exceed 100 km/h.
- **Full cat chain (simulated)**:
  1. Vulnerability calibrated on observed (risk, event) pairs: binomial GLM and Gamma GLM.
  2. **As-if** of the 1990-2025 catalogue on the current portfolio.
  3. Frequency (Poisson) × severity (lognormal) model, AEP / OEP curves.
  4. Cat loading by municipality, product and flood zone, credibility-weighted towards the region.

## 7. Steering

- **Reconciliation**: premiums, incurred claims and claim counts by product × underwriting year, with a relative
  tolerance, plus row-level checks: orphans, dates, duplicates, exposures.
- **Adverse selection**: price adequacy is the current premium divided by the technical premium, cut into deciles.
  By decile we track the share of new business, lapses and the loss ratio. The alert fires when new business
  concentrates on under-priced risks and those risks also stay longer.
- **Drift**: PSI of the new-business mix, A/E ratio of a frozen model by channel, CUSUM.
- **Renewal**: the target tariff is applied with capping (floor and cap). Retention is projected with a logistic
  lapse model driven by the gap to the market price, and the loss ratio is projected before and after.

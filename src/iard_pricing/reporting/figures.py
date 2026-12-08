"""Graphiques du rapport (matplotlib, palette catégorielle fixe et accessible)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from iard_pricing.reporting.i18n import t as tr  # noqa: E402

# Palette catégorielle dans un ordre fixe (la couleur suit l'entité, jamais le rang)
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MODEL_COLORS = {
    "observe": "#191919",
    "glm": SERIES[0],
    "gam": SERIES[2],
    "penalise": SERIES[1],
    "gbm": SERIES[6],
}
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def _style(ax, title: str, xlabel: str = "", ylabel: str = "") -> None:
    # tr() traduit les libellés si le rapport est produit en anglais (voir reporting/i18n.py)
    ax.set_title(tr(title), loc="left", fontsize=11, color=INK, pad=10)
    ax.set_xlabel(tr(xlabel), color=INK2, fontsize=9)
    ax.set_ylabel(tr(ylabel), color=INK2, fontsize=9)
    ax.tick_params(colors=INK2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)


def _save(fig, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=130, facecolor="white")
    plt.close(fig)
    return path


def lift_chart(lifts: dict[str, pd.DataFrame], path: Path, title: str) -> Path:
    """Un panneau par modèle : chaque modèle trie les risques selon SA prédiction (observé vs prédit)."""
    fig, axes = plt.subplots(1, len(lifts), figsize=(4.5 * len(lifts), 3.8), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, (name, t) in zip(axes, lifts.items(), strict=True):
        ax.plot(
            t["decile"],
            t["freq_observee"],
            color=MODEL_COLORS["observe"],
            lw=2,
            marker="o",
            ms=5,
            label=tr("Observé"),
        )
        ax.plot(
            t["decile"],
            t["freq_predite"],
            color=MODEL_COLORS.get(name, SERIES[3]),
            lw=2,
            marker="o",
            ms=4,
            label=f"{tr('Prédit')} {tr(name).upper()}",
        )
        _style(
            ax,
            tr(name).upper(),
            "Décile de prédit (exposition égale)",
            "Fréquence annuelle" if ax is axes[0] else "",
        )
        ax.legend(frameon=False, fontsize=8)
    fig.suptitle(tr(title), x=0.02, ha="left", fontsize=11, color=INK)
    return _save(fig, path)


def relativity_chart(tables: dict[str, pd.DataFrame], variable: str, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    width = 0.8 / len(tables)
    levels = list(next(iter(tables.values())).query("variable == @variable")["modalite"])
    x = np.arange(len(levels))
    for i, (name, t) in enumerate(tables.items()):
        r = t[t["variable"] == variable].set_index("modalite").reindex(levels)["relativite"]
        r = r / r.iloc[0]
        ax.bar(
            x + i * width - 0.4 + width / 2,
            r,
            width=width * 0.92,
            color=MODEL_COLORS.get(name, SERIES[i]),
            label=tr(name).upper(),
        )
    ax.axhline(1, color=INK2, lw=0.8)
    ax.set_xticks(x, levels, rotation=30, ha="right")
    _style(ax, f"{tr('Relativités')} — {variable} ({tr('base = 1re modalité')})", "", "Relativité")
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, path)


def partial_effect_chart(effect: pd.DataFrame, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(effect["valeur"], effect["relativite"], color=MODEL_COLORS["gam"], lw=2)
    ax.axhline(1, color=INK2, lw=0.8)
    _style(ax, title, effect["variable"].iloc[0], "Relativité (GAM)")
    return _save(fig, path)


def cv_path_chart(path_df: pd.DataFrame, chosen: float, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(
        path_df["n_coef_non_nuls"],
        path_df["deviance"],
        color=MODEL_COLORS["penalise"],
        lw=2,
        marker="o",
        ms=6,
    )
    sel = path_df[path_df["lambda"] == chosen]
    ax.scatter(
        sel["n_coef_non_nuls"], sel["deviance"], s=120, facecolor="none", edgecolor=INK, lw=1.5, zorder=3
    )
    for _, r in path_df.iterrows():
        ax.annotate(
            f"λ={r['lambda']:g}",
            (r["n_coef_non_nuls"], r["deviance"]),
            textcoords="offset points",
            xytext=(4, 6),
            fontsize=7,
            color=INK2,
        )
    _style(ax, title, "Nombre de coefficients non nuls", "Déviance de validation croisée")
    return _save(fig, path)


def zonier_map(communes: pd.DataFrame, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(6, 6))
    n = int(communes["zone"].max())
    colors = [SEQUENTIAL[int(round(i * (len(SEQUENTIAL) - 1) / max(n - 1, 1)))] for i in range(n)]
    for z in range(1, n + 1):
        c = communes[communes["zone"] == z]
        ax.scatter(
            c["lon"],
            c["lat"],
            s=14,
            color=colors[z - 1],
            label=f"{tr('Zone')} {z}",
            edgecolor="white",
            linewidth=0.3,
        )
    _style(ax, title, "Longitude", "Latitude")
    ax.grid(False)
    ax.set_aspect(1.4)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    return _save(fig, path)


def ep_curve(sim: pd.DataFrame, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.8))
    for col, label, color in (
        ("perte_annuelle", "AEP (perte annuelle)", SERIES[0]),
        ("perte_max_evenement", "OEP (pire événement)", SERIES[1]),
    ):
        v = np.sort(sim[col].to_numpy())[::-1]
        rp = len(v) / np.arange(1, len(v) + 1)
        m = rp >= 2
        ax.plot(rp[m], v[m] / 1e6, color=color, lw=2, label=tr(label))
    ax.set_xscale("log")
    _style(ax, title, "Période de retour (années, échelle log)", "Perte (M€)")
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, path)


def sp_chart(kpis: pd.DataFrame, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.8))
    years = kpis["annee"].to_numpy()
    ax.bar(years, kpis["sp_attr"], color=SERIES[0], width=0.6, label=tr("S/P attritionnel"))
    ax.bar(
        years,
        kpis["sp_cat"],
        bottom=kpis["sp_attr"],
        color=SERIES[1],
        width=0.6,
        label=tr("S/P climatique"),
        edgecolor="white",
        linewidth=1.5,
    )
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    _style(ax, title, "Exercice", "S/P")
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, path)


def antiselection_chart(report: pd.DataFrame, path: Path, title: str) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    axes[0].bar(report["decile_adequation"], report["part_affaires_nouvelles"], color=SERIES[0], width=0.7)
    _style(axes[0], "Part d'affaires nouvelles", "Décile d'adéquation (1 = le plus sous-tarifé)", "")
    axes[0].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    axes[1].bar(report["decile_adequation"], report["taux_resiliation"], color=SERIES[2], width=0.7)
    _style(axes[1], "Taux de résiliation", "Décile d'adéquation (1 = le plus sous-tarifé)", "")
    axes[1].yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    fig.suptitle(tr(title), x=0.02, ha="left", fontsize=11, color=INK)
    return _save(fig, path)


def renewal_chart(impact: pd.DataFrame, path: Path, title: str) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6))
    bins = np.linspace(-0.5, 0.8, 53)
    ax.hist(
        impact["evolution_cible"].clip(-0.5, 0.8), bins=bins, color=SEQUENTIAL[1], label=tr("Évolution cible")
    )
    ax.hist(
        impact["evolution_appliquee"],
        bins=bins,
        color=SERIES[0],
        alpha=0.9,
        label=tr("Évolution appliquée (lissée)"),
    )
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    _style(ax, title, "Évolution de prime au renouvellement", "Nombre de contrats")
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, path)


def tail_chart(x, tail, me: pd.DataFrame, st: pd.DataFrame, path: Path, label: str) -> Path:
    """Trois diagnostics de queue : excès moyen, stabilité de xi, survie empirique vs GPD (log-log)."""
    from scipy import stats

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
    axes[0].plot(me["seuil"], me["exces_moyen"], color=SERIES[0], lw=2, marker="o", ms=4)
    _style(axes[0], "Fonction d'excès moyen", "Seuil (k€ 2007)", "Excès moyen (k€)")
    axes[1].plot(st["seuil"], st["forme_xi"], color=SERIES[1], lw=2, marker="o", ms=4)
    axes[1].axvline(tail.threshold, color=INK2, lw=0.8, ls="--")
    _style(axes[1], "Stabilité de la forme ξ (GPD)", "Seuil (k€ 2007)", "ξ")
    xs = np.sort(np.asarray(x))
    surv = 1 - np.arange(1, len(xs) + 1) / (len(xs) + 1)
    m = xs > tail.threshold
    axes[2].scatter(xs[m], surv[m], s=8, color=INK, label=tr("Empirique"))
    grid = np.linspace(tail.threshold, xs.max(), 200)
    p_u = m.mean()
    axes[2].plot(
        grid,
        p_u * stats.genpareto.sf(grid - tail.threshold, tail.xi, scale=tail.sigma),
        color=SERIES[0],
        lw=2,
        label="GPD",
    )
    axes[2].set_xscale("log")
    axes[2].set_yscale("log")
    _style(axes[2], "Queue : survie empirique vs GPD", "Montant (k€ 2007, log)", "P(X > x)")
    axes[2].legend(frameon=False, fontsize=8)
    fig.suptitle(
        f"{tr('Sinistres graves')} — {tr(label)} ({tr('données FFSA, CASdatasets')})",
        x=0.02,
        ha="left",
        fontsize=11,
        color=INK,
    )
    return _save(fig, path)


def catnat_series_chart(series: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for i, peril in enumerate(["inondation", "secheresse", "mouvement_terrain", "submersion_marine"]):
        s = series[series["peril"] == peril]
        if not s.empty:
            ax.plot(
                s["annee"], s["reconnaissances"], color=SERIES[i], lw=2, label=tr(peril.replace("_", " "))
            )
    _style(
        ax,
        "Reconnaissances Cat Nat communales par année de survenance (GASPAR)",
        "Année",
        "Nombre de reconnaissances",
    )
    ax.legend(frameon=False, fontsize=8)
    return _save(fig, path)

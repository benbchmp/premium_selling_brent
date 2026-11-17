"""Figures of the VRP Brent study (CLAUDE.md 10.2). One function per figure, each writes a PNG.

Style: light surface, categorical hues in fixed order (one colour per leg, never re-assigned),
thin lines, recessive grid, text in neutral ink (never in the series colour).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from src.analytics import metrics, metrics_by_regime, metrics_table  # noqa: E402
from src.config import load_config  # noqa: E402

LEGS = ["ATM", "C25", "C15", "C10", "P25", "P15", "P10"]
# categorical slots 1-7 of the reference palette (light mode)
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6"]
COLOR = dict(zip(LEGS, PALETTE))
COLOR.update({"STR25": "#52514e", "STR10": "#0b0b0b"})
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SEQ = LinearSegmentedColormap.from_list("seq", ["#eaf1fb", "#2a78d6", "#0f3a73"])
DIV = LinearSegmentedColormap.from_list("div", ["#eb6834", "#f1f0ed", "#2a78d6"])
COST_C, OPT_C, HDG_C = "#e34948", "#2a78d6", "#1baf7a"


def _style(ax):
    ax.set_facecolor(SURFACE)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.xaxis.label.set_color(INK2)
    ax.yaxis.label.set_color(INK2)
    ax.title.set_color(INK)


def _fig(w=9, h=5, **kw):
    fig, ax = plt.subplots(figsize=(w, h), facecolor=SURFACE, **kw)
    for a in np.atleast_1d(ax).ravel():
        _style(a)
    return fig, ax


def _save(fig, out_path):
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=150, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)


def _shade(ax, regimes):
    for _, (a, b) in regimes.items():
        ax.axvspan(pd.Timestamp(a), pd.Timestamp(b), color="#9a9990", alpha=0.18, lw=0)


def _leg(summary, variant, leg):
    return summary[(summary.variant == variant) & (summary.leg == leg)].sort_values("entry_date")


def plot_cum_pnl(summary, variant, out_path, vega_target=None):
    """Figure 1: cumulative net PnL (M$) of the 7 legs, one line per leg, direct labels at the end."""
    fig, ax = _fig(10, 5.5)
    ends = []
    for leg in LEGS:
        g = _leg(summary, variant, leg)
        if g.empty:
            continue
        cum = g.pnl_net.cumsum() / 1e6
        ax.plot(g.entry_date, cum, color=COLOR[leg], lw=1.6, label=leg)
        ends.append((cum.iloc[-1], leg, g.entry_date.iloc[-1]))
    ax.axhline(0, color=INK2, lw=0.6)
    ax.set_ylabel("Cumulative net PnL (M$)")
    ax.set_title(f"Cumulative PnL by strike, variant '{variant}' (size: {vega_target or 10000:,.0f} $ vega per trade)",
                 fontsize=10, loc="left")
    ax.legend(ncol=7, loc="upper center", bbox_to_anchor=(0.5, -0.08), frameon=False, fontsize=8, labelcolor=INK2)
    _save(fig, out_path)


def plot_decomposition(summary, out_path, variant="base"):
    """Figure 2: mean per-cycle PnL split into option PnL, hedge PnL and costs, with net marked."""
    g = summary[summary.variant == variant].groupby("leg")
    legs = [leg for leg in LEGS if leg in g.groups]
    opt = np.array([g.pnl_opt.mean()[leg] for leg in legs]) / 1e3
    hdg = np.array([g.pnl_hdg.mean()[leg] for leg in legs]) / 1e3
    cost = -np.array([(g.cost_opt.mean() + g.cost_hdg.mean())[leg] for leg in legs]) / 1e3
    net = np.array([g.pnl_net.mean()[leg] for leg in legs]) / 1e3
    fig, ax = _fig(10, 5.5)
    x = np.arange(len(legs))
    pos_base, neg_base = np.zeros(len(legs)), np.zeros(len(legs))
    for vals, c, lab in [(opt, OPT_C, "Option PnL (premium decay and moves)"),
                         (hdg, HDG_C, "Hedge PnL (gamma side)"), (cost, COST_C, "Costs")]:
        bottom = np.where(vals >= 0, pos_base, neg_base)
        ax.bar(x, vals, 0.55, bottom=bottom, color=c, label=lab, edgecolor=SURFACE, linewidth=1.5)
        pos_base = pos_base + np.where(vals >= 0, vals, 0)
        neg_base = neg_base + np.where(vals < 0, vals, 0)
    ax.scatter(x, net, color=INK, zorder=5, s=36, label="Net")
    for xi, n in zip(x, net):
        ax.annotate(f"{n:,.0f}", (xi, n), textcoords="offset points", xytext=(10, 4), fontsize=8, color=INK)
    ax.axhline(0, color=INK2, lw=0.6)
    ax.set_xticks(x, legs)
    ax.set_ylabel("Mean PnL per cycle (k$)")
    ax.set_title(f"Where the PnL comes from, variant '{variant}'", fontsize=10, loc="left")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.08), frameon=False, fontsize=8, labelcolor=INK2)
    _save(fig, out_path)


def plot_vol_vrp(summary, regimes, out_path, variant="base", legs=("ATM", "C25", "P25")):
    """Figure 3: implied vol at entry, realised vol over the option life, and VRP (3 legs)."""
    fig, axes = plt.subplots(len(legs), 2, figsize=(11, 2.8 * len(legs)), facecolor=SURFACE, sharex=True,
                             gridspec_kw={"width_ratios": [2, 1.4]})
    for i, leg in enumerate(legs):
        g = _leg(summary, variant, leg)
        a, b = axes[i]
        _style(a), _style(b)
        _shade(a, regimes), _shade(b, regimes)
        a.plot(g.entry_date, g.sigma_entry, color="#2a78d6", lw=1.4, label="Implied (entry)")
        a.plot(g.entry_date, g.sigma_realised, color="#eb6834", lw=1.4, label="Realised (life)")
        a.set_ylabel(f"{leg}  vol")
        vrp = g.vrp * 100
        b.bar(g.entry_date, vrp, width=20, color=np.where(vrp >= 0, "#2a78d6", "#e34948"), linewidth=0)
        b.axhline(0, color=INK2, lw=0.6)
        b.set_ylabel("VRP (vol pts)")
        if i == 0:
            a.set_title("Implied vs realised vol (grey: regimes)", fontsize=9, loc="left")
            b.set_title("VRP = implied - realised (red: negative)", fontsize=9, loc="left")
            a.legend(frameon=False, fontsize=8, labelcolor=INK2, loc="upper left")
    _save(fig, out_path)


def plot_pnl_hist(summary, out_path, variant="base"):
    """Figure 4: histogram of monthly net PnL per leg, worst month marked (left tail)."""
    fig, axes = plt.subplots(2, 4, figsize=(12, 5.8), facecolor=SURFACE, sharex=True)
    allv = summary[summary.variant == variant].pnl_net / 1e3
    bins = np.linspace(allv.min(), allv.max(), 25)
    for ax, leg in zip(axes.ravel(), LEGS):
        _style(ax)
        v = _leg(summary, variant, leg).pnl_net / 1e3
        ax.hist(v, bins=bins, color=COLOR[leg], edgecolor=SURFACE, linewidth=0.8)
        ax.axvline(v.min(), color=INK, lw=1, ls="--")
        ax.set_title(f"{leg}   worst {v.min():,.0f} k$", fontsize=9, loc="left")
        ax.tick_params(labelsize=7)
    axes.ravel()[-1].axis("off")
    fig.supxlabel("Monthly net PnL (k$)", color=INK2, fontsize=9)
    fig.supylabel("Months", color=INK2, fontsize=9)
    fig.tight_layout()
    _save(fig, out_path)


def plot_sharpe_worst(summary, out_path, variant="base", vega_target=10000.0):
    """Figure 5: Sharpe (with +/- 1 standard error) and worst month, side by side, per leg."""
    mt = metrics_table(summary[summary.leg.isin(LEGS)], variant, vega_target).set_index("leg").loc[
        [leg for leg in LEGS if leg in set(summary.leg)]]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), facecolor=SURFACE)
    _style(a), _style(b)
    cols = [COLOR[leg] for leg in mt.index]
    a.bar(mt.index, mt.sharpe, yerr=mt.sharpe_se, color=cols, edgecolor=SURFACE, capsize=3,
          error_kw={"ecolor": INK2, "lw": 0.8})
    a.set_title("Sharpe (annualised; bars: +/- 1 standard error)", fontsize=9, loc="left")
    a.axhline(0, color=INK2, lw=0.6)
    b.bar(mt.index, mt.worst / 1e3, color=cols, edgecolor=SURFACE)
    b.set_title("Worst month (k$)", fontsize=9, loc="left")
    b.axhline(0, color=INK2, lw=0.6)
    for ax, vals in ((a, mt.sharpe), (b, mt.worst / 1e3)):
        for i, v in enumerate(vals):
            ax.annotate(f"{v:,.2f}" if ax is a else f"{v:,.0f}", (i, v), textcoords="offset points",
                        xytext=(0, 4 if v >= 0 else -11), ha="center", fontsize=8, color=INK)
    _save(fig, out_path)


CELLS = [(0.0, "daily"), (0.5, "daily"), (0.75, "daily"), (1.5, "daily"),
         (0.0, "weekly"), (0.5, "weekly"), (0.75, "weekly"), (1.5, "weekly")]


def sensitivity_grid(summary, vega_target) -> pd.DataFrame:
    """Sharpe per leg x (half-spread, hedge frequency). The option cost is a constant per trade
    (half_spread x vega_target), so each cell re-prices base / weekly with an additive adjustment."""
    out = {}
    for hs, freq in CELLS:
        vid = "base" if freq == "daily" else "weekly"
        col = {}
        for leg in LEGS:
            g = _leg(summary, vid, leg)
            if g.empty:
                continue
            col[leg] = metrics(g.pnl_net + (0.75 - hs) * vega_target, vega_target)["sharpe"]
        out[f"{freq}\n{hs} pt"] = col
    return pd.DataFrame(out)


def plot_sensitivity_heatmap(summary, out_path, vega_target=10000.0):
    """Figure 6: Sharpe by leg x (option half-spread, hedge frequency)."""
    grid = sensitivity_grid(summary, vega_target)
    fig, ax = _fig(9.5, 5)
    ax.grid(False)
    vmax = max(abs(np.nanmin(grid.values)), abs(np.nanmax(grid.values)), 0.1)
    im = ax.imshow(grid.values, cmap=DIV, vmin=-vmax, vmax=vmax, aspect="auto")
    ax.set_xticks(range(grid.shape[1]), grid.columns)
    ax.set_yticks(range(grid.shape[0]), grid.index)
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            ax.text(j, i, f"{grid.values[i, j]:.2f}", ha="center", va="center", fontsize=8, color=INK)
    ax.set_title("Sharpe by half-spread (vol points) and hedge frequency", fontsize=10, loc="left")
    cb = fig.colorbar(im, ax=ax, fraction=0.03)
    cb.ax.tick_params(labelsize=7, colors=INK2)
    _save(fig, out_path)


def plot_regimes(summary, regimes, out_path, variant="base"):
    """Figure 7: mean monthly net PnL per leg and regime; n cycles written under each regime."""
    br = metrics_by_regime(summary[summary.leg.isin(LEGS)], regimes, variants=(variant,))
    names = ["calm"] + [r for r in regimes if r in set(br.regime)]
    names = [n for n in names if n in set(br.regime)]
    fig, ax = _fig(11, 5.2)
    w = 0.8 / len(LEGS)
    for k, leg in enumerate(LEGS):
        vals = [br[(br.regime == n) & (br.leg == leg)].mean_pnl.mean() / 1e3 for n in names]
        ax.bar(np.arange(len(names)) + (k - 3) * w, vals, w, color=COLOR[leg], edgecolor=SURFACE, label=leg)
    n_by = br.groupby("regime").n.max()
    ax.set_xticks(range(len(names)), [f"{n}\n(n = {int(n_by[n])} cycles)" for n in names])
    ax.axhline(0, color=INK2, lw=0.6)
    ax.set_ylabel("Mean net PnL per cycle (k$)")
    ax.set_title(f"Performance by regime, variant '{variant}' (few cycles per crisis: read with care)",
                 fontsize=10, loc="left")
    ax.legend(ncol=7, loc="upper center", bbox_to_anchor=(0.5, -0.14), frameon=False, fontsize=8, labelcolor=INK2)
    _save(fig, out_path)


def plot_smile_day(m, contract, date, out_path, cfg, summary=None):
    """Entry-day smile of one contract: implied vols of listed OTM quotes, fitted smile, chosen strikes."""
    from src.backtest import select_strike
    from src.smile import Smile

    date = pd.Timestamp(date)
    q = m.options[(m.options.contract == contract) & (m.options.date == date)]
    F = float(m.futures.loc[date, contract])
    T = (m.expiries.loc[contract, "opt_expiry"] - date).days / 365
    r = float(m.rates.asof(date))
    sc = cfg["smile"]
    sm = Smile.from_quotes(q, F, T, r, sc["min_option_price"], sc["vol_min"], sc["vol_max"], sc["method"])
    fig, ax = _fig(9.5, 5)
    ax.grid(axis="x", color=GRID, lw=0.4)
    ks = np.linspace(sm.strikes.min(), sm.strikes.max(), 300)
    ax.plot(ks, [sm.vol(k) * 100 for k in ks], color="#2a78d6", lw=1.4, label="Smile (linear in ln K/F)")
    ax.scatter(sm.strikes, sm.vols * 100, s=12, color="#2a78d6", zorder=3, label="Implied vol of listed OTM settle")
    top = ax.get_ylim()[1]
    for i, (leg, spec) in enumerate(cfg["legs"].items()):
        K, d = select_strike(sm, q, spec["cp"], spec["delta"])
        ax.axvline(K, color=COLOR[leg], lw=1, ls="--")
        # stagger heights so neighbouring strikes (e.g. P10 / P15 / P25) do not overlap
        ax.annotate(f"{leg} K={K:g}", (K, top), xytext=(2, -12 - 11 * (i % 4)), textcoords="offset points",
                    fontsize=7, color=INK2)
    ax.axvline(F, color=INK2, lw=0.8)
    ax.set_xlabel(f"Strike ($/bbl); F = {F:.2f} (solid line), T = {T * 365:.0f} days")
    ax.set_ylabel("Implied vol (%)")
    ax.set_title(f"{contract} smile on {date.date()}: the 7 sold strikes", fontsize=10, loc="left")
    ax.legend(frameon=False, fontsize=8, labelcolor=INK2, loc="lower right")
    _save(fig, out_path)


def main() -> None:
    from src.data_loader import load_market

    root = Path(__file__).resolve().parent.parent
    cfg = load_config()
    vt = cfg["sizing"]["vega_target"]
    figs = root / cfg["paths"]["outputs_dir"] / "figures"
    figs.mkdir(parents=True, exist_ok=True)
    s = pd.read_csv(root / cfg["paths"]["processed_dir"] / "trades_summary.csv",
                    parse_dates=["entry_date", "expiry_date"])
    reg = cfg["regimes"]
    plot_cum_pnl(s, "base", figs / "fig1_cum_pnl_hedged.png", vt)
    plot_cum_pnl(s, "unhedged", figs / "fig1b_cum_pnl_unhedged.png", vt)
    plot_decomposition(s, figs / "fig2_decomposition.png")
    plot_vol_vrp(s, reg, figs / "fig3_vol_vrp.png")
    plot_pnl_hist(s, figs / "fig4_pnl_hist.png")
    plot_sharpe_worst(s, figs / "fig5_sharpe_worst.png", vega_target=vt)
    plot_sensitivity_heatmap(s, figs / "fig6_sensitivity.png", vt)
    plot_regimes(s, reg, figs / "fig7_regimes.png")
    m = load_market(cfg)
    for d in ("2022-03-08", "2026-03-27"):
        t = pd.Timestamp(d)
        c = s[(s.entry_date <= t) & (s.expiry_date >= t)].contract.iloc[0]
        plot_smile_day(m, c, d, figs / f"fig8_smile_{d}.png", cfg)


if __name__ == "__main__":
    main()


import json, math
import pandas as pd
import numpy as np

close = pd.read_csv("/workspace/nse-rebalance/prices_clean.csv", index_col=0, parse_dates=True)
with open("/workspace/nse-rebalance/universe.json") as f:
    UNIVERSE = json.load(f)

RF = 0.06  # 6% Indian risk-free rate
COST_NSE = 0.0025  # 0.25% per side on traded value (0.10% STT + ~0.05% stamp/exch/SEBI/GST + ~0.10% slippage)

# Helper: compute full performance metrics from a daily equity curve (indexed by dates, starting at 1.0)
def calc_metrics(eq: pd.Series, turnover_total: float = 0.0, rebal_count: int = 0):
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    if years <= 0 or len(eq) < 2:
        return None
    mult = float(eq.iloc[-1] / eq.iloc[0])
    cagr = mult ** (1.0 / years) - 1.0
    rets = eq.pct_change().dropna()
    vol = float(rets.std() * np.sqrt(252))
    sharpe = (cagr - RF) / vol if vol > 1e-9 else 0.0
    roll_max = eq.cummax()
    mdd = float((eq / roll_max - 1.0).min())
    ann_turnover = (turnover_total / years) * 100.0  # one-way % of portfolio per year
    return {
        "end_val": round(100000.0 * mult, 0),
        "mult": round(mult, 2),
        "cagr": round(cagr * 100.0, 2),
        "vol": round(vol * 100.0, 2),
        "sharpe": round(sharpe, 2),
        "mdd": round(mdd * 100.0, 2),
        "ann_turnover": round(ann_turnover, 1),
        "rebal_count": int(rebal_count),
        "years": round(years, 2)
    }

# Exact simulator for N-asset portfolio with flexible rebalancing rules
# cost_per_side: applied to BOTH buy and sell notional. Note: if we sell $X of A and buy $X of B,
# one-way turnover = X / V, total two-sided traded value = 2*X, total cost = 2*X*cost_per_side.
def simulate_portfolio(prices_df: pd.DataFrame, target_weights=None, mode="daily", band=0.10, cost_per_side=0.0):
    dates = prices_df.index
    rets = prices_df.pct_change().fillna(0.0).values
    n_days, n_assets = rets.shape
    if target_weights is None:
        tw = np.ones(n_assets) / n_assets
    else:
        tw = np.array(target_weights, dtype=float)
        tw = tw / tw.sum()

    # Determine calendar rebalance flags
    rebal_days = np.zeros(n_days, dtype=bool)
    if mode == "daily":
        rebal_days[:] = True
    elif mode == "weekly":
        # Rebalance on last trading day of each ISO week
        iso = dates.isocalendar()
        wk = iso.year.values * 100 + iso.week.values
        rebal_days[:-1] = (wk[:-1] != wk[1:])
        rebal_days[-1] = False
    elif mode == "monthly":
        ym = dates.year.values * 100 + dates.month.values
        rebal_days[:-1] = (ym[:-1] != ym[1:])
    elif mode == "quarterly":
        yq = dates.year.values * 10 + dates.quarter.values
        rebal_days[:-1] = (yq[:-1] != yq[1:])
    elif mode == "annual":
        yr = dates.year.values
        rebal_days[:-1] = (yr[:-1] != yr[1:])
    elif mode == "bh":
        pass

    # Precompute rolling 60d inverse-vol weights if mode == "inv_vol_monthly" or "inv_vol_band"
    inv_vol_w = None
    if mode.startswith("inv_vol"):
        r_df = prices_df.pct_change()
        r_vol = r_df.rolling(60, min_periods=20).std()
        inv = 1.0 / r_vol.replace(0, np.nan)
        inv_w = inv.div(inv.sum(axis=1), axis=0).fillna(1.0 / n_assets)
        inv_vol_w = inv_w.values
        if mode == "inv_vol_monthly":
            ym = dates.year.values * 100 + dates.month.values
            rebal_days[:-1] = (ym[:-1] != ym[1:])

    val = 1.0
    w = tw.copy()
    eq = np.ones(n_days)
    turnover_one_way = 0.0
    rebal_count = 0

    for t in range(1, n_days):
        asset_vals = val * w * (1.0 + rets[t])
        val = asset_vals.sum()
        w = asset_vals / val

        do_rebal = False
        cur_tw = tw if inv_vol_w is None else inv_vol_w[t]
        if mode in ("daily", "weekly", "monthly", "quarterly", "annual", "inv_vol_monthly"):
            do_rebal = bool(rebal_days[t])
        elif mode == "band":
            if np.max(np.abs(w - cur_tw)) >= band:
                do_rebal = True
        elif mode == "inv_vol_band":
            if np.max(np.abs(w - cur_tw)) >= band:
                do_rebal = True

        if do_rebal and t < n_days - 1:
            one_way = 0.5 * np.sum(np.abs(w - cur_tw))
            if one_way > 1e-6:
                turnover_one_way += one_way
                val *= (1.0 - 2.0 * one_way * cost_per_side)
                w = cur_tw.copy()
                rebal_count += 1
        eq[t] = val

    return pd.Series(eq, index=dates), turnover_one_way, rebal_count

# Cover's Universal Portfolio (discrete grid w in {0.0, 0.1, ..., 1.0} for 2 assets)
def simulate_universal(prices_df: pd.DataFrame, freq="daily", cost_per_side=0.0):
    dates = prices_df.index
    rets = prices_df.pct_change().fillna(0.0).values
    n_days = len(dates)
    grid = np.linspace(0.0, 1.0, 11)  # 11 constant-rebalanced experts
    # Track wealth of each expert (gross, as Cover defines the Universal Portfolio weights)
    expert_w = np.ones(len(grid))
    
    # Portfolio state
    val = 1.0
    w_a = 0.5  # initial average weight
    eq = np.ones(n_days)
    turnover_one_way = 0.0
    rebal_count = 0

    rebal_days = np.zeros(n_days, dtype=bool)
    if freq == "daily":
        rebal_days[:] = True
    elif freq == "monthly":
        ym = dates.year.values * 100 + dates.month.values
        rebal_days[:-1] = (ym[:-1] != ym[1:])

    for t in range(1, n_days):
        ra, rb = rets[t, 0], rets[t, 1]
        # Update expert wealths
        expert_w *= (grid * (1.0 + ra) + (1.0 - grid) * (1.0 + rb))
        target_wa = float(np.sum(expert_w * grid) / np.sum(expert_w))

        # Update actual portfolio
        va = val * w_a * (1.0 + ra)
        vb = val * (1.0 - w_a) * (1.0 + rb)
        val = va + vb
        w_a = va / val

        if rebal_days[t] and t < n_days - 1:
            one_way = abs(w_a - target_wa)
            if one_way > 1e-6:
                turnover_one_way += one_way
                val *= (1.0 - 2.0 * one_way * cost_per_side)
                w_a = target_wa
                rebal_count += 1
        eq[t] = val

    return pd.Series(eq, index=dates), turnover_one_way, rebal_count

# Define our 3 selected structural pairs
PAIRS = [
    {"id": "primary", "a": "BEL.NS", "b": "DIVISLAB.NS", "name": "Bharat Electronics + Divi's Labs", "sectors": "Defence PSU + Export Pharma"},
    {"id": "runner1", "a": "NAVINFLUOR.NS", "b": "PERSISTENT.NS", "name": "Navin Fluorine + Persistent Systems", "sectors": "Specialty Chemicals + IT Services"},
    {"id": "runner2", "a": "NATIONALUM.NS", "b": "PRESTIGE.NS", "name": "NALCO + Prestige Estates", "sectors": "Metals/Aluminium + Real Estate"},
]

# Verify 15Y data availability for all 6 stocks + ^NSEI + GOLDBEES.NS
print("=== 15Y DATA AVAILABILITY CHECK ===")
for t in ["BEL.NS", "DIVISLAB.NS", "NAVINFLUOR.NS", "PERSISTENT.NS", "NATIONALUM.NS", "PRESTIGE.NS", "GOLDBEES.NS", "^NSEI"]:
    s = close[t].dropna()
    print(f"  {t:15s}: {s.index.min().date()} to {s.index.max().date()} ({len(s)} days)")

# Define periods
PERIODS = [
    ("15Y", "2011-12-22", "2026-12-22"),
    ("10Y", "2016-12-22", "2026-12-22"),
    ("5Y",  "2021-12-22", "2026-12-22"),
    ("3Y",  "2023-12-22", "2026-12-22"),
    ("1Y",  "2025-12-22", "2026-12-22"),
    ("2017-2020 Choppy/COVID", "2017-01-01", "2020-03-31"),
    ("2020-2023 Bull Run",     "2020-04-01", "2023-12-31"),
    ("2024-2026 Recent",       "2024-01-01", "2026-12-22"),
]

results = {"pairs": {}, "variations": {}, "portfolio_extensions": {}, "walk_forward": {}, "equity_curves_10y": {}}

# 1. Multi-period backtests for all 3 pairs
for p in PAIRS:
    pid, a, b = p["id"], p["a"], p["b"]
    p_res = {"meta": p, "periods": {}, "rolling": {}}
    # Pair correlation & vols over 10Y
    d10 = close[[a, b]].loc["2016-12-22":"2026-12-22"].ffill().dropna()
    r10 = d10.pct_change().dropna()
    p_res["stats_10y"] = {
        "corr": round(float(r10[a].corr(r10[b])), 3),
        "vol_a": round(float(r10[a].std() * np.sqrt(252) * 100), 1),
        "vol_b": round(float(r10[b].std() * np.sqrt(252) * 100), 1),
    }

    for label, s_dt, e_dt in PERIODS:
        sub = close[[a, b, "^NSEI"]].loc[s_dt:e_dt].ffill().dropna()
        eq_a = sub[a] / sub[a].iloc[0]
        eq_b = sub[b] / sub[b].iloc[0]
        eq_n = sub["^NSEI"] / sub["^NSEI"].iloc[0]
        eq_bh, _, _ = simulate_portfolio(sub[[a, b]], mode="bh")
        eq_dg, to_dg, rc_dg = simulate_portfolio(sub[[a, b]], mode="daily", cost_per_side=0.0)
        eq_dn, to_dn, rc_dn = simulate_portfolio(sub[[a, b]], mode="daily", cost_per_side=COST_NSE)
        eq_b10g, to_b10g, rc_b10g = simulate_portfolio(sub[[a, b]], mode="band", band=0.10, cost_per_side=0.0)
        eq_b10n, to_b10n, rc_b10n = simulate_portfolio(sub[[a, b]], mode="band", band=0.10, cost_per_side=COST_NSE)

        m_bh = calc_metrics(eq_bh)
        m_dg = calc_metrics(eq_dg, to_dg, rc_dg)
        m_dn = calc_metrics(eq_dn, to_dn, rc_dn)
        m_b10n = calc_metrics(eq_b10n, to_b10n, rc_b10n)
        m_dg["bonus_vs_bh"] = round(m_dg["cagr"] - m_bh["cagr"], 2)
        m_dn["bonus_vs_bh"] = round(m_dn["cagr"] - m_bh["cagr"], 2)
        m_b10n["bonus_vs_bh"] = round(m_b10n["cagr"] - m_bh["cagr"], 2)

        p_res["periods"][label] = {
            "start": str(sub.index[0].date()),
            "end": str(sub.index[-1].date()),
            "stock_a": calc_metrics(eq_a),
            "stock_b": calc_metrics(eq_b),
            "nifty50": calc_metrics(eq_n),
            "bh_50_50": m_bh,
            "daily_crp_gross": m_dg,
            "daily_crp_net": m_dn,
            "band10_crp_net": m_b10n,
        }

    # Rolling 3Y (756d) and 5Y (1260d) windows over 10Y (stepping every 21 trading days = monthly starts)
    sub10 = close[[a, b]].loc["2016-12-22":"2026-12-22"].ffill().dropna()
    for w_label, w_days in [("3Y", 756), ("5Y", 1260)]:
        dg_wins, dn_wins, b10n_wins = 0, 0, 0
        dg_bonuses, dn_bonuses, b10n_bonuses = [], [], []
        total_w = 0
        for start_i in range(0, len(sub10) - w_days + 1, 21):
            win = sub10.iloc[start_i:start_i + w_days]
            yrs = (win.index[-1] - win.index[0]).days / 365.25
            eq_bh, _, _ = simulate_portfolio(win, mode="bh")
            eq_dg, _, _ = simulate_portfolio(win, mode="daily", cost_per_side=0.0)
            eq_dn, _, _ = simulate_portfolio(win, mode="daily", cost_per_side=COST_NSE)
            eq_b10n, _, _ = simulate_portfolio(win, mode="band", band=0.10, cost_per_side=COST_NSE)
            c_bh = (eq_bh.iloc[-1]**(1/yrs) - 1)*100
            c_dg = (eq_dg.iloc[-1]**(1/yrs) - 1)*100
            c_dn = (eq_dn.iloc[-1]**(1/yrs) - 1)*100
            c_b10 = (eq_b10n.iloc[-1]**(1/yrs) - 1)*100
            dg_bonuses.append(c_dg - c_bh)
            dn_bonuses.append(c_dn - c_bh)
            b10n_bonuses.append(c_b10 - c_bh)
            if c_dg > c_bh: dg_wins += 1
            if c_dn > c_bh: dn_wins += 1
            if c_b10 > c_bh: b10n_wins += 1
            total_w += 1
        p_res["rolling"][w_label] = {
            "windows": total_w,
            "daily_gross_win_pct": round(dg_wins / total_w * 100, 1),
            "daily_gross_avg_bonus": round(float(np.mean(dg_bonuses)), 2),
            "daily_net_win_pct": round(dn_wins / total_w * 100, 1),
            "daily_net_avg_bonus": round(float(np.mean(dn_bonuses)), 2),
            "band10_net_win_pct": round(b10n_wins / total_w * 100, 1),
            "band10_net_avg_bonus": round(float(np.mean(b10n_bonuses)), 2),
        }

    results["pairs"][pid] = p_res

# 2. Strategy Variations over 10Y (on Primary Pair AND averaged across all 3 pairs)
VAR_SPECS = [
    ("bh", "50/50 Buy & Hold", "bh", 0.0),
    ("daily", "Daily CRP (Cover Original)", "daily", 0.0),
    ("weekly", "Weekly CRP", "weekly", 0.0),
    ("monthly", "Monthly CRP", "monthly", 0.0),
    ("quarterly", "Quarterly CRP", "quarterly", 0.0),
    ("annual", "Annual CRP", "annual", 0.0),
    ("band5", "±5% Drift Band", "band", 0.05),
    ("band10", "±10% Drift Band", "band", 0.10),
    ("band15", "±15% Drift Band", "band", 0.15),
    ("inv_vol_m", "Inverse-Vol (Monthly)", "inv_vol_monthly", 0.0),
    ("inv_vol_b10", "Inverse-Vol (±10% Band)", "inv_vol_band", 0.10),
    ("univ_d", "Universal Portfolio (Daily)", "univ_daily", 0.0),
    ("univ_m", "Universal Portfolio (Monthly)", "univ_monthly", 0.0),
]

var_by_pair = {p["id"]: [] for p in PAIRS}
for p in PAIRS:
    pid, a, b = p["id"], p["a"], p["b"]
    sub10 = close[[a, b]].loc["2016-12-22":"2026-12-22"].ffill().dropna()
    eq_bh, _, _ = simulate_portfolio(sub10, mode="bh")
    bh_cagr = calc_metrics(eq_bh)["cagr"]

    for vid, vname, vmode, vband in VAR_SPECS:
        if vmode == "univ_daily":
            eq_g, to_g, rc_g = simulate_universal(sub10, "daily", 0.0)
            eq_n, to_n, rc_n = simulate_universal(sub10, "daily", COST_NSE)
        elif vmode == "univ_monthly":
            eq_g, to_g, rc_g = simulate_universal(sub10, "monthly", 0.0)
            eq_n, to_n, rc_n = simulate_universal(sub10, "monthly", COST_NSE)
        else:
            eq_g, to_g, rc_g = simulate_portfolio(sub10, mode=vmode, band=vband, cost_per_side=0.0)
            eq_n, to_n, rc_n = simulate_portfolio(sub10, mode=vmode, band=vband, cost_per_side=COST_NSE)
        mg = calc_metrics(eq_g, to_g, rc_g)
        mn = calc_metrics(eq_n, to_n, rc_n)
        var_by_pair[pid].append({
            "id": vid, "name": vname,
            "gross_cagr": mg["cagr"], "gross_mult": mg["mult"], "gross_end": mg["end_val"],
            "net_cagr": mn["cagr"], "net_mult": mn["mult"], "net_end": mn["end_val"],
            "cost_drag": round(mg["cagr"] - mn["cagr"], 2),
            "net_bonus_vs_bh": round(mn["cagr"] - bh_cagr, 2),
            "vol": mn["vol"], "sharpe": mn["sharpe"], "mdd": mn["mdd"],
            "ann_turnover": mn["ann_turnover"], "rebal_count": mn["rebal_count"]
        })

# Average across the 3 pairs
avg_vars = []
for idx, (vid, vname, _, _) in enumerate(VAR_SPECS):
    items = [var_by_pair[p["id"]][idx] for p in PAIRS]
    avg_vars.append({
        "id": vid, "name": vname,
        "gross_cagr": round(float(np.mean([x["gross_cagr"] for x in items])), 2),
        "net_cagr": round(float(np.mean([x["net_cagr"] for x in items])), 2),
        "cost_drag": round(float(np.mean([x["cost_drag"] for x in items])), 2),
        "net_bonus_vs_bh": round(float(np.mean([x["net_bonus_vs_bh"] for x in items])), 2),
        "sharpe": round(float(np.mean([x["sharpe"] for x in items])), 2),
        "ann_turnover": round(float(np.mean([x["ann_turnover"] for x in items])), 1),
        "rebal_count": round(float(np.mean([x["rebal_count"] for x in items])), 0),
    })

results["variations"] = {"primary": var_by_pair["primary"], "runner1": var_by_pair["runner1"], "runner2": var_by_pair["runner2"], "avg_top3": avg_vars}

# 3. Portfolio Extensions over 10Y: 3-Stock Uncorrelated CRP & Stock + Gold ETF CRP
ext_defs = [
    ("3stock_crp", "3-Stock CRP: BEL + Divi's + Persistent", ["BEL.NS", "DIVISLAB.NS", "PERSISTENT.NS"]),
    ("bel_gold", "Stock + Gold: BEL + GOLDBEES", ["BEL.NS", "GOLDBEES.NS"]),
    ("nalco_gold", "Stock + Gold: NALCO + GOLDBEES", ["NATIONALUM.NS", "GOLDBEES.NS"]),
    ("divis_gold", "Stock + Gold: Divi's + GOLDBEES", ["DIVISLAB.NS", "GOLDBEES.NS"]),
]
for eid, ename, cols in ext_defs:
    sub10 = close[cols].loc["2016-12-22":"2026-12-22"].ffill().dropna()
    eq_bh, _, _ = simulate_portfolio(sub10, mode="bh")
    eq_dg, to_dg, rc_dg = simulate_portfolio(sub10, mode="daily", cost_per_side=0.0)
    eq_dn, to_dn, rc_dn = simulate_portfolio(sub10, mode="daily", cost_per_side=COST_NSE)
    eq_b10n, to_b10n, rc_b10n = simulate_portfolio(sub10, mode="band", band=0.10, cost_per_side=COST_NSE)
    eq_m_n, to_mn, rc_mn = simulate_portfolio(sub10, mode="monthly", cost_per_side=COST_NSE)
    m_bh = calc_metrics(eq_bh)
    m_dg = calc_metrics(eq_dg, to_dg, rc_dg)
    m_dn = calc_metrics(eq_dn, to_dn, rc_dn)
    m_b10n = calc_metrics(eq_b10n, to_b10n, rc_b10n)
    m_mn = calc_metrics(eq_m_n, to_mn, rc_mn)
    r_sub = sub10.pct_change().dropna()
    avg_corr = float((r_sub.corr().values.sum() - len(cols)) / (len(cols)*(len(cols)-1)))
    results["portfolio_extensions"][eid] = {
        "name": ename, "tickers": cols, "avg_corr": round(avg_corr, 3),
        "bh": m_bh, "daily_gross": m_dg, "daily_net": m_dn,
        "monthly_net": m_mn, "band10_net": m_b10n,
        "band10_bonus": round(m_b10n["cagr"] - m_bh["cagr"], 2),
        "daily_gross_bonus": round(m_dg["cagr"] - m_bh["cagr"], 2),
    }

# 4. Walk-Forward / Out-of-Sample Check (2016-2021 selection -> 2021-2026 OOS)
df_is = close.loc["2016-12-22":"2021-12-22"].ffill().dropna(axis=1, how="any")
df_oos = close.loc["2021-12-22":"2026-12-22"].ffill().dropna(axis=1, how="any")
r_is = df_is.pct_change().dropna()
r_oos = df_oos.pct_change().dropna()
y_oos = (df_oos.index[-1] - df_oos.index[0]).days / 365.25
common = [c for c in df_is.columns if c in df_oos.columns and c not in ("^NSEI", "GOLDBEES.NS")]
corr_is = r_is[common].corr()

wf_all = []
for i in range(len(common)):
    a = common[i]
    va = float(r_is[a].std() * np.sqrt(252))
    ma_is = float(df_is[a].iloc[-1] / df_is[a].iloc[0])
    if va < 0.30 or ma_is < 1.2: continue
    for j in range(i+1, len(common)):
        b = common[j]
        if UNIVERSE[a] == UNIVERSE[b]: continue
        vb = float(r_is[b].std() * np.sqrt(252))
        mb_is = float(df_is[b].iloc[-1] / df_is[b].iloc[0])
        if vb < 0.30 or mb_is < 1.2: continue
        rho_is = float(corr_is.loc[a, b])
        if rho_is > 0.25: continue
        shannon_is = 0.125 * (va**2 + vb**2 - 2*rho_is*va*vb) * 100.0
        sub_o = df_oos[[a, b]]
        eq_bh, _, _ = simulate_portfolio(sub_o, mode="bh")
        eq_dg, _, _ = simulate_portfolio(sub_o, mode="daily", cost_per_side=0.0)
        eq_dn, _, _ = simulate_portfolio(sub_o, mode="daily", cost_per_side=COST_NSE)
        eq_b10n, _, _ = simulate_portfolio(sub_o, mode="band", band=0.10, cost_per_side=COST_NSE)
        cbh = (eq_bh.iloc[-1]**(1/y_oos)-1)*100
        cdg = (eq_dg.iloc[-1]**(1/y_oos)-1)*100
        cdn = (eq_dn.iloc[-1]**(1/y_oos)-1)*100
        cb10 = (eq_b10n.iloc[-1]**(1/y_oos)-1)*100
        wf_all.append({
            "pair": f"{a.replace('.NS','')} + {b.replace('.NS','')}",
            "sectors": f"{UNIVERSE[a]} + {UNIVERSE[b]}",
            "is_edge": round(shannon_is, 2),
            "rho_is": round(rho_is, 2),
            "rho_oos": round(float(r_oos[a].corr(r_oos[b])), 2),
            "oos_bh": round(cbh, 2),
            "oos_dg": round(cdg, 2),
            "oos_dn": round(cdn, 2),
            "oos_b10n": round(cb10, 2),
            "bon_dg": round(cdg - cbh, 2),
            "bon_dn": round(cdn - cbh, 2),
            "bon_b10n": round(cb10 - cbh, 2),
        })

wf_df = pd.DataFrame(wf_all).sort_values("is_edge", ascending=False)
top10_wf = wf_df.head(10).to_dict(orient="records")
top10_clean_wf = wf_df[~wf_df["pair"].str.contains("CGPOWER|ADANIENT")].head(8).to_dict(orient="records")

results["walk_forward"] = {
    "total_eligible_pairs": int(len(wf_df)),
    "all_dg_hit_pct": round(float((wf_df["bon_dg"] > 0).mean() * 100), 1),
    "all_dn_hit_pct": round(float((wf_df["bon_dn"] > 0).mean() * 100), 1),
    "all_b10n_hit_pct": round(float((wf_df["bon_b10n"] > 0).mean() * 100), 1),
    "top10_dg_hit_pct": round(float((wf_df.head(10)["bon_dg"] > 0).mean() * 100), 1),
    "top10_b10n_hit_pct": round(float((wf_df.head(10)["bon_b10n"] > 0).mean() * 100), 1),
    "top10_avg_b10n_bonus": round(float(wf_df.head(10)["bon_b10n"].mean()), 2),
    "top10_all": top10_wf,
    "top8_clean": top10_clean_wf,
}

# 5. Equity curves (monthly sampled over 10Y) for interactive charts
for p in PAIRS:
    pid, a, b = p["id"], p["a"], p["b"]
    sub10 = close[[a, b, "^NSEI"]].loc["2016-12-22":"2026-12-22"].ffill().dropna()
    eq_a = (sub10[a] / sub10[a].iloc[0]) * 100000
    eq_b = (sub10[b] / sub10[b].iloc[0]) * 100000
    eq_n = (sub10["^NSEI"] / sub10["^NSEI"].iloc[0]) * 100000
    eq_bh, _, _ = simulate_portfolio(sub10[[a, b]], mode="bh")
    eq_dg, _, _ = simulate_portfolio(sub10[[a, b]], mode="daily", cost_per_side=0.0)
    eq_b10n, _, _ = simulate_portfolio(sub10[[a, b]], mode="band", band=0.10, cost_per_side=COST_NSE)
    curve_df = pd.DataFrame({
        "a": eq_a, "b": eq_b, "nifty": eq_n,
        "bh": eq_bh * 100000, "daily_g": eq_dg * 100000, "band10_n": eq_b10n * 100000
    })
    # Sample every ~2 months (bi-monthly) + exact first & last date -> ~62 points, very clean and compact!
    idx_pts = list(range(0, len(curve_df), 42))
    if idx_pts[-1] != len(curve_df) - 1:
        idx_pts.append(len(curve_df) - 1)
    sampled = curve_df.iloc[idx_pts]
    results["equity_curves_10y"][pid] = [
        {
            "d": dt.strftime("%Y-%m"),
            "a": round(float(row["a"]) / 100000.0, 2),
            "b": round(float(row["b"]) / 100000.0, 2),
            "bh": round(float(row["bh"]) / 100000.0, 2),
            "dg": round(float(row["daily_g"]) / 100000.0, 2),
            "b10n": round(float(row["band10_n"]) / 100000.0, 2),
            "nifty": round(float(row["nifty"]) / 100000.0, 2),
        }
        for dt, row in sampled.iterrows()
    ]

with open("/workspace/nse-rebalance/results.json", "w") as f:
    json.dump(results, f, indent=2)

# Print concise summary for verification
print("\n=== PRIMARY PAIR: BEL.NS + DIVISLAB.NS ===")
for label in ["15Y", "10Y", "5Y", "3Y", "1Y", "2017-2020 Choppy/COVID", "2020-2023 Bull Run", "2024-2026 Recent"]:
    d = results["pairs"]["primary"]["periods"][label]
    print(f"{label:22s} | A={d['stock_a']['cagr']:5.1f}% B={d['stock_b']['cagr']:5.1f}% Nifty={d['nifty50']['cagr']:5.1f}% | "
          f"BH={d['bh_50_50']['cagr']:5.1f}% ({d['bh_50_50']['mult']:5.2f}x) | "
          f"DailyG={d['daily_crp_gross']['cagr']:5.1f}% ({d['daily_crp_gross']['bonus_vs_bh']:+5.2f}%) | "
          f"DailyN={d['daily_crp_net']['cagr']:5.1f}% ({d['daily_crp_net']['bonus_vs_bh']:+5.2f}%) | "
          f"B10N={d['band10_crp_net']['cagr']:5.1f}% ({d['band10_crp_net']['mult']:5.2f}x, {d['band10_crp_net']['bonus_vs_bh']:+5.2f}%)")

print("\n=== ROLLING WINDOWS (10Y) ===")
for pid in ["primary", "runner1", "runner2"]:
    r3 = results["pairs"][pid]["rolling"]["3Y"]
    r5 = results["pairs"][pid]["rolling"]["5Y"]
    print(f"{pid:8s} 3Y ({r3['windows']}w): DG={r3['daily_gross_win_pct']}% ({r3['daily_gross_avg_bonus']:+.2f}%) DN={r3['daily_net_win_pct']}% B10N={r3['band10_net_win_pct']}% ({r3['band10_net_avg_bonus']:+.2f}%)")
    print(f"{pid:8s} 5Y ({r5['windows']}w): DG={r5['daily_gross_win_pct']}% ({r5['daily_gross_avg_bonus']:+.2f}%) DN={r5['daily_net_win_pct']}% B10N={r5['band10_net_win_pct']}% ({r5['band10_net_avg_bonus']:+.2f}%)")

print("\n=== VARIATIONS (PRIMARY: BEL + DIVISLAB, 10Y) ===")
for v in results["variations"]["primary"]:
    print(f"{v['name']:30s} | Gross={v['gross_cagr']:5.2f}% Net={v['net_cagr']:5.2f}% (Drag={v['cost_drag']:4.2f}%) | "
          f"Bonus={v['net_bonus_vs_bh']:+5.2f}% | Sharpe={v['sharpe']:4.2f} | MDD={v['mdd']:6.1f}% | TO={v['ann_turnover']:6.1f}%/yr ({v['rebal_count']} rebs)")

print("\n=== PORTFOLIO EXTENSIONS (10Y) ===")
for k, v in results["portfolio_extensions"].items():
    print(f"{v['name']:40s} (corr={v['avg_corr']:.2f}) | BH={v['bh']['cagr']:.2f}% ({v['bh']['mult']}x) | "
          f"DailyG={v['daily_gross']['cagr']:.2f}% ({v['daily_gross_bonus']:+.2f}%) | "
          f"DailyN={v['daily_net']['cagr']:.2f}% | B10N={v['band10_net']['cagr']:.2f}% ({v['band10_net']['mult']}x, {v['band10_bonus']:+.2f}%) | Sharpe={v['band10_net']['sharpe']}")


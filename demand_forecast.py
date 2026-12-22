"""
SKU-level demand forecasting & inventory planning tool
Built with Claude Code (AI-assisted development); Claude also writes the
weekly planner brief from the tool's own numbers.

What it does
------------
1. Generates a realistic sample dataset: 12 SKUs x 104 weeks of unit sales
   (trend + annual seasonality + promotion spikes + noise). In production this
   step is replaced by the real sales extract - the rest of the pipeline is
   unchanged.
2. For every SKU it compares five forecasting methods and picks one per SKU:
     - Seasonal naive (same week last year) - the spreadsheet baseline
     - Seasonal naive x growth (last year scaled by recent year-on-year growth)
     - Smoothed seasonal profile x growth (same, with promo spikes smoothed out)
     - Holt-Winters exponential smoothing (level + trend + seasonality)
     - 8-week moving average
3. Honest validation, three windows in time order:
     weeks  1-80   fit
     weeks 81-92   SELECT the method per SKU (validation)
     weeks 93-104  SCORE the selected method (holdout, never used to select)
   The reported accuracy is the holdout score only.
4. Re-fits the selected method on the full history and forecasts the next
   8 weeks at SKU level.
5. Inventory check: compares the 8-week forecast with on-hand stock and
   flags SKUs below 4 weeks of cover (stockout risk) or above 16 weeks
   (overstock).
6. AI planner brief: sends the results to Claude, which writes a short S&OP
   note for the planner. Every number in the note is then checked against the
   tool's own outputs; any number that cannot be traced is listed as a warning.

Usage
-----
  python3 demand_forecast.py                 # weekly run
  python3 demand_forecast.py --robustness 30 # repeat the accuracy test on 30
                                             # regenerated sample datasets
  python3 demand_forecast.py --no-ai         # skip the Claude brief

Outputs (in ./output):
  forecast_accuracy.csv  - per-SKU chosen method, validation and holdout WAPE,
                           baseline WAPE, bias
  forecast_next8.csv     - SKU x week forecast for the next 8 weeks
  inventory_flags.csv    - weeks of cover + risk flag per SKU
  forecast_chart.png     - actual vs forecast for the 4 highest-volume SKUs
  summary.md             - plain-English summary of the run
  planner_brief.md       - Claude-written S&OP note + number check
  robustness.csv         - only with --robustness
"""

import argparse
import csv
import json
import math
import os
import random
import re
import statistics

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
os.makedirs(OUT, exist_ok=True)

SEED = 42
WEEKS = 104          # 2 years of weekly history
VALIDATION = 12      # weeks used to select the method
HOLDOUT = 12         # weeks used only to score the selected method
HORIZON = 8          # forecast horizon
PERIOD = 52          # annual seasonality in weekly data
BASELINE = "seasonal_naive"
CLAUDE_MODEL = "claude-opus-5-5"

SKUS = [
    ("Deck Box 30 gal - Brown",        420, 0.006, 0.55, 6.0),
    ("Storage Bench 70 gal - Grey",    260, 0.004, 0.70, 8.5),
    ("Outdoor Cabinet Tall - Black",   150, 0.003, 0.45, 10.0),
    ("Patio Cooler 60 qt - White",     310, 0.008, 1.15, 5.0),
    ("Tool Rack Garage - Black",       190, 0.002, 0.25, 7.5),
    ("Planter Box Large - Anthracite", 230, 0.005, 0.95, 3.0),
    ("Dog House XL - Beige",           120, 0.003, 0.60, 8.0),
    ("Folding Chair Set x4 - Taupe",   350, 0.007, 0.85, 9.0),
    ("Hose Reel Cart - Green",         140, 0.004, 1.05, 6.5),
    ("Storage Shed 4x6 - Grey",         65, 0.002, 0.50, 12.0),
    ("Chaise Lounge - White",          175, 0.006, 1.25, 11.0),
    ("Recycling Bin Duo - Black",      290, 0.003, 0.30, 17.5),
]

# ---------------------------------------------------------------- data ------
def gen_series(base, trend, seasonal_amp):
    """Weekly sales with trend, annual seasonality, promo spikes, noise."""
    out = []
    promo_weeks = set(random.sample(range(WEEKS), 10))
    for t in range(WEEKS):
        season = max(0.2, 1 + seasonal_amp * 0.75 * math.sin(2 * math.pi * (t - 10) / PERIOD))
        level = base * (1 + trend) ** t
        promo = 1.45 if t in promo_weeks else 1.0
        noise = random.gauss(1.0, 0.09)
        out.append(max(0, round(level * season * promo * noise)))
    return out

def gen_dataset(seed):
    random.seed(seed)
    return {name: gen_series(base, tr, amp) for name, base, tr, amp, _cover in SKUS}

# ------------------------------------------------------------ forecasters -----
def _smooth(values, half_window=2):
    """Centred moving average; evens out promo spikes and noise."""
    return [statistics.mean(values[max(0, i - half_window):i + half_window + 1])
            for i in range(len(values))]

def _growth(hist, weeks=13):
    """Recent year-on-year growth: last 13 weeks vs the same 13 weeks a year ago."""
    if len(hist) < PERIOD + weeks:
        return 1.0
    last_year = statistics.mean(hist[-PERIOD - weeks:-PERIOD])
    return statistics.mean(hist[-weeks:]) / last_year if last_year else 1.0

def seasonal_naive(hist, h):
    if len(hist) >= PERIOD:
        return [hist[-PERIOD + (i % PERIOD)] for i in range(h)]
    return [hist[-1]] * h

def seasonal_naive_growth(hist, h):
    g = _growth(hist)
    return [v * g for v in seasonal_naive(hist, h)]

def smoothed_profile(hist, h):
    """Last year's curve, smoothed, scaled by recent year-on-year growth."""
    if len(hist) < PERIOD + 2:
        return seasonal_naive_growth(hist, h)
    g = _growth(hist)
    window = hist[-PERIOD - 2:]            # 2 extra weeks so week 1 has neighbours
    curve = _smooth(window)
    return [curve[min(2 + (i % PERIOD), len(curve) - 1)] * g for i in range(h)]

def holt_winters(hist, h, alpha=0.3, beta=0.05, gamma=0.2):
    """Level + trend + multiplicative seasonality, seeded from the first year."""
    if len(hist) < PERIOD + 4:
        return moving_average(hist, h)
    level = statistics.mean(hist[:PERIOD])
    season = _smooth([v / level for v in hist[:PERIOD]])
    trend = 0.0
    for t in range(PERIOD, len(hist)):
        s = season[t % PERIOD]
        prev_level = level
        level = alpha * (hist[t] / max(s, 0.05)) + (1 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1 - beta) * trend
        season[t % PERIOD] = gamma * (hist[t] / max(level, 1e-9)) + (1 - gamma) * s
    return [max(0.0, (level + (i + 1) * trend) * season[(len(hist) + i) % PERIOD])
            for i in range(h)]

def moving_average(hist, h, window=8):
    m = statistics.mean(hist[-window:])
    return [m] * h

METHODS = {
    "seasonal_naive": seasonal_naive,
    "seasonal_naive_growth": seasonal_naive_growth,
    "smoothed_profile": smoothed_profile,
    "holt_winters": holt_winters,
    "moving_avg_8w": moving_average,
}

def wape(actual, forecast):
    num = sum(abs(a - f) for a, f in zip(actual, forecast))
    den = sum(actual)
    return 100.0 * num / den if den else float("nan")

def bias_pct(actual, forecast):
    den = sum(actual)
    return 100.0 * sum(f - a for a, f in zip(actual, forecast)) / den if den else float("nan")

# ------------------------------------------------------------- validation -----
def select_and_score(series):
    """Select the method on the validation window, score it on the holdout.

    The holdout weeks are never seen when the method is chosen.
    """
    fit_end = len(series) - HOLDOUT - VALIDATION
    val = series[fit_end:fit_end + VALIDATION]
    val_scores = {m: wape(val, fn(series[:fit_end], VALIDATION))
                  for m, fn in METHODS.items()}
    chosen = min(val_scores, key=val_scores.get)

    train, test = series[:-HOLDOUT], series[-HOLDOUT:]
    holdout_fc = METHODS[chosen](train, HOLDOUT)
    return {
        "chosen": chosen,
        "wape_validation": val_scores[chosen],
        "wape_holdout": wape(test, holdout_fc),
        "wape_baseline": wape(test, METHODS[BASELINE](train, HOLDOUT)),
        "bias": bias_pct(test, holdout_fc),
    }

def robustness(n_datasets):
    """Repeat the whole select-then-score test on regenerated sample datasets."""
    rows = []
    for seed in range(n_datasets):
        scores = [select_and_score(s) for s in gen_dataset(seed).values()]
        tool = statistics.mean(s["wape_holdout"] for s in scores)
        base = statistics.mean(s["wape_baseline"] for s in scores)
        rows.append({"dataset_seed": seed,
                     "wape_tool_pct": round(tool, 1),
                     "wape_baseline_pct": round(base, 1),
                     "tool_beats_baseline": tool < base})
    return rows

# ------------------------------------------------------- AI planner brief -----
BRIEF_SYSTEM = """You write the weekly S&OP note for a demand planner at a consumer goods company.
You are given the output of a forecasting tool as JSON. Write a short note (under 220 words) in plain English with three parts:
1. Forecast quality this week, in one or two sentences.
2. Inventory exceptions: for each flagged SKU, what the risk is and a concrete next step. For a stockout risk, give the units needed to reach the target weeks of cover, using the "units_to_target_cover" field. For overstock, give the excess units using "excess_units_over_max_cover".
3. One or two SKUs whose forecast the planner should double-check, based on high holdout error or strong bias.
Use only numbers that appear in the JSON, copied exactly. Do not calculate new numbers, do not round, and do not invent causes that the data does not show. The data is sample data."""

def _numbers(text):
    return {m.replace(",", "") for m in re.findall(r"\d[\d,]*\.?\d*", text)}

def write_planner_brief(facts):
    """Ask Claude for the planner note, then check its numbers against `facts`.

    Returns (status, text). Never raises: a missing SDK or credential just
    skips the brief so the forecast run still completes.
    """
    try:
        import anthropic
    except ImportError:
        return "skipped", "Claude brief skipped: run `pip install anthropic` first."

    payload = json.dumps(facts, indent=1)
    try:
        client = anthropic.Anthropic()
        response = client.beta.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=BRIEF_SYSTEM,
            messages=[{"role": "user", "content": payload}],
        )
    except anthropic.AuthenticationError:
        return "skipped", "Claude brief skipped: no valid Claude API credential found."
    except anthropic.APIStatusError as e:
        return "skipped", f"Claude brief skipped: API returned {e.status_code}: {e.message[:160]}"
    except anthropic.APIConnectionError:
        return "skipped", "Claude brief skipped: could not reach the Claude API."
    except Exception as e:  # e.g. no credential configured at all
        return "skipped", f"Claude brief skipped: {type(e).__name__}: {e}"

    if response.stop_reason == "refusal":
        return "skipped", "Claude brief skipped: the model declined the request."
    brief = "\n".join(b.text for b in response.content if b.type == "text").strip()

    # Guardrail: every number Claude wrote must exist in the data it was given.
    allowed = _numbers(payload) | {str(HORIZON), "1", "2", "3"}
    untraced = sorted(n for n in _numbers(brief)
                      if n not in allowed and n.rstrip("0").rstrip(".") not in allowed)
    check = ("Number check: every number in this note appears in the tool's outputs."
             if not untraced else
             "Number check WARNING - not found in the tool's outputs, verify before "
             "use: " + ", ".join(untraced))
    return ("ok" if not untraced else "warning",
            f"{brief}\n\n---\n{check}\nWritten by {response.model} from the run's "
            f"own outputs (sample data).")

# ------------------------------------------------------------------ run -----
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--robustness", type=int, metavar="N", default=0,
                    help="repeat the accuracy test on N regenerated sample datasets")
    ap.add_argument("--no-ai", action="store_true", help="skip the Claude planner brief")
    args = ap.parse_args()

    def dump(fname, rows):
        with open(os.path.join(OUT, fname), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)

    if args.robustness:
        rows = robustness(args.robustness)
        dump("robustness.csv", rows)
        tool = statistics.mean(r["wape_tool_pct"] for r in rows)
        base = statistics.mean(r["wape_baseline_pct"] for r in rows)
        wins = sum(r["tool_beats_baseline"] for r in rows)
        print(f"Robustness over {len(rows)} regenerated datasets: tool {tool:.1f}% "
              f"vs seasonal-naive {base:.1f}% average holdout WAPE; tool better "
              f"in {wins} of {len(rows)}.")
        return

    all_data = gen_dataset(SEED)
    on_hand = {name: int(statistics.mean(series[-12:]) * cover)
               for (name, *_rest, cover), series in zip(SKUS, all_data.values())}

    acc_rows, fc_rows, flag_rows = [], [], []
    forecasts = {}

    for name, series in all_data.items():
        s = select_and_score(series)
        fwd = METHODS[s["chosen"]](series, HORIZON)   # refit on full history
        forecasts[name] = fwd

        acc_rows.append({
            "sku": name, "method_chosen": s["chosen"],
            "wape_validation_pct": round(s["wape_validation"], 1),
            "wape_holdout_pct": round(s["wape_holdout"], 1),
            "wape_seasonal_naive_pct": round(s["wape_baseline"], 1),
            "bias_pct": round(s["bias"], 1),
        })
        for i, v in enumerate(fwd, 1):
            fc_rows.append({"sku": name, "week_ahead": i,
                            "forecast_units": round(v)})
        need8 = sum(fwd)
        weekly = need8 / HORIZON
        cover = on_hand[name] / weekly if need8 else float("inf")
        flag = ("STOCKOUT RISK" if cover < 4 else
                "OVERSTOCK" if cover > 16 else "OK")
        flag_rows.append({
            "sku": name, "on_hand_units": on_hand[name],
            "forecast_next8_units": round(need8),
            "weeks_of_cover": round(cover, 1), "flag": flag,
            "units_to_target_cover": max(0, round(HORIZON * weekly - on_hand[name]))
                                     if flag == "STOCKOUT RISK" else 0,
            "excess_units_over_max_cover": max(0, round(on_hand[name] - 16 * weekly))
                                           if flag == "OVERSTOCK" else 0,
        })

    dump("forecast_accuracy.csv", acc_rows)
    dump("forecast_next8.csv", fc_rows)
    dump("inventory_flags.csv", flag_rows)

    # chart: top-4 volume SKUs, last 26 weeks actual + 8-week forecast
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        top4 = sorted(all_data, key=lambda n: -sum(all_data[n]))[:4]
        fig, axes = plt.subplots(2, 2, figsize=(11, 6))
        for ax, name in zip(axes.flat, top4):
            series = all_data[name]
            row = next(r for r in acc_rows if r["sku"] == name)
            ax.plot(range(26), series[-26:], label="Actual")
            ax.plot(range(25, 26 + HORIZON), [series[-1]] + list(forecasts[name]),
                    "--", label="Forecast")
            ax.set_title(f"{name}\n({row['method_chosen']}, holdout WAPE "
                         f"{row['wape_holdout_pct']}%)", fontsize=9)
            ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, "forecast_chart.png"), dpi=130)
    except ImportError:
        pass

    avg_base = round(statistics.mean(r["wape_seasonal_naive_pct"] for r in acc_rows), 1)
    avg_tool = round(statistics.mean(r["wape_holdout_pct"] for r in acc_rows), 1)
    improvement = round((avg_base - avg_tool) / avg_base * 100)
    better = sum(r["wape_holdout_pct"] < r["wape_seasonal_naive_pct"] for r in acc_rows)
    worse = sum(r["wape_holdout_pct"] > r["wape_seasonal_naive_pct"] for r in acc_rows)
    risks = [r for r in flag_rows if r["flag"] != "OK"]

    with open(os.path.join(OUT, "summary.md"), "w") as f:
        f.write("# Demand forecast - weekly run summary\n\n")
        f.write(f"- SKUs planned: {len(SKUS)} | horizon: {HORIZON} weeks\n")
        f.write(f"- Holdout WAPE, method selected per SKU on earlier weeks: "
                f"**{avg_tool}%** vs seasonal-naive baseline **{avg_base}%** "
                f"({improvement}% lower error)\n")
        f.write(f"- Per SKU on the holdout: better than baseline on {better}, "
                f"worse on {worse}, of {len(SKUS)}\n")
        f.write(f"- Inventory exceptions needing planner action: {len(risks)}\n")
        for r in risks:
            f.write(f"  - {r['flag']}: {r['sku']} - {r['weeks_of_cover']} weeks "
                    f"of cover (on hand {r['on_hand_units']}, "
                    f"8-week demand {r['forecast_next8_units']})\n")
    print(f"Done. Avg holdout WAPE: tool {avg_tool}% vs seasonal-naive {avg_base}% "
          f"(better on {better}, worse on {worse} of {len(SKUS)} SKUs). "
          f"Exceptions: {len(risks)}")

    if not args.no_ai:
        facts = {
            "note": "sample data",
            "horizon_weeks": HORIZON,
            "cover_rules": {"stockout_below_weeks": 4, "overstock_above_weeks": 16,
                            "target_weeks": HORIZON},
            "avg_holdout_wape_pct": avg_tool,
            "avg_baseline_wape_pct": avg_base,
            "error_reduction_pct": improvement,
            "skus_better_than_baseline": better,
            "skus_worse_than_baseline": worse,
            "accuracy_by_sku": acc_rows,
            "inventory_by_sku": flag_rows,
        }
        status, text = write_planner_brief(facts)
        if status == "skipped":
            print(text)
        else:
            with open(os.path.join(OUT, "planner_brief.md"), "w") as f:
                f.write("# Planner brief (written by Claude)\n\n" + text + "\n")
            print(f"Planner brief written ({'numbers verified' if status == 'ok' else 'CHECK WARNINGS'}).")

if __name__ == "__main__":
    main()

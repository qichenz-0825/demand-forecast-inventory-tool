# Demand forecast and inventory exception tool

A small Python tool that forecasts weekly demand per SKU, checks whether the forecast really beats a spreadsheet baseline, flags stockout and overstock risks, and uses Claude to write a short S&OP note for the planner.

Built with Claude Code. All data is made-up sample data.

- **Interactive dashboard:** https://qichenz-0825.github.io/demand-forecast-inventory-tool/
- **Walkthrough video (4:49):** [Keter_Case_Study_Qichen_Zhu.mp4](Keter_Case_Study_Qichen_Zhu.mp4)
- **Write-up (half a page):** [Qichen_Zhu_Case_Study_Writeup.pdf](Qichen_Zhu_Case_Study_Writeup.pdf)

## What it does

1. Generates two years of weekly unit sales for 12 outdoor and storage SKUs (trend, seasonality, promotion spikes, noise).
2. Compares five forecasting methods per SKU: seasonal naive (the spreadsheet baseline), seasonal naive with growth, a smoothed seasonal profile, Holt-Winters, and an 8-week moving average.
3. Selects one method per SKU and scores it on weeks it never saw.
4. Forecasts the next 8 weeks and converts on-hand stock into weeks of cover, flagging SKUs below 4 weeks or above 16.
5. Sends the results to Claude through the Claude API, which writes the planner note. The tool then checks every number in the note against its own outputs and warns about any it cannot trace.

## How the results are checked

The first version chose each SKU's method on the same 12 weeks used to score it and showed a 14% gain. Re-run on 30 regenerated datasets with an honest split, that gain disappeared, so the validation was rebuilt:

| Weeks | Used for |
|---|---|
| 1-80 | Fit the models |
| 81-92 | Select the method per SKU |
| 93-104 | Score the selected method only |

## Results on the sample data

| Measure | Tool | Seasonal-naive baseline |
|---|---|---|
| Holdout WAPE, this dataset | 16.7% | 23.0% |
| Average over 30 regenerated datasets | 15.0% | 23.1% |

The tool is better on 8 of 12 SKUs and worse on 3. It beat the baseline on 30 of 30 regenerated datasets. These are sample-data results; real gains would need the same test on real sales history.

## Run it

```bash
pip install -r requirements.txt
python3 demand_forecast.py                  # weekly run
python3 demand_forecast.py --robustness 30  # repeat the accuracy test on 30 datasets
python3 build_dashboard.py                  # rebuild docs/index.html
```

The planner note needs Claude API access (`ant auth login`, or set `ANTHROPIC_API_KEY`). Without it the forecast still runs and the note is skipped; `--no-ai` skips it on purpose.

## Files

| Path | Contents |
|---|---|
| `demand_forecast.py` | The tool |
| `build_dashboard.py` | Builds the dashboard from the latest run |
| `output/` | Results of the latest run: accuracy, forecasts, inventory flags, chart, summary, planner note |
| `docs/index.html` | The interactive dashboard |

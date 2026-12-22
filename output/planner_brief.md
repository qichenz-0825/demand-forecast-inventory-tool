# Planner brief (written by Claude)

# Weekly S&OP Note (sample data)

**1. Forecast quality**
Average holdout WAPE was 16.7% against a baseline of 23.0%, a 27% error reduction. The forecast beat the baseline on 8 SKUs and was worse on 3.

**2. Inventory exceptions**
- **Planter Box Large - Anthracite: STOCKOUT RISK.** Cover is 2.3 weeks (433 on hand vs. 1499 forecast over the next 8 weeks). Next step: raise a replenishment order for **1066 units** to reach the 8-week target cover. Validate the forecast first (see section 3).
- **Recycling Bin Duo - Black: OVERSTOCK.** Cover is 19.1 weeks (6197 on hand vs. 2596 forecast). Next step: hold or cancel open inbound and review options to move the **1005 excess units** above max cover.

**3. Forecasts to double-check**
- **Planter Box Large - Anthracite:** Holdout WAPE is 33.8%, worse than seasonal naive at 16.2%, and bias is 33.8%. Since this SKU drives the stockout order above, confirm the forecast before committing the 1066 units.
- **Storage Shed 4x6 - Grey:** Holdout WAPE is 23.7%, worse than seasonal naive at 16.2%, and bias is 23.7%. Review the chosen method (holt_winters) against the baseline.

---
Number check: every number in this note appears in the tool's outputs.
Written by claude-opus-5-5 from the run's own outputs (sample data).

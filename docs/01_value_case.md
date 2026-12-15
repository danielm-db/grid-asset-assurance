# Grid Asset Assurance & Risk Evaluator: Value Case

**Fictional customer:** *Laurentian Grid Co.* (LGC), a Québec/Ontario distribution and transmission utility with about 1.4M customers. All assets and work orders are synthetic. Weather, fire and hydrometric data are real public data. The event costs below are public Canadian industry figures, used only as context.

**Problem:** Freezing rain, derecho winds, wildfire and flooding cause most major-event outage hours. Today, crews, vegetation crews and inspections are scheduled by calendar and by region. Assets are not ranked by forecast hazard exposure, so restoration starts *after* damage is reported, and mutual aid gets mobilized late and expensively.

**Solution:** Score every substation and line corridor daily against live hazard feeds (freezing rain, wind gusts, fire proximity and fire danger, river levels). Turn the scores into a ranked pre-staging and inspection plan, and track the resulting work orders through to completion.

---

## 1. What major events cost Canadian utilities (public sources)

| Event | Peak customers out | Restoration | Utility cost (CAD) | Insured loss (CAD) |
|---|---|---|---|---|
| Jan 1998 ice storm (QC/ON) | ~1.3–1.4M (QC) | Weeks | HQ ~$815M incl. rebuild and lost revenue | ~$2.49B (then-year $) |
| Dec 2013 Toronto ice storm | ~300k at once, 416k total | 75% in 48 h; ~11 days total | Toronto Hydro $13.8M incremental + $0.9M lost revenue | ~$200M |
| May 2022 derecho (ON/QC) | Hydro One ~780k; Hydro Ottawa ~181k (52%); HQ ~460k | 90% in 7–10 days | Hydro One $92.7M (about 2× its $46.6M storm budget); Hydro Ottawa ~$24M | ~$1B (6th-costliest in Canada) |
| Sept 2022 Hurricane Fiona (NS) | ~415k (~80% of NS Power) | ~16 days to last customer | NS Power ~$115M | $846M |
| **Apr 2023 Québec ice storm** | **1.125M at once (1.31M affected)** | 77% in 48 h; 99% by day 6 | HQ restoration ~$50M (initial estimate; *verify*) | ~$213M |
| Mar–Apr 2025 Ontario ice storm | ~228k at once; >600k cumulative | 90% in 4–5 days; last outage May 8 | **Hydro One ~$223M**; $69.4M Z-factor recovery **denied by OEB (Apr 2026)** | n/a |
| 2016 Fort McMurray wildfire | 41k ATCO customers | 2–4 weeks | ATCO ~$15M sought | (multi-$B total event) |
| Aug 2024 Debby floods (QC) | ~550k | ~3 days | n/a | n/a |

Sources: Hydro-Québec news releases; Hydro One major-event reports and OEB filings (EB-2025-0030); Hydro Ottawa rate application 2025; NS Power Fiona fact sheet and NSUARB 2024 decision; Toronto Hydro 2013 financial statements and Independent Review Panel; IBC/CatIQ releases; ATCO 2016 annual report. The full URL list is in `docs/sources.md`.

### Headline facts for the deck
1. **One storm can black out ~80% of a utility's customers.** That happened to HQ in 2023 (1.1M at once) and to NS Power with Fiona.
2. **Storm spend routinely blows through budget.** Hydro One's 2022 derecho cost about 2× its annual storm budget. The 2025 ice storm cost **$223M**.
3. **Regulators no longer guarantee recovery.** The OEB denied $69.4M of Hydro One's 2025 storm costs because the event was "manageable within existing resources." Avoided cost now drops straight to the bottom line.
4. **The long tail costs the most.** Most customers come back in 2–5 days, but the last 1–5% take 1–5 weeks (Fiona 16 days, Toronto 11 days, Hydro One 2025 about 5 weeks).
5. **Vegetation drives outages.** Trees caused 30–45% of Hydro One outages, and targeted trimming cuts storm outages by 16–48% (UConn/Eversource study).
6. **Societal cost runs 10–100× the utility's cost.** Insured losses alone were 7× NS Power's Fiona restoration spend.

---

## 2. Value model

Per major event:

```
Value = A + B + C
A  avoided customer-interruption cost = customers affected × hours saved per customer × kWh/customer-hour × VoLL
B  avoided restoration cost         = crew-days avoided × loaded crew-day cost  (+ mutual-aid premium avoided)
C  avoided lost distribution revenue
```

**Benchmarks:**
- VoLL, residential: LBNL ICE 2.2 gives $3.07/kWh at 8 h (USD 2025), about C$4.20. Alberta (AESO/Brattle 2024) gives $11.64/kWh residential, $108.61 weighted, and uses ~$32/kWh as its planning point.
- Crew-day: C$10–20k per equipped crew. This is an illustrative planning range, not a sourced figure.
- Lost revenue: Toronto Hydro 2013 lost ~$0.9M.

### LGC scenarios: one 2023-scale ice storm (1.1M customers out)

| Scenario | Hours saved per affected customer | VoLL (C$/kWh) | Crew-days avoided | A | B | **Total per event** |
|---|---|---|---|---|---|---|
| Conservative | 2 h | 4.20 (ICE floor) | 100 | $9.3M | $1.5M | **~$10.8M** |
| Base | 3 h | 11.64 (AB residential) | 200 | $38.4M | $3.0M | **~$41.4M** |
| Societal | 3 h | 32.00 (AESO planning) | 200 | $105.6M | $3.0M | **~$108.6M** |

Assumes 1 kWh per customer-hour, which is conservative for electrically heated Québec homes in winter, and C$15k per crew-day.

**How to present it:**
- **Executive sponsor (CEO, CFO, VP Operations):** Use the utility-controllable value (B + C), plus protection against unrecoverable storm cost. On a $223M-class storm, cutting 5% of restoration cost is about **$11M per event**. Avoiding just one OEB-style disallowance covers the program many times over.
- **Domain owner (Director Distribution Ops, Vegetation Mgmt, Asset Mgmt):** Use customer-hours avoided (2.2–3.3M per event), SAIDI improvement, the share of high-risk assets inspected before the storm, and time to first crew on site.
- **Regulator / public:** Use the customer-interruption value (A). Lead with the conservative figure.

### Honest caveats (state them in the deck)
- No study directly measures how much a predictive tool shortens restoration. The value is instead built lever by lever from documented links: forecast → earlier crews (ORU: crews take "two or more days" to arrive; pre-positioning saves "two or more days"), forecast → targeted clearing (16–48% fewer outages), and preparation → regulatory exposure (Eversource US$28.4M penalty + 90 bp ROE cut; OEB C$69.4M denial). **See `docs/02_early_warning_value.md`. That is the authoritative value model: ~C$21M conservative, ~C$56M base per 2023-scale event.**
- ICE VoLL values are US-based, and Ontario has no adopted VoLL.
- The HQ 2023 $50M figure was an early estimate and looks low against 115,000 line-worker hours.

---

## 3. KPIs the prototype will surface
- Assets in the high/critical risk tier in the next 48 h, by hazard (ice, wind, fire, flood)
- Customers served by at-risk assets (customer exposure)
- Pre-staging coverage: the share of critical-risk assets with an assigned crew or work order before the event window
- Expected customer-hours at risk, and the dollar value at risk using the scenario VoLL
- Work order cycle time (open to completed), tracked in Lakebase

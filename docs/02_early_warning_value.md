# How knowing an event is coming reduces damage, cost and restoration time

No published study measures "an outage prediction tool shortened restoration by X%." The value instead runs through a chain of well-documented links: **forecast lead time → specific mitigation actions → less damage, faster restoration, lower cost and lower regulatory exposure.** Each link below has its own evidence, so the value model credits each lever with its own evidence rather than a single vendor claim.

Tags: **[V]** means we read the passage in the primary document (the quote is from the source text). **[S]** means it comes from a secondary source or search result.

---

## Link 1: The warning is available. The failure is in acting on it.

| Evidence | Source |
|---|---|
| "ERCOT, MISO and SPP all knew from weather forecasts and warnings issued by NOAA and other meteorologists beginning in early February that an arctic cold front was expected." Freezing issues (44.2%) and fuel issues (31.4%) together caused **75.6%** of unplanned generation outages. | FERC–NERC–Regional Entity Staff Report, *February 2021 Cold Weather Outages in Texas and the South Central US*, Nov 2021 **[V]** |
| The ECCC hourly record for 29–31 Mar 2025 shows **31 h of freezing rain at Trenton, 25 h at North Bay, 20 h at Ottawa, 11 h at Muskoka and 8 h at Peterborough**, the footprint of the Hydro One ice storm. The 5 Apr 2023 record shows ~13 h each at Montréal-Trudeau and Mirabel. | Our own query of `api.weather.gc.ca/collections/climate-hourly` **[V, executed]** |

**So what:** The hazard signal exists in public data days ahead. What's missing is turning it into an asset-level, ranked action plan.

## Link 2: Crews arriving early is what shortens restoration

| Evidence | Source |
|---|---|
| "Mutual aid crews are typically engaged two to three days prior to a major storm event and take two or more days to drive their own company vehicles to the site with some crews arriving days after the event." Pre-positioning 500 crew members so they can fly in "right before the event or immediately after" could shorten "the time needed to restore the system by as much as potentially two or more days." | Con Edison / Orange & Rockland, *2023 Climate Change Resilience Plan* (NY PSC filing) **[V]** |
| "Neighboring utilities are reluctant to release internal employees or contractor resources until after a storm has passed and this will result in delayed restoration for our customers." | Same document **[V]** |
| In the Oct 2011 Connecticut nor'easter, CL&P had not escalated mutual-aid requests early enough. Its plan assumed ~100k outages against an actual ~809k, and 3,505 crew requests were unmet at peak. Witt Associates recommended forecast-based pre-staging triggers. | Witt Associates report to the State of Connecticut, 2011 **[S]** |
| FPL restored **50% of customers in 1 day after Irma (2017) vs 5 days after Wilma (2005)**, and everyone in ~10 days vs 18. FPL credits larger pre-staged crews, hardening and smart-grid devices (hardened main lines performed ~30% better). This is not a controlled comparison. | Florida PSC filing 05744-2018 (p. 9); FPL newsroom, 22 Mar 2018 **[S]** |

**So what:** Restoration capacity is set by how many crews are on site and when. A 48–72 h asset-level risk forecast lets a utility request mutual aid and stage crews one or two days earlier. This chiefly shortens the long tail: the ~23% of customers still out after 48 h in the April 2023 storm.

## Link 3: Pre-event action on the right assets prevents damage

| Evidence | Source |
|---|---|
| Enhanced tree trimming cut storm outages by **16–48%** on the backbone circuits studied. | UConn / Eversource Energy Center **[S]** |
| Trees and vegetation cause 30–45% of Hydro One outages. Vegetation was the dominant failure mode in Hydro-Québec's April 2023 storm. | Hydro One CSR 2017 and FAQ; HQ May 2023 release **[S]** |
| PG&E fast-trip settings (EPSS), applied ahead of fire-weather days, cut reportable ignitions on enabled circuits by **65–74%** (2021–24), at the cost of more frequent local outages. | PG&E / CPUC Independent Safety Monitor **[S]** |

**So what:** Utilities can't trim everything before a storm, but they can patrol and clear the 2–5% of corridors that the forecast and the asset's condition flag as critical. Over the longer term, the same ranking points the vegetation budget at the highest-risk corridors.

## Link 4: Not acting is now expensive in regulatory terms

| Evidence | Source |
|---|---|
| Tropical Storm Isaias (2020): PURA found Eversource failed "to meet its obligation to secure adequate resources in a timely manner to protect the public safety," with failures "particularly poignant in the first 48 hours." **ROE cut by 0.90%** and a **US$28.4M performance penalty**, the statutory maximum of 2.5% of distribution revenue, credited to customers. | PURA Docket 20-08-03 press release **[V]**; Eversource 2021 10-Q / SEC filings **[S]** |
| NY Isaias: Con Edison/O&R and others agreed **US$86.2M** in settlements. Findings cited inadequate storm staffing and faulty storm classification. | NY DFS release, Jul 2021 **[V by sub-agent]** |
| Hydro One 2025 ice storm: about **C$223M** total cost. The OEB **denied C$69.4M** of Z-factor recovery (Apr 2026). | OEB EB-2025-0030 **[S]** |

**So what:** Regulators now judge whether a utility *prepared* in the first 48 hours. An auditable, forecast-driven pre-staging record is a defensible prudence story.

## Link 5: Mitigation and early warning pay back

| Evidence | Source |
|---|---|
| "Early warning systems save lives and assets worth at least ten times their cost. Just 24 hours warning of a coming storm or heat wave can cut the ensuing damage by 30 percent." Resilient infrastructure "can add about 3 percent to the upfront costs but has benefit-cost ratios of about 4:1." | Global Commission on Adaptation, *Adapt Now*, 2019 ("Triple Dividend in Action" box) **[V]** |
| Utility and transportation infrastructure mitigation returns about **4:1** (~US$0.59B cost, ~$2.5B benefit). | NIBS, *Natural Hazard Mitigation Saves 2019* **[S]** |
| "For every $1 spent on the adaptation measures we modelled, $13-$15 in total benefits accrue. This includes $5-$6 of benefits … by avoiding direct damages." | Canadian Climate Institute, *Damage Control*, 2022 **[V]** |

---

## Value model v2: per-lever, evidence-tied

Reference event: a 2023-scale ice storm on LGC, with 1.1M customers out at peak. Based on the April 2023 Hydro-Québec curve, 23% (about 253k customers) are still out after 48 h.

| Lever | Mechanism | Conservative assumption | Evidence anchor | Value per event |
|---|---|---|---|---|
| **L1 Earlier crews** | Request and stage mutual aid 24–48 h earlier, guided by asset-level risk | **0.5 day saved** for tail customers (a 75% cut from ORU's "2+ days") | ORU 2023 [V]; FPL [S] | 253k × 12 h = **3.0M customer-hours avoided**. At C$4.20/kWh (ICE floor, 1 kWh/h) ≈ **C$12.8M**; at C$11.64 (Alberta residential) ≈ **C$35.3M** |
| **L2 Targeted pre-event patrol and clearing** | Clear or patrol the top-ranked corridors before the event | **5% fewer damage locations**. This is far below the 16–48% from trimming, because the action is partial and short-notice | UConn [S] | 5% of restoration cost. On a C$223M Hydro One-scale event that is **C$11.2M**; on HQ's reported C$50M it is C$2.5M |
| **L3 Regulatory exposure** | An auditable record of first-48 h preparation | Avoid one adverse outcome per ~5 major events | Eversource penalty of US$28.4M + 90 bp ROE [V/S]; OEB C$69.4M denial [S] | Expected **C$6–14M** per event (US$28.4M–C$69.4M ÷ 5) |
| L4 Generic warning benefit (sensitivity only) | Damage reduction from 24 h warning | 0% in the base case; 30% only as an upper bound | GCA 2019 [V] | Not counted |

**Conservative total per 2023-scale event:** ~C$12.8M (L1) + C$2.5M (L2, HQ cost basis) + C$6M (L3) ≈ **C$21M**.
**Base:** C$35.3M + C$11.2M + C$10M ≈ **C$56M**.

**Program payback:** At 4:1, a typical benefit-cost ratio for utility mitigation (NIBS, GCA), even one avoided conservative-case event per year justifies a C$5M/yr program.

### What the prototype measures, so a pilot can prove the levers
- **L1:** hours between the first risk alert crossing the threshold and crew assignment, logged as a Lakebase work-order timestamp.
- **L2:** the share of critical-risk assets patrolled or cleared before the event window opens.
- **L3:** a timestamped, explainable risk-and-action log per event, exportable for a regulator.
- **Backtest:** asset risk ranking against the observed freezing rain footprints of 5 Apr 2023 and 29–31 Mar 2025.

### Gaps (disclosed)
- The 0.5-day, 5% and 1-in-5 assumptions are ours, haircut heavily from the evidence. A pilot should replace them with LGC's own estimated-vs-actual restoration times, crew arrival times and mutual-aid invoices.
- The VoLL figures are US- or Alberta-based.
- NIBS 4:1 and the FPL figures are [S]. The primary PDFs could not be retrieved.

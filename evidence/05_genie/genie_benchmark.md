# Genie benchmark transcript

Space `01f1f7f89bb514d28b09de0fb296313c` · run 2026-12-15 13:31:10 EST · Conversation API

## Q1. Which 10 assets have the highest risk in the April 2023 ice storm replay, and how many customers do they serve?

**Genie:** You want to see the top 10 assets with the highest risk ranking during the April 2023 ice storm replay, along with details about each asset including the number of customers they serve.

For the **April 2023 ice storm replay** (`REPLAY_2023-04-05`), the 10 highest-risk assets shown are all in the **CRITICAL** tier; LGC assets and customer counts are **synthetic**. Examples include:
- **#1 Terrebonne F01** — **210** customers
- **#2 Line seg 00595** — **23,500** customers
- **#3 Beauharnois F01** — **552** customers
- **#4 Mascouche F03** — **3,596** customers
- **#5 Sainte-Sophie (La Rivière-du-Nord) F04** — **2,380** customers

Across all 10 assets shown, customers served range from **210** to **23,500**, and **9 of the 10** are feeders.

```sql
SELECT
  `risk_rank`,
  `asset_id`,
  `name`,
  `asset_type`,
  `region`,
  `risk_tier`,
  `risk_probability`,
  `customers_served`
FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_asset_risk_scored`
WHERE `scenario` = 'REPLAY_2023-04-05'
  AND `risk_rank` IS NOT NULL
  AND `asset_id` IS NOT NULL
ORDER BY `risk_rank` ASC
LIMIT 10
```

| risk_rank | asset_id | name | asset_type | region | risk_tier | risk_probability | customers_served |
|---|---|---|---|---|---|---|---|
| 1 | LGC-FD-0169-01 | Terrebonne F01 | FEEDER | Saint-Eustache area | CRITICAL | 0.9628607490327328 | 210 |
| 2 | LGC-TL-00595 | Line seg 00595 | TRANSMISSION_LINE_SEGMENT | Saint-Jérôme area | CRITICAL | 0.9588397340417923 | 23500 |
| 3 | LGC-FD-0114-01 | Beauharnois F01 | FEEDER | Vaudreuil area | CRITICAL | 0.9580454845914329 | 552 |
| 4 | LGC-FD-0140-03 | Mascouche F03 | FEEDER | Saint-Eustache area | CRITICAL | 0.9537122004655456 | 3596 |
| 5 | LGC-FD-0156-04 | Sainte-Sophie (La Rivière-du-Nord) F04 | FEEDER | Saint-Eustache area | CRITICAL | 0.951310631444615 | 2380 |
| 6 | LGC-FD-0129-02 | Vaudreuil-Dorion F02 | FEEDER | Vaudreuil area | CRITICAL | 0.9497069222142966 | 447 |
| 7 | LGC-FD-0161-03 | Saint-Lin–Laurentides F03 | FEEDER | Saint-Eustache area | CRITICAL | 0.942771520221637 | 1095 |
| 8 | LGC-FD-0166-01 | Saint-Sauveur (Les Pays-d'en-Haut) F01 | FEEDER | Sainte-Adèle - Saint-Sauveur area | CRITICAL | 0.9403157237633754 | 396 |
| 9 | LGC-FD-0074-03 | Mirabel F03 | FEEDER | Vaudreuil area | CRITICAL | 0.9375173423013262 | 1995 |
| 10 | LGC-FD-0157-02 | Sainte-Thérèse (Thérèse-De Blainville) F02 | FEEDER | Laval area | CRITICAL | 0.9374337332982712 | 3743 |

## Q2. For the April 2023 ice storm replay, how many customers are on critical or high-risk feeders in each region?

**Genie:** You want to see the total number of customers served by feeders that are classified as critical or high risk, broken down by region, for the April 2023 ice storm replay scenario.

For the **REPLAY_2023-04-05** April 2023 ice storm scenario, there are **50 regions** with customers on **critical or high-risk feeders**; LGC assets and customer counts are **synthetic**. Examples include:
- **Saint-Eustache area**: **62,421** customers
- **Mascouche area**: **39,699** customers
- **Laval area**: **27,255** customers
- **Châteauguay - La Prairie area**: **21,704** customers
- **Western Algonquin Park - Lake of Two Rivers**: **20,783** customers
The highest count is in **Saint-Eustache area** and the lowest shown is **Brockville - Prescott** with **342**, indicating a wide regional spread in feeder risk exposure during this replay.

```sql
SELECT `region`, SUM(`customers_served`) AS `customers_on_critical_high_risk_feeders`
FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_asset_risk_scored`
WHERE `scenario` = 'REPLAY_2023-04-05'
  AND `risk_tier` IN ('CRITICAL', 'HIGH')
  AND `asset_type` = 'FEEDER'
  AND `region` IS NOT NULL
GROUP BY `region`
ORDER BY `customers_on_critical_high_risk_feeders` DESC
```

| region | customers_on_critical_high_risk_feeders |
|---|---|
| Saint-Eustache area | 62421 |
| Mascouche area | 39699 |
| Laval area | 27255 |
| Châteauguay - La Prairie area | 21704 |
| Western Algonquin Park - Lake of Two Rivers | 20783 |
| Gatineau | 20196 |
| Valleyfield - Beauharnois area | 17065 |
| Petawawa - Pembroke - Cobden | 15118 |
| Vaudreuil area | 13534 |
| Winchester - Newington | 11972 |
| Bayfield Inlet - Dunchurch | 11318 |
| Lièvre River area | 10599 |
| Sainte-Adèle - Saint-Sauveur area | 10143 |
| Deep River - Whitney - Eastern Algonquin Park | 9944 |
| Morrisburg - Long Sault | 8810 |

## Q3. How did the model's top-10% recall compare with the calendar baseline on each storm in the backtest?

**Genie:** You want to see how the model's top 10% recall compares to the calendar baseline's top 10% recall for each storm event in the backtest, ordered by event date.

In the backtest, the model’s top-10% recall was **higher than the calendar baseline on all 6 storms**. Examples include:
- **2013-12-22 – Toronto ice storm:** model **0.506** vs baseline **0.130** (lift **0.376**)
- **2022-05-21 – Derecho (ON/QC):** model **0.632** vs baseline **0.114** (lift **0.518**)
- **2023-04-05 – Québec ice storm:** model **0.443** vs baseline **0.122** (lift **0.321**)
- **2023-06-03 – Québec wildfires:** model **0.800** vs baseline **0.200** (lift **0.600**)
- **2025-03-30 – Ontario ice storm:** model **0.472** vs baseline **0.143** (lift **0.329**)
The biggest gains were on **Québec wildfires** and **Ontario ice storm day 2**, where recall lift reached **0.600**, while the smallest gain was on the **Québec ice storm** at **0.321**.

```sql
SELECT `event_date`, `event`, `model_top10pct_recall`, `baseline_top10pct_recall`, `model_top10pct_recall` - `baseline_top10pct_recall` AS `recall_lift`
FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_model_backtest`
WHERE `event_date` IS NOT NULL
  AND `model_top10pct_recall` IS NOT NULL
  AND `baseline_top10pct_recall` IS NOT NULL
ORDER BY `event_date`
```

| event_date | event | model_top10pct_recall | baseline_top10pct_recall | recall_lift |
|---|---|---|---|---|
| 2013-12-22 | Toronto ice storm | 0.506 | 0.13 | 0.376 |
| 2022-05-21 | Derecho (ON/QC) | 0.632 | 0.114 | 0.518 |
| 2023-04-05 | Québec ice storm | 0.443 | 0.122 | 0.321 |
| 2023-06-03 | Québec wildfires (peak hotspot day near assets) | 0.8 | 0.2 | 0.6000000000000001 |
| 2025-03-30 | Ontario ice storm (Orillia/Peterborough) | 0.472 | 0.143 | 0.32899999999999996 |
| 2025-03-31 | Ontario ice storm day 2 | 0.8 | 0.2 | 0.6000000000000001 |

## Q4. Which depots would have a line-crew shortfall for critical and high assets in the March 2025 Ontario ice storm replay?

**Genie:** You want to see which depots would have a shortage of line crews compared to the number of critical and high-risk assets during the March 2025 Ontario ice storm replay scenario.

In the **REPLAY_2025-03-30** March 2025 Ontario ice storm replay, **19 depots** show a line-crew shortfall for **critical and high** assets. Some of the largest shortfalls are:
- **Montréal (DEP-02):** **71** short, with **74** critical/high assets and **3** line crews
- **Saint-Timothée (DEP-16):** **71** short, with **73** critical/high assets and **2** line crews
- **Québec (DEP-04):** **57** short, with **59** critical/high assets and **2** line crews
- **Alexandria (DEP-17):** **28** short, with **30** critical/high assets and **2** line crews
- **Brent (DEP-33):** **20** short, with **22** critical/high assets and **2** line crews

Across the 19 depots returned, shortfalls range from **1** to **71**, with only **Kingston** near balance at **1** short.

```sql
WITH `need` AS (
  SELECT `depot_id`, COUNT(*) AS `critical_high_assets`
  FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_asset_risk_scored`
  WHERE `scenario` = 'REPLAY_2025-03-30'
    AND `depot_id` IS NOT NULL
    AND `risk_tier` IN ('CRITICAL', 'HIGH')
  GROUP BY `depot_id`
),
`have` AS (
  SELECT `depot_id`, first(`town`) AS `town`, COUNT(*) AS `line_crews`
  FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_crews`
  WHERE `crew_type` ILIKE '%LINE%'
    AND `depot_id` IS NOT NULL
  GROUP BY `depot_id`
)
SELECT
  `h`.`depot_id`,
  `h`.`town`,
  `h`.`line_crews`,
  COALESCE(`n`.`critical_high_assets`, 0) AS `critical_high_assets`,
  COALESCE(`n`.`critical_high_assets`, 0) - `h`.`line_crews` AS `shortfall`
FROM `have` `h`
LEFT JOIN `need` `n`
  ON `h`.`depot_id` = `n`.`depot_id`
WHERE COALESCE(`n`.`critical_high_assets`, 0) - `h`.`line_crews` > 0
ORDER BY `shortfall` DESC, `h`.`depot_id` ASC
```

| depot_id | town | line_crews | critical_high_assets | shortfall |
|---|---|---|---|---|
| DEP-02 | Montréal | 3 | 74 | 71 |
| DEP-16 | Saint-Timothée | 2 | 73 | 71 |
| DEP-04 | Québec | 2 | 59 | 57 |
| DEP-17 | Alexandria | 2 | 30 | 28 |
| DEP-33 | Brent | 2 | 22 | 20 |
| DEP-15 | Deep River | 2 | 21 | 19 |
| DEP-12 | Winchester | 2 | 18 | 16 |
| DEP-21 | Smiths Falls | 2 | 17 | 15 |
| DEP-32 | Chénéville | 2 | 16 | 14 |
| DEP-03 | Gatineau | 2 | 15 | 13 |
| DEP-18 | Quinte West | 2 | 14 | 12 |
| DEP-35 | Renfrew | 2 | 14 | 12 |
| DEP-23 | Berthierville | 2 | 11 | 9 |
| DEP-25 | Kaladar | 2 | 10 | 8 |
| DEP-13 | Dunchurch | 2 | 9 | 7 |

## Q5. What were the 5 worst simulated outage days by customer-hours, and what were their main causes?

**Genie:** You want to see the top 5 simulated outage days ranked by the total customer-hours of outages, along with the main causes of those outages.

The **5 worst simulated outage days by customer-hours** were **2023-03-17** (6,681,994.7; main causes: **FLOOD, OTHER**), **2026-03-11** (4,035,876.7; **ICE, WIND**), **2021-09-23** (3,694,369.2; **FLOOD, OTHER**), **2016-03-31** (3,155,868.4; **FLOOD, OTHER, ICE**), and **2015-01-04** (2,936,081.8; **ICE**).

Across these 5 worst days, **FLOOD** and **ICE** appear most often, suggesting they were the most common drivers of the largest simulated customer-hour impacts.

```sql
SELECT `obs_date`, `customer_hours`, `causes`
FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_event_day_summary`
WHERE `customer_hours` IS NOT NULL
  AND `obs_date` IS NOT NULL
ORDER BY `customer_hours` DESC, `obs_date` ASC
LIMIT 5
```

| obs_date | customer_hours | causes |
|---|---|---|
| 2023-03-17 | 6681994.7 | ["FLOOD","OTHER"] |
| 2026-03-11 | 4035876.6999999993 | ["ICE","WIND"] |
| 2021-09-23 | 3694369.2 | ["FLOOD","OTHER"] |
| 2016-03-31 | 3155868.4 | ["FLOOD","OTHER","ICE"] |
| 2015-01-04 | 2936081.8000000003 | ["ICE"] |

## Q6. In the LIVE scenario, what are the dominant hazards for assets that are elevated or above, and how many assets fall under each?

**Genie:** You want to see the count of assets by their dominant hazard type for assets that have a risk tier of elevated or higher in the live scenario.

In the **LIVE** scenario, assets rated **ELEVATED** or higher are dominated by **ICE** and **FLOOD** hazards. **ICE** affects **101** assets, while **FLOOD** affects **6** assets; in this result set, **ICE** is by far the main hazard among higher-risk assets.

```sql
SELECT `dominant_hazard`, COUNT(*) AS `asset_count`
FROM `serverless_stable_bm48c2_catalog`.`grid_assurance`.`gold_asset_risk_scored`
WHERE `scenario` = 'LIVE'
  AND `risk_tier` IN ('ELEVATED', 'HIGH', 'CRITICAL')
  AND `dominant_hazard` IS NOT NULL
GROUP BY `dominant_hazard`
ORDER BY `asset_count` DESC, `dominant_hazard`
```

| dominant_hazard | asset_count |
|---|---|
| ICE | 101 |
| FLOOD | 6 |

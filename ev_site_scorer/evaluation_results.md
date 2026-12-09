# Evaluation results

Data is REAL. Generated 2026-12-09 06:59.

## 1. Data and features

Build log:

```
AFDC: 350 rows read, 350 open public EV stations kept
AFDC: 48 stations with DC fast (313 ports), 306 with Level 2 (945 ports)
AFDC: 0 stations without an open date
IDOT: 22550 segments with a count, sampled into 55179 points every 150 m
IDOT: median segment AADT 14,100, max 343,600
Census: 783 tracts with their centre inside Chicago
LEHD: jobs from 2023
Census: population 2,673,107; missing median income in 19 tracts; missing housing share in 3
Census: median tract density 15,533 people/mi2, median multi-unit share 27%
```

782 candidate tracts. Traffic scaled between 5,600 and 215,190 vehicles/day (5th-95th percentile).

Spot check (compare by hand with Google Maps / the AFDC station locator):

| address                            |       tract | busiest road ¼ mi   | AADT    |   chargers 1 mi |   DC 1 mi |   nearest DC mi | 5+ unit homes   | jobs/mi²   |
|:-----------------------------------|------------:|:--------------------|:--------|----------------:|----------:|----------------:|:----------------|:-----------|
| 233 S Wacker Dr                    | 17031839100 | Eisenhower expwy    | 82,500  |             108 |         4 |            0.21 | 99%             | 803,496    |
| 121 N Lasalle St                   | 17031839100 | Lower Wacker Dr     | 25,100  |             140 |         4 |            0.56 | 99%             | 803,496    |
| 1060 W Addison St                  | 17031061100 | Addison St          | 15,200  |              17 |         4 |            0.27 | 57%             | 29,382     |
| 2301 S Dr Martin Luther King Jr Dr | 17031841000 | Stevenson Expwy     | 131,100 |               6 |         0 |            1.81 | 69%             | 7,528      |
| 1901 W Madison St                  | 17031838100 | Damen Ave           | 15,500  |              16 |         0 |            1.03 | 83%             | 50,289     |
| 5700 S Cottage Grove Ave           | 17031836200 | Morgan Dr           | 22,900  |              13 |         0 |            1.69 | 45%             | 81,172     |

## 2-3. Top 10 areas per role (DC fast, open lot) and stability

### Fleet operator

|   rank | label                |   score | why                                       | busiest_road     |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:---------------------|--------:|:------------------------------------------|:-----------------|-------:|---------------:|----------------------:|
|      1 | Census tract 2435.00 |    74.8 | traffic nearby and few competing chargers | Kennedy Expwy    | 242200 |             56 |                   100 |
|      2 | Census tract 7608.01 |    72   | traffic nearby and few competing chargers | Kennedy Expwy    | 197800 |              0 |                   100 |
|      3 | Census tract 2434.00 |    70.5 | traffic nearby and few competing chargers | Kennedy Expwy    | 226300 |             21 |                   100 |
|      4 | Census tract 1602.00 |    68.3 | traffic nearby and few competing chargers | Kennedy Expwy    | 249800 |              2 |                    98 |
|      5 | Census tract 3103.00 |    67   | traffic nearby and few competing chargers | Dan Ryan Expwy   | 219400 |              4 |                    78 |
|      6 | Census tract 1610.00 |    66.3 | traffic nearby and few competing chargers | Kennedy Expwy    | 215000 |              1 |                    64 |
|      7 | Census tract 3102.00 |    66.2 | traffic nearby and few competing chargers | Dan Ryan Expwy   | 254300 |              5 |                    58 |
|      8 | Census tract 8380.00 |    66.2 | traffic nearby and few competing chargers | Eisenhower Expwy | 209600 |              9 |                    63 |
|      9 | Census tract 3406.00 |    65.7 | traffic nearby and few competing chargers | Dan Ryan Expwy   | 312400 |              0 |                    43 |
|     10 | Census tract 8331.00 |    65.4 | traffic nearby and few competing chargers | Eisenhower Expwy | 168000 |             53 |                    44 |

Median stability of the top 10: 71%. Top 10 that stay in at least 70% of runs: 5.

### City / municipality

|   rank | label                |   score | why                                                 | busiest_road     |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:---------------------|--------:|:----------------------------------------------------|:-----------------|-------:|---------------:|----------------------:|
|      1 | Census tract 3206.00 |    72.1 | few competing chargers and need for public charging | Lake Shore Dr    |  91800 |             30 |                   100 |
|      2 | Census tract 3301.02 |    72   | need for public charging and few competing chargers | Lake Shore Dr    | 140200 |             17 |                    99 |
|      3 | Census tract 2435.00 |    71.2 | few competing chargers and need for public charging | Kennedy Expwy    | 242200 |             56 |                    93 |
|      4 | Census tract 3301.01 |    70.9 | few competing chargers and need for public charging | Lake Shore Dr    | 139500 |             10 |                    92 |
|      5 | Census tract 7608.01 |    68.2 | few competing chargers and need for public charging | Kennedy Expwy    | 197800 |              0 |                    68 |
|      6 | Census tract 8331.00 |    67.2 | need for public charging and likely EV ownership    | Eisenhower Expwy | 168000 |             53 |                    59 |
|      7 | Census tract 3301.03 |    66.8 | few competing chargers and need for public charging | State St         |  16000 |             11 |                    49 |
|      8 | Census tract 714.00  |    66.7 | few competing chargers and need for public charging | Lake Shore Dr    | 121800 |              2 |                    49 |
|      9 | Census tract 2434.00 |    66.5 | few competing chargers and need for public charging | Kennedy Expwy    | 226300 |             21 |                    46 |
|     10 | Census tract 818.00  |    66.4 | need for public charging and likely EV ownership    | Ohio St          |  80400 |            123 |                    48 |

Median stability of the top 10: 64%. Top 10 that stay in at least 70% of runs: 4.

### Property owner

|   rank | label                |   score | why                                            | busiest_road     |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:---------------------|--------:|:-----------------------------------------------|:-----------------|-------:|---------------:|----------------------:|
|      1 | Census tract 2435.00 |    78.9 | traffic nearby and likely EV ownership         | Kennedy Expwy    | 242200 |             56 |                   100 |
|      2 | Census tract 8331.00 |    73   | likely EV ownership and traffic nearby         | Eisenhower Expwy | 168000 |             53 |                   100 |
|      3 | Census tract 2801.00 |    72.5 | traffic nearby and likely EV ownership         | Kennedy Expwy    | 248100 |            105 |                   100 |
|      4 | Census tract 3301.02 |    69.6 | daytime activity and likely EV ownership       | Lake Shore Dr    | 140200 |             17 |                    98 |
|      5 | Census tract 7608.01 |    69.5 | traffic nearby and daytime activity            | Kennedy Expwy    | 197800 |              0 |                    85 |
|      6 | Census tract 2434.00 |    67   | traffic nearby and few competing chargers      | Kennedy Expwy    | 226300 |             21 |                    68 |
|      7 | Census tract 3206.00 |    67   | daytime activity and few competing chargers    | Lake Shore Dr    |  91800 |             30 |                    64 |
|      8 | Census tract 3204.00 |    66.8 | likely EV ownership and daytime activity       | Lake Shore Dr    | 104300 |             79 |                    71 |
|      9 | Census tract 3301.01 |    66.7 | likely EV ownership and few competing chargers | Lake Shore Dr    | 139500 |             10 |                    61 |
|     10 | Census tract 2819.00 |    65.9 | traffic nearby and daytime activity            | Kennedy Expwy    | 249300 |             91 |                    55 |

Median stability of the top 10: 78%. Top 10 that stay in at least 70% of runs: 6.

Overlap of top 10 lists: fleet vs city 4, fleet vs property 4, city vs property 7. Different users get different answers, as intended.

## 4. Backtest against a proxy: where new public stations opened from 2024-01-01

145 of 350 current stations opened on or after 2024-01-01 (0 have no open date and are left out).

Hit = a new station opened within 0.5 mile of the tract centre. Rankings use only chargers open before 2024-01-01.

| ranking                    | 20   | 50   |
|:---------------------------|:-----|:-----|
| Model: City / municipality | 40%  | 34%  |
| Model: Fleet operator      | 40%  | 30%  |
| Model: Property owner      | 60%  | 58%  |
| Naive: densest housing     | 75%  | 64%  |
| Naive: fewest chargers     | 5%   | 10%  |
| Naive: highest traffic     | 20%  | 30%  |
| Naive: most jobs           | 100% | 86%  |
| Random (base rate)         | 26%  | 26%  |

Read with care: this proxy shows where the market built next, not whether those stations are used. A ranking that rewards few competing chargers is designed to point at gaps, so it can score lower here and still be right for a city filling gaps.

## 5. Language layers

Request interpretation on 8 test requests (expected values set by hand):

| interpreter   | fields correct   |
|:--------------|:-----------------|
| v2 rules      | 17/24            |

Summaries for the top 5 of each role:

| writer   |   memos |   numbers |   numbers_ok |   flagged |   unsupported_claims |   mean_words |
|:---------|--------:|----------:|-------------:|----------:|---------------------:|-------------:|
| template |      15 |       135 |          135 |         0 |                    0 |          124 |

Set ANTHROPIC_API_KEY to add the Claude rows.

## 6. Speed

Loading the data and computing features for every tract: 2.7s.

Seconds for the tool to rank every Chicago tract and run 300 stability variations: Fleet operator: 0.1s, City / municipality: 0.1s, Property owner: 0.1s. Compare with your own timed manual shortlist (spreadsheet + map) for one role.

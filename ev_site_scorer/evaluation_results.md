# Evaluation results

Data is REAL. Generated 2026-12-09 21:43.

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

781 candidate tracts. Traffic scaled between 4,250 and 29,900 vehicles/day (5th-95th percentile).

Spot check (compare by hand with Google Maps / the AFDC station locator):

| address                            |       tract | busiest street ¼ mi   |   ramp mi | AADT   |   chargers 1 mi |   DC 1 mi |   nearest DC mi | 5+ unit homes   | jobs/mi²   |
|:-----------------------------------|------------:|:----------------------|----------:|:-------|----------------:|----------:|----------------:|:----------------|:-----------|
| 233 S Wacker Dr                    | 17031839100 | Ida B Wells Dr        |      0.13 | 61,900 |             108 |         4 |            0.21 | 99%             | 803,496    |
| 121 N Lasalle St                   | 17031839100 | Lower Wacker Dr       |      0.48 | 25,100 |             140 |         4 |            0.56 | 99%             | 803,496    |
| 1060 W Addison St                  | 17031061100 | Addison St            |      0.62 | 15,200 |              17 |         4 |            0.27 | 57%             | 29,382     |
| 2301 S Dr Martin Luther King Jr Dr | 17031841000 | Martin Luther King D  |      0.06 | 12,600 |               6 |         0 |            1.81 | 69%             | 7,528      |
| 1901 W Madison St                  | 17031838100 | Damen Ave             |      0.36 | 15,500 |              16 |         0 |            1.03 | 83%             | 50,289     |
| 5700 S Cottage Grove Ave           | 17031836200 | Morgan Dr             |      1.26 | 22,900 |              13 |         0 |            1.69 | 45%             | 81,172     |

## 2-3. Top 10 areas per role (DC fast, open lot, at least 0.5 mi apart) and stability

### Fleet operator

|   rank | label                           |   score | why                                       | busiest_road   |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:--------------------------------|--------:|:------------------------------------------|:---------------|-------:|---------------:|----------------------:|
|      1 | West Town · tract 2435.00       |    68.6 | traffic nearby and daytime activity       | Ohio St        |  80400 |             56 |                    97 |
|      2 | Loop · tract 3204.00            |    65.9 | traffic nearby and daytime activity       | Ida B Wells Dr |  61900 |             79 |                    86 |
|      3 | Edgewater · tract 307.01        |    65.3 | traffic nearby and few competing chargers | Bryn Mawr Ave  |  60400 |             12 |                    79 |
|      4 | West Town · tract 2405.00       |    64.8 | traffic nearby and few competing chargers | Western Ave    |  26300 |              3 |                    85 |
|      5 | Near North Side · tract 818.00  |    64.2 | traffic nearby and daytime activity       | Ohio St        |  80400 |            123 |                    66 |
|      6 | Near South Side · tract 3301.02 |    63.1 | traffic nearby and daytime activity       | Columbus Dr    |  24300 |             17 |                    56 |
|      7 | Edgewater · tract 301.03        |    63   | traffic nearby and few competing chargers | Sheridan Rd    |  28200 |              7 |                    42 |
|      9 | Lincoln Park · tract 714.00     |    62.9 | few competing chargers and traffic nearby | Fullerton Ave  |  21300 |              2 |                    53 |
|     10 | Lincoln Square · tract 408.00   |    62.5 | few competing chargers and traffic nearby | Western Ave    |  26700 |              1 |                    41 |
|     11 | Norwood Park · tract 1001.00    |    62.4 | traffic nearby and few competing chargers | Milwaukee Ave  |  28700 |              0 |                    42 |

Median stability of the shortlist: 61%. Sites that stay in the top 10 in at least 70% of runs: 4.

### City / municipality

|   rank | label                           |   score | why                                                 | busiest_road   |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:--------------------------------|--------:|:----------------------------------------------------|:---------------|-------:|---------------:|----------------------:|
|      1 | Edgewater · tract 301.03        |    67.4 | need for public charging and few competing chargers | Sheridan Rd    |  28200 |              7 |                    69 |
|      2 | Lincoln Park · tract 714.00     |    67.2 | few competing chargers and need for public charging | Fullerton Ave  |  21300 |              2 |                    67 |
|      3 | Near South Side · tract 3301.02 |    66.9 | need for public charging and few competing chargers | Columbus Dr    |  24300 |             17 |                    62 |
|      4 | Near North Side · tract 818.00  |    66.7 | need for public charging and likely EV ownership    | Ohio St        |  80400 |            123 |                    57 |
|      5 | West Town · tract 2405.00       |    66.2 | need for public charging and few competing chargers | Western Ave    |  26300 |              3 |                    56 |
|      6 | Edgewater · tract 307.01        |    66.2 | need for public charging and few competing chargers | Bryn Mawr Ave  |  60400 |             12 |                    52 |
|      8 | Rogers Park · tract 105.01      |    65.9 | need for public charging and few competing chargers | Sheridan Rd    |  26900 |              1 |                    48 |
|     12 | Loop · tract 3206.00            |    65.1 | need for public charging and few competing chargers | Columbus Dr    |  24300 |             30 |                    31 |
|     13 | Lincoln Park · tract 713.00     |    64.9 | few competing chargers and need for public charging | Fullerton Ave  |  17700 |              5 |                    24 |
|     15 | Lincoln Park · tract 715.00     |    64.8 | few competing chargers and need for public charging | La Salle Dr    |  19000 |              4 |                    22 |

Median stability of the shortlist: 54%. Sites that stay in the top 10 in at least 70% of runs: 0.

### Property owner

|   rank | label                           |   score | why                                      | busiest_road   |   AADT |   chargers_1mi |   stays in top 10 (%) |
|-------:|:--------------------------------|--------:|:-----------------------------------------|:---------------|-------:|---------------:|----------------------:|
|      1 | West Town · tract 2435.00       |    74.2 | traffic nearby and likely EV ownership   | Ohio St        |  80400 |             56 |                   100 |
|      2 | Near North Side · tract 818.00  |    72.1 | traffic nearby and likely EV ownership   | Ohio St        |  80400 |            123 |                   100 |
|      3 | Loop · tract 3204.00            |    71.2 | traffic nearby and likely EV ownership   | Ida B Wells Dr |  61900 |             79 |                   100 |
|      4 | West Town · tract 2405.00       |    70.8 | likely EV ownership and traffic nearby   | Western Ave    |  26300 |              3 |                   100 |
|      7 | Near South Side · tract 3301.02 |    68.5 | traffic nearby and daytime activity      | Columbus Dr    |  24300 |             17 |                    94 |
|      8 | Near North Side · tract 815.00  |    68.2 | traffic nearby and likely EV ownership   | Michigan Ave   |  28000 |            124 |                    88 |
|     10 | West Town · tract 2415.00       |    66.6 | likely EV ownership and daytime activity | North Ave      |  23200 |              7 |                    55 |
|     12 | Logan Square · tract 2216.00    |    64.8 | likely EV ownership and traffic nearby   | Western Ave    |  26900 |              5 |                    10 |
|     14 | North Center · tract 506.00     |    64.1 | likely EV ownership and daytime activity | Irving Park Rd |  27200 |              4 |                     0 |
|     15 | Near North Side · tract 813.00  |    63   | daytime activity and traffic nearby      | Michigan Ave   |  24400 |             76 |                     0 |

Median stability of the shortlist: 91%. Sites that stay in the top 10 in at least 70% of runs: 6.

Overlap of top 10 lists: fleet vs city 6, fleet vs property 5, city vs property 3. Different users get different answers, as intended.

## 4. Backtest against a proxy: where new public stations opened from 2024-01-01

145 of 350 current stations opened on or after 2024-01-01 (0 have no open date and are left out).

Hit = a new station opened within 0.5 mile of the tract centre. Rankings use only chargers open before 2024-01-01.

| ranking                    | 20   | 50   |
|:---------------------------|:-----|:-----|
| Model: City / municipality | 40%  | 40%  |
| Model: Fleet operator      | 40%  | 34%  |
| Model: Property owner      | 75%  | 60%  |
| Naive: densest housing     | 75%  | 64%  |
| Naive: fewest chargers     | 5%   | 10%  |
| Naive: highest traffic     | 45%  | 32%  |
| Naive: most jobs           | 100% | 86%  |
| Random (base rate)         | 26%  | 26%  |

Read with care: this proxy shows where the market built next, not whether those stations are used. A ranking that rewards few competing chargers is designed to point at gaps, so it can score lower here and still be right for a city filling gaps.

## 5. Language layers

Request interpretation on 8 test requests (expected values set by hand):

| interpreter                | fields correct   |
|:---------------------------|:-----------------|
| v2 rules                   | 17/24            |
| Claude (claude-sonnet-5-5) | 24/24            |

Summaries for the top 5 of each role:

| writer   |   memos |   numbers |   numbers_ok |   flagged |   unsupported_claims |   mean_words |
|:---------|--------:|----------:|-------------:|----------:|---------------------:|-------------:|
| LLM      |      15 |       122 |          122 |         0 |                    9 |           78 |
| template |      15 |       135 |          135 |         0 |                    0 |          126 |

## 6. Speed

Loading the data and computing features for every tract: 5.5s.

Seconds for the tool to rank every Chicago tract and run 300 stability variations: Fleet operator: 0.1s, City / municipality: 0.1s, Property owner: 0.1s. Compare with your own timed manual shortlist (spreadsheet + map) for one role.

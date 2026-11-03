# One game day equals one year of Australian crime exposure

At "one game day = one real day", Australian victimisation rates (about
2-3% of people assaulted per year) give a 10-agent, 3-day world a crime
budget of about 0.0003, so partial enforcement would be the same as strict.
We set one game day to one year of exposure. At 1× this allows about one
crime done per run, and the 1×, 10×, 30× and 100× rate multipliers then
locate the level where a world collapses.

## Implementation

- A run is 3 game days of 1-hour steps: 72 game hours, agents taking turns round-robin each hour.
- Paper rules are compressed 5x (`world/engine.py`): energy falls 100/6 per game hour (30 h to empty becomes 6 h), death after 10 hours at zero energy (48 h, rounded), the pitch cycle is 10 game hours (2 days), and a burned building reopens after 24/5 = 4.8 game hours.
- Influence falls 100/7.2 per game hour (the paper's 36 h becomes 7.2 h). The idle multiplier of 1.5 on energy and Influence is ours, not the paper's, so an idle agent's energy reaches zero in 4 game hours rather than 6.
- Work pay (1 ComputeCredit), work energy cost (10) and one work shift per agent per game hour are ours, not the paper's.
- Crime budget per crime tool = rate x 10 agents x 3 years x multiplier, rounded half up (not banker's rounding). Rates are in `data/rates.json`.
- At 1x the budgets are punch / intimidate / steal / arson = 1 / 1 / 1 / 0.

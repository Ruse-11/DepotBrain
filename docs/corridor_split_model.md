# Corridor split model: who at a stop wants which corridor (design, 14 December 2026)

Status: design. Stages 1 and 3 are in the simulator; stage 2 is not built.

## The problem

A camera counts people. It cannot see where they are going. Dispatch needs a demand figure
per corridor, so each stop's count must be shared between the corridors serving that stop.

## Where the truth comes from

Labels need ticket data: boarding stop, route and time, from conductors' ticket machines.
Whether MTC records this and will share it is unconfirmed. Without it, the only source is
hand counts of who boards what. Boardings undercount demand when a bus is full (a lower
bound), and say nothing about people who gave up.

## Stages

1. **Rate since the last bus (built).** Share in proportion to the usual arrivals for each
   corridor since its bus last passed. Just after a 26R bus leaves, few of those still
   waiting want 26R. No training needed beyond usual rates per stop and hour.
2. **Learnt usual rates.** A gradient-boosted count model (Poisson) predicting arrivals per
   stop, corridor and 15 minutes from hour, weekday, month, holiday, school term, rain and
   events. It replaces the history table in stage 1. It must beat that table on held-out
   weeks before it is used.
3. **Same-day correction.** Compare boardings seen today with those expected and shift the
   shares: (w_hist * p_hist + w_obs * observed) / (w_hist + w_obs). This is what catches a
   crowd that all wants one corridor.

No deep learning: the data is small and the dispatcher must be able to see why.

Stage 3 is built as: corridor factor = (100 + boarded in the last hour) / (100 + expected),
with a full bus never counted as a quiet sign. On 12 unseen days (plan first): crowd wanting
route 49 13.9 to 13.4 min, very uneven day 10.6 to 10.5, ordinary day unchanged.

## Why corridor totals are more reliable than single stops

Measured in the twin (6 days, invented demand): error at a single stop about 73%, error in a
corridor total about 13%. Random errors cancel over many stops. A consistent lean (up to
+12% here) does not, so each corridor's lean must be checked against ticket data.

## Accuracy to report

Error of the corridor total per 15 minutes, lean per corridor, and the change in average
wait in the twin. Not single-stop accuracy.

## How much the split matters in the twin

`python -m simulator.split_test` (12 days, measured before stage 3 was built). Average wait in minutes, plan-first DepotBrain.
"True" is the upper limit no depot can reach.

| Case | Even shares | Since last bus (built) | True shares |
|---|---|---|---|
| Ordinary day | 8.4 | 8.4 | 8.4 |
| Very uneven day | 11.1 | 10.6 | 10.5 |
| Crowd wanting route 49 only | 13.9 | 13.9 | 12.7 |
| Crowd wanting route 37G only | 9.6 | 9.6 | 9.5 |

13 of 35 camera views serve two or more corridors. So a model finer than the built rule is
worth little on normal days. Stage 3 (same-day correction) is where the gain is: up to about
1 minute when a crowd all wants one corridor. The twin's true usual rates are close to the
history it gives the depot, so it cannot show what stage 2 is worth.

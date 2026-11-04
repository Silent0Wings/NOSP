# offline_window

```
# idea 28 offline window sweep (measured cost vectors, no C++ run)
holdout_every=10 (test = id % N == 0), k in [1, 3, 5], W in [1, 2, 3, 5, 8, 10], freeze_k=3, eps_flat=0.005, retention=0.97

### seed 1337: bunny_v1000_r64_seed1337_shells0.4-1-4.nospds
n=3000 pool=2700 test=300; distinct pool winners=96; top winner share=12.8 %; test flat (all-view, full sweep)=31.0 %; median test headroom=1.11 %

### seed 7331: bunny_v1000_r64_seed7331_shells0.4-1-4.nospds
n=3000 pool=2700 test=300; distinct pool winners=96; top winner share=12.8 %; test flat (all-view, full sweep)=31.0 %; median test headroom=1.11 %

### seed 9101: bunny_v1000_r64_seed9101_shells0.4-1-4.nospds
n=3000 pool=2700 test=300; distinct pool winners=96; top winner share=12.8 %; test flat (all-view, full sweep)=31.0 %; median test headroom=1.11 %

## Window sweep (test queries, mean over seeds; percentages)

| k | W | evaluated % | rho>=0.97 non-flat % | non-flat % (worst seed) | rho>=0.97 all-view % | global-top-m non-flat % | stride non-flat % |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 2.0 | 40.6 | 40.6 | 50.0 | 17.9 | 0.0 |
| 1 | 2 | 3.3 | 46.4 | 46.4 | 55.7 | 30.0 | 1.4 |
| 1 | 3 | 4.6 | 50.7 | 50.7 | 60.0 | 38.2 | 4.3 |
| 1 | 5 | 7.2 | 58.0 | 58.0 | 65.7 | 49.3 | 7.7 |
| 1 | 8 | 11.0 | 64.7 | 64.7 | 71.0 | 60.9 | 15.9 |
| 1 | 10 | 13.6 | 68.1 | 68.1 | 74.3 | 68.1 | 22.7 |
| 3 | 1 | 4.3 | 62.3 | 62.3 | 72.0 | 38.2 | 4.3 |
| 3 | 2 | 6.8 | 72.9 | 72.9 | 79.7 | 46.9 | 10.6 |
| 3 | 3 | 9.1 | 78.3 | 78.3 | 83.3 | 53.1 | 13.5 |
| 3 | 5 | 13.3 | 81.6 | 81.6 | 85.7 | 66.7 | 22.7 |
| 3 | 8 | 19.3 | 85.5 | 85.5 | 88.3 | 78.3 | 22.2 |
| 3 | 10 | 23.1 | 90.8 | 90.8 | 92.7 | 82.6 | 16.9 |
| 5 | 1 | 5.9 | 71.0 | 71.0 | 78.7 | 44.9 | 4.3 |
| 5 | 2 | 9.1 | 79.7 | 79.7 | 84.7 | 53.1 | 13.5 |
| 5 | 3 | 12.0 | 83.6 | 83.6 | 87.7 | 62.3 | 15.9 |
| 5 | 5 | 17.1 | 88.9 | 88.9 | 91.3 | 74.9 | 22.2 |
| 5 | 8 | 23.8 | 90.3 | 90.3 | 92.3 | 83.1 | 16.9 |
| 5 | 10 | 28.1 | 94.2 | 94.2 | 95.0 | 87.9 | 38.6 |

## Label-only references (0 evaluations)

| arm | rho>=0.97 non-flat % | rho>=0.97 all-view % |
|---|---|---|
| knn5_direct | 39.6 | 49.7 |
| constant_majority | 2.9 | 24.0 |

## Training-fold leave-one-out, k=3 (freeze input)

| seed | W | train poses | non-flat rho>=0.97 % | all-view rho>=0.97 % | evaluated % |
|---|---|---|---|---|---|
| 1337 | 1 | 2700 | 65.0 | 72.9 | 4.3 |
| 1337 | 2 | 2700 | 72.0 | 78.6 | 6.9 |
| 1337 | 3 | 2700 | 76.0 | 81.8 | 9.3 |
| 1337 | 5 | 2700 | 80.0 | 84.9 | 13.7 |
| 1337 | 8 | 2700 | 85.3 | 88.8 | 19.7 |
| 1337 | 10 | 2700 | 87.1 | 90.2 | 23.6 |
| 7331 | 1 | 2700 | 65.0 | 72.9 | 4.3 |
| 7331 | 2 | 2700 | 72.0 | 78.6 | 6.9 |
| 7331 | 3 | 2700 | 76.0 | 81.8 | 9.3 |
| 7331 | 5 | 2700 | 80.0 | 84.9 | 13.7 |
| 7331 | 8 | 2700 | 85.3 | 88.8 | 19.7 |
| 7331 | 10 | 2700 | 87.1 | 90.2 | 23.6 |
| 9101 | 1 | 2700 | 65.0 | 72.9 | 4.3 |
| 9101 | 2 | 2700 | 72.0 | 78.6 | 6.9 |
| 9101 | 3 | 2700 | 76.0 | 81.8 | 9.3 |
| 9101 | 5 | 2700 | 80.0 | 84.9 | 13.7 |
| 9101 | 8 | 2700 | 85.3 | 88.8 | 19.7 |
| 9101 | 10 | 2700 | 87.1 | 90.2 | 23.6 |
```

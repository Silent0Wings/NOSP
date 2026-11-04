# offline_window

```
# idea 28 offline window sweep (measured cost vectors, no C++ run)
holdout_every=10 (test = id % N == 0), k in [1, 3, 5], W in [1, 2, 3, 5, 8, 10], freeze_k=3, eps_flat=0.005, retention=0.97

### seed 1337: bunny_v1000_r64_seed1337_fixed.nospds
n=1000 pool=900 test=100; distinct pool winners=42; top winner share=23.8 %; test flat (all-view, full sweep)=48.0 %; median test headroom=0.54 %

## Window sweep (test queries, mean over seeds; percentages)

| k | W | evaluated % | rho>=0.97 non-flat % | non-flat % (worst seed) | rho>=0.97 all-view % | global-top-m non-flat % | stride non-flat % |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 2.0 | 42.3 | 42.3 | 61.0 | 36.5 | 0.0 |
| 1 | 2 | 3.3 | 48.1 | 48.1 | 66.0 | 57.7 | 0.0 |
| 1 | 3 | 4.6 | 50.0 | 50.0 | 70.0 | 69.2 | 3.8 |
| 1 | 5 | 7.2 | 61.5 | 61.5 | 78.0 | 84.6 | 9.6 |
| 1 | 8 | 11.1 | 73.1 | 73.1 | 85.0 | 96.2 | 23.1 |
| 1 | 10 | 13.7 | 76.9 | 76.9 | 87.0 | 96.2 | 28.8 |
| 3 | 1 | 3.8 | 69.2 | 69.2 | 84.0 | 59.6 | 0.0 |
| 3 | 2 | 6.0 | 78.8 | 78.8 | 89.0 | 76.9 | 5.8 |
| 3 | 3 | 8.0 | 80.8 | 80.8 | 90.0 | 86.5 | 0.0 |
| 3 | 5 | 11.7 | 88.5 | 88.5 | 94.0 | 96.2 | 23.1 |
| 3 | 8 | 16.9 | 92.3 | 92.3 | 96.0 | 98.1 | 26.9 |
| 3 | 10 | 20.3 | 94.2 | 94.2 | 97.0 | 98.1 | 17.3 |
| 5 | 1 | 5.1 | 82.7 | 82.7 | 91.0 | 75.0 | 15.4 |
| 5 | 2 | 7.8 | 88.5 | 88.5 | 94.0 | 86.5 | 0.0 |
| 5 | 3 | 10.2 | 88.5 | 88.5 | 94.0 | 94.2 | 15.4 |
| 5 | 5 | 14.5 | 96.2 | 96.2 | 98.0 | 96.2 | 9.6 |
| 5 | 8 | 20.3 | 96.2 | 96.2 | 98.0 | 98.1 | 17.3 |
| 5 | 10 | 24.0 | 98.1 | 98.1 | 99.0 | 98.1 | 17.3 |

## Label-only references (0 evaluations)

| arm | rho>=0.97 non-flat % | rho>=0.97 all-view % |
|---|---|---|
| knn5_direct | 46.2 | 66.0 |
| constant_majority | 7.7 | 43.0 |

## Training-fold leave-one-out, k=3 (freeze input)

| seed | W | train poses | non-flat rho>=0.97 % | all-view rho>=0.97 % | evaluated % |
|---|---|---|---|---|---|
| 1337 | 1 | 900 | 76.1 | 85.7 | 3.9 |
| 1337 | 2 | 900 | 83.9 | 90.6 | 6.2 |
| 1337 | 3 | 900 | 86.6 | 92.2 | 8.4 |
| 1337 | 5 | 900 | 90.7 | 94.6 | 12.4 |
| 1337 | 8 | 900 | 94.8 | 96.8 | 17.8 |
| 1337 | 10 | 900 | 96.1 | 97.6 | 21.3 |
```

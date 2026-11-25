# Idea 183 step 1: skip-share check on large statues (a measurement aid: no frame timed, never a result)

Idea 179's check, unchanged, on each mesh: 2048 training views, 1792 anchors, 108 held-out views, seed 1337, trained on CUDA. Shares are triangles NOT drawn, median over the held-out views (lowest to highest view). Wrong pixels are reported only, never a criterion. The saving is a PROJECTION (4.3 microseconds per frame for the field against 0.29 microseconds per thousand triangles drawn, idea 179's quick-run rates).

| mesh | triangles as run (published) | field skips | wrong px | ceiling | stored mask | wrong px | stored mask at the field's wrong px | field at the mask's wrong px | break-even | projected saving per frame | enough? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| armadillo | 345,944 (345,944) | 30.9 % (14.8 to 49.2) | 0.076 % | 41.2 % | 55.9 % | 0.713 % | 52.4 % (k = 2, 0.135 %); 49.7 % (k = 3, 0.050 %) | 46.5 % | 4.3 % | +27 us (+11 to +45; 27 % of about 100 us) | **YES** |
| happy_buddha | 1,087,474 (1,087,716) | 35.1 % (16.4 to 80.0) | 0.080 % | 44.2 % | 66.9 % | 1.598 % | 61.2 % (k = 3, 0.225 %); 58.3 % (k = 6, 0.064 %) | 53.8 % | 1.4 % | +106 us (+47 to +248; 34 % of about 315 us) | **YES** |
| thai_statue | 10,000,000 (10,000,000) | 25.4 % (3.3 to 69.1) | 0.046 % | 36.5 % | 87.1 % | 31.870 % | 59.8 % (k = 32, 0.081 %); 56.0 % (k = 48, 0.023 %) | 75.9 % | 0.1 % | +733 us (+92 to +1998; 25 % of about 2900 us) | **YES** |
| thai_statue_2m5 | 2,479,962 (10,000,000, simplified) | 27.4 % (9.3 to 66.1) | 0.037 % | 37.4 % | 74.0 % | 6.312 % | 57.9 % (k = 12, 0.057 %); 55.9 % (k = 16, 0.026 %) | 56.7 % | 0.6 % | +193 us (+62 to +471; 27 % of about 719 us) | **YES** |
| thai_statue_1m | 1,018,158 (10,000,000, simplified) | 28.6 % (18.0 to 67.7) | 0.054 % | 38.4 % | 68.0 % | 2.031 % | 58.7 % (k = 4, 0.187 %); 56.0 % (k = 8, 0.042 %) | 50.8 % | 1.5 % | +80 us (+49 to +196; 27 % of about 295 us) | **YES** |
| lucy_2m5 | 2,449,662 (28,055,742, simplified) | 25.7 % (9.6 to 73.8) | 0.040 % | 37.7 % | 70.6 % | 8.673 % | 56.3 % (k = 12, 0.077 %); 52.0 % (k = 24, 0.015 %) | 60.2 % | 0.6 % | +178 us (+64 to +520; 25 % of about 710 us) | **YES** |
| lucy_1m | 996,938 (28,055,742, simplified) | 26.5 % (14.4 to 69.1) | 0.066 % | 37.3 % | 63.3 % | 2.623 % | 56.7 % (k = 4, 0.256 %); 52.8 % (k = 8, 0.056 %) | 49.8 % | 1.5 % | +72 us (+37 to +195; 25 % of about 289 us) | **YES** |
| dragon_res1 | 871,414 (871,414) | 30.5 % (11.0 to 53.5) | 0.081 % | 41.4 % | 64.9 % | 1.237 % | 58.5 % (k = 3, 0.115 %); 57.1 % (k = 4, 0.068 %) | 51.5 % | 1.7 % | +73 us (+24 to +131; 29 % of about 253 us) | **YES** |

Stored mask at the field's wrong px: the mask widened to the k nearest stored views, k chosen on the validation views; after the semicolon, where it differs, the first k that is at or below the field's wrong pixels on the held-out views themselves. Field at the mask's wrong px: the field cut per view at the plain mask's wrong pixels (an oracle threshold per view).

| mesh | field model file | field's per-unit table at run time | stored mask file |
|---|---:|---:|---:|
| armadillo | 1.9 MB | 5.5 MB | 1.2 MB |
| happy_buddha | 1.9 MB | 17.4 MB | 3.8 MB |
| thai_statue | 1.9 MB | 160.0 MB | 35.0 MB |
| thai_statue_2m5 | 1.9 MB | 39.7 MB | 8.7 MB |
| thai_statue_1m | 1.9 MB | 16.3 MB | 3.6 MB |
| lucy_2m5 | 1.9 MB | 39.2 MB | 8.6 MB |
| lucy_1m | 1.9 MB | 16.0 MB | 3.5 MB |

The projection says YES on 7 of 7 statue runs (armadillo, happy_buddha, thai_statue, thai_statue_2m5, thai_statue_1m, lucy_2m5, lucy_1m); a projection, no frame was timed.

# 88_scene_type_pooled_control - gate summary (full run)

gate: for every category (architecture, clutter, interior), on idea 85's 8 new meshes of that category and its 24 new single-object meshes (8 each of organic, thin and lowpoly), on the held-out unseen directions (cap_holdout): the median over the category's meshes of pooled median traversal time of idea 75's per-view pick / pooled median traversal time of the default SAH tree, divided by the same median over the single-object meshes, < 1, and the upper end of its 95 % bootstrap CI over meshes < 1. For each of the six types, the median over its 8 meshes of the A/A ratio of two separate copies of the default SAH tree must be within 0.25 % of 1, with a 95 % bootstrap CI over meshes of half-width at most 0.5 %; if any type fails this, the verdict is INCOMPLETE, recorded BLOCKED.

Gate declared before any code or run (plan_scene_type_pooled_control.md section 2).

## The A/A control per type (read first)

Median of the type's meshes' A/A ratios, with a 95 % percentile CI over those meshes. A type fails when its median is more than 0.25 % from 1 or its CI half-width is above 0.5 %.

| type | meshes | median A/A | CI lower | CI upper | half-width | fails | meshes over idea 85's per-mesh rule |
|---|---:|---:|---:|---:|---:|---|---:|
| architecture | 8 | 0.9999 | 0.9989 | 1.0009 | 0.104 % | pass | 0 |
| clutter | 8 | 0.9997 | 0.9987 | 1.0004 | 0.085 % | pass | 0 |
| interior | 8 | 0.9999 | 0.9989 | 1.0007 | 0.089 % | pass | 0 |
| organic | 8 | 0.9997 | 0.9984 | 1.0025 | 0.209 % | pass | 2 |
| thin | 8 | 1.0000 | 0.9995 | 1.0018 | 0.115 % | pass | 1 |
| lowpoly | 8 | 0.9999 | 0.9991 | 1.0001 | 0.052 % | pass | 0 |

The statistic is the category's median time ratio over the single-object meshes' median. Below 1 means the category gains more.

| category | meshes | single-object meshes | median pick/SAH | single-object median | statistic | CI upper | gate |
|---|---:|---:|---:|---:|---:|---:|---|
| architecture | 8 | 24 | 0.9263 | 0.9730 | 0.9520 | 1.0021 | fail |
| clutter | 8 | 24 | 0.9846 | 0.9730 | 1.0119 | 1.0340 | fail |
| interior | 8 | 24 | 0.9546 | 0.9730 | 0.9811 | 1.0080 | fail |

## The same statistic against plain bvh-index (reported, not gated)

This isolates the pick from `bvh-index` itself.

| category | median pick/plain | single-object median | statistic | CI lower | CI upper |
|---|---:|---:|---:|---:|---:|
| architecture | 0.9653 | 0.9958 | 0.9694 | 0.9043 | 0.9892 |
| clutter | 0.9749 | 0.9958 | 0.9791 | 0.8730 | 1.0045 |
| interior | 0.9770 | 0.9958 | 0.9812 | 0.9409 | 1.0001 |

## Median per type (reported, not gated)

| type | meshes | pick/SAH | pick/plain | counted against time, Pearson r |
|---|---:|---:|---:|---:|
| architecture | 8 | 0.9263 | 0.9653 | 0.979 |
| clutter | 8 | 0.9846 | 0.9749 | 0.881 |
| interior | 8 | 0.9546 | 0.9770 | 0.970 |
| organic | 8 | 0.9699 | 0.9970 | 0.923 |
| thin | 8 | 0.9768 | 0.9935 | 0.917 |
| lowpoly | 8 | 0.9767 | 0.9947 | 0.929 |

## Every mesh (reported, not gated)

| mesh | type | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | distinct picked | rejected picks | Pearson r | usable trees MB | picked trees MB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| architecture_20ec027e13e84d74b82949dfe0765736 | architecture | 0.7812 | 0.7878 | 0.7982 | 0.8054 | 0.7950 | 0.9995 | 0.110 % | 2 | 0 | 0.998 | 49.58 | 1.73 |
| architecture_71beaae082a44ee1b86d38ae0bfcb71b | architecture | 0.8370 | 0.8477 | 0.9636 | 0.9751 | 0.7929 | 1.0013 | 0.153 % | 9 | 1 | 0.993 | 127.53 | 10.23 |
| architecture_62609419e7fc4ac78882bc1d1b5b78e9 | architecture | 0.9227 | 0.9257 | 0.9859 | 0.9894 | 0.9171 | 1.0005 | 0.110 % | 7 | 0 | 0.993 | 14.44 | 0.97 |
| architecture_5f76ae90feec49138db773d634f5a8d5 | architecture | 0.9263 | 0.9307 | 0.9765 | 0.9804 | 0.9128 | 0.9986 | 0.245 % | 21 | 0 | 0.959 | 257.99 | 47.12 |
| architecture_845816d6493147fab7a884d74c22c69b | architecture | 0.9264 | 0.9397 | 0.9000 | 0.9144 | 0.9102 | 1.0009 | 0.137 % | 6 | 0 | 0.972 | 43.30 | 1.95 |
| architecture_e5b1cdbc006f45928ed3b3d4b4043304 | architecture | 0.9504 | 0.9591 | 0.9529 | 0.9606 | 0.9144 | 0.9996 | 0.097 % | 9 | 1 | 0.986 | 23.15 | 2.03 |
| architecture_e593681fdc3240a6b30d3153aed9dfe0 | architecture | 0.9822 | 0.9873 | 0.9669 | 0.9719 | 0.9606 | 0.9989 | 0.139 % | 2 | 0 | 0.932 | 20.65 | 0.61 |
| architecture_31ef4e67a388429398846816a0556d7e | architecture | 1.0026 | 1.0039 | 1.0012 | 1.0023 | 0.9989 | 1.0002 | 0.039 % | 2 | 64 | 0.709 | 7.61 | 0.11 |
| clutter_6a7665623afa428a9cbed7e9187cb86d | clutter | 0.6636 | 0.6718 | 0.9747 | 0.9782 | 0.6064 | 1.0004 | 0.103 % | 10 | 1 | 0.999 | 143.24 | 17.26 |
| clutter_ad2698caa032486d80d4484f18f7141c | clutter | 0.8211 | 0.8275 | 0.8199 | 0.8303 | 0.7547 | 0.9994 | 0.153 % | 1 | 0 | 0.997 | 66.95 | 0.57 |
| clutter_1e670d29ab9f4415862722edc3ddd83c | clutter | 0.9411 | 0.9444 | 0.9461 | 0.9500 | 0.9349 | 1.0001 | 0.144 % | 9 | 0 | 0.988 | 48.30 | 5.64 |
| clutter_efda3efcc76648238e71f33fa56fad1e | clutter | 0.9830 | 0.9879 | 0.9971 | 1.0007 | 0.9870 | 0.9979 | 0.274 % | 10 | 57 | 0.847 | 250.21 | 18.67 |
| clutter_a1bd2b1d94794464a8fe66763100fbda | clutter | 0.9862 | 0.9889 | 1.0008 | 1.0022 | 0.9778 | 0.9987 | 0.098 % | 2 | 188 | 0.835 | 50.55 | 1.16 |
| clutter_fa4a3b8dc76a45c2a4688ef6a8e23345 | clutter | 0.9868 | 0.9929 | 0.9751 | 0.9808 | 0.9563 | 0.9990 | 0.086 % | 6 | 0 | 0.866 | 6.88 | 0.35 |
| clutter_8019ed6efcaf4425a7d8db0c3b2be78e | clutter | 1.0045 | 1.0071 | 0.9998 | 1.0020 | 1.0127 | 1.0007 | 0.119 % | 13 | 54 | 0.766 | 257.57 | 29.38 |
| clutter_f5b1e692c073474482962cb4d0b3420f | clutter | 1.0416 | 1.0496 | 0.8660 | 0.8876 | 1.0574 | 1.0000 | 0.124 % | 10 | 0 | 0.896 | 163.59 | 11.94 |
| interior_660b7c0022424891b548547bdd530ac9 | interior | 0.7956 | 0.8148 | 1.0064 | 1.0147 | 0.7581 | 0.9984 | 0.124 % | 2 | 36 | 0.998 | 170.87 | 4.68 |
| interior_8e13a866ee184bed95bb5b59ddee62cd | interior | 0.9103 | 0.9176 | 0.9557 | 0.9593 | 0.8755 | 1.0007 | 0.090 % | 5 | 0 | 0.989 | 73.45 | 3.22 |
| interior_229d686ed3c348808432d9093621eefd | interior | 0.9121 | 0.9279 | 0.9298 | 0.9404 | 0.8786 | 1.0011 | 0.157 % | 5 | 1 | 0.988 | 32.52 | 2.15 |
| interior_0e8bae18369349a69017bdc2d7c26c59 | interior | 0.9482 | 0.9498 | 0.9745 | 0.9763 | 0.9469 | 1.0001 | 0.126 % | 3 | 0 | 0.974 | 61.46 | 1.41 |
| interior_c58a848ec15f4179a6258bac5a922ed1 | interior | 0.9609 | 0.9654 | 0.9795 | 0.9842 | 0.9464 | 1.0005 | 0.208 % | 11 | 0 | 0.956 | 62.68 | 5.52 |
| interior_c2651a434cff49e0a2e41a3828d38a89 | interior | 0.9716 | 0.9764 | 0.9954 | 0.9994 | 0.9625 | 0.9989 | 0.233 % | 8 | 11 | 0.882 | 75.85 | 6.40 |
| interior_f53c680e22044541b7ddcb5f712de4d0 | interior | 0.9773 | 0.9854 | 0.9921 | 0.9947 | 0.9574 | 0.9998 | 0.087 % | 2 | 0 | 0.962 | 5.82 | 0.14 |
| interior_f910a53a1f674b089d01d3b382efc6dc | interior | 1.0357 | 1.0452 | 0.9336 | 0.9499 | 1.0330 | 0.9991 | 0.202 % | 3 | 0 | 0.966 | 184.00 | 4.97 |
| organic_7883f3408919459f9ad03647105bc292 | organic | 0.9342 | 0.9384 | 0.9609 | 0.9670 | 0.9030 | 0.9984 | 0.324 % | 25 | 0 | 0.962 | 37.59 | 8.38 |
| organic_6fb9ded6d2694346abd221051987707f | organic | 0.9373 | 0.9401 | 0.9925 | 0.9948 | 0.9309 | 0.9999 | 0.069 % | 22 | 19 | 0.990 | 30.95 | 6.43 |
| organic_ca3ca69b0fdf496dac1f9a9cfb830c90 | organic | 0.9440 | 0.9492 | 0.9973 | 1.0002 | 0.9329 | 1.0001 | 0.214 % | 4 | 53 | 0.949 | 158.52 | 5.56 |
| organic_7a4b19a56ba04d9eb8687c645bdfaddc | organic | 0.9684 | 0.9702 | 0.9961 | 0.9980 | 0.9669 | 0.9994 | 0.101 % | 14 | 151 | 0.955 | 32.35 | 3.65 |
| organic_296e93b26e944102abf8f547a6fd68e3 | organic | 0.9715 | 0.9747 | 0.9967 | 1.0006 | 0.9673 | 1.0025 | 0.301 % | 40 | 0 | 0.886 | 258.99 | 84.24 |
| organic_b76b73a65ec941588a232e64b311323a | organic | 0.9821 | 0.9864 | 1.0008 | 1.0046 | 0.9741 | 0.9982 | 0.423 % | 9 | 3 | 0.658 | 159.41 | 12.16 |
| organic_1cbaa543782c4a23ba09c5535653065d | organic | 0.9847 | 1.0039 | 1.0281 | 1.0471 | 0.9737 | 1.0115 | 2.501 % | 2 | 0 | 0.185 | 180.51 | 3.32 |
| organic_5b4bf0763aee4e0485003526193bd5fb | organic | 0.9857 | 0.9890 | 0.9979 | 1.0000 | 0.9782 | 0.9991 | 0.132 % | 26 | 32 | 0.898 | 32.69 | 6.58 |
| thin_a37b8b1b0b5a4ca8a84221364055f2bd | thin | 0.9304 | 0.9341 | 0.9974 | 0.9998 | 0.9433 | 0.9994 | 0.241 % | 1 | 194 | 0.985 | 71.33 | 1.27 |
| thin_30a91150d5924ba9bc3789330e6ba9a9 | thin | 0.9602 | 0.9635 | 1.0020 | 1.0052 | 0.9455 | 0.9998 | 0.190 % | 23 | 54 | 0.955 | 59.07 | 15.98 |
| thin_15d9b4775e264e0a8c88eae320d3c60b | thin | 0.9650 | 0.9682 | 0.9884 | 0.9914 | 0.9545 | 1.0018 | 0.319 % | 24 | 5 | 0.901 | 161.69 | 41.26 |
| thin_04692fcaa26d429ebedc2b647dc19507 | thin | 0.9745 | 0.9785 | 0.9851 | 0.9891 | 0.9538 | 0.9999 | 0.223 % | 3 | 0 | 0.933 | 110.53 | 5.10 |
| thin_3f5b5430e2ff490885dc36133ca4dd18 | thin | 0.9791 | 0.9833 | 0.9919 | 0.9962 | 0.9782 | 1.0001 | 0.299 % | 14 | 45 | 0.865 | 70.46 | 12.03 |
| thin_5ee9cee1757041be80ee370e4ae264a3 | thin | 0.9838 | 0.9882 | 0.9954 | 1.0002 | 0.9763 | 1.0043 | 0.448 % | 14 | 21 | 0.706 | 30.09 | 4.08 |
| thin_75243354e58948d2869ced9f019a600a | thin | 0.9899 | 0.9922 | 0.9863 | 0.9889 | 0.9545 | 0.9995 | 0.289 % | 15 | 0 | 0.657 | 151.60 | 23.93 |
| thin_c4809405c7f54c85aa3ed910a8f8b33d | thin | 1.0198 | 1.0245 | 0.9950 | 0.9969 | 1.0308 | 1.0001 | 0.092 % | 11 | 0 | 0.932 | 29.19 | 2.77 |
| lowpoly_da4100e56b114cc6bacb5d4c4b85f188 | lowpoly | 0.8958 | 0.9008 | 0.9929 | 0.9959 | 0.8504 | 0.9991 | 0.175 % | 1 | 55 | 0.990 | 1.76 | 0.02 |
| lowpoly_9275fe90ad264391b819e08274d3d1f4 | lowpoly | 0.9401 | 0.9448 | 0.9751 | 0.9811 | 0.9044 | 1.0001 | 0.099 % | 12 | 4 | 0.994 | 1.11 | 0.13 |
| lowpoly_722cec53a18f40c89c574f92a7864cf2 | lowpoly | 0.9580 | 0.9635 | 0.9875 | 0.9942 | 0.9457 | 0.9991 | 0.277 % | 11 | 50 | 0.945 | 7.49 | 1.01 |
| lowpoly_d5f66e424c1d42f2883037e2bc87b0cc | lowpoly | 0.9708 | 0.9745 | 0.9978 | 0.9990 | 0.9582 | 1.0000 | 0.072 % | 2 | 29 | 0.954 | 4.69 | 0.14 |
| lowpoly_9668b2004b8847b28232eab6d1f22068 | lowpoly | 0.9827 | 0.9855 | 0.9965 | 1.0004 | 0.9824 | 0.9997 | 0.081 % | 14 | 141 | 0.905 | 3.12 | 0.32 |
| lowpoly_1cdc1bd371d44f2ea1659bfdaf4a9593 | lowpoly | 0.9887 | 0.9904 | 0.9976 | 0.9997 | 0.9812 | 1.0003 | 0.066 % | 7 | 154 | 0.913 | 1.90 | 0.12 |
| lowpoly_3de893a0f1504fb2b43c8d8ece0f060e | lowpoly | 0.9957 | 0.9994 | 0.9819 | 0.9857 | 0.9910 | 0.9999 | 0.107 % | 5 | 0 | 0.566 | 12.22 | 0.62 |
| lowpoly_671a58125ac94b628079c62c9149fd66 | lowpoly | 1.0123 | 1.0168 | 0.9997 | 1.0043 | 0.9923 | 0.9999 | 0.061 % | 14 | 8 | 0.715 | 2.78 | 0.30 |

## What this does not say

- A PASS is about the whole method. The plain bvh-index table says how much of it is the pick.
- Category labels come from Objaverse tags and are approximate. All views are exterior.
- Traversal only, one thread, one laptop, 153 prebuilt trees per mesh.
- The three categories share one single-object group, so their comparisons are not independent.
- The control is pooled per type: one biased mesh can hide inside its type's median. Its own figures are shown above.
- Quick runs time one mesh per type with 5 rounds, each type's control rests on that one mesh, and are never a verdict.

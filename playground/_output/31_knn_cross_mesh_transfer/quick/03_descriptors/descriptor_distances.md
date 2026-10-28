# Descriptors

Dims 0..7 of the tool descriptor were checked against `geometry_descriptors.extract_mesh_descriptors` within abs 1e-05 (passed). The 24D vector is the idea-17 8D descriptor plus a 16-bin sorted silhouette signature.

### 1a. Idea-17 8D descriptor (tool output)

| Mesh | aspect_ratio_y | aspect_ratio_z | compactness | pca_lambda_1 | pca_lambda_2 | pca_lambda_3 | log_triangles | density_factor |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| `bunny` | 0.9905 | 0.7759 | 0.3536 | 0.5589 | 0.2700 | 0.1711 | 0.7393 | 1.1524 |
| `elongated_diagonal` | 0.1048 | 1.0000 | 0.0702 | 0.9651 | 0.0174 | 0.0174 | 0.4833 | 0.5670 |
| `high_depth_complexity` | 1.5200 | 1.0000 | 0.3244 | 0.3508 | 0.3508 | 0.2983 | 0.4571 | 0.4956 |
| `curved_torus` | 0.2500 | 1.0000 | 0.1612 | 0.4750 | 0.4750 | 0.0500 | 0.5772 | 0.5631 |
| `ellipsoid_cluster` | 0.5091 | 0.3636 | 0.2154 | 0.6285 | 0.2884 | 0.0831 | 0.5716 | 0.6127 |

### 1b. Silhouette signature (dims 8..23)

| Mesh | min | max | mean |
|:---|---:|---:|---:|
| `bunny` | 0.1765 | 0.2483 | 0.2108 |
| `elongated_diagonal` | 0.0298 | 0.0962 | 0.0725 |
| `high_depth_complexity` | 0.3223 | 0.5264 | 0.4424 |
| `curved_torus` | 0.1284 | 0.2734 | 0.2092 |
| `ellipsoid_cluster` | 0.1367 | 0.2754 | 0.2062 |

### 1c. Pairwise distance (24D, z-scored over the 5 LOMO meshes, Euclidean)

| | `bunny` | `elongated_diagonal` | `high_depth_complexity` | `curved_torus` | `ellipsoid_cluster` |
|:---|---:|---:|---:|---:|---:|
| `bunny` | 0.000 | 7.438 | 8.910 | 4.404 | 3.876 |
| `elongated_diagonal` | 7.438 | 0.000 | 13.685 | 6.121 | 6.022 |
| `high_depth_complexity` | 8.910 | 13.685 | 0.000 | 8.846 | 9.062 |
| `curved_torus` | 4.404 | 6.121 | 8.846 | 0.000 | 3.077 |
| `ellipsoid_cluster` | 3.876 | 6.022 | 9.062 | 3.077 | 0.000 |

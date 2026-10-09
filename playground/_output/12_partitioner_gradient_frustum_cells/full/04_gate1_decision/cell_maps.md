# Cell winner maps

### C_T4_S2_uniform (best for W_ray)

```
W_ray, depth level 0 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||  bruteforce||  bruteforce||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||  bruteforce||  bruteforce||   sah-leaf4|
                          slice 0                                                    slice 1                         

W_ray, depth level 1 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
                          slice 0                                                    slice 1                         

W_ray, depth level 2 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
                          slice 0                                                    slice 1                         

W_ray, depth level 3 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

W_ray, depth level 4 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

W_ray, depth level 5 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|   |  bruteforce||   sah-leaf4||   sah-leaf4||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

W_cull, depth level 0 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf8||   sah-leaf8||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||  sah-leaf16||   sah-leaf4|
  |   sah-leaf8||   sah-leaf8||   sah-leaf8||   sah-leaf8|   |   sah-leaf8||  sah-leaf16||  sah-leaf16||   sah-leaf8|
  |   sah-leaf8||   sah-leaf8||   sah-leaf8||   sah-leaf8|   |   sah-leaf8||  sah-leaf16||  sah-leaf16||  sah-leaf16|
  |   sah-leaf8||   sah-leaf8||   sah-leaf8||   sah-leaf8|   |   sah-leaf8||  sah-leaf16||  sah-leaf16||   sah-leaf8|
                          slice 0                                                    slice 1                         

W_cull, depth level 1 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf8||   sah-leaf8||   sah-leaf4|   |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|
  |  sah-leaf16||   sah-leaf8||   sah-leaf8||  sah-leaf16|   |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf8|
  |  sah-leaf16||  sah-leaf16||  sah-leaf16||  sah-leaf16|   |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|
                          slice 0                                                    slice 1                         

W_cull, depth level 2 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|   |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|
  |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|   |   sah-leaf4||  sah-leaf16||  sah-leaf16||   sah-leaf4|
  |   sah-leaf4||   sah-leaf8||   sah-leaf8||   sah-leaf4|   |   sah-leaf4||   sah-leaf4||   sah-leaf4||   sah-leaf4|
                          slice 0                                                    slice 1                         

W_cull, depth level 3 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

W_cull, depth level 4 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

W_cull, depth level 5 (majority winner per cell; rows = screen rows top to bottom)
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|   |  bruteforce||  sah-leaf16||  sah-leaf16||  bruteforce|
  |  bruteforce||  bruteforce||  bruteforce||  bruteforce|   |  bruteforce||  bruteforce||  bruteforce||  bruteforce|
                          slice 0                                                    slice 1                         

```

### C_T2_S2_log (best for W_cull)

```
W_ray, depth level 0 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_ray, depth level 1 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_ray, depth level 2 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_ray, depth level 3 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_ray, depth level 4 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_ray, depth level 5 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
  |   sah-leaf4||   sah-leaf4|   |   sah-leaf4||   sah-leaf4|
            slice 0                        slice 1           

W_cull, depth level 0 (majority winner per cell; rows = screen rows top to bottom)
  |   sah-leaf8||   sah-leaf8|   |  sah-leaf16||  sah-leaf16|
  |   sah-leaf8||   sah-leaf8|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

W_cull, depth level 1 (majority winner per cell; rows = screen rows top to bottom)
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

W_cull, depth level 2 (majority winner per cell; rows = screen rows top to bottom)
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

W_cull, depth level 3 (majority winner per cell; rows = screen rows top to bottom)
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

W_cull, depth level 4 (majority winner per cell; rows = screen rows top to bottom)
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

W_cull, depth level 5 (majority winner per cell; rows = screen rows top to bottom)
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
  |  sah-leaf16||  sah-leaf16|   |  sah-leaf16||  sah-leaf16|
            slice 0                        slice 1           

```

// Recorded counts of idea 176 (playground/_output/176_ray_scene_shadow_count/count_summary.json, the re-count of
// 2026-11-20). Box tests per ray, per scene size (S10, S40, S160 objects) and sun (1, 2, 3). Counts only, nothing timed.
export const RESULTS = {
 "cases": {
  "S10_sun1": {
   "size": 10,
   "sun": 1,
   "hitShare": 62.09,
   "occluded": 34.7,
   "arms": {
    "sah_default": {
     "box": 29.88,
     "inside": 23.503,
     "top": 6.377,
     "nodes": 14.82,
     "cost": 34.549,
     "tris": 3.891
    },
    "bvh_index": {
     "box": 29.026,
     "inside": 22.65,
     "top": 6.377,
     "nodes": 14.471,
     "cost": 33.018,
     "tris": 3.326
    },
    "best_panel": {
     "box": 29.371,
     "inside": 22.994,
     "top": 6.377,
     "nodes": 14.497,
     "cost": 32.775,
     "tris": 2.837
    },
    "rule75_sun": {
     "box": 28.878,
     "inside": 22.501,
     "top": 6.377,
     "nodes": 14.401,
     "cost": 32.896,
     "tris": 3.349
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.79,
    "bvh_index": 0.37,
    "best_panel": -0.37
   }
  },
  "S10_sun2": {
   "size": 10,
   "sun": 2,
   "hitShare": 60.59,
   "occluded": 34.65,
   "arms": {
    "sah_default": {
     "box": 29.732,
     "inside": 23.381,
     "top": 6.351,
     "nodes": 14.762,
     "cost": 34.441,
     "tris": 3.925
    },
    "bvh_index": {
     "box": 28.892,
     "inside": 22.542,
     "top": 6.351,
     "nodes": 14.424,
     "cost": 32.917,
     "tris": 3.354
    },
    "best_panel": {
     "box": 29.239,
     "inside": 22.888,
     "top": 6.351,
     "nodes": 14.448,
     "cost": 32.64,
     "tris": 2.835
    },
    "rule75_sun": {
     "box": 28.839,
     "inside": 22.488,
     "top": 6.351,
     "nodes": 14.402,
     "cost": 32.876,
     "tris": 3.364
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.55,
    "bvh_index": 0.13,
    "best_panel": -0.72
   }
  },
  "S10_sun3": {
   "size": 10,
   "sun": 3,
   "hitShare": 63.94,
   "occluded": 37.19,
   "arms": {
    "sah_default": {
     "box": 30.925,
     "inside": 24.53,
     "top": 6.396,
     "nodes": 15.385,
     "cost": 35.808,
     "tris": 4.069
    },
    "bvh_index": {
     "box": 30.006,
     "inside": 23.61,
     "top": 6.396,
     "nodes": 15.002,
     "cost": 34.158,
     "tris": 3.46
    },
    "best_panel": {
     "box": 30.424,
     "inside": 24.029,
     "top": 6.396,
     "nodes": 15.07,
     "cost": 33.904,
     "tris": 2.9
    },
    "rule75_sun": {
     "box": 29.711,
     "inside": 23.315,
     "top": 6.396,
     "nodes": 14.853,
     "cost": 33.865,
     "tris": 3.462
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 5.43,
    "bvh_index": 0.86,
    "best_panel": 0.11
   }
  },
  "S40_sun1": {
   "size": 40,
   "sun": 1,
   "hitShare": 61.74,
   "occluded": 35.0,
   "arms": {
    "sah_default": {
     "box": 33.956,
     "inside": 23.791,
     "top": 10.164,
     "nodes": 16.852,
     "cost": 38.734,
     "tris": 3.982
    },
    "bvh_index": {
     "box": 33.1,
     "inside": 22.936,
     "top": 10.164,
     "nodes": 16.495,
     "cost": 37.124,
     "tris": 3.353
    },
    "best_panel": {
     "box": 33.47,
     "inside": 23.306,
     "top": 10.164,
     "nodes": 16.545,
     "cost": 36.865,
     "tris": 2.829
    },
    "rule75_sun": {
     "box": 32.901,
     "inside": 22.737,
     "top": 10.164,
     "nodes": 16.396,
     "cost": 36.94,
     "tris": 3.365
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.63,
    "bvh_index": 0.5,
    "best_panel": -0.2
   }
  },
  "S40_sun2": {
   "size": 40,
   "sun": 2,
   "hitShare": 60.58,
   "occluded": 34.2,
   "arms": {
    "sah_default": {
     "box": 33.453,
     "inside": 23.328,
     "top": 10.125,
     "nodes": 16.586,
     "cost": 38.156,
     "tris": 3.919
    },
    "bvh_index": {
     "box": 32.681,
     "inside": 22.556,
     "top": 10.125,
     "nodes": 16.268,
     "cost": 36.618,
     "tris": 3.28
    },
    "best_panel": {
     "box": 32.974,
     "inside": 22.849,
     "top": 10.125,
     "nodes": 16.279,
     "cost": 36.302,
     "tris": 2.773
    },
    "rule75_sun": {
     "box": 32.472,
     "inside": 22.347,
     "top": 10.125,
     "nodes": 16.165,
     "cost": 36.425,
     "tris": 3.294
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.54,
    "bvh_index": 0.53,
    "best_panel": -0.34
   }
  },
  "S40_sun3": {
   "size": 40,
   "sun": 3,
   "hitShare": 63.68,
   "occluded": 36.08,
   "arms": {
    "sah_default": {
     "box": 34.68,
     "inside": 24.44,
     "top": 10.239,
     "nodes": 17.205,
     "cost": 39.528,
     "tris": 4.041
    },
    "bvh_index": {
     "box": 33.801,
     "inside": 23.561,
     "top": 10.239,
     "nodes": 16.831,
     "cost": 37.838,
     "tris": 3.364
    },
    "best_panel": {
     "box": 34.219,
     "inside": 23.98,
     "top": 10.239,
     "nodes": 16.91,
     "cost": 37.624,
     "tris": 2.838
    },
    "rule75_sun": {
     "box": 33.644,
     "inside": 23.405,
     "top": 10.239,
     "nodes": 16.755,
     "cost": 37.695,
     "tris": 3.375
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.64,
    "bvh_index": 0.38,
    "best_panel": -0.19
   }
  },
  "S160_sun1": {
   "size": 160,
   "sun": 1,
   "hitShare": 62.01,
   "occluded": 34.45,
   "arms": {
    "sah_default": {
     "box": 37.942,
     "inside": 23.828,
     "top": 14.114,
     "nodes": 18.853,
     "cost": 42.642,
     "tris": 3.917
    },
    "bvh_index": {
     "box": 37.062,
     "inside": 22.948,
     "top": 14.114,
     "nodes": 18.483,
     "cost": 41.016,
     "tris": 3.295
    },
    "best_panel": {
     "box": 37.397,
     "inside": 23.283,
     "top": 14.114,
     "nodes": 18.521,
     "cost": 40.75,
     "tris": 2.794
    },
    "rule75_sun": {
     "box": 36.879,
     "inside": 22.765,
     "top": 14.114,
     "nodes": 18.392,
     "cost": 40.837,
     "tris": 3.299
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.23,
    "bvh_index": 0.44,
    "best_panel": -0.21
   }
  },
  "S160_sun2": {
   "size": 160,
   "sun": 2,
   "hitShare": 60.83,
   "occluded": 34.29,
   "arms": {
    "sah_default": {
     "box": 37.556,
     "inside": 23.511,
     "top": 14.045,
     "nodes": 18.662,
     "cost": 42.254,
     "tris": 3.916
    },
    "bvh_index": {
     "box": 36.676,
     "inside": 22.631,
     "top": 14.045,
     "nodes": 18.286,
     "cost": 40.565,
     "tris": 3.241
    },
    "best_panel": {
     "box": 37.007,
     "inside": 22.962,
     "top": 14.045,
     "nodes": 18.324,
     "cost": 40.31,
     "tris": 2.752
    },
    "rule75_sun": {
     "box": 36.485,
     "inside": 22.44,
     "top": 14.045,
     "nodes": 18.192,
     "cost": 40.389,
     "tris": 3.254
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.41,
    "bvh_index": 0.43,
    "best_panel": -0.2
   }
  },
  "S160_sun3": {
   "size": 160,
   "sun": 3,
   "hitShare": 64.26,
   "occluded": 36.07,
   "arms": {
    "sah_default": {
     "box": 38.699,
     "inside": 24.475,
     "top": 14.224,
     "nodes": 19.23,
     "cost": 43.44,
     "tris": 3.951
    },
    "bvh_index": {
     "box": 37.788,
     "inside": 23.564,
     "top": 14.224,
     "nodes": 18.823,
     "cost": 41.697,
     "tris": 3.257
    },
    "best_panel": {
     "box": 38.239,
     "inside": 24.015,
     "top": 14.224,
     "nodes": 18.933,
     "cost": 41.518,
     "tris": 2.732
    },
    "rule75_sun": {
     "box": 37.614,
     "inside": 23.39,
     "top": 14.224,
     "nodes": 18.736,
     "cost": 41.531,
     "tris": 3.264
    }
   },
   "strongest": "best_panel",
   "gain": {
    "sah_default": 4.4,
    "bvh_index": 0.4,
    "best_panel": -0.03
   }
  }
 },
 "pooled": {
  "gainTotal": {
   "sah_default": 4.61,
   "bvh_index": 0.45,
   "best_panel": -0.23
  },
  "gainInside": {
   "sah_default": 6.25,
   "bvh_index": 0.62,
   "best_panel": -0.32
  },
  "range": {
   "sah_default": [
    4.53,
    4.69
   ],
   "bvh_index": [
    0.41,
    0.48
   ],
   "best_panel": [
    -0.29,
    -0.17
   ]
  }
 }
};

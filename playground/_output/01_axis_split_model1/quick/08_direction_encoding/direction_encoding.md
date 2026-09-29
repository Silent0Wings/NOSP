# direction_encoding

```
dataset=C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v40_r16_seed1337_shells0.4-0.6-1-2-4-8.nospds records=240 strategy=interleaved train/val/test=192/24/24
encoding=direction+log_dist+rot6d (dim=10) fourier_bands=6 hidden_width=128 depth=4
seed=1337 epochs=3 best_epoch=1 best_val_loss=1.2479 axis_accuracy=0.5000 offset_mae=0.1877 final_train_acc=0.6667 oracle_best_test_acc=0.5000@epoch1
seed=2024 epochs=3 best_epoch=1 best_val_loss=1.1133 axis_accuracy=0.3333 offset_mae=0.1584 final_train_acc=0.6406 oracle_best_test_acc=0.3750@epoch2

SUMMARY (direction+log_dist+rot6d encoding, interleaved, hard CE + SmoothL1):
  axis accuracy  0.4167 +- 0.0833 (min 0.3333, max 0.5000)
  offset MAE     0.1730 +- 0.0147 (min 0.1584, max 0.1877)
```

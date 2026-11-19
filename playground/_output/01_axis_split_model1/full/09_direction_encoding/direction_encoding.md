# direction_encoding

```
dataset=C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\bunny_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds records=6000 strategy=interleaved train/val/test=4800/600/600
encoding=direction+log_dist+rot6d (dim=10) fourier_bands=6 hidden_width=128 depth=4
seed=1337 epochs=24 best_epoch=4 best_val_loss=0.6759 axis_accuracy=0.6750 offset_mae=0.1157 final_train_acc=0.9890 oracle_best_test_acc=0.7000@epoch20
seed=2024 epochs=24 best_epoch=4 best_val_loss=0.7141 axis_accuracy=0.6800 offset_mae=0.1202 final_train_acc=0.9869 oracle_best_test_acc=0.7283@epoch10
seed=7 epochs=24 best_epoch=4 best_val_loss=0.6361 axis_accuracy=0.7150 offset_mae=0.1181 final_train_acc=0.9852 oracle_best_test_acc=0.7317@epoch11

SUMMARY (direction+log_dist+rot6d encoding, interleaved, hard CE + SmoothL1):
  axis accuracy  0.6900 +- 0.0178 (min 0.6750, max 0.7150)
  offset MAE     0.1180 +- 0.0018 (min 0.1157, max 0.1202)
```

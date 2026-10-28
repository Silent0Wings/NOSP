# direction_encoding

```
dataset=C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds records=6000 strategy=interleaved train/val/test=4800/600/600
encoding=direction+log_dist+rot6d (dim=10) fourier_bands=6 hidden_width=128 depth=4
seed=1337 epochs=100 best_epoch=92 best_val_loss=0.0020 axis_accuracy=1.0000 offset_mae=0.0508 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=2024 epochs=75 best_epoch=55 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0547 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=7 epochs=80 best_epoch=60 best_val_loss=0.0022 axis_accuracy=1.0000 offset_mae=0.0554 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=11 epochs=87 best_epoch=67 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0528 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=23 epochs=69 best_epoch=49 best_val_loss=0.0022 axis_accuracy=1.0000 offset_mae=0.0540 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=42 epochs=100 best_epoch=84 best_val_loss=0.0020 axis_accuracy=1.0000 offset_mae=0.0538 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=99 epochs=100 best_epoch=96 best_val_loss=0.0019 axis_accuracy=1.0000 offset_mae=0.0544 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=314 epochs=86 best_epoch=66 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0527 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1

SUMMARY (direction+log_dist+rot6d encoding, interleaved, hard CE + SmoothL1):
  axis accuracy  1.0000 +- 0.0000 (min 1.0000, max 1.0000)
  offset MAE     0.0536 +- 0.0014 (min 0.0508, max 0.0554)
```

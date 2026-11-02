# direction_encoding

```
dataset=C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds records=6000 strategy=interleaved train/val/test=4800/600/600
encoding=direction+log_dist+rot6d (dim=10) fourier_bands=6 hidden_width=128 depth=4
seed=101 epochs=41 best_epoch=21 best_val_loss=0.0023 axis_accuracy=1.0000 offset_mae=0.0560 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=202 epochs=100 best_epoch=86 best_val_loss=0.0020 axis_accuracy=1.0000 offset_mae=0.0530 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=303 epochs=66 best_epoch=46 best_val_loss=0.0022 axis_accuracy=1.0000 offset_mae=0.0564 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=404 epochs=88 best_epoch=68 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0556 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=505 epochs=47 best_epoch=27 best_val_loss=0.0023 axis_accuracy=1.0000 offset_mae=0.0563 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=606 epochs=92 best_epoch=72 best_val_loss=0.0022 axis_accuracy=1.0000 offset_mae=0.0561 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=808 epochs=82 best_epoch=62 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0532 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=909 epochs=67 best_epoch=47 best_val_loss=0.0023 axis_accuracy=1.0000 offset_mae=0.0543 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1

SUMMARY (direction+log_dist+rot6d encoding, interleaved, hard CE + SmoothL1):
  axis accuracy  1.0000 +- 0.0000 (min 1.0000, max 1.0000)
  offset MAE     0.0551 +- 0.0013 (min 0.0530, max 0.0564)
```

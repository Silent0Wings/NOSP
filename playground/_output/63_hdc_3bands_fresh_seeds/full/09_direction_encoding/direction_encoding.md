# direction_encoding

```
dataset=C:\Users\Gica\Github_Clones\NOSP-\playground\_cache\datasets\hdc_v1000_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds records=6000 strategy=interleaved train/val/test=4800/600/600
encoding=direction+log_dist+rot6d (dim=10) fourier_bands=6 hidden_width=128 depth=4
seed=1101 epochs=100 best_epoch=91 best_val_loss=0.0020 axis_accuracy=1.0000 offset_mae=0.0524 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1202 epochs=69 best_epoch=49 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0535 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1303 epochs=90 best_epoch=70 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0533 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1404 epochs=56 best_epoch=36 best_val_loss=0.0023 axis_accuracy=1.0000 offset_mae=0.0564 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1505 epochs=100 best_epoch=92 best_val_loss=0.0020 axis_accuracy=1.0000 offset_mae=0.0517 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1606 epochs=40 best_epoch=20 best_val_loss=0.0024 axis_accuracy=1.0000 offset_mae=0.0563 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1707 epochs=65 best_epoch=45 best_val_loss=0.0023 axis_accuracy=1.0000 offset_mae=0.0563 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1
seed=1808 epochs=90 best_epoch=70 best_val_loss=0.0021 axis_accuracy=1.0000 offset_mae=0.0541 final_train_acc=1.0000 oracle_best_test_acc=1.0000@epoch1

SUMMARY (direction+log_dist+rot6d encoding, interleaved, hard CE + SmoothL1):
  axis accuracy  1.0000 +- 0.0000 (min 1.0000, max 1.0000)
  offset MAE     0.0542 +- 0.0017 (min 0.0517, max 0.0564)
```

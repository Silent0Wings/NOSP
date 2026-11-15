#!/usr/bin/env bash
# usage: timed_gpu.sh LOGNAME CMD... : 50-minute cooldown after the last heavy run (owner 2026-11-14: thermal throttling;
# every ~2 h of work needs 50 min idle), then the GPU-aware quiet watcher up to 4 tries, then CMD through cmd.exe
SP=/c/Users/Gica/AppData/Local/Temp/claude/102accb9a714f945/ee711c67-63be-4980-a173-79cb51cd70d4/scratchpad
L=$SP/$1.log; shift; cd /c/Users/Gica/Github_Clones/NOSP-
last=$(ls -t $SP/*.log 2>/dev/null | grep -v "/$(basename $L)$" | head -1)
if [ -n "$last" ]; then
  until_ts=$(( $(stat -c %Y "$last") + 3000 ))
  : > $L; echo "cooldown: last heavy log $(basename $last), idle until $(date -d @$until_ts +%H:%M)" >> $L
  # Owner 2026-11-14: a GPU below 47 C ends the cooldown early (CPU temperature is not readable on this machine). The
  # temperature is read only in this idle time, once at its start and then every 10 minutes (never during a run).
  next_check=0
  while [ $(date +%s) -lt $until_ts ]; do
    if [ $(date +%s) -ge $next_check ]; then
      gt=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null | tr -d '\r ' | head -1)
      echo "cooldown temperature check $(date +%H:%M): GPU ${gt:-?} C" >> $L
      if [ -n "$gt" ] && [ "$gt" -lt 47 ] 2>/dev/null; then echo "cooldown cut short: GPU $gt C is below 47 C (owner rule) $(date +%H:%M)" >> $L; break; fi
      next_check=$(( $(date +%s) + 600 ))
    fi
    sleep 30
  done
  echo "cooldown done $(date +%s)" >> $L
else : > $L; fi
date +%s > ${L%.log}.start
quiet=0
for i in 1 2 3 4; do
  echo "watcher try $i" >> $L
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w $SP/watch_quiet_gpu.ps1)" -Need 6 -Threshold 1.5 -LimitMinutes 15 >> $L 2>&1
  if [ $? -eq 0 ]; then quiet=1; break; fi
done
[ $quiet = 1 ] && echo "QUIETSTART $(date +%s)" >> $L || echo "NOQUIET: watcher limit reached 4 times; running anyway (goal rule) $(date +%s)" >> $L
cmd.exe //c "$*" >> $L 2>&1
echo "EXIT $?" >> $L

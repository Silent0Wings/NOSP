#!/usr/bin/env bash
# Silent watcher: writes heartbeats to heartbeat.txt only, and never queries the GPU (owner 2026-11-14: temperature checks only in
# the idle time, so nothing interrupts the capture). It exits (and so wakes the session) only on: the run named $1 ending (its EXIT
# line), a Traceback/StepFailed, a stall (the run log has not grown for 60 minutes after QUIETSTART), or the chain's done marker.
S=/c/Users/Gica/AppData/Local/Temp/claude/102accb9a714f945/ee711c67-63be-4980-a173-79cb51cd70d4/scratchpad
H=$S/heartbeat.txt
LOGS="${1:-r102 r104}"
start=$(date +%s); i=0
echo "watch_c start $(date +%H:%M:%S) logs=$LOGS" >> $H
while true; do
  [ -f $S/retime.done ] && { echo "ALLDONE $(date +%H:%M)"; exit 0; }
  for r in $LOGS; do
    L=$S/$r.log; [ -f $L ] || continue
    if tr -d '\000' < $L | grep -aqE "Traceback|StepFailed"; then echo "ERROR in $r.log $(date +%H:%M)"; tr -d '\000' < $L | grep -aE "Traceback|StepFailed|rror" | tail -3; exit 3; fi
    if tr -d '\000' < $L | grep -aq "^EXIT"; then
      if [ "$r" = "$1" ]; then echo "$r ended $(date +%H:%M)"; tr -d '\000' < $L | grep -aE "VERDICT|run_measured|pooled" | tail -6 | cut -c1-200; exit 0; fi
    fi
  done
  i=$((i+1))
  if [ $((i % 20)) -eq 0 ]; then
    echo "$(date +%H:%M) elapsed=$(( ($(date +%s)-start)/60 ))min" >> $H
    # stall: inside a run (QUIETSTART seen, no EXIT yet) and the log has not changed for 60 minutes
    for r in $LOGS; do L=$S/$r.log; [ -f $L ] || continue
      if tr -d '\000' < $L | grep -aq QUIETSTART && ! tr -d '\000' < $L | grep -aq "^EXIT"; then
        age=$(( $(date +%s) - $(stat -c %Y $L) ))
        if [ $age -ge 3600 ]; then echo "STALL: $r.log unchanged for $((age/60)) min inside the run $(date +%H:%M)"; exit 5; fi
      fi
    done
  fi
  sleep 30
done

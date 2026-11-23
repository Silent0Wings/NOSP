#!/usr/bin/env bash
# Build the five reports and the full book, one after another, each under a time limit with a stall watch
# (owner: every build gets a timer). Run from this folder:  bash build_reports.sh [report names...]
# Writes NOSP_report_<name>.pdf next to NOSP_ideas_book.pdf.
cd "$(dirname "$0")"
names="${*:-method setup winners app losing}"
for n in $names; do
  out="_build_report_$n"; mkdir -p "$out"
  timeout 900 latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir="$out" "report_$n.tex" > "$out/latexmk_out.txt" 2>&1 &
  pid=$!; last=0; still=0
  while kill -0 $pid 2>/dev/null; do
    sleep 20
    sz=$(stat -c %s "$out/report_$n.log" 2>/dev/null || echo 0)
    if [ "$sz" = "$last" ]; then still=$((still+20)); else still=0; last=$sz; fi
    if [ $still -ge 240 ]; then echo "$n: STALL, no log growth for 240 s"; taskkill //F //IM pdflatex.exe >/dev/null 2>&1; kill $pid 2>/dev/null; break; fi
  done
  wait $pid; rc=$?
  pages=$(grep -o "report_$n.pdf ([0-9]* pages" "$out/report_$n.log" | tail -1)
  err=$(grep -c "^!" "$out/report_$n.log")
  undef=$(grep -cE "Reference .* undefined|Citation .* undefined" "$out/report_$n.log")
  echo "$n: exit $rc, $pages, errors $err, undefined $undef"
  [ -f "$out/report_$n.pdf" ] && cp "$out/report_$n.pdf" "NOSP_report_$n.pdf"
done

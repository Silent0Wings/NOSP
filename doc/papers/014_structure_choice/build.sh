#!/usr/bin/env bash
# Build paper.pdf (run from any folder, with Git Bash). Figures: python scripts/make_figures.py
cd "$(dirname "$0")" || exit 1
mkdir -p _build
cp structure_choice.bib _build/   # bibtex runs inside _build and does not look in the parent folder
timeout 300 latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=_build paper.tex > _build/latexmk_out.txt 2>&1
rc=$?
# a first run from a clean folder can stop at bibtex before the citations are written: run once more
if [ $rc -ne 0 ]; then timeout 300 latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=_build paper.tex > _build/latexmk_out.txt 2>&1; rc=$?; fi
pages=$(grep -o "paper.pdf ([0-9]* pages" _build/paper.log | tail -1)
echo "exit $rc, $pages, errors $(grep -c '^!' _build/paper.log), undefined $(grep -c 'undefined' _build/paper.log), bibtex warnings $(grep -c 'Warning--' _build/paper.blg), overfull $(grep -c 'Overfull' _build/paper.log)"
[ $rc -eq 0 ] && cp _build/paper.pdf structure_choice_paper.pdf

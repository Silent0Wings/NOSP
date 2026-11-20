#!/usr/bin/env bash
# Idea 172: untimed drawn-pixels check of winners 149 (v3), 160 (v2) and 165 (onion, 4 anchors, 4-degree zone).
# One mesh per tier, seed 1337 networks of idea 149 (read only), first 2 held views x 64 frames = 128 frames per arm.
# No timing: the tool's drawn_pixels_check mode reads pixels back only. Never a gate.
set -u
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
TOOL="$REPO/build-variants/x172/bin/nosp_x172_onscreen_checks.exe"
OUT="$REPO/playground/_output/172_onscreen_checks"
S149="$REPO/playground/_output/149_gpu_resident_visibility/full"
mkdir -p "$OUT"
declare -A RIG UNIT
RIG[T100k_1]="1.04999995,0.5,0.490914166"; UNIT[T100k_1]="3.79344463"
RIG[T250k_1]="1.04999995,0.5,0.832540572"; UNIT[T250k_1]="4.29804564"
RIG[T500k_1]="2.1500001,0.5,1.60000002";  UNIT[T500k_1]="8.19267368"
for MESH in T100k_1 T250k_1 T500k_1; do
  POSES="$REPO/playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/$MESH/poses.csv"
  ROWS="$S149/03_labels/$MESH/held_rows.txt"
  OBJ="$REPO/playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/$MESH.obj"
  WEIGHTS="$(cygpath -m "$S149/05_export/$MESH/seed1337_all.x149net")"  # the tool reads a Windows path inside --arm
  COMMON=(--mode drawn_pixels_check --mesh "$OBJ" --max-group 64 --poses "$POSES" --rows "$ROWS"
          --rig "${RIG[$MESH]}" --unit "${UNIT[$MESH]}" --width 1024 --height 1024 --hiz-base 512 --hiz-levels 4
          --views 2 --path-frames 64 --path-amp 4.0 --label "$MESH")
  "$TOOL" "${COMMON[@]}" --zone-deg 2.0 --arm "v3=v3:$WEIGHTS" --out "$OUT/${MESH}_v3" || echo "FAILED v3 $MESH"
  "$TOOL" "${COMMON[@]}" --zone-deg 2.0 --arm "v2=v2:$WEIGHTS" --out "$OUT/${MESH}_v2" || echo "FAILED v2 $MESH"
  "$TOOL" "${COMMON[@]}" --anchors 4 --zone-deg 4.0 --search linear --store ring --protocol view \
          --arm "onion4=onion:$WEIGHTS" --out "$OUT/${MESH}_onion4" || echo "FAILED onion4 $MESH"
done

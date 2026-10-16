# split-family-registry parity (HTP E), written 2026-10-16

The `split-family-registry` entry was ticked with this report named as its HTP E artifact, but the file was never written (found by the classified reference checker, `reference-integrity-defect-fix`). This report records exactly what is measured today.

Command: `build/tests/nosp_split_family_tests.exe` (CTest `split_family_registry`), exit 0:

```
Running split-family-registry tests...
test_ids_frozen: registry IDs 0..4 and contracts verified (PASS)
test_candidate_count_fixed: fixed candidate counts across 48 poses (PASS)
test_single_scorer_enforced: pure geometric candidate generation contract verified (PASS)
test_degenerate_is_inf_and_counted: degenerate candidates mapped to +inf and tallied (PASS)
test_parity_bit_identical_to_legacy: 100% bit-identity across 16 bunny poses (PASS)
test_nospfam_read_write_parity: round-trip write/read and CRC corruption rejection (PASS)
test_pca_frame_computation: cyclic Jacobi eigensolver and orthonormality verified (PASS)
Total checks: 24166, Failures: 0
```

What this proves: registry ids 0..4 frozen; candidate counts fixed over 48 poses; degenerate candidates are +inf and counted; the axis and view-depth families are **bit-identical to the legacy vectors on 16 bunny poses**; the .nospfam sidecar round-trips and rejects a corrupted CRC; the PCA frame is orthonormal.

What it does NOT prove: the entry's HTP G and Done-when say bit-identical "on the bunny + both contrasting meshes" / "on all three meshes". The test covers the bunny only; no contrasting-mesh parity run exists. Filed as `split-family-registry-three-mesh-parity-unevidenced` in `.ignore/todo/todo.md`.

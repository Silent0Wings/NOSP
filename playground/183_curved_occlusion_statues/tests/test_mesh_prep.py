"""Idea 183: the PLY reader, the OBJ writer and the vertex clustering on tiny synthetic meshes (no download is read)."""
import gzip
import io
import struct
import tarfile

import numpy as np
import pytest

import mesh_prep as MP

V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], np.float64)
F = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], np.int64)


def ascii_ply() -> bytes:
    head = ("ply\nformat ascii 1.0\nelement vertex 4\nproperty float x\nproperty float y\nproperty float z\n"
            "property float confidence\nelement face 4\nproperty list uchar int vertex_indices\nend_header\n")
    body = "".join(f"{x} {y} {z} 0.5\n" for x, y, z in V) + "".join(f"3 {a} {b} {c}\n" for a, b, c in F)
    return (head + body).encode("ascii")


def binary_ply(big: bool, face_extra: bool = False) -> bytes:
    e = ">" if big else "<"
    head = (f"ply\nformat binary_{'big' if big else 'little'}_endian 1.0\nelement vertex 4\nproperty float x\n"
            "property float y\nproperty float z\nelement face 4\n"
            + ("property uchar intensity\n" if face_extra else "")
            + "property list uchar int vertex_indices\nend_header\n").encode("ascii")
    body = b"".join(struct.pack(e + "fff", *row) for row in V)
    for a, b, c in F:
        body += (struct.pack("B", 7) if face_extra else b"") + struct.pack(e + "Biii", 3, a, b, c)
    return head + body


@pytest.mark.parametrize("data", [ascii_ply(), binary_ply(True), binary_ply(False), binary_ply(True, True)])
def test_read_ply_all_forms(data):
    v, f = MP.read_ply(data)
    assert np.allclose(v, V) and (f == F).all()


def test_read_ply_refuses_a_quad_and_a_bad_index():
    with pytest.raises(ValueError):
        MP.read_ply(ascii_ply().replace(b"3 1 2 3\n", b"4 1 2 3 0\n"))
    with pytest.raises(ValueError):
        MP.read_ply(ascii_ply().replace(b"3 1 2 3\n", b"3 1 2 9\n"))
    with pytest.raises(ValueError):
        MP.parse_ply_header(b"not a ply")


def test_weld_collapse_repeat_compact():
    v = np.vstack([V, V[1:2]])                       # vertex 4 repeats vertex 1
    f = np.array([[0, 2, 4], [0, 1, 3], [1, 4, 3]])  # the last one collapses after the weld
    v2, f2, merged = MP.weld(v, f)
    assert merged == 1 and len(v2) == 4
    assert len(MP.drop_collapsed(f2)) == 2
    rep = np.array([[0, 1, 2], [1, 2, 0], [2, 1, 0], [0, 1, 3]])     # a rotation is a repeat; the mirror is kept
    assert MP.drop_repeated(rep).tolist() == [[0, 1, 2], [2, 1, 0], [0, 1, 3]]
    v3, f3 = MP.compact(np.vstack([V, [[9, 9, 9]]]), F)
    assert len(v3) == 4 and (f3 == F).all()


def grid_mesh(n: int):
    xs, ys = np.meshgrid(np.arange(n + 1.0), np.arange(n + 1.0), indexing="ij")
    v = np.stack([xs.ravel(), ys.ravel(), np.zeros(xs.size)], axis=1)

    def idx(i, j):
        return i * (n + 1) + j

    f = [[idx(i, j), idx(i + 1, j), idx(i + 1, j + 1)] for i in range(n) for j in range(n)]
    f += [[idx(i, j), idx(i + 1, j + 1), idx(i, j + 1)] for i in range(n) for j in range(n)]
    return v, np.asarray(f, np.int64)


def area(v, f):
    a, b = v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    return 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()


def test_cluster_reduces_and_keeps_the_shape():
    v, f = grid_mesh(40)                               # 3200 triangles on a flat square
    v2, f2 = MP.cluster(v, f, 2.0)
    assert 0 < len(f2) < len(f) / 3
    assert f2.max() < len(v2) and len(MP.drop_collapsed(f2)) == len(f2)
    assert np.allclose(v2[:, 2], 0.0) and v2.min() >= 0.0 and v2.max() <= 40.0
    assert area(v2, f2) == pytest.approx(area(v, f), rel=0.15)
    v3, f3 = MP.cluster(v, f, 1.0e-3)                  # a tiny cell changes nothing
    assert len(f3) == len(f) and len(v3) == len(v)


def test_cell_for_target_hits_the_target():
    v, f = grid_mesh(60)                               # 7200 triangles
    cell = MP.cell_for_target(v, f, 1800, tol=0.1)
    got = len(MP.cluster(v, f, cell)[1])
    assert abs(got - 1800) <= 0.25 * 1800


def test_labels():
    assert MP.label_of(1_000_000) == "1m" and MP.label_of(2_500_000) == "2m5" and MP.label_of(300_000) == "300k"


def test_write_obj_and_archives(tmp_path):
    rec = MP.write_obj(tmp_path / "t.obj.txt", V, F, ["test"])
    text = (tmp_path / "t.obj.txt").read_bytes()
    assert b"\r" not in text and rec["triangles"] == 4 and rec["bytes"] == len(text)
    lines = text.decode().splitlines()
    assert [ln for ln in lines if ln.startswith("f ")][0] == "f 1 3 2"
    assert sum(ln.startswith("v ") for ln in lines) == 4
    gz = tmp_path / "a.ply.gz"
    gz.write_bytes(gzip.compress(ascii_ply()))
    data, member = MP.read_archive(gz, None)
    assert data == ascii_ply() and member == "a.ply"
    tar = tmp_path / "a.tar.gz"
    with tarfile.open(tar, "w:gz") as tf:
        info = tarfile.TarInfo("dir/a.ply")
        info.size = len(ascii_ply())
        tf.addfile(info, io.BytesIO(ascii_ply()))
    data, member = MP.read_archive(tar, "a.ply")
    assert data == ascii_ply() and member == "dir/a.ply"
    with pytest.raises(SystemExit):
        MP.read_archive(tar, "other.ply")


def test_main_end_to_end(tmp_path):
    gz = tmp_path / "in" / "tet.ply.gz"
    gz.parent.mkdir()
    gz.write_bytes(gzip.compress(binary_ply(True)))
    out = tmp_path / "out"
    assert MP.main(["--archive", str(gz), "--out-dir", str(out), "--name", "tet", "--expect-triangles", "4", "--full"]) == 0
    assert (out / "tet.obj.txt").is_file() and (out / "tet.prep.json").is_file()
    with pytest.raises(SystemExit):
        MP.main(["--archive", str(gz), "--out-dir", str(out), "--name", "tet", "--expect-triangles", "5"])

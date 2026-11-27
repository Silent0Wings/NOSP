"""Idea 218: the sine model file (version 2), its numpy forward pass against idea 204's network, and the parity rule
of the tool's scores. No GPU, no tool.

The weights are a deterministic function of the index (no random draws), so the test is repeatable. sine_core (idea 204)
is imported read only; its torch import happens inside its CUDA functions, not at load."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parents[1]
for p in (HERE / "scripts", HERE.parent / "204_sine_field_curved_occlusion" / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import export_sine as ES  # noqa: E402
import sine_core as SC  # noqa: E402

CENTRE = (1.5, -2.0, 0.25)


def _fill(shape, scale, offset):
    n = int(np.prod(shape))
    return (scale * np.sin(0.37 * np.arange(n) + offset)).reshape(shape).astype(np.float32)


def _layers():
    return [(_fill((64, 7), 0.3, 0.1), _fill((64,), 0.05, 0.2)),
            (_fill((64, 64), 0.12, 0.3), _fill((64,), 0.05, 0.4)),
            (_fill((1, 64), 0.12, 0.5), _fill((1,), 0.01, 0.6))]


def _pack(layers=None, planar=(1.25, -0.5), w0=10.0, tau=-0.125, rho=(1.0, 2.5), units=5406, crc=0xDEADBEEF):
    return ES.pack_model(layers or _layers(), planar, w0, tau, rho[0], rho[1], CENTRE, 4.0, units, crc)


def test_pack_unpack_round_trip_keeps_every_value():
    layers = _layers()
    raw = _pack(layers)
    assert ES.HEADER_BYTES == 68 and len(raw) == 68 + 4 * ES.FLOATS
    assert raw[:8] == b"X218SIN2"
    m = ES.unpack_model(raw)
    assert m["w0"] == 10.0 and m["tau"] == -0.125 and m["a"] == 1.25 and m["b0"] == -0.5
    assert m["rho_min"] == 1.0 and m["rho_max"] == 2.5
    assert m["centre"] == [1.5, -2.0, 0.25] and m["radius"] == 4.0
    assert m["units"] == 5406 and m["units_crc"] == 0xDEADBEEF
    assert np.array_equal(m["W0"], layers[0][0].astype(np.float64))
    assert np.array_equal(m["B0"], layers[0][1].astype(np.float64))
    assert np.array_equal(m["W1"], layers[1][0].astype(np.float64))
    assert np.array_equal(m["B1"], layers[1][1].astype(np.float64))
    assert np.array_equal(m["W2"], layers[2][0].reshape(-1).astype(np.float64))
    assert m["B2"][0] == float(layers[2][1][0])


def test_unpack_refuses_a_wrong_magic_and_size():
    raw = _pack()
    bad = b"X218SIN1" + raw[8:]
    for data in (bad, raw[:-4]):
        try:
            ES.unpack_model(data)
        except ValueError:
            continue
        raise AssertionError("a bad model file must be refused")


def test_pack_refuses_bad_shapes_frames_and_values():
    layers = _layers()
    broken = [(layers[0][0][:, :6], layers[0][1])] + layers[1:]
    not_finite = [(layers[0][0].copy(), layers[0][1])] + layers[1:]
    not_finite[0][0][0, 0] = np.inf
    cases = [lambda: _pack(broken), lambda: _pack(not_finite), lambda: _pack(rho=(2.0, 1.0)), lambda: _pack(units=0),
             lambda: ES.pack_model(layers, (1.0, 0.0), 10.0, 0.0, 0.0, 1.0, CENTRE, 0.0, 10, 1)]
    for call in cases:
        try:
            call()
        except ValueError:
            continue
        raise AssertionError("a bad model must be refused")


def _cells_and_cameras():
    cells = np.linspace(-0.9, 0.9, 5 * 3).reshape(5, 3)              # cell centres
    omega = np.array([[0.0, 0.6, 0.8], [0.6, 0.0, 0.8], [1.0, 0.0, 0.0]])
    rho = np.array([0.4, 1.1, 1.8])
    return cells, omega, rho


def _reference(layers, planar, w0, cells, omega, rho):
    """Idea 204's own forward pass (sine_core.forward_np) on its inputs: cell centre, camera direction, rho - ln 6."""
    X = np.empty((omega.shape[0], cells.shape[0], SC.N_IN), np.float64)
    X[:, :, 0:3] = cells[None, :, :]
    X[:, :, 3:6] = omega[:, None, :]
    X[:, :, 6] = (rho - SC.RHO_CENTRE)[:, None]
    return SC.field_f(SC.forward_np(layers, X, w0, np.float64), SC.planar_eta(cells, omega), planar[0], planar[1])


def test_numpy_forward_matches_the_network_of_idea_204():
    layers, planar = _layers(), (0.8, 0.1)
    cells, omega, rho = _cells_and_cameras()
    for w0 in (10.0, 30.0):                                           # the two values idea 204 kept
        model = ES.unpack_model(_pack(layers, planar, w0, 0.0, (0.0, 1.0)))
        ref = _reference(layers, planar, w0, cells, omega, rho)
        got = ES.forward(model, cells, omega, rho)
        assert got.shape == ref.shape == (3, 5)
        assert float(np.max(np.abs(got - ref))) < 1e-6  # the packed model is float32
        assert float(np.max(np.abs(ES.forward(model, cells, omega, rho, chunk_views=1) - got))) < 1e-12


def test_forward_matches_idea_204s_float32_inputs_closely():
    layers, planar = _layers(), (0.8, 0.1)
    cells, omega, rho = _cells_and_cameras()
    model = ES.unpack_model(_pack(layers, planar, 10.0, 0.0, (0.0, 1.0)))
    X = SC.build_inputs(cells, omega, rho)                           # float32 inputs, as idea 204 scored
    ref = SC.field_f(SC.forward_np(layers, X, 10.0, np.float64), SC.planar_eta(cells, omega), planar[0], planar[1])
    assert float(np.max(np.abs(ES.forward(model, cells, omega, rho) - ref))) < 1e-3


def test_camera_part_is_the_first_layer_without_the_cell():
    layers = _layers()
    model = ES.unpack_model(_pack(layers))
    cells, omega, rho = _cells_and_cameras()
    c = ES.camera_part(model, omega, rho)
    assert c.shape == (3, 64)
    W0, b0 = layers[0][0].astype(np.float64), layers[0][1].astype(np.float64)
    j, v = 17, 1
    want = W0[j, 3:6] @ omega[v] + W0[j, 6] * (rho[v] - np.log(6.0)) + b0[j]
    assert abs(c[v, j] - want) < 1e-12


def test_parity_counts_boundary_and_differing_cells():
    ref = np.array([[0.5, 0.0004, -0.5, 0.2]])
    got = np.array([[0.5002, -0.0004, -0.5, -0.2]])                  # cell 1 crosses within the tolerance, cell 3 far away
    p = ES.parity(ref, got, 0.0, 0.001)
    assert p["boundary_cells"] == 1 and p["differing_cells"] == 1 and p["cells"] == 4
    assert abs(p["max_abs"] - 0.4) < 1e-12
    assert ES.parity_ok(p, 0.001, 0.001) is False
    close = ES.parity(ref, np.array([[0.5002, -0.0004, -0.5, 0.2001]]), 0.0, 0.001)
    assert close["differing_cells"] == 0 and ES.parity_ok(close, 0.001, 0.0) is True


def test_parity_reads_the_draw_commands_when_given():
    ref = np.array([[0.5, -0.5]])
    got = np.array([[0.5, -0.5]])
    drawn_ok = np.array([[True, False]])
    drawn_bad = np.array([[False, False]])                           # scores agree, the command list does not
    assert ES.parity(ref, got, 0.0, 0.001, drawn_ok)["differing_cells"] == 0
    bad = ES.parity(ref, got, 0.0, 0.001, drawn_bad)
    assert bad["differing_cells"] == 1 and bad["answer_from"] == "draw commands"
    assert ES.parity_ok(bad, 0.001, 0.001) is False


def test_parity_refuses_other_shapes_and_missing_scores():
    for got in (np.zeros((1, 3)), np.array([[np.nan, 0.0]])):
        try:
            ES.parity(np.zeros((1, 2)), got, 0.0, 0.001)
        except ValueError:
            continue
        raise AssertionError("scores of another shape, or a missing score, must be refused")


def test_read_scores_checks_the_size(tmp_path):
    prefix = tmp_path / "p"
    np.arange(6, dtype="<f4").tofile(f"{prefix}_scores.bin")
    np.array([1, 0, 1, 1, 0, 0], np.uint8).tofile(f"{prefix}_drawn.bin")
    scores, drawn = ES.read_scores(prefix, 2, 3)
    assert scores.shape == (2, 3) and scores[1, 2] == 5.0
    assert drawn.tolist() == [[True, False, True], [True, False, False]]
    try:
        ES.read_scores(prefix, 2, 4)
    except ValueError:
        return
    raise AssertionError("files of another size must be refused")


# -- the small set's width (2 x 32) -------------------------------------------------------------------------------

def _small_layers():
    return [(_fill((32, 7), 0.3, 0.1), _fill((32,), 0.05, 0.2)),
            (_fill((32, 32), 0.15, 0.3), _fill((32,), 0.05, 0.4)),
            (_fill((1, 32), 0.15, 0.5), _fill((1,), 0.01, 0.6))]


def test_a_width_32_model_round_trips_and_says_its_width():
    layers = _small_layers()
    raw = ES.pack_model(layers, (0.9, 0.05), 30.0, -0.25, 1.0, 2.5, CENTRE, 4.0, 5406, 7)
    assert len(raw) == ES.HEADER_BYTES + 4 * ES.floats_for(32) == 68 + 4 * 1345
    m = ES.unpack_model(raw)
    assert m["hidden"] == 32 and m["W0"].shape == (32, 7) and m["W1"].shape == (32, 32) and m["W2"].shape == (32,)
    assert np.array_equal(m["W1"], layers[1][0].astype(np.float64)) and m["w0"] == 30.0
    assert ES.unpack_model(_pack())["hidden"] == 64 and ES.floats_for(64) == ES.FLOATS


def test_the_width_32_forward_pass_is_idea_204s():
    layers, planar = _small_layers(), (0.9, 0.05)
    cells, omega, rho = _cells_and_cameras()
    for w0 in (10.0, 30.0):
        model = ES.unpack_model(ES.pack_model(layers, planar, w0, 0.0, 0.0, 1.0, CENTRE, 4.0, 5, 1))
        ref = _reference(layers, planar, w0, cells, omega, rho)
        assert float(np.max(np.abs(ES.forward(model, cells, omega, rho) - ref))) < 1e-6  # the packed model is float32
        assert ES.camera_part(model, omega, rho).shape == (3, 32)


def test_a_width_without_a_shader_build_is_refused():
    odd = [(_fill((48, 7), 0.3, 0.1), _fill((48,), 0.05, 0.2)), (_fill((48, 48), 0.1, 0.3), _fill((48,), 0.05, 0.4)),
           (_fill((1, 48), 0.1, 0.5), _fill((1,), 0.01, 0.6))]
    mixed = [_small_layers()[0], _layers()[1], _layers()[2]]            # 32 in the first layer, 64 after
    for layers in (odd, mixed):
        try:
            ES.pack_model(layers, (1.0, 0.0), 10.0, 0.0, 0.0, 1.0, CENTRE, 4.0, 5, 1)
        except ValueError:
            continue
        raise AssertionError("a network the tool cannot run must be refused")
    try:
        ES.layout(48)
    except ValueError:
        pass
    else:
        raise AssertionError("no layout for a width without a shader build")
    raw = bytearray(_pack())
    raw[12:16] = (48).to_bytes(4, "little")                             # the header's width field
    try:
        ES.unpack_model(bytes(raw))
    except ValueError:
        return
    raise AssertionError("a file of another width must be refused")


def test_the_layout_fits_the_network_exactly():
    for h in ES.WIDTHS:
        lay = ES.layout(h)
        assert lay["w1"] == h and lay["b1"] - lay["w1"] == h * h // 4          # H rows of H / 4 vec4
        assert lay["w2"] - lay["b1"] == h // 4 == lay["b2"] - lay["w2"] == lay["quads"]
        assert lay["vec4s"] == lay["b2"] + 1

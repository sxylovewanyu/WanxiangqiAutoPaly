import importlib.util
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest


@pytest.fixture(scope="module")
def recognizer():
    path = Path(__file__).resolve().parents[1] / "图鉴/拟合用/商店拟合用/商店卡识别.py"
    spec = importlib.util.spec_from_file_location("shop_sift_cache_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_numeric_cache_roundtrip_and_fingerprints(recognizer, tmp_path):
    first, second = (tmp_path / s for s in ("a.jpg", "b.jpg"))
    first.write_bytes(b"face a")
    second.write_bytes(b"face b")
    sources = [("英雄", "甲", first), ("英雄", "乙", second)]
    digest = recognizer._sift_digest(sources)
    d = np.arange(20 * 128, dtype=np.float32).reshape(20, 128)
    labels = np.repeat([0, 1], 10).astype(np.int64)
    indices = np.array([0, 1], dtype=np.int64)
    filename = tmp_path / "cache" / "sift.npz"
    recognizer._sift_save(filename, digest, d, labels, indices)
    loaded = recognizer._sift_load(filename, digest, 2)
    for expected, actual in zip((d, labels, indices), loaded):
        assert actual.dtype == expected.dtype
        np.testing.assert_array_equal(actual, expected)
    assert recognizer._sift_digest(sources[::-1]) != digest
    first.write_bytes(b"face c")  # same-sized replacement must invalidate
    assert recognizer._sift_load(filename, recognizer._sift_digest(sources), 2) is None


def test_rejects_bad_labels_and_bad_shapes(recognizer, tmp_path):
    filename = tmp_path / "sift.npz"
    digest = b"a" * 32
    d = np.zeros((20, 128), dtype=np.float32)
    labels = np.array([0] * 9 + [1] * 11, dtype=np.int64)
    indices = np.array([0, 1], dtype=np.int64)
    recognizer._sift_save(filename, digest, d, labels, indices)
    assert recognizer._sift_load(filename, digest, 2) is None
    # A tiny zip member claiming a huge NPY descriptor matrix must be rejected
    # before NumPy can allocate from the header.
    import io
    header = io.BytesIO()
    np.lib.format.write_array_header_1_0(header, dict(
        descr="<f4", fortran_order=False, shape=(500_000_000, 128)))
    with ZipFile(filename, "w") as archive:
        archive.writestr("descriptors.npy", header.getvalue())
    with ZipFile(filename) as archive:
        with pytest.raises(ValueError):
            recognizer._sift_read_array(archive, "descriptors.npy", np.float32,
                                        lambda s: s == (20, 128), 20 * 128 * 4)


def test_failed_atomic_publish_keeps_existing_cache(recognizer, tmp_path, monkeypatch):
    filename = tmp_path / "sift.npz"
    filename.write_bytes(b"previous")
    def fail(*args):
        raise PermissionError("read-only")
    monkeypatch.setattr(recognizer.os, "replace", fail)
    recognizer._sift_save(filename, b"a" * 32, np.empty((0, 128), np.float32),
                          np.empty(0, np.int64), np.empty(0, np.int64))
    assert filename.read_bytes() == b"previous"
    assert list(tmp_path.iterdir()) == [filename]

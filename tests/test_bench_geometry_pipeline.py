from types import SimpleNamespace

import pytest
from PIL import Image

from tools import bench_identify as bench
import wanxiangqi_strategy as strategy
import wanxiangqi_card_hash as card_hash


@pytest.fixture
def no_external_matchers(monkeypatch):
    monkeypatch.setattr(bench, "_LAST_BENCH", None)
    monkeypatch.setattr(bench, "crop_archive", None)
    monkeypatch.setattr(bench, "recog_log", None)
    monkeypatch.setattr(bench, "_special_bench_match", lambda *_: {})
    monkeypatch.setattr(card_hash, "lookup", lambda *_: pytest.fail("unexpected hash fallback"))
    monkeypatch.setattr(bench, "_art_mat", lambda *_: pytest.fail("unexpected full-art lookup"))
    monkeypatch.setattr(bench, "name_fit_many",
                        lambda strips: [("力量腰带", .96, .40)] * len(strips))
    monkeypatch.setattr(bench, "card_fit_many", lambda *_: pytest.fail("unexpected art fallback"))
    monkeypatch.setattr(strategy, "_bench_identify_module", lambda: bench)
    monkeypatch.setattr(strategy.wa, "capture_deadline", lambda: 0.)
    monkeypatch.setattr(strategy.wa, "load_catalogs", lambda: {})
    monkeypatch.setattr(strategy.wa, "_option_match", lambda *_: None)


def _card(bbox, title):
    width = bbox[2] - bbox[0]
    return dict(kind="normal", bbox=bbox, title_bbox=title,
                visible_width_px=width, full_width_px=158, display_ratio=width / 158)


def test_live_board_reader_exports_actual_boxes_and_leaves_the_gap(no_external_matchers, monkeypatch):
    first = _card((600, 1136, 721, 1280), (605, 1247, 710, 1275))
    second = _card((820, 1136, 978, 1280), (825, 1247, 973, 1275))
    monkeypatch.setattr(bench.bench_geometry, "detect",
                        lambda *_a, **_k: dict(state="confirmed", has_secret=False,
                                               cards=[first, second]))
    frame = SimpleNamespace(view=Image.new("RGB", (2048, 1280)), state=strategy.STATE_PREP)
    strategy.reset_bench_recognition()
    cards = strategy.bench_cards(frame, {})
    assert frame._board_bench_readable
    assert len(cards) == 2
    assert cards[0]["bbox_xyxy_normalized"] == tuple(
        round(v / d, 6) for v, d in zip(first["bbox"], (2048, 1280, 2048, 1280))
    )
    assert cards[0]["name_bbox_xyxy_normalized"] == [
        round(v / d, 6) for v, d in zip(first["title_bbox"], (2048, 1280, 2048, 1280))
    ]
    assert cards[0]["bbox_xyxy_normalized"][2] < cards[1]["bbox_xyxy_normalized"][0]
    assert cards[0]["display_ratio"] == pytest.approx(121 / 158)


def test_bench_roi_resize_keeps_exported_coordinates_and_skips_full_resize(
    no_external_matchers, monkeypatch,
):
    first = _card((650, 1223, 810, 1380), (655, 1343, 805, 1374))
    second = _card((810, 1223, 970, 1380), (815, 1343, 965, 1374))
    geometry_calls = []
    def detect(_image, **opts):
        geometry_calls.append(opts.get("use_roi_resize", False))
        return dict(state="confirmed", has_secret=False, cards=[first, second])

    monkeypatch.setattr(bench.bench_geometry, "detect", detect)
    frame = Image.new("RGB", (2206, 1380))
    original = bench.identify_pil(frame, use_bench_roi_resize=False)

    resize = Image.Image.resize
    outputs = []

    def track(image, size, *args, **kwargs):
        outputs.append(tuple(size))
        return resize(image, size, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "resize", track)
    assert bench.identify_pil(frame) == original
    assert outputs and all(h < 220 for _, h in outputs)
    assert geometry_calls == [False, True]


def test_geometry_roi_resize_preserves_empty_capture_and_explicit_viewport():
    from wanxiangqi.bench_geometry import detector
    for size, viewport in [((1237, 799), None), ((2168, 1356), None), ((2206, 1380), (15, 10, 2168, 1356))]:
        image = Image.new("RGB", size)
        assert detector.detect(image, viewport, board_confirmed=True, use_roi_resize=True) == (
            detector.detect(image, viewport, board_confirmed=True))


@pytest.mark.parametrize("state,readable", [("unconfirmed", False), ("partial", False), ("empty", True)])
def test_unknown_or_partial_is_not_a_confirmed_empty_bench(
    no_external_matchers, monkeypatch, state, readable
):
    def detect(_im, *, board_confirmed, use_roi_resize=False):
        assert board_confirmed
        return dict(state=state, has_secret=False if readable else None, cards=[])
    monkeypatch.setattr(bench.bench_geometry, "detect", detect)
    monkeypatch.setattr(bench, "name_fit_many", lambda *_: pytest.fail("read names without boxes"))
    frame = SimpleNamespace(view=Image.new("RGB", (2048, 1280)), state=strategy.STATE_PREP)
    assert strategy.bench_cards(frame, {}) == []
    assert frame._board_bench_readable is readable


def test_unsupported_viewport_does_not_invent_slots(no_external_matchers, monkeypatch):
    monkeypatch.setattr(bench.bench_geometry, "detect", lambda *_a, **_k: pytest.fail("unsupported crop"))
    got = bench.identify_pil(Image.new("RGB", (2886, 1241)), board_confirmed=True)
    assert (got["geometry_state"], got["slot_count"], got["cards"]) == ("unconfirmed", None, [])


def test_post_action_frame_only_accepts_explicit_board_evidence(
    no_external_matchers, monkeypatch
):
    passed = []

    def detect(_im, *, board_confirmed, use_roi_resize=False):
        passed.append(board_confirmed)
        return dict(state="empty" if board_confirmed else "unconfirmed",
                    has_secret=False if board_confirmed else None, cards=[])

    monkeypatch.setattr(bench.bench_geometry, "detect", detect)
    image = Image.new("RGB", (2048, 1280))
    board = SimpleNamespace(view=image, state="", rule=SimpleNamespace(state="备战", shop_open=False))
    overlay = SimpleNamespace(view=image, state="", rule=SimpleNamespace(state="备战", selection_kind="talent"))
    assert strategy._bench_cards_from_pipeline(board) == []
    assert strategy._bench_cards_from_pipeline(overlay) is None
    assert passed == [True, False]



def test_ordinary_bench_uses_left_for_folded_and_full_width_misses(no_external_matchers, monkeypatch):
    named = _card((300, 1136, 420, 1280), (305, 1247, 413, 1275))
    folded = _card((420, 1136, 540, 1280), (425, 1247, 533, 1275))
    covered = dict(_card((540, 1136, 660, 1280), (545, 1247, 653, 1275)), occluded=True)
    full = _card((660, 1136, 818, 1280), (665, 1247, 813, 1275))
    monkeypatch.setattr(bench.bench_geometry, "detect", lambda *_a, **_k: {
        "state": "confirmed", "has_secret": False, "cards": [named, folded, covered, full],
    })
    monkeypatch.setattr(bench, "name_fit_many", lambda _: [
        ("力量腰带", .96, .40), (None, 0., 0.), (None, 0., 0.), (None, 0., 0.),
    ])
    calls = []

    def left(image, box, full_width, root, profile):
        assert profile == bench.bench_left_atlas.HALF
        calls.append((box, full_width))
        return ("阿轲", .90) if box == folded["bbox"] else ("马超", .91)

    monkeypatch.setattr(bench.bench_left_atlas, "match", left)
    cards = bench.identify_pil(Image.new("RGB", (2048, 1280)))["cards"]
    assert [c["name"] for c in cards] == ["力量腰带", "阿轲", "未识别", "马超"]
    assert [c["method"] for c in cards] == ["名条", bench.bench_left_atlas.HALF_METHOD, "弹窗遮挡", bench.bench_left_atlas.HALF_METHOD]
    assert calls == [(folded["bbox"], folded["full_width_px"]), (full["bbox"], full["full_width_px"])]

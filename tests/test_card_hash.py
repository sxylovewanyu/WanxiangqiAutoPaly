import numpy as np
from PIL import Image

import wanxiangqi_card_hash as ch
from tools import bench_identify as bi


def sample(scene="shop", w=262, h=364):
    rng=np.random.default_rng(59)
    return ch.Features(0x17A11,0xA2513,
        rng.integers(-80,81,np.prod(ch.ART_SHAPE),dtype=np.int8),
        rng.integers(-80,81,np.prod(ch.NAME_SHAPE),dtype=np.int8),
        (scene,w,h))


def test_two_region_agreement_and_scope():
    f=sample()
    db=ch.Index([f],["弈星"],["英雄"])
    assert db.match(f).name=="弈星"
    q=f._replace(art_hash=f.art_hash^0x7f)
    assert db.match(q).name=="弈星"  # all seven bit changes may occupy different bands
    assert db.match(f._replace(title_hash=f.title_hash^(1<<11)-1)) is None
    assert db.match(f._replace(title=-f.title)) is None
    assert db.match(f._replace(art=-f.art)) is None
    assert db.match(f._replace(profile=("bench",262,364))) is None


def test_ambiguous_hash_never_resolves_different_card_names():
    f=sample()
    db=ch.Index([f,f],["大乔","小乔"],["英雄","英雄"])
    assert db.match(f) is None


def test_bench_width_only_allows_one_pixel_same_height():
    f=sample("bench",105,139)
    db=ch.Index([f],["速击之枪"],["装备"])
    assert db.match(f._replace(profile=("bench",106,139)))
    assert db.match(f._replace(profile=("bench",107,139))) is None
    assert db.match(f._replace(profile=("bench",105,144))) is None


def test_flat_title_has_no_hash_and_flag_retains_legacy(monkeypatch):
    assert ch.extract(Image.new("RGB",(262,364),"silver"),"shop") is None
    assert ch.extract(Image.new("RGB",(155,139),"white"),"bench") is None
    monkeypatch.setenv("WXQ_CARD_HASH","0")
    def denied(*args):
        raise AssertionError("disabled hash must not read disk")
    monkeypatch.setattr(ch,"load_index",denied)
    assert ch.lookup(None,"shop") is None


def test_shop_single_and_batch_do_not_query_shared_hash(monkeypatch):
    from collections import OrderedDict

    def forbidden(*args):
        raise AssertionError("shop recognition must not query the shared hash")

    monkeypatch.setattr(ch, "lookup", forbidden)
    rec = bi.rec()
    monkeypatch.setattr(rec, "_match_cache", OrderedDict())
    monkeypatch.setattr(rec, "_match_before_sift", lambda *args: None)
    monkeypatch.setattr(rec, "_match_sift", lambda *args: (None, None, .20, "无", 0))
    card = Image.new("RGB", (262, 364), "silver")
    assert rec.recognize(card, with_price=False)[0] == "未识别"
    assert rec.recognize_many([card], with_price=False)[0][0] == "未识别"


def test_dark_title_bank_is_separate_and_still_checks_art():
    f=sample("bench_dark",107,139)
    db=ch.Index([f],["万镜"],["秘技"])
    assert db.match(f).name=="万镜"
    assert db.match(f._replace(profile=("bench",107,139))) is None
    assert db.match(f._replace(art=-f.art)) is None

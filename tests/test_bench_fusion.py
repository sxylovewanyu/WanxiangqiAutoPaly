from tools import bench_identify as b


def test_bench_fusion_requires_same_top_name_and_strict_sum():
    assert b.same_name_fusion("曹操", .48, "曹操", .53) == .48+.53
    assert b.same_name_fusion("曹操", .6, "曹操", .4) is None
    assert b.same_name_fusion("曹操", .9, "关羽", .9) is None
    assert b.same_name_fusion("", .8, "", .8) is None
    assert b.same_name_fusion("曹操", float('nan'), "曹操", .8) is None


def test_bench_fusion_does_not_bypass_disabled_or_occluded(monkeypatch):
    from PIL import Image
    bench=Image.new('RGB',(2048,1280))
    def row(x,*,hidden=False):
        return dict(bbox=(x,1136,x+123,1280),title_bbox=(x+8,1252,x+117,1277),
                    kind='normal',visible_width_px=123,full_width_px=156,display_ratio=123/156,occluded=hidden)
    monkeypatch.setattr(b.bench_geometry,'detect',lambda *a,**k:
                        {'state':'confirmed','has_secret':False,'cards':[row(620),row(743,hidden=True)]})
    monkeypatch.setattr(b,'name_fit_many',lambda *_:[('曹操',.49,.3),('曹操',.49,.3)])
    monkeypatch.setattr(b,'_special_bench_match',lambda *_:{})
    monkeypatch.setattr(b,'crop_archive',None)
    monkeypatch.setattr(b,'recog_log',None)
    monkeypatch.setattr(b.bench_left_atlas,'match',lambda *a:None)
    calls=[]
    def raw(im,box,*args):
        calls.append(box)
        return '曹操',.54,.52,.1
    monkeypatch.setattr(b.bench_left_atlas,'candidate',raw)
    r=b.identify_pil(bench,use_derived_templates=False)['cards']
    assert r[0]['name']=='曹操' and r[0]['fusion_scores']['sum']==1.03
    assert r[1]['name']=='未识别' and r[1]['disabled']
    assert calls==[(620,1136,743,1280)]


def test_low_gap_recheck_requires_independent_agreement(monkeypatch):
    from PIL import Image
    im = Image.new('RGB', (50, 30))
    rect = (0, 0, 40, 20)
    alt = (0, 3, 45, 25)
    first = ('古币', .79, .77)
    monkeypatch.setattr(b, 'name_fit_many', lambda crops: [('吕布', .93, .65)])
    def check(art, initial=first):
        return b._low_gap_recheck(im, im.crop(rect), initial, rect, (alt,), .95, lambda: art)
    assert check(('吕布', .80, .67, .23)) == ('吕布', .80, '低分差补测·名条+牌图')
    assert check(('古币', .90, .86, .30)) is None
    assert check(('吕布', .80, .67, .06)) is None
    assert check(('吕布', .80, .67, .23), ('古币', .79, .72)) is None


def test_voucher_recheck_keeps_whole_title_choice_only(monkeypatch):
    import numpy as np
    from PIL import Image
    im = Image.new('L', (60, 20))
    digit = np.zeros(53 * 355)
    digit[0] = 1.
    wrong = np.zeros(53 * 75)
    wrong[1] = 1.
    monkeypatch.setattr(b, 'text_canvas', lambda img: img)
    monkeypatch.setattr(b, 'abin_vec', lambda img: digit)
    monkeypatch.setattr(b, '_voucher_digit_bank',
                        lambda: (np.array([wrong, digit.reshape(53, 355)[:, :75].ravel()]),
                                 ['2阶英雄兑换券', '3阶英雄兑换券']))
    assert b._voucher_digit_recheck(im, ('3阶英雄兑换券', .97, .96), .90) == ('3阶英雄兑换券', 1.)
    assert b._voucher_digit_recheck(im, ('2阶英雄兑换券', .97, .96), .90) is None
    assert b._voucher_digit_recheck(im, ('3阶英雄兑换券', .97, .96), .70) is None

def test_bench_band_sum_is_strict_and_keeps_margin():
    from wanxiangqi import bench_left_atlas as atlas

    assert atlas.passes_band_sum((.958 + .633) / 2, .13, .12)
    assert not atlas.passes_band_sum(.7, .13, .12)
    assert not atlas.passes_band_sum((.958 + .633) / 2, .1199, .12)

def test_bench_effect_pouch_and_other_cards_share_art_margin(monkeypatch):
    from wanxiangqi import bench_left_atlas as atlas

    args = (None, None, 0, None, atlas.HALF)
    for name in ('2阶效果锦囊', '4阶效果锦囊', '吕布'):
        monkeypatch.setattr(atlas, 'candidate', lambda *_: (name, .89, .84, .10))
        assert atlas.match(*args) is None
        monkeypatch.setattr(atlas, 'candidate', lambda *_: (name, .89, .84, .12))
        assert atlas.match(*args) == (name, .89)

def test_high_primary_and_backup_name_bypass_gap_strictly_over_point_nine(monkeypatch):
    from tools import bench_dense_names as dense

    for name in ('吕布', '3阶效果锦囊'):
        assert b._primary_name_confident((name, .90001, .90))
        assert not b._primary_name_confident((name, .90, .89999))
        assert b._primary_name_confident((name, .78, .68))
        assert not b._confident_name((name, .95, .94999))
    assert dense.high_title_score(.90001)
    assert not dense.high_title_score(.90)
    monkeypatch.setattr(dense, '_ranks', lambda *_: ('吕布', .90001, .90))
    assert dense.match(None, None)[0] == '吕布'
    assert dense.match(None, None, skill_layout=True)[0] == '吕布'
    monkeypatch.setattr(dense, '_ranks', lambda *_: ('吕布', .90, .89999))
    assert dense.match(None, None)[0] is None

def test_high_art_average_only_bypasses_margin(monkeypatch):
    from wanxiangqi import bench_left_atlas as atlas

    args = (None, None, 0, None, atlas.HALF)
    for candidate, expected in [
        (('4阶效果锦囊', .90001, .89, .01), ('4阶效果锦囊', .90001)),
        (('吕布', .90001, .89, .01), ('吕布', .90001)),
        (('吕布', .90, .89, .01), None),
        (('吕布', .94, .69, .01), None),
        (None, None),
    ]:
        monkeypatch.setattr(atlas, 'candidate', lambda *_: candidate)
        assert atlas.match(*args) == expected
    assert atlas.passes_band_sum(.93, .01, .12)
    assert not atlas.passes_band_sum(.90, .01, .12)

def test_art_ranks_same_candidate_sum_even_if_zones_have_different_winners(monkeypatch):
    import numpy as np
    from PIL import Image
    from wanxiangqi import bench_left_atlas as atlas

    upper = np.array([[.96], [.88]], dtype=np.float32)
    lower = np.array([[.85], [.94]], dtype=np.float32)
    monkeypatch.setattr(atlas, 'bank', lambda *_: (('甲', '乙'), (upper, lower)))
    monkeypatch.setattr(atlas, '_feature', lambda *_: np.array([1.0]))
    monkeypatch.setattr(atlas, '_unit', lambda v: v)
    image = Image.new('RGB', (200, 180))
    result = atlas.match(image, (0, 0, 200, 180), 200, None, atlas.HALF)
    assert result[0] == '乙'
    assert abs(result[1] - .91) < 1e-6

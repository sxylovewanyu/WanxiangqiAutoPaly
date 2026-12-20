from pathlib import Path
import pytest
from PIL import Image
from tools import bench_identify as bench
from wanxiangqi import bench_skill_atlas as atlas
from wanxiangqi.bench_geometry import detector

ROOT=Path(__file__).resolve().parents[1]
DAY=ROOT/'日志/动作截图/2026-12-20'

def fixture(prefix):
    p=next(DAY.glob(prefix+'*_前_*'),None)
    if p is None: pytest.skip("local screenshot")
    return Image.open(p)

def test_all_chessmasters_are_in_the_display_bank():
    rows=atlas.bank()
    assert len(rows)==len({r['player_id'] for r,_ in rows})==22
    assert all(r['auto_action_verified'] is False for r,_ in rows)
    assert atlas.identify(Image.new('RGB',(100,100),'gray')) is None

@pytest.mark.parametrize('stamp, starts',[
    ('141121',[154,243,301,358,417,475,532,590,647,705,764,821]),
    ('142224',[154,243,296,349,401,454,506,559,611,664,716,768,820]),
    ('142318',[154,243,301,359,417,475,532,590,648,706,763,820]),
])
def test_dense_baige_visual_edges(stamp,starts):
    with fixture(stamp) as im:
        result=detector.detect(im,board_confirmed=True)
        boxes=detector._canon_boxes(result,(0,0,*im.size))
    assert len(boxes)==len(starts)
    assert all(abs(l-x)<=4 for (l,r),x in zip(boxes,starts))
    assert 73<=boxes[-1][1]-boxes[-1][0]<=83

def test_overlay_recovers_footer_boxes_but_disables_covered_cards(monkeypatch):
    monkeypatch.setattr(bench,'crop_archive',None)
    monkeypatch.setattr(bench,'recog_log',None)
    with fixture('142216') as im:
        result=detector.detect(im,board_confirmed=True)
        boxes=detector._canon_boxes(result,(0,0,*im.size))
        actual=bench.identify_pil(im,board_confirmed=True)
    assert result['evidence']=='visible_footer_rails'
    assert len(boxes)==12 and actual['slot_count']==12
    expected=[154,243,299,354,408,464,519,575,629,685,739,794]
    assert all(abs(l-x)<=3 for (l,r),x in zip(boxes,expected))
    assert boxes[-1][1]==872 and 73<=boxes[-1][1]-boxes[-1][0]<=83
    assert not any(c.get('occluded') for c in actual['cards'][:9])
    assert all(c['occluded'] and c['disabled'] and c['name']=='未识别'
               for c in actual['cards'][9:])

def test_footer_recovery_requires_real_rails_below_the_popup():
    from wanxiangqi.bench_geometry.badge_recovery import _visible_footer_row
    with fixture('142216') as im:
        a,_=detector.canon(im,None)
    a[611:634,735:800]=0
    assert _visible_footer_row(a,567,243,872,56,10,(154,231)) is None

def test_white_skill_is_read_only_and_does_not_get_overwritten(monkeypatch):
    monkeypatch.setattr(bench,'crop_archive',None)
    monkeypatch.setattr(bench,'recog_log',None)
    with fixture('141657') as im:
        cards=bench.identify_pil(im,board_confirmed=True)['cards']
    assert cards[0]['name']=='神来之笔' and cards[0]['disabled']
    assert cards[0]['special_card']['auto_action_verified'] is False
    assert all(c['method']!='棋手特技图标' for c in cards[1:])


def test_real_display_bank_refuses_non_skill_and_is_display_only():
    import json

    data = json.loads((atlas.ROOT/'real_display/manifest.json').read_text())
    assert len(data['samples']) == 4
    by_key = {r['key']:r for r, _, _ in atlas.display_bank()}
    assert {r['name'] for r in by_key.values()} == {'无穷镜像', '可爱小鹿'}
    for ref in data['samples']:
        assert ref['stage'] == 'bench_display_only'
        with Image.open(atlas.ROOT/ref['path']) as img:
            hit = atlas.identify_display(img)
        assert hit is not None and hit[1]['key'] == ref['key']
        assert hit[1]['auto_action_verified'] is False
    assert atlas.identify_display(Image.new('RGB',(110,110),'gray')) is None


@pytest.mark.parametrize('kind,ratio,occluded,named,expected', [
    ('normal',1.,False,False,'手牌特技实机模板'),
    ('secret',1.,False,False,'棋手特技实机模板'),
    ('normal',.85,False,False,None),
    ('normal',1.,True,False,None),
    ('normal',1.,False,True,None),
])
def test_real_skill_template_is_last_resort_and_read_only(
        monkeypatch, kind, ratio, occluded, named, expected):
    def shape(kind):
        return dict(kind=kind, bbox=(400,1138,551,1280),
                    title_bbox=(405,1248,545,1278),
                    visible_width_px=round(151*ratio), full_width_px=151,
                    display_ratio=ratio, occluded=occluded)
    monkeypatch.setattr(bench, '_special_bench_match', lambda *_:{})
    monkeypatch.setattr(bench, 'name_fit_many', lambda crops:
                        [('曹操',.98,.50) if named else (None,0.,0.)]*len(crops))
    monkeypatch.setattr(bench, 'crop_archive', None)
    monkeypatch.setattr(bench, 'recog_log', None)
    monkeypatch.setattr(atlas, 'identify', lambda *_:None)
    monkeypatch.setattr(bench, '_disabled_mirror', lambda *_:False)
    row = next(r for r in atlas.records() if r['name']=='可爱小鹿')
    calls = []
    def identify(_):
        calls.append(True)
        return .95, row
    monkeypatch.setattr(atlas, 'identify_display', identify)
    opts=dict(use_left_templates=False,use_name_art_fusion=False,use_band_sum_recheck=False)
    image=Image.new('RGB',(bench.W,bench.H))
    monkeypatch.setattr(bench.bench_geometry, 'detect', lambda *_a,**_kw:
                        dict(state='confirmed',has_secret=kind=='secret',cards=[shape(kind)]))
    card=bench.identify_pil(image,**opts)['cards'][0]
    if expected is None:
        assert not calls and card['name']==('曹操' if named else '未识别')
    else:
        assert calls==[True] and card['name']=='可爱小鹿' and card['disabled']
        assert card['method']==expected
        assert card['special_card']['stage']=='bench_display_only'
        assert card['special_card']['auto_action_verified'] is False


def test_observed_skill_cards_enter_main_name_and_art_banks():
    from wanxiangqi import bench_left_atlas
    rows = atlas.hand_templates(bench.TEMPLATE_DIR)
    expected = {'究极弩炮','万镜','武器改造','神奇小鹿·嘲讽','神奇小鹿·重装','神奇小鹿·双生'}
    assert {r['name'] for r in rows} == expected and len(rows) == 12
    assert expected <= set(bench.name_mat()[1])
    assert expected <= set(bench_left_atlas.bank(bench.TEMPLATE_DIR, bench_left_atlas.HALF)[0])
    assert '神奇小鹿' not in expected
    assert all(r['stage']=='bench_display_only' and not r['auto_action_verified'] for r in rows)


def test_main_skill_template_match_does_not_authorize_use(monkeypatch):
    slot=dict(kind='normal', bbox=(400,1138,551,1280),title_bbox=(405,1248,545,1278),
              visible_width_px=151,full_width_px=151,display_ratio=1.)
    monkeypatch.setattr(bench.bench_geometry,'detect',lambda *_a,**_kw:
                        dict(state='confirmed',has_secret=False,cards=[slot]))
    monkeypatch.setattr(bench,'name_fit_many',lambda *_:[('武器改造',.98,.8)])
    monkeypatch.setattr(bench,'_special_bench_match',lambda *_:{})
    monkeypatch.setattr(bench,'crop_archive',None)
    monkeypatch.setattr(bench,'recog_log',None)
    card=bench.identify_pil(Image.new('RGB',(bench.W,bench.H)))['cards'][0]
    assert card['name']=='武器改造' and card['method']=='名条' and card['disabled']
    assert not card['special_card']['auto_action_verified']


def test_common_deer_title_cannot_override_a_different_variant(monkeypatch):
    slot=dict(kind='normal', bbox=(400,1138,551,1280),title_bbox=(405,1248,545,1278),
              visible_width_px=151,full_width_px=151,display_ratio=1.)
    monkeypatch.setattr(bench.bench_geometry,'detect',lambda *_a,**_kw:
                        dict(state='confirmed',has_secret=False,cards=[slot]))
    monkeypatch.setattr(bench,'name_fit_many',lambda *_:[('神奇小鹿·双生',.98,.97)])
    monkeypatch.setattr(bench,'_special_bench_match',lambda *_:{})
    monkeypatch.setattr(bench,'crop_archive',None)
    monkeypatch.setattr(bench,'recog_log',None)
    image=Image.new('RGB',(bench.W,bench.H))
    monkeypatch.setattr(bench.bench_left_atlas,'match',lambda *_:('神奇小鹿·嘲讽',.94))
    card=bench.identify_pil(image)['cards'][0]
    assert card['name']=='神奇小鹿·嘲讽' and card['method']=='小鹿卡图复核' and card['disabled']
    monkeypatch.setattr(bench.bench_left_atlas,'match',lambda *_:None)
    assert bench.identify_pil(image)['cards'][0]['name']=='未识别'

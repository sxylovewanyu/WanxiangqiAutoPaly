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

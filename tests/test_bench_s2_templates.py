import pytest
import json
from PIL import Image,ImageChops
from pathlib import Path
from collections import Counter

from tools import bench_identify as bench

ROOT=Path(__file__).resolve().parents[1]

def test_s2_bench_manifest_only_uses_current_catalog():
    path=ROOT/'图鉴/识别模板'
    data=json.loads((path/'manifest.json').read_text())
    keys = data['scenes']['备战席位']
    rows=[data['templates'][k] for k in keys if k.startswith('bench_s2/')]
    live=[data['templates'][k] for k in keys if k.startswith('bench_real/')]
    assert {r['name'] for r in live} == {f'{i}阶效果锦囊' for i in range(1, 6)}
    assert all(r['category']=='效果牌' and r['source_field']=='bench_capture' for r in live)
    assert len(rows)==1371
    assert {r['dataset_id'] for r in rows}=={'s2-live-20261210'}
    assert Counter(r['kind'] for r in rows)=={'卡名':326,'Benth':621,'觉醒卡上2-3':98,'上部左1-3':326}
    names={r['name'] for r in rows}
    assert {'叛誓者·牛魔','永不失约·百里守约','始祖熊灵','桑启','宫本武藏','暃'}<=names
    assert names.isdisjoint({'牛魔','百里守约','虚无法杖'})
    assert all((path/data['assets'][r['asset']]['path']).is_file() for r in rows + live)
    from wanxiangqi import bench_derived_atlas as derived
    from wanxiangqi import bench_skill_atlas
    assert len(bench.bench_templates()) == (1047 + len(live) + len(derived.template_rows(path))
                                           + len(bench_skill_atlas.hand_templates(path)))
    assert all(not k.startswith(('bench_s2/','bench_real/')) for scene,keys in data['scenes'].items()
               for k in keys if scene!='备战席位')


def test_left_third_is_pixel_exact_and_never_used_as_full_face():
    root=ROOT/'图鉴/识别模板'
    data=json.loads((root/'manifest.json').read_text())
    groups={}
    for key in data['scenes']['备战席位']:
        row=data['templates'][key]
        if key.startswith('bench_s2/') and row['category'] in {'英雄牌','效果牌','装备牌'}:
            groups.setdefault((row['category'],row['card_id']),{})[row['kind']]=row
    assert len(groups)==326
    cards={(r[0],r[1],r[2]) for r in bench.bench_templates()}
    for group in groups.values():
        top,left=group['Benth'],group['上部左1-3']
        assert top['source_image_sha256']==left['source_image_sha256']
        topfile=root/data['assets'][top['asset']]['path']
        leftfile=root/data['assets'][left['asset']]['path']
        assert (left['name'],left['kind'],leftfile) not in cards
        with Image.open(topfile) as a, Image.open(leftfile) as b:
            assert a.size==(404,376) and b.size==(134,376)
            assert ImageChops.difference(a.crop((0,0,134,376)),b).getbbox(alpha_only=False) is None



def test_left_third_is_a_separate_bank_and_rejects_narrow_cards():
    from wanxiangqi import bench_left_atlas as left
    root=ROOT/'图鉴/识别模板'
    names, features=left.bank(root)
    assert len(names)==326
    assert all(matrix.shape==(326,576) for matrix in features)
    image=Image.new('RGB',(404,376))
    assert left.match(image,(0,0,108,376),404,root) is None
    assert left.match(image,(0,0,404,376),404,root) is None


def test_left_third_recognizes_a_card_even_when_right_two_thirds_are_missing():
    from wanxiangqi import bench_left_atlas as left
    root=ROOT/'图鉴/识别模板'
    data=json.loads((root/'manifest.json').read_text())
    row=next(data['templates'][k] for k in data['scenes']['备战席位']
             if data['templates'][k]['kind']==left.KIND and data['templates'][k]['name']=='阿轲')
    with Image.open(root/data['assets'][row['asset']]['path']) as art:
        query=Image.new('RGB',(138,376))
        query.paste(art.convert('RGB'))
    hit=left.match(query,(0,0,138,376),404,root)
    assert hit is not None and hit[0]=='阿轲' and hit[1]>.99
    modified=query.copy()
    modified.paste((255,255,255),(0,0,138,78))
    assert left.match(modified,(0,0,138,376),404,root)==hit



@pytest.mark.parametrize("profile,crop_width", [("left_2_5_center_quarter",162),("left_half_center_quarter",202)])
def test_left_center_quarter_uses_only_the_exact_crop(profile,crop_width):
    from wanxiangqi import bench_left_atlas as left
    root=ROOT/'图鉴/识别模板'
    data=json.loads((root/'manifest.json').read_text())
    row=next(data['templates'][k] for k in data['scenes']['备战席位']
             if data['templates'][k]['kind']=='Benth' and data['templates'][k]['name']=='阿轲')
    with Image.open(root/data['assets'][row['asset']]['path']) as art:
        tile=art.convert('RGB').crop((0,212,crop_width,353))
    assert tile.size==(crop_width,141)
    query=Image.new('RGB',(crop_width+1,376),'white')
    query.paste(tile,(0,212))
    hit=left.match(query,(0,0,crop_width+1,376),404,root,profile)
    assert hit is not None and hit[0]=='阿轲' and hit[1]>.99
    names = left.bank(root,profile)[0]
    from wanxiangqi import bench_derived_atlas as derived
    expected = 326 + sum(1 for k in data['scenes']['备战席位']
                         if k.startswith('bench_real/') and data['templates'][k]['kind']=='Benth')
    if profile == left.HALF:
        from wanxiangqi import bench_skill_atlas
        expected += len(derived.template_rows(root)) + len(bench_skill_atlas.hand_templates(root))
    assert len(names) == expected
    assert left.match(query,(0,0,crop_width-1,376),404,root,profile) is None

def test_backup_title_recovers_an_unread_ordinary_effect_card(monkeypatch):
    folder = ROOT / '日志' / '动作截图' / '2026-12-12'
    img = next(folder.glob('225049_1463_前_拖拽-蔡文姬*'), None)
    if img is None:
        pytest.skip('local benchmark photo')
    monkeypatch.setattr(bench, 'crop_archive', None)
    monkeypatch.setattr(bench, 'recog_log', None)
    with Image.open(img) as im:
        cards = bench.identify_pil(im)['cards']
    assert cards[1]['name'] == '4阶效果锦囊'
    assert cards[1]['method'] == '备用名条'


def test_awakened_bank_has_all_s2_hero_variants_and_rejects_plain_card():
    from wanxiangqi import bench_left_atlas as left
    names, matrices = left.awakened_bank(bench.TEMPLATE_DIR)
    assert len(names) == 98 and len(matrices) == 2
    data = json.loads((bench.TEMPLATE_DIR/'manifest.json').read_text())
    for kind in (left.AWAKENED_KIND,'Benth'):
        ref = next(data['templates'][k] for k in data['scenes']['备战席位']
                   if data['templates'][k]['kind'] == kind and data['templates'][k]['name'] == '曹操')
        with Image.open(bench.TEMPLATE_DIR/data['assets'][ref['asset']]['path']) as im:
            half = im.convert('RGB').crop((0,0,202,376))
        hit = left.awakened_match(half,(0,0,202,376),404,bench.TEMPLATE_DIR)
        if kind == left.AWAKENED_KIND:
            assert hit and hit[0] == '曹操' and hit[1] > .99
        else:
            assert hit is None


def test_equipment_emblem_matches_visible_part_only():
    from wanxiangqi import bench_equipment_atlas as equipment

    labels, _ = equipment.bank(bench.TEMPLATE_DIR, 12)
    assert len(labels) == 110
    face = next(im for name, im in equipment._faces(bench.TEMPLATE_DIR) if name == '速击之枪')
    cut = face.crop((0,0,262,376))
    hit = equipment.match(cut,(0,0,262,376),404,bench.TEMPLATE_DIR)
    assert hit and hit[0]=='速击之枪' and hit[1]>.99
    assert equipment.match(cut,(0,0,200,376),404,bench.TEMPLATE_DIR) is None
    assert equipment.match(Image.new('RGB',(262,376)), (0,0,262,376), 404,
                           bench.TEMPLATE_DIR) is None

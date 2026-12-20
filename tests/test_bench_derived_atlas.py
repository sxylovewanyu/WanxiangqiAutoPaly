from pathlib import Path
import json
from PIL import Image
from tools import bench_identify as bench
from wanxiangqi import bench_derived_atlas as derived


def test_derived_templates_not_same_name_talent_and_pending_is_not_loaded():
    root=bench.TEMPLATE_DIR/derived.BANK_DIR
    data=json.loads((root/'manifest.json').read_text())
    assert len(data['items'])==58
    pending={r['name'] for r in data['items'] if r['state']=='待补正确牌面'}
    assert pending=={'挂帅','群星宝箱'}
    reused=next(r for r in data['items'] if r['state']=='复用现有备战席模板')
    assert (reused['lookup_alias'], reused['name'], reused['id']) == ('云中君','神巫·云中神君','1015061')
    bear=next(r for r in data['items'] if r['name']=='始祖熊灵')
    assert bear['id']=='31191' and bear['id']!='636507'
    rows, _, _=derived.bank(bench.TEMPLATE_DIR,bench.text_canvas,bench.abin_vec)
    assert len(rows)>45 and all(r['name'] not in pending for r in rows)
    for row in data['items']:
        if row.get('art'):
            with Image.open(root/row['art']) as im:
                assert list(im.size)==row['art_size']
                if row['source']=='S2 关联手牌原图': assert im.size==(202,141)


def test_derived_match_needs_agreement_between_named_strip_and_art():
    root=bench.TEMPLATE_DIR/derived.BANK_DIR
    data=json.loads((root/'manifest.json').read_text())
    bear=next(r for r in data['items'] if r['name']=='始祖熊灵')
    talent=next(r for r in data['items'] if r['name']=='魔力扭蛋')
    view=Image.new('RGB',(404,376))
    with Image.open(root/bear['art']) as im:
        view.paste(im,(0,212))
    opts=(bench.TEMPLATE_DIR,bench.text_canvas,bench.abin_vec)
    with Image.open(root/bear['title']) as title, Image.open(root/talent['title']) as wrong:
        hit=derived.match(view,(0,0,404,376),404,title,*opts)
        assert hit and hit[0]=='始祖熊灵'
        assert derived.match(view,(0,0,404,376),404,wrong,*opts) is None
        assert derived.match(view,(0,0,190,376),404,title,*opts) is None

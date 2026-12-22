"""Initialize a versioned, bench-only supplemental bank from verified S2 card identities."""
import argparse
from collections import defaultdict, Counter
import csv
import hashlib
import json
from pathlib import Path
import re
from PIL import Image


def norm(text):
    return re.sub(r'[\s·・:：]+', '', text)


def read_pending(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as fh:
        return [r['核对名称'] for r in csv.DictReader(fh)
                if any(x != '限定候选、容器或场景另列' for x in r['来源类别'].split('｜'))
                and not r['备战席覆盖结论'].startswith('已启用')]


def build(index_dir, scope_csv, output):
    source = json.loads((index_dir/'关联卡牌索引.json').read_text())
    if (source['dataset'], source['patch']) != ('s2-live-20261210','2.0.1.2'):
        raise ValueError('wrong source version')
    wanted=read_pending(scope_csv)
    if len(wanted)!=58 or len(set(wanted))!=58:
        raise ValueError('expected 58 distinct gaps from the audited scope')
    cards=defaultdict(list); samples=defaultdict(list)
    for card in source['cards']:
        cards[norm(card['name'])].append(card)
    for row in source.get('live_bench_samples', ()):
        samples[norm(row['name'])].append(row)
    output.mkdir(parents=True,exist_ok=True)
    (output/'assets').mkdir(exist_ok=True)
    result=[]
    main_path = output.parent/'manifest.json'
    main = json.loads(main_path.read_text()) if main_path.is_file() else None
    for name in wanted:
        if name == '云中君' and main:
            formal, raw_id = '神巫·云中神君', '1015061'
            matches = [main['templates'][k] for k in main['scenes']['备战席位']
                       if str(main['templates'][k]['card_id']) == raw_id
                       and main['templates'][k]['name'] == formal]
            kinds = {r['kind'] for r in matches if
                     (main_path.parent/main['assets'][r['asset']]['path']).is_file()}
            if {'卡名', 'Benth', '上部左1-3'} <= kinds:
                result.append({'name':formal, 'lookup_alias':name, 'id':raw_id,
                               'state':'复用现有备战席模板', 'reference_ids':[raw_id],
                               'source':'S2 英雄正式模板；旧称由用户确认', 'reason':''})
                continue
        found=cards[norm(name)]
        eligible=[c for c in found if '手牌来源候选' in c['roles'] and c.get('image') and c.get('source_sha256')]
        row={'name':name,'state':'待补正确牌面','reference_ids':[c['card_id'] for c in found],
             'source':'','reason':'缺独立手牌原图或身份尚不能确认'}
        if len(eligible)==1:
            card=eligible[0]
            full=index_dir/card['image']
            if hashlib.sha256(full.read_bytes()).hexdigest()!=card['source_sha256']:
                raise ValueError(f'wrong image: {name}')
            with Image.open(full) as im:
                canonical=im.convert('RGB').resize((404,564),Image.Resampling.LANCZOS)
            title=canonical.crop((24,296,379,353))
            art=canonical.crop((0,212,202,353))
            row.update(id=card['card_id'],state='已初始化',source='S2 关联手牌原图',
                       identity_verified_by='pinned reference id and image checksum',
                       source_sha256=card['source_sha256'],source_url=card['source'],reason='')
        elif name=='传世珍宝' and samples[norm(name)]:
            # No independently published card image. This hand copy is human-
            # labeled and selected from the existing 86-slot audit.
            seed=next(s for s in samples[norm(name)] if s['frame']==821)
            with Image.open(index_dir/seed['名条']) as im:
                title=im.convert('RGB').copy()
            with Image.open(index_dir/seed['原牌']) as im:
                view=im.convert('RGB'); w,h=view.size
                # The audited source slot (821/7) shows 80.814% of full width.
                # Use its measured full width, not a fraction of visible width.
                full_width=round(w/.80814)
                if w<round(full_width/2):raise ValueError('seed is too narrow')
                art=view.crop((0,round(h*212/376),round(full_width/2),round(h*353/376)))
            row.update(id='live-chuanshizhenbao',state='已初始化',source='已人工标注的实机手牌',
                       identity_verified_by='reviewed live frame 821 slot 7',training_sample=seed['sample'],
                       source_sha256=hashlib.sha256((index_dir/seed['原牌']).read_bytes()).hexdigest(),reason='')
        if row['state']=='已初始化':
            filekey=row['id']
            row['title']=f'assets/{filekey}_名条.png'
            row['art']=f'assets/{filekey}_左半宽.png'
            title.save(output/row['title'])
            art.save(output/row['art'])
            row['title_size']=list(title.size)
            row['art_size']=list(art.size)
        result.append(row)
    manifest={'schema':1,'dataset':source['dataset'],'patch':source['patch'],'scene':'备战席位',
              'template_profile':'left_half_center_quarter','items':result}
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('index','scope','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    doc=build(a.index,a.scope,a.output)
    print(Counter(x['state'] for x in doc['items']))
    print('pending:',[(x['name'],x['reason']) for x in doc['items'] if x['state']=='待补正确牌面'])

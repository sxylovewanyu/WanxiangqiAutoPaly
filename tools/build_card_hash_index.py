"""Build the two-region hash index from a reviewed crop CSV; also create a time holdout."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import json
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wanxiangqi_card_hash as ch


def read_source(source):
    with Path(source).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_categories():
    catalog = json.loads(ch.REFERENCE.read_text())
    out = defaultdict(set)
    for scene_cn, scene in [("商店","shop"),("备战席位","bench")]:
        for k in catalog["scenes"][scene_cn]:
            v = catalog["templates"][k]
            cat = {"英雄牌":"英雄","装备牌":"装备","效果牌":"效果"}.get(v["category"],v["category"])
            if cat in {"英雄","装备","效果"}:
                out[scene,v["name"]].add(cat)
    return {k:next(iter(v)) for k,v in out.items() if len(v)==1}


def load_candidates(rows, cats):
    for r in rows:
        scene = {"商店":"shop","备战席":"bench"}.get(r["来源"])
        path = ch.ROOT / r["原文件"]
        if not scene or not path.is_file() or not path.resolve().is_relative_to(ch.ROOT/"日志/裁片归档"):
            continue
        name = r["名称"]
        cat = cats.get((scene,name))
        s = float(r["得分"] or 0)
        method = r["方法"]
        # Archive labels were inferred. Admit only independently corroborated
        # shop examples or clearly separable bench titles, not debug action labels.
        seed = cat and (
            (scene=="shop" and method=="卡图特征+名条校验" and s>=8)
            or (scene=="bench" and (
                (method=="名条" and s>=.87)
                or (method=="名条+卡图" and s>=.76)
            )))
        yield path.stat().st_mtime, path, scene, name, cat, bool(seed)


def save(path, features, names, cats):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as out:
        np.savez_compressed(out, schema=ch.SCHEMA, reference=ch.reference_digest(),
            ah=np.asarray([f.art_hash for f in features],dtype=np.uint64),
            th=np.asarray([f.title_hash for f in features],dtype=np.uint64),
            art=np.asarray([f.art for f in features],dtype=np.int8),
            title=np.asarray([f.title for f in features],dtype=np.int8),
            scene=np.asarray([f.profile[0] for f in features]), w=[f.profile[1] for f in features],
            h=[f.profile[2] for f in features], names=names, cats=cats)
    tmp.replace(path)


def build(source, path):
    rows=list(load_candidates(read_source(source),load_categories()))
    cutoff={scene: sorted(t for t,p,s,*_ in rows if s==scene)[int(sum(s==scene for t,p,s,*_ in rows)*.75)]
            for scene in {"shop","bench"} if any(s==scene for t,p,s,*_ in rows)}
    # Most confidence at equal bucket; index diverse fingerprints, not almost-identical JPEGs.
    groups=defaultdict(list); conflicts=set(); exact={}
    from tools import bench_identify as bi
    def add(f, name, cat):
        if f is None:
            return
        key=(*f.profile,f.art_hash,f.title_hash)
        if key in exact and exact[key] != (name,cat):
            conflicts.add(key)
        exact[key]=name,cat
        group=groups[(*f.profile,name,cat)]
        if len(group)<12 and not any((f.art_hash^x.art_hash).bit_count()<=2
                and (f.title_hash^x.title_hash).bit_count()<=2 for x in group):
            group.append(f)
    for t,p,scene,name,cat,seed in sorted(rows,key=lambda q:(q[0],str(q[1]))):
        if not seed or t>=cutoff[scene]:
            continue
        with Image.open(p) as im:
            if scene=="bench":
                mat, labels=bi._art_mat(im.width)
                art, quality, runner=bi._rank(mat@bi._art_vec(im),labels)
                # Auto archive title scores are not ground truth. Require the
                # independent official card artwork to agree before using a seed.
                if art!=name or quality<.60 or quality-runner<.12:
                    continue
            f=ch.extract(im,scene)
            views=[f] if f is not None else []
            if f is not None and scene=="bench" and im.width >= 115 and len(name) <= 5:
                # Crowded-bench cards are clipped on the right, not scaled down.
                # Re-create that visible left fragment at the same height; never
                # infer an unseen right crop from a compressed sample.
                widths={139:(85,91,98,106,116,128),144:(88,96,104,115,128)}[im.height]
                for w in widths:
                    if w >= im.width-2:
                        continue
                    clipped=ch.extract(im.crop((0,0,w,im.height)),scene)
                    # Dismiss a near-empty title and require plausible visual text
                    # to remain in frame. Lookup still verifies both exact regions.
                    if clipped is not None:
                        views.append(clipped)
        for f in views:
            add(f,name,cat)
    reviewed=json.loads(ch.REVIEWED.read_text())
    for r in reviewed.get("bench_dark",[]):
        p=ch.ROOT/r["path"]
        # The shipped table works without private local logs; on rebuild do not
        # silently substitute an unreviewed file or a later holdout sample.
        if not p.is_file() or not p.resolve().is_relative_to(ch.ROOT/"日志/裁片归档"):
            continue
        if sha256(p.read_bytes()).hexdigest()!=r["sha256"] or p.stat().st_mtime>=cutoff.get("bench",0):
            continue
        if r["name"]!="万镜":
            continue
        with Image.open(p) as im:
            add(ch.extract(im,"bench_dark"),r["name"],"秘技")
            if im.width>=115:
                widths={139:(85,91,98,106,116,128),144:(88,96,104,115,128)}.get(im.height,())
                for w in widths:
                    if w<im.width-2:
                        add(ch.extract(im.crop((0,0,w,im.height)),"bench_dark"),r["name"],"秘技")
    features=[]; names=[]; cats=[]
    for (*profile,name,cat), ff in sorted(groups.items()):
        for f in ff:
            if (*f.profile,f.art_hash,f.title_hash) not in conflicts:
                features.append(f); names.append(name); cats.append(cat)
    if not features:
        raise ValueError("no eligible reference crops; previous index preserved")
    save(path, features,names,cats)
    result={"cutoffs_unix":cutoff,
            "index":{scene:{"rows":sum(f.profile[0]==scene for f in features),
                "names":len({n for f,n in zip(features,names) if f.profile[0]==scene})}
                for scene in sorted({f.profile[0] for f in features})},
            "conflicting_keys_excluded":len(conflicts)}
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("--out",type=Path,default=ch.INDEX_FILE)
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    m=build(a.source,a.out)
    if a.report:
        a.report.write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(m,ensure_ascii=False))

if __name__=="__main__":
    main()

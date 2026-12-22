"""Build a scene-scoped S2 bench catalog from a pinned snapshot and media cache."""
import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from pathlib import Path

from PIL import Image

DATASET="s2-live-20261210"
SCENE="备战席位"
RANGES={"hero":("英雄牌",98),"effect":("效果牌",118),
        "equipment":("装备牌",110),"talent":("天赋牌",295)}
TITLE=(24,296,379,353)
LEFT=(0,0,404//3,376)


def verified(path, expected):
    data=path.read_bytes()
    if sha256(data).hexdigest()!=expected:
        raise ValueError(f"source checksum mismatch: {path.name}")
    return data


def build(snapshot, sources, current, dest):
    version=json.loads((snapshot/"manifest.json").read_text())
    if version.get("datasetId")!=DATASET:
        raise ValueError("unexpected S2 snapshot")
    d=json.loads((current/"manifest.json").read_text())
    if d["schema_version"]!=2:raise ValueError("expected v2 template manifest")
    old={key:d["templates"][key] for key in d["scenes"][SCENE]}
    other={key for s,keys in d["scenes"].items() if s!=SCENE for key in keys}
    for key in set(old)-other: del d["templates"][key]
    d["scenes"][SCENE]=[]
    (dest/"images").mkdir(parents=True,exist_ok=True)
    counts=Counter(); new_ids=set()
    def emit(cat, row, kind, crop, source_hash, image_field):
        fname=io.BytesIO()
        crop.save(fname,format="PNG",optimize=False)
        data=fname.getvalue(); digest=sha256(data).hexdigest()
        rel=f"images/{digest}.png"
        (dest/rel).write_bytes(data)
        d["assets"][digest]={"path":rel,"width":crop.width,"height":crop.height}
        rid=str(row["rawId"]); key=f"bench_s2/{cat}/{rid}/{kind}"
        d["templates"][key]={"category":cat,"kind":kind,"card_id":rid,"name":row["name"],
                             "asset":digest,"dataset_id":DATASET,"source_id":rid,
                             "source_image_sha256":source_hash,
                             "source_field":image_field,"art_kind":row.get("imageKind")}
        d["scenes"][SCENE].append(key);counts[cat,kind]+=1
        new_ids.add((cat,rid,row["name"],kind))
    for kind,(cat,n) in RANGES.items():
        rel=f"explorer-catalogs/{kind}.json"
        # The snapshot records catalog checksums under `resources`.
        expected=version["resources"][rel]
        expected=expected["sha256"] if isinstance(expected,dict) else expected
        doc=json.loads(verified(snapshot/rel,expected))
        if len(doc["items"])!=n or doc["currentCount"]!=n:
            raise ValueError(f"unexpected {kind} catalog count")
        for row in doc["items"]:
            for field in (("cardImage","awakeImage") if kind=="hero" else ("cardImage",)):
                url=row[field]
                if not url.startswith(f"/datasets/{DATASET}/media/"):
                    raise ValueError("unbound card image")
                h=Path(url).stem
                with Image.open(io.BytesIO(verified(Path(sources[h]),h))) as im:
                    card=im.convert("RGBA").resize((404,564),Image.Resampling.LANCZOS)
                crop=card.crop((0,0,404,376))
                if field=="awakeImage":
                    emit(cat,row,"觉醒卡上2-3",crop,h,field)
                else:
                    emit(cat,row,"Benth",crop,h,field)
                    if kind!="talent":
                        emit(cat,row,"卡名",card.crop(TITLE),h,field)
                        emit(cat,row,"上部左1-3",crop.crop(LEFT),h,field)
    latest={x for x in d["scenes"][SCENE]}
    assert len(latest)==1371 and sum(counts.values())==len(latest)
    old_ids={(r["category"],r["card_id"],r["name"],r["kind"]) for r in old.values()}
    report=dict(dataset=DATASET,templates=len(latest),by_category={f"{a}/{b}":v for (a,b),v in counts.items()},
                no_longer_active=sorted(old_ids-new_ids),newly_active=sorted(new_ids-old_ids))
    (dest/"manifest.json").write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n")
    (dest/"bench_s2_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("snapshot","sources","current","out"):p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    r=build(a.snapshot,json.loads(a.sources.read_text()),a.current,a.out)
    print(r["templates"],r["by_category"],"retired",len(r["no_longer_active"]))

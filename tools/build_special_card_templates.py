"""Build shop name/portrait and bench reference crops from the versioned atlas."""
from pathlib import Path
import hashlib
import json
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import bench_identify as bench

INDEX = ROOT / "图鉴/牌面专项_S2_2.0.1.2"
OUT = ROOT / "图鉴/识别模板/专项牌面"

SHOP_SIZE = (262, 364)
# The atlas and the shop have the same name band. Wider reference-only band
# keeps long secret names; it is not used to scan neighboring live slots.
SHOP_NAME = (47, 193, 215, 228)
ATLAS_NAME = (17, 192, 245, 229)
ART = (.12, .15, .88, .45)

def portrait_crop(im):
    w,h=im.size
    return im.crop(tuple(round(v*(w if i%2==0 else h)) for i,v in enumerate(ART)))

def save(im,p):
    im.save(OUT/p)
    return str(p)

def main():
    (OUT/"name").mkdir(parents=True,exist_ok=True)
    (OUT/"art").mkdir(exist_ok=True)
    (OUT/"bench").mkdir(exist_ok=True)
    (OUT/"shop").mkdir(exist_ok=True)
    doc=json.loads((INDEX/"牌面索引.json").read_text())
    refs=json.loads((INDEX/"实机备战席/实机索引.json").read_text())
    rows={}
    for q in doc["cards"]:
        if q["kind"]=="player_ability_info" and q["key"]!="player-jing:info:92199":
            continue  # archive info cards are not deck/hand actions
        face=q["face"]
        if not face:continue
        with Image.open(INDEX/face["path"]) as im:
            c=im.convert("RGB").resize(SHOP_SIZE,Image.LANCZOS)
        key=q["key"]
        stem=key.replace(":","_")
        u=q["use"]
        stage=("shop_effect" if q["kind"]=="effect" else
               "candidate_only" if u["interaction_context"]=="choice_option" or
                 (u["target_mode"] in {"not_applicable","unknown"} and q["name"] not in {"镜像","无穷镜像"}) else
               "bench_card")
        rows[key]=dict(key=key,name=q["name"],kind=q["kind"],raw_id=q["raw_id"],stage=stage,
                       fleeting=q["fleeting"],tier=q.get("tier"),player_id=q.get("player_id"),
                       use_target_mode=u["target_mode"],source_url=q["source_url"],
                       title=save(c.crop(ATLAS_NAME),Path("name")/(stem+".png")),
                       shop_title=save(c.crop(SHOP_NAME),Path("shop")/(stem+".png")) if stage=="shop_effect" else None,
                       art=save(portrait_crop(c),Path("art")/(stem+".png")),
                       bench=[])
    # Exact human-visible OCR labels from the existing log screenshots. The
    # title center must fall safely in its own slot, even when cards overlap.
    ids={"古币":"effect-311002","镜像":"player-jing:card:92100","无穷镜像":"player-jing:info:92199"}
    for ref in refs:
        p=ROOT/ref["source"]
        if hashlib.sha256(p.read_bytes()).hexdigest()!=ref["source_sha256"]:
            raise ValueError(f"source changed: {p.name}")
        with Image.open(p) as im:
            frame=im.convert("RGB").resize((bench.W,bench.H),Image.LANCZOS)
        hit=bench.judge_mod().judge_image(frame,p.name)
        skill=bool(hit.get("skill_present"))
        top,bottom=bench.YBAND["skill" if skill else "plain"]
        boxes=bench.boxes_for(skill, int(hit.get("slot_count") or 0),crop_left=hit.get("crop_left"))
        board_left,_,board_right,_=ref["roi_xyxy"]
        per_slot={}
        for obs in ref["label_hints"]:
            name=obs["name"]
            centre=bench.W*(board_left+(board_right-board_left)*(obs["relative_label_left"]+.5*obs["relative_label_width"]))
            target=next((i for i,(x0,x1) in enumerate(boxes) if x0+12<=centre<=x1-12),None)
            if target is not None:
                per_slot.setdefault(target,[]).append(name)
        for i,names in per_slot.items():
            if len(names)!=1:continue
            name=names[0]
            if name=="无穷镜像" and not (skill and i==0):
                continue
            row=rows[ids[name]]
            x0,x1=boxes[i]
            card=frame.crop((x0,top,x1,bottom))
            nb=bench.name_box(card.width,card.height)
            tag=f"{p.name[:6]}_{i+1:02d}"
            name_rel=save(card.crop(nb),Path("bench")/(tag+"_name.png"))
            card_rel=save(card,Path("bench")/(tag+"_card.png"))
            row["bench"].append(dict(card=card_rel,title=name_rel,slot=i+1,width=card.width,
                                     source_sha256=ref["source_sha256"],source_name=p.name))
    manifest=dict(schema_version=1,patch=doc["patch"],shop_size=SHOP_SIZE,shop_name=SHOP_NAME,art_box=ART,
                  cards=list(rows.values()))
    (OUT/"manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    print("special templates",len(rows),"shop",sum(q["shop_title"] is not None for q in rows.values()),
          "real bench",[(q["name"],len(q["bench"])) for q in rows.values() if q["bench"]])

if __name__=="__main__":main()

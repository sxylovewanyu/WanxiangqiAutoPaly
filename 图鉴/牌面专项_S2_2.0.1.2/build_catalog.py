"""Build an offline visual catalog from the versioned public atlas snapshot."""
import collections
import concurrent.futures
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urljoin

from PIL import Image, ImageDraw, ImageFont, ImageOps
from card_use import make_use, write_use_index

ROOT = Path(__file__).resolve().parent
HOST = "https://wzwxq.com"
DATASET = "s2-live-20261210"
BASE = f"{HOST}/datasets/{DATASET}/"
SCOPE = ("effect", "player_secret_reward_or_option", "player_skill_card_or_option",
         "player_related_card_unclassified", "player_ability_info", "linked_atlas_card")

def pull(url, path):
    if not url.startswith(BASE):
        raise ValueError("unexpected asset origin")
    subprocess.run(("curl", "-fsSL", "--retry", "1", "--max-time", "15", url, "-o", str(path)),
                   check=True, capture_output=True)

def dataset(in_dir, path):
    fp = in_dir / path.rsplit("/", 1)[-1]
    if not fp.exists():
        pull(BASE + path, fp)
    return json.loads(fp.read_text())

def url(path):
    return urljoin(HOST, path) if path else None

def fleeting(text):
    return bool(re.match(r"^转瞬(?:\s|[：:]|$)", (text or "").strip()))

def digest(fp):
    with fp.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def fetch_asset(asset_url):
    name = asset_url.rsplit("/",1)[-1]
    if not re.fullmatch(r"[a-f\d]{64}\.webp", name):
        return None, "unexpected_file_name"
    rel = f"assets/{name}"
    dest = ROOT / rel
    try:
        if not dest.exists():
            part = dest.with_suffix(".part")
            pull(asset_url, part)
            with Image.open(part) as im:
                im.load()
            part.replace(dest)
        with Image.open(dest) as im:
            im.load()
            w,h = im.size
        return {"path":rel,"width":w,"height":h,"sha256":digest(dest),"bytes":dest.stat().st_size}, None
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        return None, str(exc.__class__.__name__)

def asset_ref(assets, link):
    return dict(assets[link], source_url=link) if link in assets else None

def write_index(rows, players, assets, errors, provenance):
    counts = dict(collections.Counter(r["kind"] for r in rows))
    counts.update(fleeting=sum(r["fleeting"] is True for r in rows),
                  records=len(rows), players=len(players),
                  decoded_images=len(assets), download_failures=len(errors),
                  missing_face_records=sum(r["face"] is None for r in rows))
    meta = {
        "schema_version":1, "dataset_id":DATASET, "patch":"2.0.1.2",
        "mode":"万象大赛（正式服图鉴来源，非万象速决复核）",
        "source_manifest":BASE+"manifest.json","sources":provenance,"counts":counts,
        "fleeting_rule":"回合结束自毁，出售无能量。unknown/null 代表没确认，不能当作否。",
        "usage":"图鉴牌面用于候选检索；非实机裁片，不授权拖拽。附卡不推断为可操作手牌。",
        "players":players,"cards":rows,"asset_failures":errors,
        "unresolved_preview_links":[
            {"from": r["key"], "player_id":r["player_id"],"raw_id":raw}
            for r in rows for raw in r.get("related_card_ids",[])
            if not any(q["raw_id"] == raw and (q["player_id"] == r["player_id"] or q["player_id"] is None)
                       and q["kind"] != "player_ability_info" for q in rows)
        ],
    }
    (ROOT/"牌面索引.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n")
    cols=("key","name","kind","raw_id","player_id","player_name","fleeting","source_url")
    with (ROOT/"牌面索引.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow((*cols,"face_path","thumb_path"))
        for r in rows:
            writer.writerow([r.get(k) for k in cols]+[(r.get(k) or {}).get("path") for k in ("face","thumb")])
    return counts

def gallery(rows):
    headings = {
        "effect":"效果牌","linked_atlas_card":"棋手关联的图鉴牌","player_secret_reward_or_option":"秘技奖励／候选",
        "player_skill_card_or_option":"技能产出／候选",
        "player_related_card_unclassified":"棋手关联卡（用途待核）",
        "player_ability_info":"棋手图鉴说明卡（不凭此确认手牌身份）",
    }
    e=lambda v:html.escape(str(v),quote=True)
    sections={}
    for r in rows:
        section="转瞬牌（牌面明示）" if r["fleeting"] is True else headings[r["kind"]]
        p=r["face"]
        img=f'<a href="{e(p["path"])}"><img loading="lazy" src="{e(p["path"])}" alt="{e(r["name"])}"></a>' if p else "<p>暂无可用牌面</p>"
        sub=" · ".join(str(q) for q in (r.get("player_name"),r.get("section_type"),r["raw_id"]) if q)
        sections.setdefault(section,[]).append(f'<article>{img}<b>{e(r["name"])}</b><small>{e(sub)}</small></article>')
    sections = dict(sorted(sections.items(),key=lambda q: (not q[0].startswith("转瞬"), q[0])))
    body="".join(f"<h2>{e(k)}（{len(tiles)}）</h2><section>{''.join(tiles)}</section>" for k,tiles in sections.items())
    (ROOT/"浏览牌面.html").write_text(f"""<!doctype html><meta charset=utf-8><title>王者万象棋｜S2 牌面</title>
<style>body{{background:#101522;color:#eef2ff;font:16px system-ui;margin:28px}}section{{display:grid;grid-template-columns:repeat(auto-fill,minmax(135px,1fr));gap:14px}}article{{background:#1b2539;border-radius:8px;padding:8px;display:grid;gap:5px}}small{{color:#b9c7e3}}img{{width:100%;height:175px;object-fit:contain}}a{{color:#a8c8ff}}</style>
<h1>王者万象棋｜S2 牌面</h1><p>2.0.1.2 · 本地图鉴参考，不是实战裁片。点牌面查看原图。</p>{body}""")

def contact_sheet(rows):
    names={"古币","破损古币","精致古币","万镜","镜像","镜像之力","超绝可爱小鹿","超级扭蛋机","古币多多","小鹿的庇护"}
    picked=[r for r in rows if r["face"] and (r["fleeting"] is True or r["name"] in names or r["name"].startswith("神奇小鹿"))]
    first={"古币":0,"破损古币":1,"精致古币":2,"古币多多":3,"镜像之力":4,"万镜":5,"镜像":6,"超绝可爱小鹿":7}
    picked.sort(key=lambda r:(first.get(r["name"],9 if r["player_id"]=="player-yaomei" else 10),r["name"],r["kind"]))
    w,h=184,252
    out=Image.new("RGB",(w*6,76+h*((len(picked)+5)//6)),"#111827")
    draw=ImageDraw.Draw(out)
    font_path="/System/Library/Fonts/STHeiti Medium.ttc"
    font=ImageFont.truetype(font_path,19)
    title=ImageFont.truetype(font_path,32)
    draw.text((21,19),"S2 牌面对照｜转瞬、万镜与神奇小鹿",font=title,fill="#f8fafc")
    for i,r in enumerate(picked):
        x,y=(i%6)*w,76+(i//6)*h
        with Image.open(ROOT/r["face"]["path"]) as im:
            pix=ImageOps.contain(im.convert("RGBA"),(w-18,h-47))
        out.paste(pix,(x+(w-pix.width)//2,y),pix)
        text=r["name"]+("（说明）" if r["kind"]=="player_ability_info" else "")
        draw.text((x+w//2,y+h-28),text,font=font,anchor="mt",fill="#f1f5f9")
    out.save(ROOT/"重点牌面对照.jpg",quality=88,optimize=True)

def main(in_dir):
    paths=("manifest.json","explorer-catalogs/effect.json","players.json","explorer-catalogs/equipment.json")
    manifest, effects, pdata, equipment=[dataset(in_dir,p) for p in paths]
    assert manifest["datasetId"]==DATASET and manifest["patchId"]=="2.0.1.2"
    provenance={}
    for p in paths:
        got=digest(in_dir/p.rsplit("/",1)[-1])
        expected=manifest["resources"].get(p,{}).get("sha256")
        provenance[p]={"url":BASE+p,"sha256":got,"manifest_hash_matches":got==expected if expected else None}
    r=[]
    players=[]
    for c in effects["items"]:
        r.append(dict(key=c["id"], name=c["name"],kind="effect",raw_id=c["rawId"],
                      player_id=None,player_name=None,section_type=None,
                      fleeting=fleeting(c.get("descriptionPlain")),
                      faction=c.get("faction"),tier=c.get("quality"),
                      face_url=url(c.get("cardImage") or c.get("image")),thumb_url=url(c.get("thumbnail")),
                      face_kind=c.get("imageKind"),
                      source_url=f"{HOST}/explore/{c['id']}?dataset={DATASET}"))
    for p in pdata["items"]:
        pid=p["id"]
        base=f"{HOST}/players/{pid}?dataset={DATASET}"
        players.append({"id":pid,"name":p["name"],
                        "search_aliases":["瑶"] if pid=="player-yaomei" else [],
                        "avatar_url":url(p.get("avatar")),"source_url":base})
        relation=collections.defaultdict(set)
        for s in p["skillSections"]:
            for c in s.get("cards",[]):
                for arg in c.get("previewCardIDs",[]):
                    relation[str(arg)].add(s["type"])
                r.append(dict(key=f"{pid}:info:{c['id']}", name=c["name"],kind="player_ability_info",
                              raw_id=str(c["id"]),player_id=pid,player_name=p["name"],section_type=s["type"],
                              fleeting=None,face_url=url(c.get("path")),thumb_url=url(c.get("thumbnail")),
                              related_card_ids=[str(n) for n in c.get("previewCardIDs",[])],
                              source_url=base+"#"+s["anchor"]))
        for c in p["datasetReading"]["otherCards"]:
            cid=str(c["id"])
            tags=sorted(relation[cid])
            kind=("player_secret_reward_or_option" if "秘技" in tags else
                  "player_skill_card_or_option" if "技能" in tags else "player_related_card_unclassified")
            r.append(dict(key=f"{pid}:card:{cid}", name=c["name"],kind=kind,raw_id=cid,
                          player_id=pid,player_name=p["name"],section_type="、".join(tags) or None,
                          fleeting=True if fleeting(c.get("description")) else None,
                          face_url=url(c.get("path")),thumb_url=url(c.get("thumbnail")),
                          source_url=base+f"&reference={cid}"))
    referenced = {rid for q in r for rid in q.get("related_card_ids",[])}
    known_ids = {q["raw_id"] for q in r}
    for c in equipment["items"]:
        if c["rawId"] not in referenced - known_ids:
            continue
        r.append(dict(key=c["id"],name=c["name"],kind="linked_atlas_card",
                      raw_id=c["rawId"],player_id=None,player_name=None,section_type="装备",
                      fleeting=None, face_url=url(c.get("cardImage") or c.get("image")),
                      thumb_url=url(c.get("thumbnail")),
                      source_url=f"{HOST}/explore/{c['id']}?dataset={DATASET}"))
    assert len({q["key"] for q in r})==len(r)
    assert len(players)==manifest["counts"]["player"] and len(effects["items"])==manifest["counts"]["effect"]
    paths=set(q["face_url"] for q in r if q["face_url"])
    paths.update(q["thumb_url"] for q in r if q["thumb_url"] and
                 (q["fleeting"] or q["kind"]=="player_secret_reward_or_option" or
                  q["player_id"] in {"player-jing","player-yaomei"}))
    paths.update(p["avatar_url"] for p in players if p["avatar_url"])
    (ROOT/"assets").mkdir(exist_ok=True)
    assets,errors={},{}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for path,(found,err) in zip(sorted(paths),pool.map(fetch_asset,sorted(paths))):
            (assets if found else errors)[path]=found or err
    for q in r:
        q["face"]=asset_ref(assets,q["face_url"])
        q["thumb"]=asset_ref(assets,q["thumb_url"])
    for p in players:
        p["avatar"]=asset_ref(assets,p["avatar_url"])
    for q in r:
        q["use"] = make_use(q)
    print("target_modes",write_use_index(ROOT,r))
    counts=write_index(r,players,assets,errors,provenance)
    gallery(r)
    contact_sheet(r)
    print(json.dumps(counts,ensure_ascii=False))
    print("provenance",provenance)
    for q in r:
        if q["face"] is None: print("missing",q["name"],q["kind"],q["face_url"])

if __name__=="__main__":
    main(Path(sys.argv[1]))

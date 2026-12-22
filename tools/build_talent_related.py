"""Build the S2 talent-to-card inventory with verified artwork from the pinned catalog."""
import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

DATASET = "s2-live-20261210"
BASE = "https://wzwxq.com"
CATALOGS = ("talent", "hero", "effect", "equipment")
CHOOSE = {"637018021", "63701801"}
BATTLE = {"6363061", "6367201", "6367202", "6367203", "60110", "60100", "31280", "314009"}
UNCLEAR = {"41128", "33001"}
HAND_TEXT = {
 "636206": ("传世珍宝",), "636316": ("挂帅",), "614004": ("2阶效果锦囊","3阶效果锦囊"),
 "614007": ("4阶效果锦囊","5阶效果锦囊"), "636402": tuple(f"{i}阶效果锦囊" for i in range(1,6)),
 "613003": ("装备箱",), "614002": ("装备箱",), "613008": ("装备箱",),
 "730010": ("开局狂飙",), "730009": ("妙音",), "730008": ("精选武装",),
 "730006": ("人才搜寻",), "730005": ("快速成长",), "730003": ("全员增幅",),
 "671020": ("珍品宝箱",), "671019": ("5阶英雄兑换券",), "636204": ("古币机",),
 "681010": ("扩编名额的可购买项",), "681011": ("扩编高峰的可购买项",),
}
NON_CARD_TEXT = {"古币机", "扩编名额的可购买项", "扩编高峰的可购买项"}
NAMES = re.compile(r"[\s·・【】]+")

def canonical(s):
    return NAMES.sub("",s)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def validated(snapshot, manifest, relative):
    b = (snapshot/relative).read_bytes()
    if digest(b) != manifest["resources"][relative]["sha256"]:
        raise ValueError(f"catalog checksum mismatch: {relative}")
    return json.loads(b)

def png(image, path):
    image.save(path, format="PNG")

def build(snapshot, cached, out, allow_network=False):
    m=json.loads((snapshot/"manifest.json").read_text())
    if (m["datasetId"],m["patchId"]) != (DATASET,"2.0.1.2"):
        raise ValueError("wrong version")
    catalogs={k:validated(snapshot,m,f"explorer-catalogs/{k}.json")["items"] for k in CATALOGS}
    assert len(catalogs["talent"])==295
    byid={c["rawId"]:c for r in catalogs.values() for c in r}
    cards={}
    edges={}
    parents={}
    def add(parent, child, source, role):
        key=child.get("rawId") or "text:"+child["name"]
        cards[key]=cards.get(key,child)
        edges.setdefault((parent["rawId"],key),dict(talent_id=parent["rawId"], talent=parent["name"],
            card_id=key, card=child["name"], evidence=source, role=role))
    for parent in catalogs["talent"]:
        for field in ("relatedCards","derivedCards"):
            for child in parent[field]:
                k=child["rawId"]
                role=("选择选项" if k in CHOOSE else "战斗召唤或形态" if k in BATTLE else
                    "用途待核" if k in UNCLEAR else "普通卡关联" if k in byid else "手牌来源候选")
                add(parent,child,field,role)
    # All explicitly named text omissions are retained, but random pools are
    # recorded as pool descriptions, not expanded into invented fixed rewards.
    byname=collections.defaultdict(list)
    for key,card in {**byid,**cards}.items():
        if card["type"]!="天赋牌" or key not in byid:
            byname[canonical(card["name"])].append(card)
    prefixes=sorted(byname,key=len,reverse=True)
    text_action=re.compile(r"(?:获得|再获得|领取|发放|生成)(?:至多|额外|随机|永久|每回合|各|立即|[0-9一二三四五六七八九十两]+[张件枚个]){0,5}\s*(?:天赋牌|装备牌|英雄牌|效果牌)?\s*([\u4e00-\u9fff0-9·：]{2,})")
    for parent in catalogs["talent"]:
        rid=parent["rawId"]
        t=parent["descriptionPlain"]
        named=set(HAND_TEXT.get(rid,()))
        for mm in text_action.finditer(t):
            rest=canonical(mm[1])
            n=next((n for n in prefixes if rest.startswith(n)),None)
            if n and len(byname[n])==1: named.add(byname[n][0]["name"])
        for n in sorted(named):
            if n in NON_CARD_TEXT:
                add(parent, {"name":n,"type":"场景/可购项"}, "S2 描述补录", "非备战席记录")
                continue
            found=byname[canonical(n)]
            if len(found)==1:
                child=found[0]; role="普通卡关联" if child["rawId"] in byid else "手牌来源候选"
            else:
                child={"name":n,"type":"效果锦囊" if "效果锦囊" in n else "描述关联道具"}
                role="资料有牌名，独立牌面待核"
            add(parent,child,"S2 描述补录",role)
        pool=bool(re.search(r"(随机|同名|从中|选[一二三四1-4]|[一二三四1-4]选|根据|任意)",t) and
                  re.search(r"(牌|装备|英雄|扭蛋|锦囊)",t))
        parents[rid]={"name":parent["name"],"structured_edges":sum(len(parent[f]) for f in ("relatedCards","derivedCards")),
                      "random_or_choice_rule":pool, "source":f"{BASE}/explore/{parent['id']}?dataset={DATASET}"}
    out.mkdir(parents=True,exist_ok=True)
    for name in ("sources","previews"):
        (out/name).mkdir(exist_ok=True)
    checked = {}
    def get(url):
        path=urlsplit(url)
        if path.netloc or path.query or not re.fullmatch(r"/datasets/s2-live-20261210/media/[0-9a-f]{64}\.webp",path.path):
            raise ValueError("source image is not bound to S2")
        h=Path(url).stem
        save=out/"sources"/f"{h}.webp"
        candidates=[save,snapshot.parent/"bench-media"/f"{h}.webp",snapshot/"media"/f"{h}.webp"]
        if h in cached:candidates.insert(1,Path(cached[h]))
        for source in candidates:
            if source.is_file():
                data=source.read_bytes()
                if digest(data)==h:break
        else:
            if not allow_network:raise FileNotFoundError(h)
            request=urllib.request.Request(BASE+url,headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(request,timeout=20) as r:
                if urlsplit(r.geturl()).netloc!="wzwxq.com":raise ValueError("unexpected redirect")
                data=r.read(8*1024*1024)
        if digest(data)!=h:raise ValueError("image checksum mismatch")
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            dimensions=list(im.size)
        save.write_bytes(data)
        return (h,dimensions)
    urls=sorted({c["cardImage"] for c in cards.values() if c.get("cardImage")})
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(get,url):url for url in urls}
        for job in concurrent.futures.as_completed(futures):
            url=futures[job]
            try: checked[url]=job.result()
            except Exception as exc: checked[url]=str(exc)
    outputs=[]
    for key,card in sorted(cards.items()):
        url=card.get("cardImage")
        got=checked.get(url)
        row=dict(card_id=key,name=card["name"],type=card["type"],already_in_base=key in byid,
                 roles=sorted({e["role"] for e in edges.values() if e["card_id"]==key}),
                 source=BASE+url if url else None,source_kind=card.get("imageKind"))
        if isinstance(got,tuple):
            h,dim=got
            row.update(source_sha256=h, source_size=dim, image=f"sources/{h}.webp")
            if key not in byid:
                with Image.open(out/row["image"]) as im:
                    canon=im.convert("RGB").resize((404,564),Image.Resampling.LANCZOS)
                name=f"previews/{key}.png"
                png(canon,out/name);row["preview"]=name
        elif url:row["image_issue"]=got
        outputs.append(row)
    result={"dataset":DATASET,"patch":"2.0.1.2","parents":parents,
            "cards":outputs,"relations":list(edges.values())}
    (out/"关联卡牌索引.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key in ("snapshot","paths","out"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--download",action="store_true")
    a=p.parse_args()
    r=build(a.snapshot,json.loads(a.paths.read_text()),a.out,a.download)
    print("parents",len(r["parents"]),"links",len(r["relations"]),"cards",len(r["cards"]))
    print("sources",sum(bool(c.get("image")) for c in r["cards"]), "new",sum(not c["already_in_base"] for c in r["cards"]))
    print("roles",collections.Counter(e["role"] for e in r["relations"]))
    print("issues",[(c["name"],c.get("image_issue")) for c in r["cards"] if not c.get("image")])

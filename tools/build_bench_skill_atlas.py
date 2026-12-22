from pathlib import Path
import hashlib, json, sys
from PIL import Image
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P))
from wanxiangqi import bench_skill_atlas as match
src=P/"图鉴/牌面专项_S2_2.0.1.2"
doc=json.loads((src/"牌面索引.json").read_text())
roles={"player_skill_card_or_option":"skill_option","player_secret_reward_or_option":"secret_reward"}
out=[]
for card in doc["cards"]:
    role=roles.get(card["kind"])
    if card["kind"]=="player_ability_info":
        role={"技能":"left_skill","秘技":"secret_info"}.get(card.get("section_type"))
    if not role:continue
    face=card["face"]
    p=src/face["path"]
    if hashlib.sha256(p.read_bytes()).hexdigest()!=face["sha256"]:
        raise ValueError(f"unexpected source: {p.name}")
    dst=match.ROOT/role
    dst.mkdir(parents=True,exist_ok=True)
    stem=card["key"].replace(":","_")
    icon=Path(role)/(stem+"_icon.png")
    title=Path(role)/(stem+"_name.png")
    with Image.open(p) as im:
        face=im.convert("RGB")
        match.crop(face,match.ICON).resize((64,64),Image.Resampling.LANCZOS).save(match.ROOT/icon)
        match.crop(face,match.NAME).resize((144,28),Image.Resampling.LANCZOS).save(match.ROOT/title)
    out.append(dict(key=card["key"],raw_id=card["raw_id"],name=card["name"],
                    player_id=card["player_id"],role=role,icon=str(icon),title=str(title),
                    source=card["face_url"],auto_action_verified=False))
assert len(out)==79 and sum(r["role"]=="left_skill" for r in out)==22
(match.ROOT/"manifest.json").write_text(json.dumps(dict(patch=doc["patch"],cards=out),ensure_ascii=False,indent=2)+"\n")
print("preprocessed",len(out),"cards")

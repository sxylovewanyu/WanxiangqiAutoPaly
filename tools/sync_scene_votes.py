#!/usr/bin/env python3
"""Copy the exact shared Vision matcher and calibrated bank into this project."""
from argparse import ArgumentParser
from pathlib import Path
import shutil
import json

def sync(source, destination):
    matcher = source / "src/wanxiang_vision/scene_votes.py"
    bank = source / "dataset/scene_votes"
    metadata = json.loads((bank / "catalog.json").read_text(encoding="utf-8"))
    expected = {"board_players","board_bench","board_field","board_energy","board_level"}
    if not expected <= set(metadata["features"]):
        raise ValueError("source is missing the five board feature templates")
    files = {"catalog.json"} | {ref["file"] for f in metadata["features"].values()
                                for ref in f["templates"]}
    sources = {name: (bank / name).read_bytes() for name in files}
    implementation = matcher.read_bytes()
    target = destination / "config/scene_votes"
    target.mkdir(parents=True, exist_ok=True)
    for name, raw in sources.items():
        (target / name).write_bytes(raw)
    (destination / "scene_votes_shared.py").write_bytes(implementation)
    print(f"{len(metadata['features'])} features synchronized ({len(files)-1} crops)")

if __name__ == "__main__":
    bot = Path(__file__).resolve().parents[1]
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=bot.parent / "wanxiang_vision")
    sync(parser.parse_args().source, bot)


"""从动作截图中每隔 300 帧抽取一张，检查页面分类结果与耗时。"""
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wanxiangqi.samples import input_frames
from wanxiangqi_env import ensure_dependencies


def main() -> None:
    _, frames = input_frames(())
    ensure_dependencies()
    from PIL import Image
    from wanxiangqi_state_rules import judge

    sample = frames[::300][:10]
    start = perf_counter()
    for path in sample:
        with Image.open(path) as source:
            image = source.convert("RGB")
        before = perf_counter()
        result = judge(image)
        print(f"{path.name} -> {result.label} (score={result.score:.1f}, "
              f"state={result.state}, shop={result.shop_open}) {perf_counter()-before:.3f}s")
    print(f"avg {(perf_counter()-start)/len(sample):.3f}s/帧")


if __name__ == "__main__":
    main()

"""Local evidence for planned and successfully dispatched frame-guarded input."""
from __future__ import annotations

import atexit
from datetime import datetime
from functools import lru_cache
import json
import re
import logging
import os
from pathlib import Path
from wanxiangqi.paths import ROOT as PROJECT_ROOT
from queue import SimpleQueue
from threading import Lock, Thread
from uuid import uuid4

from PIL import Image, ImageDraw


SWITCH = "WXQ_LOG_ACTION_ROI"
PIC_SWITCH = "WXQ_PIC_SAVE_FLAG"
ROOT = PROJECT_ROOT / "日志" / "裁片调试"
_log = logging.getLogger(__name__)
_lock = Lock()
_writer = None
_STOP = object()


def enabled():
    return os.environ.get(SWITCH,"1").strip().lower() not in {"0","false","no","off"}


@lru_cache(maxsize=1)
def _configured_pic_flag():
    try:
        with (PROJECT_ROOT / "config" / "coordinates.json").open(encoding="utf-8") as handle:
            return json.load(handle).get("pic_save_flag", 1)
    except (OSError, ValueError, AttributeError):
        return 1


def planned_enabled():
    raw = os.environ.get(PIC_SWITCH)
    return str(_configured_pic_flag() if raw is None else raw).strip() != "0"


class Archive:
    def __init__(self, root):
        now=datetime.now().astimezone()
        self.directory=Path(root)/now.strftime("%Y-%m-%d")/(
            now.strftime("%H%M%S")+f"_{os.getpid()}_"+uuid4().hex[:8])
        self.queue=SimpleQueue()
        self.worker=Thread(target=self._run,name="wxq-roi-archive",daemon=True)
        self.worker.start()

    def submit(self, record, before, latest):
        self.queue.put((record,before,latest))

    def submit_planned(self, label, regions):
        self.queue.put(("planned", label, regions, None))

    def close(self):
        if self.worker.is_alive():
            self.queue.put(_STOP)
            self.worker.join(timeout=10)
            if self.worker.is_alive():
                _log.warning("动作裁片留档尚未全部写完：%s",self.directory)

    def _run(self):
        seq=planned_seq=0
        while True:
            item=self.queue.get()
            if item is _STOP:
                return
            try:
                if len(item) == 4:
                    planned_seq += 1
                    self._write_planned(planned_seq, item[1], item[2])
                    continue
                seq += 1
                self._write(seq,*item)
            except (OSError,ValueError,TypeError) as exc:
                _log.warning("动作裁片留档失败（%s／%s）：%s",self.directory,seq,exc)

    def _write_planned(self, seq, label, regions):
        folder = self.directory / "准备执行"
        folder.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[\s/\\:*?\"<>|\x00-\x1f]+", "_", label).strip("._")[:48] or "未命名动作"
        for role, size, raw in regions:
            suffix = f"_{role}" if len(regions) > 1 else ""
            path = folder / f"{slug}_{seq:06d}{suffix}.png"
            Image.frombytes("RGB", size, raw).save(path, compress_level=1)

    def _write(self, seq, record, before, latest):
        folder=self.directory/f"{seq:06d}"
        folder.mkdir(parents=True)
        for i,(region,old,fresh) in enumerate(zip(record["regions"],before,latest),1):
            l,t,r,b=region["bbox_px"]
            for key,raw in (("recognition_png",old),("verified_png",fresh)):
                if raw is None:
                    continue
                name=f"{i:02d}_"+("识别帧" if key=="recognition_png" else "执行前帧")+".png"
                patch=Image.frombytes("RGB",(r-l,b-t),raw)
                patch.save(folder/name,compress_level=1)
                region[key]=name
                if key=="verified_png" or (key=="recognition_png" and fresh is None):
                    mark=_crop_input_point(record,i-1,region["bbox_px"])
                    if mark is not None:
                        x,y=mark
                        radius=max(2,min(6,min(patch.size)//16))
                        ImageDraw.Draw(patch).ellipse((x-radius,y-radius,x+radius,y+radius),
                                                      fill=(255,0,0))
                        annotated=f"{i:02d}_"+("执行前帧" if key=="verified_png" else "识别帧")+"_标点.png"
                        patch.save(folder/annotated,compress_level=1)
                        region["annotated_png"]=annotated
                        region["input_point_in_crop_px"]=mark
        record["id"]=folder.name
        # Write metadata last: a manifest marks an action with all of its PNGs.
        out=folder/"动作.json"
        out.write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        index={"id":folder.name,"time":record["time"],"label":record["label"],
               "action":record["action"],"manifest":f"{folder.name}/动作.json"}
        with (self.directory/"动作.jsonl").open("a",encoding="utf-8") as handle:
            handle.write(json.dumps(index,ensure_ascii=False)+"\n")


def _crop_input_point(record,index,bbox):
    """Translate the exact sent device/window coordinate into the validation crop."""
    points=record.get("input_points_px",())
    viewport=record.get("input_viewport")
    if index>=len(points) or not viewport:
        return None
    px,py=points[index]
    vx,vy,vw,vh=viewport
    fw,fh=record["frame_size"]
    if vw<=0 or vh<=0:
        return None
    l,t,r,b=bbox
    x=round((px-vx)*fw/vw)-l
    y=round((py-vy)*fh/vh)-t
    if not (0<=x<r-l and 0<=y<b-t):
        return None
    return x,y


def _get_writer():
    global _writer
    with _lock:
        if _writer is None:
            _writer=Archive(ROOT)
            atexit.register(_writer.close)
        return _writer


def save_planned(label, regions):
    """Queue original target crops before verification or input."""
    try:
        _get_writer().submit_planned(label, regions)
    except (RuntimeError, OSError) as exc:
        _log.warning("未能提交准备执行裁片：%s", exc)


def save_success(record, before, latest):
    """Enqueue existing RGB buffers only. PNG and log writes happen off the input path."""
    try:
        _get_writer().submit(record,before,latest)
    except (RuntimeError, OSError) as exc:
        _log.warning("动作已发送，但未能提交裁片留档：%s",exc)

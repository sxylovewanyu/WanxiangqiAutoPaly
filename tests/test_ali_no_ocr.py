from PIL import Image
from pathlib import Path
import annotate_bench as ab
import wanxiangqi_reader as reader
import wanxiangqi_strategy as strategy
import wanxiangqi_lineups as lineups
import wanxiangqi_state_rules as rules

def fail(*args, **kwargs):
    raise AssertionError("Ali must not invoke OCR")

def test_ali_ocr_engines_bypassed(monkeypatch):
    monkeypatch.setattr(lineups, "ali_mode", True)
    monkeypatch.setattr(ab, "_read_crops", fail)
    monkeypatch.setattr(reader.subprocess, "run", fail)
    image = Image.new("RGB",(100,100))
    task = reader.OcrTask("a", image)
    assert ab.read_visible_texts({"a": image}) == {"a": []}
    assert reader.ocr_tasks([task]) == {"a": ""}
    assert reader._run_tesseract(task) == ("a","")
    assert reader.ocr_region(image, {"xywh":(0,0,1,1)}) == ""

def test_ali_third_medal_template_no_ocr(monkeypatch):
    monkeypatch.setattr(lineups,"ali_mode",True)
    monkeypatch.setattr(ab,"_read_crops",fail)
    monkeypatch.setattr(reader.subprocess,"run",fail)
    view=Image.open(Path(__file__).with_name("settlement_third_single_glyph_air.png"))
    result=rules.judge(view)
    assert result.rank=="第3名"
    _,state,screen=strategy.read_frame_state(view,result,vote={},foreground_hint=(None,None))
    assert state==strategy.STATE_LOBBY
    assert screen["label"]=="现在退出"
    assert .48<screen["click"][0]<.52

def test_ali_unknown_does_not_scan_text(monkeypatch):
    monkeypatch.setattr(lineups,"ali_mode",True)
    monkeypatch.setattr(strategy,"_flip_screen_from_text",fail)
    monkeypatch.setattr(strategy,"find_text_button",fail)
    view=Image.new("RGB",(552,345))
    assert strategy.detect_state(view,rule=rules.StateRuleResult(label="未识别"))==("未识别",None)

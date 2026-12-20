from wanxiangqi_shop_slide import search_window

def test_window_uses_percent_per_side():
    assert search_window((1600,1000),(300,100,560,460)) == ((248,28,612,532),52,72)
    assert search_window((1600,1000),(300,100,560,460),horizontal_percent=10) == ((274,28,586,532),26,72)

def test_window_does_not_pad_offscreen_or_process_tiny_box():
    assert search_window((1600,1000),(300,30,560,390)) is None
    assert search_window((1600,1000),(300,100,380,200)) is None


def test_align_expands_only_if_inner_match_fails(monkeypatch):
    import wanxiangqi_shop_slide as slide
    calls = []
    def match(view,slot,is_back,percent):
        calls.append(percent)
        return "outer" if percent == 20 else None
    monkeypatch.setattr(slide,"_align",match)
    assert slide.align(None,None,None) == "outer"
    assert calls == [10,20]
    calls.clear()
    monkeypatch.setattr(slide,"_align",lambda *args: calls.append(args[-1]) or "inner")
    assert slide.align(None,None,None) == "inner"
    assert calls == [10]

from PIL import Image
import pytest


@pytest.mark.parametrize("profile,size",[("wide",(1440,810)),("narrow",(1440,900))])
def test_protection_variants_require_question_close_and_left_cancel(profile,size):
    import numpy as np
    import wanxiangqi_live_ui as ui
    regions,cancel_box=ui._PROTECTION_TEXT_LAYOUTS[profile]
    refs=ui._protection_text_templates(profile)
    image=np.full((450,720),24,dtype=np.uint8)
    for name,(x,y,X,Y) in regions.items():
        image[y:Y,x:X]=refs[name]
    view=Image.fromarray(image).resize(size)
    point=ui.protection_cancel_point(view)
    assert point and point[0]<.5 and point.bbox[2]<.5
    x,y,X,Y=regions["cancel"]
    image[y:Y,x:X]=24
    point=ui.protection_cancel_point(Image.fromarray(image).resize(size))
    assert point and .68 < point[0] < .77 and point.bbox[3] < .36
    x,y,X,Y=regions["body"]
    image[y:Y,x:X]=24
    assert ui.protection_cancel_point(Image.fromarray(image).resize(size)) is None

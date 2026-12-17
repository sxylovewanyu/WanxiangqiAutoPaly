import cv2
import numpy as np
from PIL import Image
from unittest.mock import Mock

from wanxiangqi.roi_similarity import compare
import wanxiangqi_frame_guard as fg


def patch():
    image=np.full((78,118,3),68,np.uint8)
    cv2.rectangle(image,(9,7),(105,69),(90,108,134),2)
    cv2.putText(image,"PRICE 6",(17,48),cv2.FONT_HERSHEY_SIMPLEX,.65,(225,235,239),2,cv2.LINE_AA)
    return image


def test_small_translation_and_uniform_light_shift_pass():
    a=patch()
    b=cv2.warpAffine(a,np.float32([[1,0,2],[0,1,-1]]),(a.shape[1],a.shape[0]),
                     borderMode=cv2.BORDER_REPLICATE)
    b=np.clip(b.astype(np.int16)+3,0,255).astype(np.uint8)
    r=compare(a.tobytes(),b.tobytes(),(118,78))
    assert r.passed and r.shift==(2,-1) and r.ssim>=.974


def test_a_local_digit_change_does_not_independently_cancel_generic_roi():
    a=patch();b=a.copy()
    b[29:52,77:100]=68
    cv2.putText(b,"8",(79,48),cv2.FONT_HERSHEY_SIMPLEX,.65,(225,235,239),2,cv2.LINE_AA)
    result=compare(a.tobytes(),b.tobytes(),(118,78))
    assert result.local_changes>=15 and result.passed


def test_equal_luma_hue_change_does_not_pass():
    a=np.full((48,60,3),(240,20,20),np.uint8)
    b=np.full_like(a,(20,132,20))
    assert abs(int(cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)[0,0])-int(cv2.cvtColor(b,cv2.COLOR_RGB2GRAY)[0,0]))<3
    assert not compare(a.tobytes(),b.tobytes(),(60,48)).passed


def test_large_registration_displacement_is_rejected():
    a=patch()
    b=cv2.warpAffine(a,np.float32([[1,0,5],[0,1,0]]),(118,78),
                     borderMode=cv2.BORDER_REPLICATE)
    assert not compare(a.tobytes(),b.tobytes(),(118,78)).passed


def test_real_guard_accepts_small_registration_and_sends_only_once(monkeypatch):
    a=patch()
    b=cv2.warpAffine(a,np.float32([[1,0,1],[0,1,0]]),(118,78),borderMode=cv2.BORDER_REPLICATE)
    im=Image.fromarray(a)
    box=(0.,0.,1.,1.)
    point=(.5,.5)
    sent=Mock(return_value=True)
    monkeypatch.setenv("WXQ_LOG_ACTION_ROI","0")
    with fg.bind(im,(box,),(point,)):
        assert fg.send((point,),lambda *x:(b.tobytes(),),sent)
    sent.assert_called_once()


def test_changed_pixel_ratio_is_strictly_below_twenty_percent(monkeypatch):
    from wanxiangqi import roi_similarity
    monkeypatch.setattr(roi_similarity,"_ssim",lambda *args:1.0)
    a=np.full((10,10,3),90,np.uint8)
    b=a.copy()
    b.reshape(-1,3)[:19]=104
    result_19=compare(a.tobytes(),b.tobytes(),(10,10))
    assert result_19.passed and result_19.changed==.19
    b.reshape(-1,3)[19]=104
    result_20=compare(a.tobytes(),b.tobytes(),(10,10))
    assert not result_20.passed and result_20.changed==.20

def test_local_change_is_diagnostic_only(monkeypatch):
    from wanxiangqi import roi_similarity
    monkeypatch.setattr(roi_similarity,"_ssim",lambda *args:1.0)
    a=np.full((32,32,3),100,np.uint8)
    b=a.copy()
    b[9:14,9:14]=132
    result=compare(a.tobytes(),b.tobytes(),(32,32))
    assert result.local_changes>=15
    assert result.changed<.20 and result.passed

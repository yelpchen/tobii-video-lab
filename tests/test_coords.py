from tobii_video_lab.core.coords import Geometry,letterbox
import pytest

@pytest.mark.parametrize("scale",[1,1.25,1.5,2])
def test_letterbox(scale):
    screen = (1600*scale,1000*scale)
    rect = letterbox((0,0,*screen),(1920,1080))
    g = Geometry(screen,(600,375),(1920,1080),rect)
    assert g.project((.5,.5),600)[4:] == pytest.approx([960,540,1,0,0])
    assert g.project((.5,.02),600)[6] == 0
    assert g.project((.75,.5),None)[7] is None
    assert g.project((.75,.5),600)[7] == pytest.approx(14.03624,abs=.0001)
    assert g.project(None,None)[6:] == [0,None,None]

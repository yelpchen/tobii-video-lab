import numpy as np
from tobii_video_lab.analysis.heatmap import density,blend

def test_density():
    m=density((640,360),[[150,100],[150,100],[500,250]],25)
    assert m.dtype==np.float32 and m.shape==(360,640)
    assert np.isfinite(m).all() and m.min()>=0 and m.max()==1
    assert m[100,150]>m[250,500]
    assert density((320,180),[],3).max()==0
    assert blend(np.zeros((360,640,3),np.uint8),m)[1].shape==(360,640,4)

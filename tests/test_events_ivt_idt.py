import numpy as np
from tobii_video_lab.analysis.events import gaps,ivt,idt
from tobii_video_lab.analysis.filtering import prepare
from tobii_video_lab.analysis.stats import similarity,compare,fdr
from tobii_video_lab.analysis.aoi import analyze,polygon


def test_truth():
    t=np.arange(101)/100
    xy=np.zeros((101,2))
    xy[40:46,0]=np.linspace(0,10,6)
    xy[46:,0]=10
    xy[65:77]=np.nan
    missing=np.isnan(xy[:,0])
    assert gaps(t,missing)[0]["duration_ms"]==120
    for detector in (ivt,idt):
        fix=detector(t,xy)
        assert fix==[(0,41),(45,65),(77,101)]
    xy[3:5]=np.nan
    filtered,inferred=prepare(t,xy)
    assert inferred.sum()==2 and np.isnan(filtered[70]).all()
    assert np.allclose(filtered[3],0)


def test_aoi_time_and_transition():
    area=dict(name="A",points=[[0,0],[10,0],[10,10],[0,10]],start=0,end=5,
              keyframes=[dict(t=2,points=[[20,0],[30,0],[30,10],[20,10]])])
    assert polygon(area,1)[0,0]==10
    fx=[dict(x_px=x,y_px=5,video_start_s=t,duration_ms=100) for t,x in [(1,15),(2,8),(3,25)]]
    result=analyze(fx,[area])
    assert result["metrics"][0]["revisits"]==1 and result["metrics"][0]["ttff_s"]==1
    assert result["transitions"]==[[0,1],[1,0]]


def test_similarity():
    x=np.eye(3)
    m=similarity(x,x,[[0,0]])
    assert np.isclose(m["CC"],1) and m["SIM"]==1 and m["KL"]==0 and m["NSS"]>0
    results=[compare([1,2,4],[2,5,6],k) for k in ["Wilcoxon","Mann-Whitney U","paired t","Welch t"]]
    fdr(results)
    assert all(r["p"]<=r["q_bh"]<=1 for r in results)

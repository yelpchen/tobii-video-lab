import numpy as np


def entropy(count):
    values=np.asarray(count,float).ravel()
    p=values[values>0]
    if not len(p):
        return None
    p/=p.sum()
    return float(-np.sum(p*np.log2(p)))


def spatial(track,events):
    fix=events["fixations"]
    durations=[r["duration_ms"] for r in fix]
    t=events["time"]
    dt=np.diff(t)
    exposure=dt[(dt<.1)&np.isfinite(track.raw[1:,0])].sum()
    deg=events["filtered"][:,:2]
    deg=deg[np.isfinite(deg).all(axis=1)]
    bcea=None
    if len(deg)>=3:
        bcea=float(-2*np.pi*np.log(.05)*np.sqrt(max(0,np.linalg.det(np.cov(deg.T)))))
    w,h=track.size
    grid=[int(e["x_px"]*8/w)+8*int(e["y_px"]*6/h) for e in fix if
          0<=e["x_px"]<w and 0<=e["y_px"]<h]
    transitions=np.zeros((48,48))
    for a,b in zip(grid,grid[1:]):
        transitions[a,b]+=1
    gte=(sum((entropy(row) or 0)*row.sum() for row in transitions)/transitions.sum()
         if transitions.sum() else None)
    counts=np.histogram2d(track.good[:,1],track.good[:,2],bins=(8,6),range=((0,w),(0,h)))[0]
    return dict(fixation_count=len(fix),fixation_hz=float(len(fix)/exposure) if exposure else None,
        mean_fixation_ms=float(np.mean(durations)) if fix else None,
        median_fixation_ms=float(np.median(durations)) if fix else None,total_fixation_ms=sum(durations),
        saccade_count=len(events["saccades"]),missing_gap_count=len(events["blinks"]),
        bcea95_deg2=bcea,shannon_bits=entropy(counts),sge_bits=entropy(np.bincount(grid)),
        gte_bits=float(gte) if gte is not None else None)

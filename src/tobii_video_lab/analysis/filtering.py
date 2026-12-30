import numpy as np
from scipy.signal import savgol_filter


def spans(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2)


def prepare(t,values,max_gap=.075,smooth=False):
    out=np.array(values,dtype=float,copy=True)
    valid=np.isfinite(out).all(axis=1)
    inferred=np.zeros(len(t),bool)
    for a,b in spans(~valid):
        if a and b<len(t) and 0<t[b]-t[a-1]<=max_gap:
            f=(t[a:b]-t[a-1])/(t[b]-t[a-1])
            out[a:b]=out[a-1]+f[:,None]*(out[b]-out[a-1])
            inferred[a:b]=True
    if smooth:
        for a,b in spans(valid|inferred):
            if b-a>=5:
                out[a:b]=savgol_filter(out[a:b],5,2,axis=0)
    return out,inferred


def velocity(t,xy):
    diff=np.diff(t)
    speed=np.full(len(t),np.nan)
    np.divide(np.linalg.norm(np.diff(xy,axis=0),axis=1),diff,
              out=speed[1:],where=(diff>0)&(diff<=.1))
    return speed

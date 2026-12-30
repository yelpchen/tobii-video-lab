import numpy as np
from .filtering import velocity,spans


def ivt(t,xy,threshold=30,minimum=.06,merge_gap=.075,merge_deg=.5):
    speed=velocity(t,xy)
    result=[]
    for a,b in spans(speed<=threshold):
        a-=1
        if t[b-1]-t[a]+1e-9 < minimum:
            continue
        if result:
            i,j=result[-1]
            if (t[a]-t[j-1]<=merge_gap and np.isfinite(xy[j:a]).all()
                and np.linalg.norm(xy[i:j].mean(0)-xy[a:b].mean(0))<=merge_deg):
                result[-1]=(i,b)
                continue
        result.append((a,b))
    return result


def idt(t,xy,dispersion=1,minimum=.1):
    groups=[]
    def small(i,j):
        return np.ptp(xy[i:j],axis=0).sum()<=dispersion
    for start,end in spans(np.isfinite(xy).all(axis=1)):
        for section in np.split(np.arange(start,end),np.where(np.diff(t[start:end])>.1)[0]+1):
            i,stop=section[0],section[-1]+1
            while i<stop:
                j=max(i+2,np.searchsorted(t,t[i]+minimum-1e-9)+1)
                if j>stop:
                    break
                if not small(i,j):
                    i+=1
                    continue
                while j<stop and small(i,j+1):
                    j+=1
                groups.append((i,j))
                i=j
    return groups


def gaps(t,missing,lower=.075,upper=.5):
    return [dict(kind="inferred_missing_gap",onset_s=float(t[a]),duration_ms=float(1000*(t[b]-t[a])))
            for a,b in spans(missing) if a>0 and b<len(t) and lower<=t[b]-t[a]<=upper]


def describe(groups,t,deg,pixels,video,speed):
    events=[]
    for i,j in groups:
        a,b=int(i),int(j)
        xy=pixels[a:b].mean(0)
        angles=deg[a:b].mean(0)
        events.append(dict(start_index=a,end_exclusive=b,onset_s=float(t[a]),
            duration_ms=float(1000*(t[b-1]-t[a])),video_start_s=float(video[a]),
            video_end_s=float(video[b-1]),x_px=float(xy[0]),y_px=float(xy[1]),
            x_deg=float(angles[0]),y_deg=float(angles[1]),
            amplitude_deg=float(np.linalg.norm(deg[b-1]-deg[a])),
            peak_deg_s=float(np.nanmax(speed[a+1:b]))))
    return events


def detect(track,method="I-VT",threshold=30,minimum=60,dispersion=1,
           smooth=False,max_gap=75,merge_gap=75,merge_deg=.5):
    from .filtering import prepare
    raw=track.raw
    if len(raw)<2:
        raise ValueError("采样数不足")
    t=(raw[:,7]-raw[0,7])*1e-6
    if np.any(np.diff(t)<=0):
        raise ValueError("设备时钟非单调，无法安全检测事件")
    video=raw[:,0]
    coords=raw[:,[5,6,1,2]].copy()
    coords[raw[:,3]!=1]=np.nan
    filtered,interp=prepare(t,coords,max_gap/1000,smooth)
    filtered[~np.isfinite(video)]=np.nan
    # Split at seeks, pauses and geometry changes.
    jumps=(np.abs(np.diff(video)-np.diff(t))>.15) | np.any(np.diff(raw[:,10:12],axis=0)!=0,axis=1)
    filtered[1:][jumps]=np.nan
    deg,px=filtered[:,:2],filtered[:,2:]
    v=velocity(t,deg)
    groups=ivt(t,deg,threshold,minimum/1000,merge_gap/1000,merge_deg) if method=="I-VT" else idt(t,deg,dispersion,minimum/1000)
    fix=describe(groups,t,deg,px,video,v)
    fast=(v>threshold)
    if method=="I-DT":
        for i,j in groups:
            fast[i+1:j]=False
    sac=describe([(a-1,b) for a,b in spans(fast)],t,deg,px,video,v)
    return dict(time=t,filtered=filtered,speed=v,interpolated=interp,fixations=fix,saccades=sac,
                blinks=gaps(t,raw[:,3]!=1))

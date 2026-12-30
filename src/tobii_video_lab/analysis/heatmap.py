import math
from pathlib import Path
import cv2
import numpy as np
from ..storage.bids_writer import dump

MAPS={name:getattr(cv2,"COLORMAP_"+name.upper()) for name in ("turbo","inferno","magma","viridis","jet")}


def sigma_pixels(track,points,degrees):
    z=points[:,8:10].ravel()
    z=z[np.isfinite(z)&(z>0)]
    if not len(z):
        raise ValueError("无有效眼距，请选择像素带宽")
    scale=track.meta["ScreenResolutionPx"][0]/track.meta["DisplayAreaMm"]["width"]
    return float(np.median(z)*math.tan(math.radians(degrees))*scale*track.size[0]/np.median(points[:,10]))


def density(size,xy,sigma,weights=None):
    w,h=size
    if not 0 < sigma <= 2*max(size):
        raise ValueError("带宽必须大于零且不超过画面长边的两倍")
    xy=np.asarray(xy).reshape(-1,2)
    hist=np.zeros((h,w),np.float32)
    if len(xy):
        inside=np.isfinite(xy).all(axis=1)&(xy>=0).all(axis=1)&(xy<size).all(axis=1)
        x,y=xy[inside].astype(int).T
        np.add.at(hist,(y,x),1 if weights is None else np.asarray(weights)[inside])
        if sigma>12:
            # OpenCV's DFT filter keeps large, full-resolution kernels practical.
            radius=math.ceil(4*sigma)
            kernel=cv2.getGaussianKernel(min(radius,2*max(w,h))*2+1,sigma,cv2.CV_32F)
            hist=cv2.sepFilter2D(hist,-1,kernel,kernel,borderType=cv2.BORDER_CONSTANT)
        else:
            hist=cv2.GaussianBlur(hist,(0,0),sigma,borderType=cv2.BORDER_CONSTANT)
        np.maximum(hist,0,out=hist)
        if hist.max()>0:
            hist/=hist.max()
    return hist


def fixation_weights(rows):
    # I-VT, uninterrupted movements only. Timestamps are device microseconds.
    delta=np.diff(rows[:,7])*1e-6
    speed=np.linalg.norm(np.diff(rows[:,5:7],axis=0),axis=1)/np.maximum(delta,1e-9)
    good=(delta>0)&(delta<=.075)&(speed<=30)
    edges=np.flatnonzero(np.diff(np.r_[False,good,False]))
    groups=[(rows[i:j+1,1:3].mean(axis=0),float(delta[i:j].sum()))
            for i,j in edges.reshape(-1,2) if delta[i:j].sum()>=.06]
    if not groups:
        raise ValueError("时段内未检出有效注视，请选择采样点权重或扩大时段")
    return zip(*groups)


def blend(frame,density,cmap="turbo",alpha=.7,clip=.1):
    intensity=np.uint8(255*density)
    color=cv2.applyColorMap(intensity,MAPS[cmap])
    opacity=np.where(density>=clip,density**.5*alpha,0).astype(np.float32)
    overlay=np.dstack([color,np.uint8(opacity*255)])
    return np.uint8(frame*(1-opacity[:,:,None])+color*opacity[:,:,None]),overlay


def generate(track,a,b,sigma=1,unit="°",weighted=False,background="中间帧",cmap="turbo",
             alpha=.7,clip=.1,contours=False,scanpath=False,save=False,segment="manual"):
    if not 0<=a<b<=track.duration+.001:
        raise ValueError("请选择有效时间范围")
    points=track.span(a,b)
    if not len(points):
        raise ValueError("区间内没有落在视频中的有效注视点")
    bandwidth=sigma_pixels(track,points,sigma) if unit=="°" else sigma
    xy,weights=fixation_weights(points) if weighted else (points[:,1:3],None)
    heat=density(track.size,xy,bandwidth,weights)
    prob=heat/heat.sum(dtype=np.float64).astype(np.float32)
    frame,overlay=blend(track.background(a,b,background),heat,cmap,alpha,clip)
    for image in (frame,overlay):
        if contours:
            for level in (.25,.5,.75):
                paths=cv2.findContours(np.uint8(heat>=level),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0]
                cv2.drawContours(image,paths,-1,(255,255,255,225),1)
        if scanpath:
            cv2.polylines(image,[np.int32(xy).reshape(-1,1,2)],False,(255,255,255,235),2,cv2.LINE_AA)
    if save:
        folder=track.run.visual/"heatmaps"
        folder.mkdir(parents=True,exist_ok=True)
        name=f"{segment}_t{a:07.2f}-{b:07.2f}_desc-heatmap"
        if Path(name).name!=name:
            raise ValueError("时段 ID 不合法")
        path=str(folder/name)
        np.save(path+".npy",heat)
        np.save(path+"_probability.npy",prob)
        for suffix,img in [(".png",overlay if background=="透明" else frame),("_overlay.png",overlay)]:
            cv2.imencode(".png",img)[1].tofile(path+suffix)
        y,x=np.unravel_index(heat.argmax(),heat.shape)
        nz=prob[prob>0]
        dump(Path(path+".json"),dict(start_s=a,end_s=b,sigma=sigma,unit=unit,sigma_px=bandwidth,
             weighted=weighted,background=background,colormap=cmap,alpha=alpha,clip=clip,
             contours=contours,scanpath=scanpath,sample_count=len(points),
             valid_ratio=len(points)/len(track.span(a,b,False)),peak_x_px=int(x),peak_y_px=int(y),
             peak_value=float(heat.max()),shannon_entropy=float(-np.sum(nz*np.log2(nz))),
             coverage_pct=float(100*np.mean(heat>=clip))))
    return frame

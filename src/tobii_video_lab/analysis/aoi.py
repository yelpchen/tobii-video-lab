import numpy as np
import cv2
from ..storage.bids_writer import dump
import json


def path(run):
    return run.root/"derivatives/aoi"/(run.id.task+"_aois.json")


def load(run):
    p=path(run)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def save(run,areas):
    if len({a["name"] for a in areas})!=len(areas):
        raise ValueError("AOI 名称重复")
    for a in areas:
        if not a["name"] or len(a["points"])<3 or a["end"]<=a["start"]:
            raise ValueError("请设置名称、有效多边形和时间范围")
    dump(path(run),areas)


def polygon(area,t):
    keys=sorted(area.get("keyframes",[]),key=lambda k:k["t"])
    if not keys:
        return np.float32(area["points"])
    frames=[dict(t=area["start"],points=area["points"]),*keys]
    times=[k["t"] for k in frames]
    values=np.array([k["points"] for k in frames],dtype=float)
    return np.float32([[np.interp(t,times,axis) for axis in point] for point in values.transpose(1,2,0)])


def analyze(fixations,areas):
    results=[]
    labels=[]
    indices=[]
    for f in fixations:
        name="outside"
        t=f["video_start_s"]
        for a in areas:
            if a["start"]<=t<a["end"] and cv2.pointPolygonTest(
                    polygon(a,t),(f["x_px"],f["y_px"]),False)>=0:
                name=a["name"]
                break
        labels.append(name)
    names=[a["name"] for a in areas]+["outside"]
    matrix=np.zeros((len(names),len(names)),int)
    for a,b in zip(labels,labels[1:]):
        matrix[names.index(a),names.index(b)]+=1
    for area in areas:
        name=area["name"]
        hit=[f for f,k in zip(fixations,labels) if name==k]
        visits=sum(k==name and (i==0 or labels[i-1]!=name) for i,k in enumerate(labels))
        eligible=sum(area["start"]<=f["video_start_s"]<area["end"] for f in fixations)
        results.append(dict(name=name,ttff_s=hit[0]["video_start_s"]-area["start"] if hit else None,
            dwell_ms=sum(min(f["duration_ms"],1000*(area["end"]-f["video_start_s"])) for f in hit),
            fixation_count=len(hit),revisits=max(0,visits-1),hit_rate=len(hit)/eligible if eligible else None))
    return dict(metrics=results,labels=labels,names=names,transitions=matrix.tolist())

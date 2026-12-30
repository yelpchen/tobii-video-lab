import base64
import html
import io
import json
from pathlib import Path
import csv
import numpy as np
from matplotlib.figure import Figure
from .bids_writer import atomic,dump,field
from ..analysis import aoi,stats
from ..analysis.events import detect
from ..analysis.qc import summary
from ..analysis.metrics import spatial
from ..analysis.heatmap import density
from ..media.frame_cache import Track


def write_table(path,columns,rows,csv_copy=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    for delimiter,file in [("\t",path)]+([(",",path.with_suffix(".csv"))] if csv_copy else []):
        with file.open("w",encoding="utf-8",newline="") as f:
            writer=csv.writer(f,delimiter=delimiter,lineterminator="\n")
            writer.writerow(columns)
            writer.writerows([[field(v) for v in row] for row in rows])


def prolab(track,ev,path):
    names=["Recording timestamp [μs]","Computer timestamp [μs]","Sensor","Participant name",
           "Gaze point X [MCS px]","Gaze point Y [MCS px]","Validity left","Validity right",
           "Recording media name","Recording media width [px]","Recording media height [px]",
           "Eye movement type","Eye movement event duration [ms]","Eye movement type index",
           "Fixation point X [MCS px]","Fixation point Y [MCS px]"]
    movements={}
    for kind,key in [("Saccade","saccades"),("Fixation","fixations")]:
        for i,event in enumerate(ev[key]):
            for j in range(event["start_index"],event["end_exclusive"]):
                movements[j]=[kind,event["duration_ms"],i+1,
                              event["x_px"] if key=="fixations" else None,
                              event["y_px"] if key=="fixations" else None]
    def rows():
        for i,row in enumerate(track.rows):
            # Combined gaze validity is not per-eye gaze validity.
            yield [round(ev["time"][i]*1e6),row["host_monotonic_us"],"Eye Tracker",track.run.id.subject,
                   row["gaze_video_x_px"],row["gaze_video_y_px"],None,None,
                   track.video["filename"],*track.size,*movements.get(i,[None]*5)]
    write_table(path,names,rows())


def figures(track,ev,areas):
    fig=Figure(figsize=(11,11),layout="constrained")
    ax=fig.subplots(5,2)
    t=ev["time"]
    raw=track.raw
    for i,(title,values) in enumerate([("Video position (px)",raw[:,1:3]),
        ("Visual angle (deg)",raw[:,5:7]),("Velocity (deg/s)",ev["speed"]),
        ("Eye distance (mm)",raw[:,8:10]),("Validity",raw[:,3]),
        ("Clock offset (ms)",np.array([float(r["clock_offset_us"]) for r in track.rows])/1000)]):
        a=ax.flat[i]
        a.plot(t,values,lw=.85)
        a.set_title(title,loc="left",fontsize=10)
        for seg in track.segments:
            mask=(raw[:,0]>=float(seg["start_s"]))&(raw[:,0]<=float(seg["end_s"]))
            a.fill_between(t,0,1,where=mask,transform=a.get_xaxis_transform(),alpha=.13,color="orange")
    ax[3,0].hist(np.diff(raw[:,7])/1000,bins=30,color="#178679")
    ax[3,0].set_title("Sample interval (ms)")
    sac=ev["saccades"]
    ax[3,1].scatter([s["amplitude_deg"] for s in sac],[s["peak_deg_s"] for s in sac],color="#ca5648")
    ax[3,1].set_title("Main sequence (deg vs deg/s)")
    ax[4,0].imshow(areas["transitions"],cmap="Blues",aspect="auto")
    ax[4,0].set_title("AOI transitions (index)")
    scarf(ax[4,1],[(track.run.id.subject,ev["fixations"],areas)])
    return fig


def scarf(ax,records):
    colors=["#25897b","#f2ae48","#cf556a","#506dce","#7550a4"]
    for i,(name,fix,areas) in enumerate(records):
        for f,k in zip(fix,areas["labels"]):
            color=colors[areas["names"].index(k)%len(colors)] if k!="outside" else "#c1cbd5"
            ax.broken_barh([(f["video_start_s"],f["duration_ms"]/1000)],(i,.75),facecolors=color)
    ax.set_yticks(np.arange(len(records))+.35,[r[0] for r in records])
    ax.set_title("AOI scarf plot (video seconds)")


def report(folder,name,title,fig,content):
    images=folder/"figures"
    images.mkdir(parents=True,exist_ok=True)
    for ext in ("png","pdf","svg"):
        fig.savefig(images/(name+"."+ext),dpi=300)
    image=base64.b64encode((images/(name+".png")).read_bytes()).decode()
    blocks=[]
    for heading,section in content.items():
        rows=[]
        for key,value in section.items():
            if isinstance(value,float):
                value=f"{value:.5g}"
            if isinstance(value,(list,dict)):
                value=json.dumps(value,ensure_ascii=False)
            rows.append(f"<tr><th>{html.escape(str(key))}</th><td>{html.escape(field(value))}</td></tr>")
        blocks.append(f"<h2>{html.escape(heading)}</h2><table>{''.join(rows)}</table>")
    path=folder/(name+".html")
    atomic(path,f"""<!doctype html><html lang="zh"><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>body{{background:#eef3f7;color:#18324b;font:15px/1.6 'Microsoft YaHei UI',sans-serif;margin:4% auto;max-width:1080px}}
article{{background:white;padding:4%;border-radius:14px}}h2,strong{{color:#087e76}}img,table{{width:100%}}
th,td{{padding:7px 12px;border-bottom:1px solid #dde6ec;text-align:left;overflow-wrap:anywhere}}th{{width:32%}}
@media print{{body{{margin:0}}img{{break-inside:avoid}}}}</style><article><strong>TobiiVideoLab / 眼动分析</strong>
<h1>{html.escape(title)}</h1>{''.join(blocks)}<h2>分析图表</h2><img alt="眼动图表" src="data:image/png;base64,{image}">
<p>缺失间隙仅作为眨眼代理。AOI 按注视起点时刻与质心归属，重叠时采用列表中第一个区域。灰色表示区域外。
时序图横轴为录制时间（秒）。缺测和不可计算的统计量显示为 n/a。</p></article></html>""")
    return path


def individual(track,options):
    run=track.run
    ev=detect(track,**options)
    qc=summary(track)
    metrics=spatial(track,ev)
    areas=aoi.analyze(ev["fixations"],aoi.load(run))
    def out(desc,ext="tsv"):
        return run.deriv/f"{run.id.prefix}_desc-{desc}_eyetrack.{ext}"
    dump(out("qc","json"),dict(qc,metrics=metrics,parameters=options))
    dump(out("aoi","json"),areas)
    write_table(out("filtered"),["time_s","vdx_deg","vdy_deg","x_px","y_px","velocity_deg_s","interpolated"],
        ([t,*v,s,int(i)] for t,v,s,i in zip(ev["time"],ev["filtered"],ev["speed"],ev["interpolated"])))
    for key in ("fixations","saccades","blinks"):
        names=("kind onset_s duration_ms" if key=="blinks" else
               "start_index end_exclusive onset_s duration_ms video_start_s video_end_s x_px y_px x_deg y_deg amplitude_deg peak_deg_s").split()
        write_table(out(key),names,([r[n] for n in names] for r in ev[key]),True)
    prolab(track,ev,run.deriv/f"{run.id.prefix}_desc-prolab_physio.tsv")
    hdr="name ttff_s dwell_ms fixation_count revisits hit_rate".split()
    write_table(out("aoi"),hdr,([r[k] for k in hdr] for r in areas["metrics"]),True)
    write_table(out("transitions"),["source",*areas["names"]],
                ([name,*row] for name,row in zip(areas["names"],areas["transitions"])))
    report_path=report(run.visual/"reports",run.id.prefix+"_report",run.id.prefix,
        figures(track,ev,areas),{"采集与质控":dict(Backend=track.meta["Backend"],**qc),
        "注视、扫视与空间分布":metrics,"检测参数":options,
        "兴趣区":dict(enumerate(areas["metrics"])) or {"AOI":"未设置"}})
    return dict(subject=run.id.subject,session=run.id.session,metrics={**qc,**metrics},
                fix=ev["fixations"],areas=areas,points=track.good[:,:3].copy(),report=report_path,
                size=track.size,sha=track.video["sha256"],backend=track.meta["Backend"])


def comparison(folder,records,sessions,method):
    if len({r["sha"] for r in records})!=1 or len({r["backend"] for r in records})!=1:
        raise ValueError("请仅比较相同源视频、同一后端的记录")
    paired=method in ("Wilcoxon","paired t")
    groups=[{r["subject"]:r for r in records if r["session"]==s} for s in sessions]
    shared=sorted(groups[0].keys()&groups[1].keys())
    selected=[[g[k] for k in (shared if paired else sorted(g))] for g in groups]
    if not all(selected):
        raise ValueError("缺少可比较的被试或完整配对")
    tests=[]
    for key in ("valid_ratio","fixation_count","mean_fixation_ms","saccade_count","bcea95_deg2","sge_bits","gte_bits"):
        values=[[r["metrics"][key] for r in group] for group in selected]
        if paired:
            valid=[pair for pair in zip(*values) if None not in pair]
            values=list(zip(*valid)) if valid else [[],[]]
        else:
            values=[[v for v in vs if v is not None] for vs in values]
        tests.append(dict(metric=key,**stats.compare(*values,method)))
    stats.fdr(tests)
    size=records[0]["size"]
    sigma=max(2,size[0]/40)
    def average(group):
        total=np.zeros(size[::-1],np.float64)
        for r in group:
            d=density(size,r["points"][:,1:3],sigma)
            total+=d/max(float(d.sum()),1e-12)
        return total/len(group)
    a,b=map(average,selected)
    if not a.sum() or not b.sum():
        raise ValueError("条件中没有有效视频注视点")
    sim=stats.similarity(a,b,np.vstack([r["points"][:,1:3] for r in selected[1]]))
    folder.mkdir(exist_ok=True,parents=True)
    diff=a-b
    np.save(folder/"difference.npy",diff.astype(np.float32))
    write_table(folder/"statistics.tsv",["metric","method","n1","n2","p","effect","q_bh"],
                ([r.get(k) for k in ("metric","method","n1","n2","p","effect","q_bh")] for r in tests),True)
    keys=list(records[0]["metrics"])
    write_table(folder/"subjects.tsv",["subject","session",*keys],
                ([r["subject"],r["session"],*(r["metrics"][k] for k in keys)] for r in records),True)
    dump(folder/"comparison.json",dict(sessions=sessions,paired=paired,subjects=shared,statistics=tests,similarity=sim))
    fig=Figure(figsize=(11,8),layout="constrained")
    axes=fig.subplots(2,2)
    scale=max(float(abs(diff).max()),1e-12)
    im=axes[0,0].imshow(diff,cmap="RdBu_r",vmin=-scale,vmax=scale)
    axes[0,0].set_title(f"{sessions[0]} minus {sessions[1]}")
    fig.colorbar(im,ax=axes[0,0],shrink=.6)
    for i,group in enumerate(selected):
        scarf(axes[1,i],[(r["subject"],r["fix"],r["areas"]) for r in group])
        axes[1,i].set_title(sessions[i]+" / AOI")
        bins={}
        for r in group:
            points=r["points"]
            for k in np.unique((points[:,0]*10).astype(int)):
                u,v=np.searchsorted(points[:,0],[k/10,(k+1)/10])
                if u<v:
                    bins.setdefault(k,[]).append(points[u:v,1:3].mean(0))
        line=[(k/10,float(np.linalg.norm(np.std(bins[k],axis=0)))) for k in sorted(bins) if len(bins[k])>=2]
        write_table(folder/(sessions[i]+"_dispersion.tsv"),["video_time_s","dispersion_px"],line)
        if line:
            axes[0,1].plot(*zip(*line),label=sessions[i])
    axes[0,1].set_title("Between-subject dispersion (px / time s)")
    if axes[0,1].lines:
        axes[0,1].legend()
    return report(folder,"comparison","同一视频的双条件比较",fig,{"条件":dict(A=sessions[0],B=sessions[1],
        method=method,backend=records[0]["backend"],effect="Cohen d" if " t" in method else "rank-biserial",
        correction="Benjamini-Hochberg",note="小样本仅用于流程核验，不据此推断总体效果。"),
        "热力图相似度":sim,"统计检验":{r["metric"]:r for r in tests}})


def batch(runs,options,sessions=None,method="Wilcoxon",progress=None,source=None):
    records=[]
    for i,run in enumerate(runs):
        if progress:
            progress(int(90*i/len(runs)),run.id.prefix)
        records.append(individual(Track(run,source),options))
    if sessions:
        return comparison(runs[0].root/"derivatives/visualizations"/runs[0].id.task/
                          ("_vs_".join(sessions)),records,sessions,method)
    return records[0]["report"]

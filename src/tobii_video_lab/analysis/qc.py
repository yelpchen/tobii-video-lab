import numpy as np


def summary(track):
    raw=track.raw
    dt=np.diff(raw[:,7])/1000
    valid=raw[:,3]==1
    seen=np.isfinite(raw[:,0])
    z=raw[:,8:10]
    z=z[np.isfinite(z)&(z>0)]
    def rms(points):
        delta=np.diff(points,axis=0)
        good=np.isfinite(delta).all(axis=1)&(dt>0)&(dt<100)
        return float(np.sqrt(np.mean(np.sum(delta[good]**2,axis=1)))) if good.any() else None
    ratio=float(valid.mean())
    return dict(valid_ratio=ratio,quality="green" if ratio>=.9 else "yellow" if ratio>=.7 else "red",
        sampling_hz=float(1000/np.median(dt)),interval_sd_ms=float(np.std(dt)),
        interval_p95_ms=float(np.percentile(dt,95)),rms_s2s_deg=rms(raw[:,5:7]),rms_s2s_px=rms(raw[:,1:3]),
        off_video_ratio=float((raw[valid&seen,4]==0).mean()) if (valid&seen).any() else None,
        median_eye_z_mm=float(np.median(z)) if len(z) else None,
        drift_max_ms=track.meta.get("ClockSyncSummary",{}).get("max_ms"),
        offscreen_ratio=float(np.mean([not(0<=float(r["gaze_x_norm"])<=1 and 0<=float(r["gaze_y_norm"])<=1)
                            for r in track.rows if r["validity"]=="1"])) if valid.any() else None)

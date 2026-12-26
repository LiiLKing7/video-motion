"""Local temporal evidence for video-motion."""
import argparse
import json
import math
import subprocess as sp
from fractions import Fraction
from pathlib import Path
from contextlib import contextmanager

import cv2 as cv
import numpy as np


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def probe(src, limit):
    info = json.loads(sp.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,time_base,avg_frame_rate:stream_side_data=rotation:frame=best_effort_timestamp,duration",
        "-of", "json", str(src.resolve())]))
    st, frames = info["streams"][0], info["frames"]
    unit = Fraction(st["time_base"])
    if not frames or any("best_effort_timestamp" not in f for f in frames):
        raise ValueError("Missing presentation times. Cannot certify frame timing.")
    pts = [int(f["best_effort_timestamp"]) for f in frames]
    if any(b <= a for a, b in zip(pts, pts[1:])):
        raise ValueError("Non-increasing presentation times. Check source.")
    last = int(frames[-1].get("duration", 0))
    fallback = last <= 0
    if fallback:
        last = pts[-1]-pts[-2] if len(pts)>1 else round(1/Fraction(st["avg_frame_rate"])/unit)
    w, h = st["width"], st["height"]
    rotation = next((x["rotation"] for x in st.get("side_data_list", []) if "rotation" in x), 0)
    if abs(rotation) % 180 == 90:
        w, h = h, w
    scale = min(1, limit/max(w,h))
    size = [max(1,round(d*scale)) for d in (w,h)]
    times = [round(float((p-pts[0])*unit*1000), 6) for p in pts + [pts[-1]+last]]
    return dict(source=src.name, display_px=[w,h], analysis_px=size, time_base=str(unit),
                frames=len(pts), first_pts=pts[0], end_ms=times[-1], estimated_last_duration=fallback,
                coordinates="Screen pixels after rotation, origin top left, x right, y down, positive rotation clockwise",
                clock="Frame 0 begins at 0 ms. Intervals [start_frame,end_frame) exclude the end. PTS in time_base ticks."), pts, times


@contextmanager
def decode(src, size, start=0, stop=None):
    w,h = size
    vf = f"scale={w}:{h}:flags=area"
    if stop is not None:
        vf = f"trim=start_frame={start}:end_frame={stop}," + vf
    args = ["ffmpeg","-nostdin","-v","error","-xerror","-i",str(src.resolve()),"-map","0:v:0",
            "-vf",vf,"-fps_mode","passthrough","-pix_fmt","bgr24","-f","rawvideo","-"]
    with sp.Popen(args,stdout=sp.PIPE) as proc:
        def stream():
            while buf := proc.stdout.read(w*h*3):
                yield np.frombuffer(buf,np.uint8).reshape(h,w,3)
        try:
            yield stream()
        except BaseException:
            proc.kill()
            raise
        if proc.wait():
            raise RuntimeError("FFmpeg decode failed")


def match(a,b,mask=None):
    p = cv.goodFeaturesToTrack(a,500,0.006,5,mask=mask)
    if p is None:
        return None,0,0,0
    q,ok,_ = cv.calcOpticalFlowPyrLK(a,b,p,None)
    r,back,_ = cv.calcOpticalFlowPyrLK(b,a,q,None)
    good = (ok & back).ravel().astype(bool) & (np.linalg.norm(r-p,axis=2).ravel()<1.25)
    x,y = p[good,0],q[good,0]
    if len(x)<3:
        return None,0,0,0
    m,inliers = cv.estimateAffinePartial2D(x,y,ransacReprojThreshold=1.6)
    if m is None:
        return None,0,0,0
    points = x[inliers.ravel()>0]
    span = cv.contourArea(cv.convexHull(points))/a.size
    return m,len(points),round(len(points)/len(x),3),round(span,4)


def transform(m,center):
    a,b = m[:2,0]
    dx,dy = m[:,:2] @ center + m[:,2] - center
    return [round(float(dx),4),round(float(dy),4),round(math.hypot(a,b),6),round(math.degrees(math.atan2(b,a)),4)]


def compare(prev,cur,gray0,gray,ratio):
    h,w = gray.shape
    d = cv.absdiff(prev,cur).max(axis=2)
    changed = (d>=12).astype(np.uint8)
    frac = round(float(changed.mean()),6)
    diff = round(float(d.mean()),4)
    result = dict(delta=diff, area=frac, bounds=None, dominant=None, local=[])
    if not changed.any():
        return result
    result["bounds"] = [round(float(v*s),2) for v,s in zip(cv.boundingRect(changed),ratio*2)]
    m,n,share,span = match(gray0,gray)
    if n>=9 and share>=0.5 and span>=0.08:
        t = transform(m,[w/2,h/2])
        result["dominant"] = dict(dx=round(t[0]*ratio[0],3),dy=round(t[1]*ratio[1],3),
                                  scale=t[2],deg=t[3],inliers=n,share=share,span=span)
    else:
        m = np.eye(2,3)
    # Preserve simultaneous motions using spatially indexed residual flow.
    flow = cv.calcOpticalFlowFarneback(gray0,gray,None,0.5,3,15,3,5,1.2,0)
    gy,gx = np.mgrid[0:h:3,0:w:3]
    p = np.stack([gx,gy],axis=2).astype(np.float32)
    residual = flow[::3,::3] - (cv.transform(p,m)-p)
    rows,cols = (6,10) if w>=h else (10,6)
    labels = (gy*rows//h)*cols + gx*cols//w
    active = (np.linalg.norm(residual,axis=2)>.32) & (cv.dilate(changed,np.ones((9,9),np.uint8))[::3,::3]>0)
    for k in np.unique(labels[active]):
        vectors = residual[(labels==k)&active]
        if len(vectors)<3:
            continue
        dx,dy = np.median(vectors,axis=0)*ratio
        result["local"].append([int(k%cols),int(k//cols),round(float(dx),2),round(float(dy),2),len(vectors)])
    return result


def runs(values):
    start = None
    for i,v in enumerate([*values,False]):
        if v and start is None:
            start = i
        if not v and start is not None:
            yield start,i
            start = None


def cues(rows,times):
    events = []
    def add(kind,a,b):
        events.append(dict(candidate=kind,start_frame=a,end_frame=b,start_ms=times[a],end_ms=times[b]))
    y = np.array([r["luma"] for r in rows])
    dy = np.diff(y,prepend=y[0])
    sharp = np.array([r["sharpness"] for r in rows])
    d = np.array([r.get("delta",0) for r in rows])
    area = np.array([r.get("area",0) for r in rows])
    for i in range(1,len(rows)):
        if area[i]>.52 and d[i]>32 and d[i]>2*np.median(d[max(0,i-5):i])+8:
            add("abrupt_change",i,i+1)
        if abs(dy[i])>30:
            for j in range(i+1,min(i+7,len(rows))):
                if abs(y[j]-y[i-1])<abs(dy[i])*.3:
                    add("bright_pulse" if dy[i]>0 else "dark_pulse",i,j)
                    break
    for sign,kind in [(1,"brightening"),(-1,"darkening")]:
        for a,b in runs(dy*sign>.25):
            if b-a>=3 and abs(y[b-1]-y[a-1])>9:
                add(kind,a-1,b)
    for a,b in runs((area>.32)&(d>.8)&(d<45)):
        if b-a>=3:
            add("broad_gradual_change",a-1,b)
    for a,b in runs((area>0)|(d>.65)):
        add("visible_change",max(0,a-1),b)
    for a,b in runs(d==0):
        if b-max(a-1,0)>=2:
            add("unchanged_at_analysis_size",max(0,a-1),b)
    for i in range(1,len(rows)):
        if sharp[i-1]>20 and sharp[i]<.52*sharp[i-1]:
            add("detail_drop",i,i+1)
    return sorted(events,key=lambda x:x["start_frame"])


def scan(args):
    meta,pts,times = probe(args.video,args.size)
    w,h = meta["analysis_px"]
    ratio = [d/s for d,s in zip(meta["display_px"],[w,h])]
    meta.update(grid_cols_rows=[10,6] if w>=h else [6,10],
                local_format=["column","row","residual_dx_px","residual_dy_px","sample_count"],
                metrics="delta = mean maximum channel change (0..255), area = fraction with channel change >=12, bounds = changed xywh, sharpness = Laplacian variance. Motion is estimated from previous to current frame.")
    rows = []
    args.out.mkdir(exist_ok=True,parents=True)
    with decode(args.video,[w,h]) as frames, (args.out/"frames.jsonl").open("w",encoding="utf-8") as out:
        for i,im in enumerate(frames):
            g = cv.cvtColor(im,cv.COLOR_BGR2GRAY)
            r = dict(frame=i,pts=pts[i],ms=times[i],duration_ms=round(times[i+1]-times[i],6),
                     luma=round(float(g.mean()),3),sharpness=round(float(cv.Laplacian(g,cv.CV_32F).var()),3),
                     rgb_mean=[round(x,2) for x in cv.mean(im)[:3][::-1]])
            if i:
                r.update(compare(prev,im,old,g,ratio))
            out.write(json.dumps(r,separators=(",",":"),allow_nan=False)+"\n")
            rows.append({k:r[k] for k in ["luma","sharpness","delta","area"] if k in r})
            prev,old = im,g
    if len(rows)!=len(pts):
        raise ValueError("Decoded frame count mismatch")
    events = cues(rows,times)
    save(args.out/"candidates.json",events)
    save(args.out/"meta.json",meta)
    print(json.dumps(meta,ensure_ascii=True),len(events),"candidates")


def interval(args):
    meta,_,times = probe(args.video,args.size)
    stop = args.stop if args.stop is not None else meta["frames"]
    if not 0<=args.start<stop<=meta["frames"]:
        raise ValueError("Invalid frame interval")
    return meta,times,stop


def sheet(args):
    meta,times,stop = interval(args)
    w,h = meta["analysis_px"]
    args.out.mkdir(exist_ok=True,parents=True)
    cols = 5 if w<h else 4
    page = cols*4
    with decode(args.video,[w,h],args.start,stop) as frames:
        for i,im in enumerate(frames,args.start):
            slot = (i-args.start)%page
            if slot==0:
                canvas = np.full(((h+26)*4,w*cols,3),23,np.uint8)
            x,y = slot%cols*w,slot//cols*(h+26)
            canvas[y:y+h,x:x+w] = im
            cv.putText(canvas,f"{i}   {times[i]:.2f} ms",(x+4,y+h+18),cv.FONT_HERSHEY_SIMPLEX,
                       min(.48,w/360),(225,230,235),1,cv.LINE_AA)
            if slot==page-1 or i==stop-1:
                path = args.out/f"f{i-slot:07}-{i:07}.png"
                path.write_bytes(cv.imencode(".png",canvas)[1].tobytes())
                print(path.name)


def fit(samples,values):
    if len(samples)<5:
        return None
    t = np.array([s["ms"] for s in samples])
    t = (t-t[0])/(t[-1]-t[0])
    curves = {"linear":t,"smoothstep":t*t*(3-2*t)}
    for power in [2,3,4]:
        curves[f"in_{power}"] = t**power
        curves[f"out_{power}"] = 1-(1-t)**power
        curves[f"in_out_{power}"] = np.where(t<.5,(2*t)**power/2,1-(2-2*t)**power/2)
    errs = {k:float(np.sqrt(np.mean((v-values)**2))) for k,v in curves.items()}
    best = min(errs,key=errs.get)
    return dict(closest_curve=best,normalized_rmse=round(errs[best],5),
                from_ms=samples[0]["ms"],to_ms=samples[-1]["ms"])


def blend(args):
    meta,times,stop = interval(args)
    size = meta["analysis_px"]
    x,y,w,h = args.box or [0,0,*meta["display_px"]]
    W,H = meta["display_px"]
    if min(x,y)<0 or min(w,h)<=0 or x+w>W or y+h>H:
        raise ValueError("Box must fit display_px")
    l,t,r,b = np.rint(np.array([x,y,x+w,y+h])*np.tile(np.array(size)/[W,H],2)).astype(int)
    # Project current colors onto the line between the two endpoint images.
    with decode(args.video,size,args.start,stop) as frames:
        first = next(frames)[t:b,l:r].astype(np.float32)
        last = first
        for im in frames:
            last = im[t:b,l:r].astype(np.float32)
    v = last-first
    energy = (v*v).sum(axis=2)
    mask = energy>225
    if mask.sum()<10:
        raise ValueError("Endpoints too similar. Pick distinct endpoint frames.")
    samples = []
    with decode(args.video,size,args.start,stop) as frames:
        for i,im in enumerate(frames,args.start):
            diff = im[t:b,l:r]-first
            dot = (diff*v).sum(axis=2)
            alpha = float(dot[mask].sum()/energy[mask].sum())
            err = float(np.abs(diff-v*alpha).mean())
            q = np.percentile(dot[mask]/energy[mask],[10,90])
            samples.append(dict(frame=i,ms=times[i],mix=round(alpha,5),mae_255=round(err,3),
                                spatial_p10_p90=q.round(4).tolist()))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    save(args.out,dict(xywh=[x,y,w,h],samples=samples,
                       fit=fit(samples,np.array([s["mix"] for s in samples]))))


def track(args):
    meta,times,stop = interval(args)
    x,y,w,h = args.box
    W,H = meta["display_px"]
    if min(x,y)<0 or min(w,h)<=0 or x+w>W or y+h>H:
        raise ValueError("Box must fit display_px")
    size = meta["analysis_px"]
    ratio = np.array(size)/[W,H]
    poly = np.array([[x,y],[x+w,y],[x+w,y+h],[x,y+h]],np.float32)*ratio
    scale,deg = 1.,0.
    samples = []
    lost = None
    with decode(args.video,size,args.start,stop) as frames:
        for i,im in enumerate(frames,args.start):
            if lost is not None:
                continue
            g = cv.cvtColor(im,cv.COLOR_BGR2GRAY)
            support = None
            if samples:
                mask = np.zeros_like(g)
                cv.fillConvexPoly(mask,np.rint(poly).astype(np.int32),255)
                m,n,share,span = match(old,g,mask)
                if n<3 or share<.55 or span*g.size < .015*abs(cv.contourArea(poly.astype(np.float32))):
                    lost = i
                    continue
                _,_,s,angle = transform(m,poly.mean(axis=0))
                if not .55<s<1.8:
                    lost = i
                    continue
                support = dict(inliers=n,share=share)
                scale *= s
                deg += angle
                poly = cv.transform(poly[None,:,:],m)[0]
            center = poly.mean(axis=0)/ratio
            speed = None
            if samples:
                speed = round(float(np.linalg.norm(center-last))*1000/(times[i]-times[i-1]),3)
            samples.append(dict(frame=i,ms=times[i],center_px=center.round(3).tolist(),scale=round(scale,5),
                                deg=round(deg,3),speed_px_s=speed,support=support))
            last,old = center,g
    args.out.parent.mkdir(parents=True,exist_ok=True)
    coords = np.array([s["center_px"] for s in samples])
    axis = coords[-1]-coords[0]
    curve = None
    if np.linalg.norm(axis)>4:
        progress = (coords-coords[0])@axis/(axis@axis)
        curve = fit(samples,progress)
        if curve:
            curve["max_lateral_error_px"] = round(float(np.linalg.norm(
                coords-coords[0]-progress[:,None]*axis,axis=1).max()),3)
    save(args.out,dict(initial_xywh=args.box,lost_at_frame=lost,samples=samples,fit=curve))
    print(len(samples),"samples, lost_at_frame",lost)


def build(args):
    meta = read(args.scan/"meta.json")
    with (args.scan/"frames.jsonl").open(encoding="utf-8") as f:
        times = [json.loads(line)["ms"] for line in f]+[meta["end_ms"]]
    n = meta["frames"]
    if len(times)!=n+1 or any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError("Invalid evidence timeline")
    draft = read(args.draft)
    covered = np.zeros(n,bool)
    for event in draft["events"]:
        a,b = event["start_frame"],event["end_frame"]
        if not 0<=a<b<=n:
            raise ValueError(f"Bad range {a}..{b}")
        for key in ("subject","kind","description","evidence"):
            if not event.get(key):
                raise ValueError(f"Missing {key} at {a}")
        if event["confidence"] not in ("low","medium","high"):
            raise ValueError("Bad confidence")
        event.update(start_ms=times[a],end_ms=times[b],duration_ms=round(times[b]-times[a],6))
        covered[a:b] = True
        prev = a-1
        for k in event.get("keyframes",[]):
            i = k["frame"]
            if not prev<i<b:
                raise ValueError(f"Out of order or out of range keyframe {i}")
            k["ms"] = times[i]
            prev = i
    if not covered.all():
        raise ValueError(f"Unaccounted frame ranges {list(runs(~covered))[:20]}. Describe holds or mark unknown.")
    draft["events"].sort(key=lambda e:e["start_frame"])
    for name,track in draft.get("tracks",{}).items():
        for s in track["samples"]:
            if not 0<=s["frame"]<n or s["ms"]!=times[s["frame"]]:
                raise ValueError(f"Track time mismatch {name}")
    draft.update(format="video-motion/1",video=meta,frame_start_ms=times[:-1])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    save(args.out,draft)
    print(len(draft["events"]),"events checked across",n,"frames")
    if not args.json_only:
        from export_html import export
        export(args.out,args.out.with_suffix(".html"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(required=True)
    for fn,default in [(scan,640),(sheet,320),(track,1280),(blend,640),(build,None)]:
        p = modes.add_parser(fn.__name__)
        p.set_defaults(fn=fn)
        if fn==build:
            p.add_argument("--json-only",action="store_true",help="Skip the paired offline HTML render")
            p.add_argument("scan",type=Path)
            p.add_argument("draft",type=Path)
        else:
            p.add_argument("video",type=Path)
            p.add_argument("--size",type=int,default=default,help="Maximum long side in pixels")
            if fn!=scan:
                p.add_argument("--start",type=int,default=0)
                p.add_argument("--stop",type=int)
            if fn in (track,blend):
                p.add_argument("--box",nargs=4,type=float,required=fn==track,metavar=("X","Y","W","H"))
        p.add_argument("out",type=Path)
    args = cli.parse_args()
    args.fn(args)


if __name__=="__main__":
    main()

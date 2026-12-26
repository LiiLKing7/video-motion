"""Produce a local evidence bundle from a video in one pass. No remote inference."""
import argparse
import csv
import io
import json
import math
import shutil
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import cv2 as cv
import numpy as np

from inspect_video import preview
from motion import compare, cues, probe, save


def ocr_engine(choice):
    if choice in ('auto', 'rapid'):
        try:
            from rapidocr_onnxruntime import RapidOCR
            reader = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
            def rapid(image):
                items, _ = reader(image, use_cls=False)
                for polygon, text, confidence in items or []:
                    yield text, float(confidence), cv.boundingRect(np.asarray(polygon, np.float32))
            return 'rapid', rapid
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            if choice == 'rapid':
                raise
            print('RapidOCR unavailable:', error)
    if choice in ('auto', 'tesseract') and shutil.which('tesseract'):
        def tesseract(image):
            encoded = cv.imencode('.png', image)[1].tobytes()
            raw = subprocess.check_output(['tesseract', 'stdin', 'stdout', '--psm', '11', 'tsv'], input=encoded)
            for word in csv.DictReader(io.StringIO(raw.decode('utf8')), delimiter='\t'):
                if word['text'].strip():
                    yield word['text'], float(word['conf'])/100, [int(word[k]) for k in ('left','top','width','height')]
        return 'tesseract', tesseract
    if choice == 'tesseract':
        raise ValueError('Tesseract missing from PATH')
    return 'visual review only', None


def collect_tracks(checks, stride):
    """Associate nearby, similar OCR detections. Keep raw observations for review."""
    tracks = []
    active = []
    for row in checks:
        frame = row['frame']
        active = [t for t in active if frame-t['samples'][-1]['frame'] <= stride*2]
        for word in row['ocr']:
            x,y,w,h = word['box']
            best, cost = None, float('inf')
            for track in active:
                last = track['samples'][-1]
                if last['frame'] == frame:
                    continue
                similarity = SequenceMatcher(None, word['text'].casefold(), last['text'].casefold()).ratio()
                a,b,c,d = last['box']
                distance = math.hypot(x+w/2-a-c/2, y+h/2-b-d/2)/max(w,c,h,d,1)
                if similarity >= .74 and distance < 1.3 and distance+1-similarity < cost:
                    best, cost = track, distance+1-similarity
            if best is None:
                best = dict(id=f"text-{len(tracks)+1}", samples=[])
                tracks.append(best)
                active.append(best)
            best["samples"].append(dict(frame=frame, **word))
            word["track"] = best["id"]
    for track in tracks:
        seq = track['samples']
        track.update(first=seq[0]['frame'], last=seq[-1]['frame'],
                     suggested_text=max(seq,key=lambda s:s['confidence'])['text'])
    return tracks


def prepare(video, folder, step, engine, size):
    if folder.exists() and any(folder.iterdir()):
        raise ValueError('Choose a fresh work folder to preserve existing observations')
    folder.mkdir(exist_ok=True,parents=True)
    cv.setNumThreads(2)
    name, read = ocr_engine(engine)
    print('OCR:',name,flush=True)
    meta = None
    if shutil.which('ffprobe'):
        try:
            meta, pts, times = probe(video, size)
        except (ValueError, KeyError, subprocess.CalledProcessError, ZeroDivisionError) as exc:
            print('Using nominal FPS:',exc)
    if not meta:
        capture = cv.VideoCapture(str(video))
        fps = capture.get(cv.CAP_PROP_FPS)
        capture.release()
        if not fps or not math.isfinite(fps) or fps <= 0:
            raise ValueError('Need presentation timestamps or a valid nominal FPS')
    previous = gray0 = None
    rows = []
    failures = []
    def analyze(image, i):
        nonlocal previous, gray0
        h,w = image.shape[:2]
        factor = min(1,size/max(w,h))
        small = cv.resize(image,(max(1,round(w*factor)),max(1,round(h*factor))),interpolation=cv.INTER_AREA)
        gray = cv.cvtColor(small,cv.COLOR_BGR2GRAY)
        if meta and (i >= meta['frames'] or [w,h] != meta['display_px']):
            raise ValueError('Frame size/order mismatch. Inspect orientation and source decoder.')
        row = dict(frame=i, ms=times[i] if meta else round(i*1000/fps,6),
                   luma=round(float(gray.mean()),3),sharpness=round(float(cv.Laplacian(gray,cv.CV_32F).var()),3))
        if meta:
            row.update(pts=pts[i],duration_ms=round(times[i+1]-times[i],6))
        if previous is not None:
            row.update(compare(previous,small,gray0,gray,[w/small.shape[1],h/small.shape[0]]))
        stream.write(json.dumps(row, allow_nan=False)+'\n')
        rows.append({k:row[k] for k in ('luma','sharpness','area','delta') if k in row})
        previous, gray0 = small, gray
        if i and i % 100 == 0:
            print(i, 'frames processed', flush=True)

    def recognize(image,index):
        if not read:
            return []
        scale = min(1,1280/max(image.shape))
        if scale < 1:
            image = cv.resize(image,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA)
        try:
            return [dict(text=text.strip(),confidence=round(conf,4),box=[round(v/scale) for v in box])
                    for text,conf,box in read(image) if text.strip() and conf >= .42]
        except (ValueError, RuntimeError, cv.error, subprocess.CalledProcessError) as exc:
            failures.append(dict(frame=index,reason=str(exc)[:160]))
            return []

    with (folder/'frames.jsonl').open('w',encoding='utf8') as stream:
        source = preview(video, folder/'pages',step,analyze,recognize)
    count = source['decoded']
    if meta and count != meta['frames']:
        raise ValueError('Incomplete decode, check source and ffprobe')
    if not meta:
        times = [round(i*1000/fps,6) for i in range(count+1)]
        meta = dict(source=video.name, frames=count, display_px=source['display_px'],
                    analysis_px=list(previous.shape[1::-1]),end_ms=times[-1],clock='estimated from nominal FPS',
                    estimated_last_duration=True)
    meta['grid_cols_rows'] = [10,6] if previous.shape[1]>=previous.shape[0] else [6,10]
    source.update(ocr_engine=name,ocr_errors=failures)
    tracks = collect_tracks(source['checks'],source['sampling_step'])
    save(folder/'pages'/'source-template.json',source)
    save(folder/'text-tracks.json', tracks)
    save(folder/'source.json',source)
    save(folder/'meta.json',meta)
    save(folder/'candidates.json',cues(rows,times))
    print(len(tracks),'candidate text tracks,',len(failures),'OCR failures. Inspect pages and fill source.json.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video',type=Path)
    parser.add_argument('work',type=Path)
    parser.add_argument('--ocr',choices=['auto','rapid','tesseract','off'],default='auto')
    parser.add_argument('--step',type=int)
    parser.add_argument('--size',type=int,default=320)
    args=parser.parse_args()
    if args.size<64 or (args.step is not None and args.step<1):
        parser.error('Use size >=64 and step >=1')
    prepare(args.video,args.work,args.step,args.ocr,args.size)

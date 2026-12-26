"""Make labelled review sheets and a source-only checklist, even without ffprobe."""
import argparse
import json
from pathlib import Path

import cv2 as cv
import numpy as np


def lettering_candidates(image):
    """Flag aligned groups of contrasting strokes for a second look, without guessing words."""
    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY)
    scale = min(1, 960 / max(gray.shape))
    if scale < 1:
        gray = cv.resize(gray, None, fx=scale, fy=scale, interpolation=cv.INTER_AREA)
    edges = cv.Canny(gray, 28, 78)
    joined = cv.dilate(edges, cv.getStructuringElement(cv.MORPH_RECT, (9, 3)))
    # Search inside UI panels as well as on the outer background.
    contours, _ = cv.findContours(joined, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours:
        x,y,w,h = cv.boundingRect(contour)
        if h < 7 or w < 2*h or h > gray.shape[0] * .32:
            continue
        row = edges[y:y+h,x:x+w]
        if np.count_nonzero(row, axis=1).max() >= 7:
            boxes.append([round(v/scale) for v in (x,y,w,h)])
    return sorted(boxes, key=lambda box:box[2]*box[3], reverse=True)[:6]


def preview(source, out, step, analyze=None, recognize=None):
    out.mkdir(parents=True, exist_ok=True)
    video = cv.VideoCapture(str(source))
    if not video.isOpened():
        raise ValueError("Cannot read video")
    fps = video.get(cv.CAP_PROP_FPS)
    stride = step or max(1, round(fps / 4))
    checks = []
    cells = []
    frame = 0
    previous = None
    page = 0
    last_saved = -1

    def add(image, index):
        nonlocal page, last_saved
        h, w = image.shape[:2]
        scale = min(480 / w, 360 / h, 1)
        tile = cv.resize(image, (round(w * scale), round(h * scale)), interpolation=cv.INTER_AREA)
        tile = cv.copyMakeBorder(tile, 27, 0, 0, 0, cv.BORDER_CONSTANT, value=(28,28,28))
        cv.putText(tile, f"f{index}", (8,19), cv.FONT_HERSHEY_SIMPLEX, .55, (255,255,255), 1, cv.LINE_AA)
        cells.append(tile)
        row = dict(frame=index, inspect_xywh=lettering_candidates(image), observations=None)
        if recognize:
            row["ocr"] = recognize(image, index)
        checks.append(row)
        last_saved = index
        if len(cells) == 12:
            flush()

    def flush():
        nonlocal page
        if not cells:
            return
        while len(cells) % 3:
            cells.append(np.zeros_like(cells[0]))
        sheet = np.vstack([np.hstack(cells[i:i+3]) for i in range(0, len(cells), 3)])
        if not cv.imwrite(str(out / f"view-{page:04}.png"), sheet):
            raise OSError("Cannot save sheet")
        page += 1
        cells.clear()

    while True:
        ok, image = video.read()
        if not ok:
            break
        if analyze:
            analyze(image,frame)
        # Luminance edges retain dark letters on white and ignore most flat backgrounds.
        gray = cv.resize(cv.cvtColor(image, cv.COLOR_BGR2GRAY), (320,180), interpolation=cv.INTER_AREA)
        edges = cv.Canny(gray, 35, 85)
        cut = False
        if previous is not None:
            change = cv.absdiff(gray, previous)
            cut = np.mean(change > 40) > .12 or (np.mean(change > 24) > .015 and np.mean(edges > 0) > .006)
        if frame % stride == 0 or (cut and frame - last_saved >= 2):
            add(image, frame)
        previous = gray
        last = image
        frame += 1
    video.release()
    if not frame:
        raise ValueError("No readable frames")
    if last_saved != frame - 1:
        add(last, frame - 1)
    flush()
    data = dict(decoded=frame, display_px=list(last.shape[1::-1]), nominal_fps=fps or None,
                sampling_step=stride, checks=checks)
    (out / 'source-template.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    print(frame, "frames decoded,", len(checks), "sampled,", page, "pages awaiting visual inspection")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--step', type=int)
    args = parser.parse_args()
    if args.step is not None and args.step < 1:
        parser.error('step must be positive')
    preview(args.video, args.directory, args.step)

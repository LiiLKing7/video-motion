"""Compare an independently observed source checklist to the authored scene data."""
import argparse
import json
import re
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normalize(value):
    return re.sub(r"\s+", "", value).casefold()


def verify(source, timeline):
    problems = []
    frames = source["decoded"]
    if timeline.get("video", {}).get("frames") != frames:
        problems.append("Missing or mismatched video.frames")
    if timeline.get("video", {}).get("display_px") != source["display_px"]:
        problems.append("Missing or mismatched display size")
    scenes = timeline.get("animation", {}).get("scenes", [])
    checks = source["checks"]
    indices = [item["frame"] for item in checks]
    if not indices or indices != sorted(set(indices)) or indices[0] != 0 or indices[-1] != frames-1:
        problems.append("Check the first, last and increasing sample indices")
    if any(b-a > source["sampling_step"] for a,b in zip(indices,indices[1:])):
        problems.append("Missing source samples")
    for sc in scenes:
        if not any(sc["start"] <= i < sc["end"] for i in indices):
            problems.append(f"Add an observation inside scene starting at {sc['start']}")
    for row in checks:
        i = row["frame"]
        obs = row.get("observations")
        if not isinstance(obs, dict) or not str(obs.get("seen") or "").strip():
            problems.append(f"f{i} requires direct visual inspection")
            continue
        if not isinstance(obs.get("texts"), list) or not isinstance(obs.get("objects"), list):
            problems.append(f"f{i} list visible texts and object IDs")
            continue
        explanation = str(obs.get("lettering_review") or "").strip()
        transcript = normalize("".join(obs["texts"]))
        for hit in row.get("ocr", []):
            value = normalize(hit["text"])
            if hit["confidence"] >= .70 and value not in transcript and not explanation:
                problems.append(f"f{i} review OCR {hit['text']!r} at {hit['box']} and document corrections")
        if row.get("inspect_xywh") and not obs["texts"] and not explanation:
            problems.append(f"f{i} inspect suspected lettering at {row['inspect_xywh']} and explain any false positives")
        if not obs["texts"] and not obs["objects"] and not obs.get("blank"):
            problems.append(f"f{i} mark confirmed blank or identify foreground")
        if obs.get("blank") and (obs["objects"] or obs["texts"]):
            problems.append(f"f{i} conflicting blank flag")
        active = [layer for sc in scenes if sc["start"] <= i < sc["end"]
                  for layer in sc.get("layers", [])
                  if layer.get("start",sc["start"]) <= i < layer.get("end",sc["end"])]
        text = "".join(normalize(layer.get("text","")) for layer in active)
        ids = {layer.get("id") for layer in active}
        for value in obs["texts"]:
            if not normalize(value) or normalize(value) not in text:
                problems.append(f"f{i} missing text {value!r}")
        for name in obs["objects"]:
            if name not in ids:
                problems.append(f"f{i} missing object {name}")
        if obs.get("blank") and active:
            problems.append(f"f{i} active layers on a confirmed blank frame")
    if problems:
        raise ValueError("\n".join(problems[:25]) + f"\n{len(problems)} issues. Revisit the source and correct the timeline.")
    return len(indices)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("timeline", type=Path)
    args = parser.parse_args()
    try:
        print(verify(load(args.source), load(args.timeline)), "observations matched. Render review still required.")
    except ValueError as exc:
        parser.exit(1, str(exc)+"\n")

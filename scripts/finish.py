"""Compile observed scene data, apply confirmed text corrections and review the result."""
import argparse
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from custom import build as pack
from export_html import validate
from motion import build, save
from verify import load, verify


def check_evidence(folder, source):
    original = load(folder/'pages'/'source-template.json')
    if any(source[k] != original[k] for k in ('decoded','sampling_step','display_px')):
        raise ValueError('Use the source dimensions, frame count and sample spacing from prepare.py')
    by_frame = {row['frame']:row for row in source['checks']}
    for row in original['checks']:
        frame = row['frame']
        if any(row.get(k) != by_frame.get(frame,{}).get(k) for k in ('frame','ocr','inspect_xywh')):
            raise ValueError(f'Restore f{frame} and its original OCR evidence. Record edits in observations.')


def correct_labels(source, scenes):
    """Only change an existing label if unambiguous reviewed evidence identifies it."""
    corrections = []
    for scene in scenes:
        for layer in scene['layers']:
            if 'text' not in layer:
                continue
            start = layer.get('start',scene['start'])
            end = layer.get('end',scene['end'])
            key = layer['id']
            readings = set()
            for row in source['checks']:
                if start <= row['frame'] < end and scene['start'] <= row['frame'] < scene['end']:
                    observation = row.get('observations') or {}
                    labels = observation.get('labels',{})
                    if key in labels:
                        if not labels[key] or labels[key] not in observation['texts']:
                            raise ValueError(f'Confirm {key} in texts at frame {row["frame"]}')
                        readings.add(labels[key])
            if len(readings) > 1:
                raise ValueError(f'Split changing label {key} into separately timed layers')
            if readings and layer['text'] not in readings:
                value = readings.pop()
                corrections.append(dict(id=key,start=start,end=end,before=layer['text'],after=value))
                layer['text'] = value
    return corrections


def finish(video, folder, output, manual):
    if output.exists() and any(output.iterdir()):
        raise ValueError('Choose an empty output folder for each revision')
    source_path = folder/'source.json'
    source = load(source_path)
    check_evidence(folder,source)
    if not all(item.get('observations') for item in source['checks']):
        raise ValueError('Open the labelled sheets and complete source.json first')
    draft = load(folder/'draft.json')
    animation = draft['animation']
    corrections = correct_labels(source,animation['scenes'])
    custom = folder/'renderer.js'
    if not custom.is_file():
        for scene in animation['scenes']:
            for layer in scene['layers']:
                validate(layer,source['decoded'])
        animation['renderer']='layers'
    save(folder/'corrections.json',corrections)
    print(len(corrections),'text corrections from reviewed labels')
    save(folder/'resolved.json',draft)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp)
        timeline = dest/'timeline.json'
        build(SimpleNamespace(scan=folder,draft=folder/'resolved.json',out=timeline,json_only=True))
        data = load(timeline)
        verify(source,data)
        renderer = dest/'renderer.js'
        shutil.copyfile(custom if custom.is_file() else Path(__file__).with_name('layers.js'),renderer)
        html = dest/'timeline.html'
        pack(timeline,renderer,html,source_path)
        if not manual:
            from review import check
            boundaries = {i for sc in animation['scenes'] for edge in (sc['start'],sc['end'])
                          for i in (edge-1,edge,edge+1) if 0<=i<source['decoded']}
            check(video,html,folder/'qa',boundaries,source_path)
        output.mkdir(exist_ok=True)
        for file in dest.iterdir():
            file.replace(output/file.name)
    print('Manual playback review required.' if manual else 'Open work QA pairs for visual review.',output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('video','work','output'):
        parser.add_argument(name,type=Path)
    parser.add_argument('--manual-review',action='store_true',help='Use only with an alternate browser review workflow')
    args = parser.parse_args()
    finish(args.video,args.work,args.output,args.manual_review)

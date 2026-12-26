"""Offline timeline to Canvas renderer. Reads one timeline and the bundled player only."""
from pathlib import Path
import argparse,json,math,re

NUMERIC='x y w h sx sy scale shearX shearY angle opacity blur glow shadowY line r spacing'.split()
STRINGS='text fill stroke shadow'.split()
SHAPES={'rect','ellipse','line','path','text','group'}
FIELDS=set(NUMERIC+STRINGS+'type id start end gradient radial clip dash blend weight font italic d children'.split())
def require(ok,reason):
    if not ok:raise ValueError(reason)
def number(v):return type(v) in (int,float) and math.isfinite(v)
def channel(v,n,string=False):
    def valid(x):
        return isinstance(x,str) if string else number(x)
    if valid(v):return
    require(isinstance(v,list) and len(v),'Invalid animation property')
    last=-1
    for point in v:
        require(isinstance(point,list) and len(point) in (2,3),'Expected [frame,value,easing?]')
        i,x=point[:2]
        require(type(i)==int and last<i<n and valid(x),f'Invalid keyframe {i}')
        if len(point)==3:require(point[2] in ('linear','hold','in','out','smooth'),'Invalid easing')
        last=i

def validate(layer,n):
    require(isinstance(layer,dict) and layer.get('type') in SHAPES,'Unknown layer type')
    require(not set(layer)-FIELDS,'Unknown properties '+str(set(layer)-FIELDS))
    a,b=layer.get('start',0),layer.get('end',n)
    require(type(a)==type(b)==int and 0<=a<b<=n,'Bad layer range')
    for k in NUMERIC+STRINGS:
        if k in layer:channel(layer[k],n,k in STRINGS)
    for k in ('w','h','r','blur','glow'):
        v=layer.get(k,0)
        require(all(p[1]>=0 for p in v) if isinstance(v,list) else v>=0,'Negative '+k)
    if 'children' in layer:
        require(layer['type']!='text' and isinstance(layer['children'],list),'Invalid children')
    if layer['type']=='path':
        require(isinstance(layer.get('d'),str) and re.fullmatch(r'[MmLlTtAaHhVvCcSsQqZzEe0-9.,+\s-]+',layer['d']),'Invalid SVG path data')
    if layer['type']=='text':require('text' in layer,'Missing text')
    if 'gradient' in layer:
        g=layer['gradient']
        require(isinstance(g,list) and len(g)>1 and all(isinstance(v,str) for v in g),'Invalid gradient')
    if 'dash' in layer:require(all(number(x) and x>=0 for x in layer['dash']),'Bad dash pattern')
    for child in layer.get('children',[]):validate(child,n)

def export(source,target):
    require(source.resolve()!=target.resolve() and target.suffix.lower() in ('.htm','.html'),'Use a separate HTML output path')
    data=json.loads(source.read_text(encoding='utf-8-sig'))
    clock=data['frame_start_ms']
    v=data['video'];n=len(clock)
    require(n and n==v['frames'] and number(v['end_ms']) and clock[0]==0 and all(number(t) for t in clock) and
            all(a<b for a,b in zip(clock,clock[1:]+[v['end_ms']])),'Invalid presentation clock')
    require(len(v['display_px'])==2 and all(type(x)==int and x>0 for x in v['display_px']),'Invalid size')
    anim=data.get('animation',{})
    require(isinstance(anim.get('layers'),list) and anim['layers'],'Missing animation.layers. Author the scene in JSON first.')
    for c in data.get('chapters',[]):
        require(isinstance(c['title'],str) and type(c['start_frame'])==type(c['end_frame'])==int
                and 0<=c['start_frame']<c['end_frame']<=n,'Bad chapter')
    require(set(anim)<={'title','background','layers'},'Unknown animation field')
    channel(anim.get('background','#000'),n,True)
    for layer in anim['layers']:validate(layer,n)
    payload=dict(video=dict(display_px=v['display_px'],end_ms=v['end_ms']),frame_start_ms=clock,
                 animation=anim,chapters=[{k:c[k] for k in ('start_frame','end_frame','title')} for c in data.get('chapters',[])])
    raw=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    require(not re.search(r'(?:data:(?:image|video|audio)|file://|https?://|blob:|[A-Za-z0-9+/]{500,})',raw,re.I),'External or binary media is not allowed')
    from player_template import template as player_template
    template=player_template()
    require(template.count('___DATA___')==1,'Bad player template')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(template.replace('___DATA___',raw.replace('<',r'\u003c')),encoding='utf8')
    print('HTML ready',n,'frames,',len(anim['layers']),'top-level layers')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('timeline',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    export(args.timeline,args.output)

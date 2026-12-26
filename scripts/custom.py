"""Build standalone playback for an explicitly authored, trusted local JS renderer."""
import argparse,json,re,math
from pathlib import Path
def build(src,renderer,dest,source=None):
    if dest.suffix.lower()!='.html' or dest.resolve() in (src.resolve(),renderer.resolve()):
        raise ValueError('Provide a separate HTML destination')
    d=json.loads(src.read_text(encoding='utf-8-sig'))
    if source is not None:
        from verify import verify, load
        verify(load(source), d)
    v=d['video'];t=d['frame_start_ms'];n=len(t)
    if n!=v['frames'] or not t or t[0]!=0 or not all(math.isfinite(x) and x<y for x,y in zip(t,t[1:]+[v['end_ms']])):
        raise ValueError('Clock mismatch')
    a=d['animation']
    if not a.get('design') or not a.get('scenes') or not a.get('renderer'):raise ValueError('Missing v3 design or scenes')
    seen=0
    for sc in a['scenes']:
        if not (0<=sc['start']<=seen<sc['end']<=n):raise ValueError('Order scenes by increasing end and cover all frames')
        seen=sc['end']
    if seen!=n:raise ValueError('Incomplete ending')
    payload=dict(video={k:v[k] for k in ('display_px','end_ms')},frame_start_ms=t,animation=a,chapters=d.get('chapters',[]))
    data=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    js=renderer.read_text(encoding='utf-8-sig')
    if re.search(r'</script|data:(?:audio|image|video)|file:/{2}|https?://|blob:|\b(?:fetch|eval|importScripts|WebSocket|XMLHttpRequest)\s*\(',js+' '+data,re.I):
        raise ValueError('Review external code or media references')
    from player_template import template
    player=template()
    old='A.layers.forEach(layer);'
    if old not in player:raise ValueError('Unexpected player version')
    html=player.replace(old,'custom(ctx,i,times[i],A,W,H);').replace('function draw(f){','const custom=(()=>{\n'+js+'\nreturn render;})();\nfunction draw(f){').replace('___DATA___',data)
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(html,encoding='utf8')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('timeline','trusted_js','output'):p.add_argument(k,type=Path)
    p.add_argument('--source',type=Path,required=True,help='Completed source-only checklist')
    a=p.parse_args();build(a.timeline,a.trusted_js,a.output,a.source)

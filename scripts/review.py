"""Compare a trusted local player against source by presentation index. QA only."""
import cv2 as cv, numpy as np, argparse,json,base64,shutil,os
from pathlib import Path
from playwright.sync_api import sync_playwright
def check(video,html,out,indices,source=None):
    out.mkdir(parents=True,exist_ok=True)
    expected = {}
    regions = {}
    if source:
        from verify import load, normalize
        for row in load(source)['checks']:
            expected[row['frame']] = row['observations']
            regions[row['frame']] = [word['box'] for word in row.get('ocr',[])] + row['observations'].get('regions',[])
        indices.update(expected)
    if not indices:
        raise ValueError('Provide source observations or frame indices')
    v=cv.VideoCapture(str(video));results=[];errors=[]
    with sync_playwright() as pl:
        exe=os.getenv('CHROME_PATH') or shutil.which('chromium') or shutil.which('google-chrome')
        if not exe and Path('C:/Program Files/Google/Chrome/Application/chrome.exe').exists():exe='C:/Program Files/Google/Chrome/Application/chrome.exe'
        b=pl.chromium.launch(executable_path=exe,headless=True)
        t=b.new_page();t.on('pageerror',lambda e:errors.append(str(e)))
        t.on('request',lambda r:errors.append(r.url[:90]) if r.url!=html.resolve().as_uri() else None)
        t.goto(html.resolve().as_uri());t.evaluate('run(false)')
        t.evaluate("""() => {
            window.drawnWords = [];
            for (const method of ['fillText','strokeText']) {
                const original = ctx[method];
                ctx[method] = function(text, ...args) {
                    if (this.globalAlpha > 0) drawnWords.push(String(text));
                    return original.call(this, text, ...args);
                };
            }
        }""")
        n=t.evaluate('N')
        if min(indices)<0 or max(indices)>=n:raise ValueError('Frame out of range')
        t.keyboard.press('Home');t.keyboard.press('ArrowRight');assert t.evaluate('i')==min(n-1,1)
        t.evaluate('()=>{draw(0);repeat=true;run(true);tick(epoch+end+1);run(false)}')
        assert t.evaluate('i')==0 or t.evaluate('times[i]')<=1
        t.set_viewport_size(dict(width=390,height=844))
        assert t.evaluate('canvas.clientWidth<=391 && canvas.clientHeight<=845')
        for i in range(max(indices)+1):
            if not v.grab():raise ValueError('Source ended early')
            if i not in indices:continue
            _,src=v.retrieve()
            data,words=t.evaluate("f=>{drawnWords.length=0;draw(f);return [canvas.toDataURL().split(',')[1],drawnWords]}",i)
            dst=cv.imdecode(np.frombuffer(base64.b64decode(data),np.uint8),1)
            dst=cv.resize(dst,src.shape[1::-1],interpolation=cv.INTER_AREA)
            diff=cv.absdiff(src,dst)
            if i in expected:
                for text in expected[i]['texts']:
                    if normalize(text) not in normalize(''.join(words)):
                        errors.append(f'f{i} verify visible lettering in pair: {text}')
                if not expected[i].get('blank') and np.ptp(dst.reshape(-1,3),axis=0).max()==0:
                    errors.append(f'f{i} expected content but output is solid')
            cv.imwrite(str(out/f'{i}.jpg'),np.hstack([src,dst]),[1,95])
            details = []
            for x,y,w,h in regions.get(i,[]):
                patch = diff[max(0,y):y+h, max(0,x):x+w]
                if patch.size:
                    details.append(dict(box=[x,y,w,h],mae=round(float(patch.mean()),2)))
            results.append(dict(frame=i,mae=round(float(diff.mean()),3),area_over_40=round(float((diff.max(2)>40).mean()),4),regions=details))
        b.close()
    v.release()
    (out/'review.json').write_text(json.dumps(results,indent=1))
    (out/'issues.json').write_text(json.dumps(errors,ensure_ascii=False,indent=1),encoding='utf8')
    if errors:raise RuntimeError(errors[:4])
    worst = sorted(results,key=lambda r:max([r['mae']]+[d['mae'] for d in r['regions']]), reverse=True)
    print(len(results),'pairs. Inspect these frames first:',[r['frame'] for r in worst[:8]])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('video','html','out'):p.add_argument(k,type=Path)
    p.add_argument('indices',nargs='*',type=int)
    p.add_argument('--source',type=Path)
    a=p.parse_args();check(a.video,a.html,a.out,set(a.indices),a.source)

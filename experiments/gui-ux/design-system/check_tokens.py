# SPDX-License-Identifier: AGPL-3.0-only
"""Design candidate checks, not native accessibility certification."""
import json, re, pathlib, copy
p = pathlib.Path(__file__).parent / 'tokens.json'
t = json.loads(p.read_text())
count=0

def luminance(h):
    if not isinstance(h, str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}', h):
        raise ValueError('invalid RGB')
    c=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    c=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in c]
    return sum(a*b for a,b in zip(c,(.2126,.7152,.0722)))

def ratio(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)

def require(condition, label):
    global count
    if not condition: raise AssertionError(label)
    count+=1

def pairs(t):
    c=t['contrast_contract']
    for name,theme in t['themes'].items():
        for fg in ['text','muted','accent']:
            for bg in c['text_on']:
                yield name,fg,bg,ratio(theme[fg],theme[bg]),c['text_min']
        for fg in ['danger','success','warning']:
            for bg in c['status_on']:
                yield name,fg,bg,ratio(theme[fg],theme[bg]),c['text_min']
        for fg in ['focus','control_border']:
            for bg in c['interactive_on']:
                yield name,fg,bg,ratio(theme[fg],theme[bg]),c['nontext_min']
        yield name,'on_accent','accent',ratio(theme['on_accent'],theme['accent']),c['text_min']

for name,fg,bg,r,minr in pairs(t):
    require(r>=minr,f'{name} {fg}/{bg}: {r:.4f} < {minr}')
    print(f'PASS {name:5} {fg:15}/{bg:10} {r:5.2f}:1 (min {minr})')
m=t['metrics']
for key,minv in [('body_sp',14),('secondary_sp',13),('desktop_action_min_px',32),('touch_action_min_px',44),('focus_px',2)]:
    require(m[key]>=minv,key)
require(m['reduced_motion_ms']==0,'reduced motion')
require(m['sidebar_initial_px']>=m['sidebar_min_px'],'sidebar')
require(m['inspector_initial_px']>=m['inspector_min_px'],'inspector')
require(sorted(set(m['spacing_px']))==m['spacing_px'],'spacing')
bad=copy.deepcopy(t); bad['themes']['light']['text']='#FFFFFF'
require(any(r<minr for _,_,_,r,minr in pairs(bad)),'bad contrast must fail')
try: luminance('#abcd'); raise AssertionError('malformed accepted')
except ValueError: require(True,'invalid RGB rejected')
print(f'{count}/{count} checks PASS. Only static token checks; no rendered/native accessibility evidence.')

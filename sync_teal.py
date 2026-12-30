import re, io, base64, os
from PIL import Image
exp=open('/home/hatch/workspace/your_files/portfolio-website/portfolio-website.html').read()
print('octet before', exp.count('octet-stream'))
# 1) UGC videos first (5: 4 UGC + 1 short) -> data-ugc u01..u05
uc=[0]
def repl_u(m):
    uc[0]+=1
    return f'<video class="ugc-video" data-ugc="u{uc[0]:02d}" preload="none"'
exp=re.sub(r'<video class="ugc-video" src="data:application/octet-stream;base64,[^"]+"', repl_u, exp)
print('ugc mapped', uc[0])
# 2) Films src: "data:..." -> v01..v13
fc=[0]
def repl_f(m):
    fc[0]+=1
    return f'src: "v{fc[0]:02d}"'
exp=re.sub(r'src:\s*"data:application/octet-stream;base64,[^"]+"', repl_f, exp)
print('films mapped', fc[0])
# 3) Robot GLB remaining octet -> assets/robot.glb
m=re.search(r'data:application/octet-stream;base64,([A-Za-z0-9+/=]+)', exp)
if m:
    os.makedirs('/home/hatch/workspace/github-portfolio/assets', exist_ok=True)
    data=base64.b64decode(m.group(1))
    open('/home/hatch/workspace/github-portfolio/assets/robot.glb','wb').write(data)
    print('robot glb bytes', len(data), data[:4])
    pass # keep robot GLB inline (push-files rejects binary)
# 4) shrink big jpegs
def shrink(m):
    b64=m.group(1)
    if len(b64)<40000: return m.group(0)
    try:
        img=Image.open(io.BytesIO(base64.b64decode(b64))).convert('RGB')
        if img.width>640: img=img.resize((640,int(img.height*640/img.width)))
        buf=io.BytesIO(); img.save(buf,'JPEG',quality=55)
        return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return m.group(0)
exp=re.sub(r'data:image/jpeg;base64,([A-Za-z0-9+/=]+)', shrink, exp)
# 5) film loader: replace video.src = data.src;
loader='''var _code=data.src; var _key="__vid"+_code.slice(1);
      if(window[_key]){video.src=window[_key];}
      else{var _sc=document.createElement("script");_sc.src="videos/"+_code+".js";_sc.onload=function(){video.src=window[_key];video.play().catch(function(){});};document.head.appendChild(_sc);}'''
assert 'video.src = data.src;' in exp
exp=exp.replace('video.src = data.src;', loader, 1)
# 6) UGC loader before </body>: load on click/play attempt; existing handler toggles play, so intercept click capture
ugc_loader='''<script>
(function(){
  function loadUgc(v){
    if(v.getAttribute('data-loaded')) return;
    v.setAttribute('data-loaded','1');
    var code=v.getAttribute('data-ugc'); var key='__ugc'+code.slice(1);
    var done=function(){ v.src=window[key]||''; v.controls=true; v.muted=false; v.play().catch(function(){}); };
    if(window[key]){done();return;}
    var sc=document.createElement('script'); sc.src='videos/'+code+'.js';
    sc.onload=done; document.head.appendChild(sc);
  }
  document.querySelectorAll('video.ugc-video[data-ugc]').forEach(function(v){
    v.addEventListener('click',function(){loadUgc(v);},true);
    var phone=v.closest('.phone');
    var btn=phone?phone.querySelector('.ugc-play'):null;
    if(btn) btn.addEventListener('click',function(){loadUgc(v);},true);
  });
})();
</script>
'''
exp=exp.replace('</body>', ugc_loader+'</body>',1)
# Register UGC delegation BEFORE CDN scripts so slow CDN cannot delay play loader
deleg='''<script>
document.addEventListener('click',function(e){
  var btn=e.target.closest?e.target.closest('.ugc-play'):null;
  var vid=e.target.closest?e.target.closest('video.ugc-video[data-ugc]'):null;
  var v=vid||(btn&&btn.closest('.phone')?btn.closest('.phone').querySelector('video.ugc-video[data-ugc]'):null);
  if(!v||v.getAttribute('data-loaded'))return;
  v.setAttribute('data-loaded','1');
  var code=v.getAttribute('data-ugc');var key='__ugc'+code.slice(1);
  var done=function(){v.src=window[key]||'';v.controls=true;v.muted=false;v.play().catch(function(){});};
  if(window[key]){done();return;}
  var sc=document.createElement('script');sc.src='videos/'+code+'.js';sc.onload=done;document.head.appendChild(sc);
},true);
</script>
'''
cdn='<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"'
assert cdn in exp
exp=exp.replace(cdn, deleg+cdn,1)
# 7) Showreel: hi-res 960x540 clips videos/s01..s05.js (window.__sr01..), sharp posters
#    Export may already carry builder poster logic; normalize srcOf/loadInto to s-codes.
import json as _json_sr
_sr_posters={}
for _c in ['s01','s02','s03','s04','s05']:
    _p=f'/home/hatch/workspace/github-portfolio/showreel/{_c}-poster.jpg'
    _sr_posters[_c]='data:image/jpeg;base64,'+base64.b64encode(open(_p,'rb').read()).decode()
_sr_map='var CODES={"oryx-world-without-killers-final":"s01","egypt-drill-in-word-for-skill-final":"s02","pythons7-first7min-final":"s03","daintree-finale-4min":"s04","oryx-gardeners-of-the-world-final":"s05"}; var SRPOSTERS='+_json_sr.dumps(_sr_posters)+'; function srcOf(clip) { return CODES[clip.id]; }'
old_sr='function srcOf(clip) { return "assets/previews/" + clip.id + ".mp4"; }'
if old_sr in exp:
    exp=exp.replace(old_sr,_sr_map,1)
else:
    exp=re.sub(r'var CODES=\{[^}]*\}; function srcOf\(clip\) \{ return CODES\[clip\.id\]; \}',_sr_map,exp,count=1)
assert 'SRPOSTERS' in exp
# loadInto: replace whole function body (brace-balanced scan from its start)
_i=exp.find('function loadInto(layer, clip) {')
assert _i!=-1
_depth=0; _j=_i
while True:
    if exp[_j]=='{': _depth+=1
    elif exp[_j]=='}':
        _depth-=1
        if _depth==0: break
    _j+=1
_new_load='''function loadInto(layer, clip) {
    var code = srcOf(clip);
    layer.muted = true;
    if (SRPOSTERS[code]) layer.poster = SRPOSTERS[code];
    if (layer.getAttribute("data-code") === code) return;
    layer.setAttribute("data-code", code);
    var key = "__sr" + code.slice(1);
    var setSrc = function () { if (layer.getAttribute("data-code") !== code) return; layer.src = window[key]; layer.muted = true; layer.load(); };
    if (window[key]) setSrc();
    else { var sc = document.createElement("script"); sc.src = "videos/" + code + ".js"; sc.onload = setSrc; document.head.appendChild(sc); }
  }'''
exp=exp[:_i]+_new_load+exp[_j+1:]
print('showreel hi-res mapped')
# 8) Poster frames (UGC + showreel) extracted from repo videos, embedded as data URIs
import subprocess, tempfile
def poster_uri(code):
    js=open(f'/home/hatch/workspace/github-portfolio/videos/{code}.js').read()
    raw=base64.b64decode(js.split('base64,',1)[1].strip('";\n'))
    with tempfile.TemporaryDirectory() as td:
        mp4=os.path.join(td,'v.mp4'); jpg=os.path.join(td,'p.jpg')
        open(mp4,'wb').write(raw)
        subprocess.run(['ffmpeg','-y','-loglevel','error','-ss','1','-i',mp4,'-frames:v','1','-vf','scale=360:-2','-q:v','6',jpg],check=True)
        return 'data:image/jpeg;base64,'+base64.b64encode(open(jpg,'rb').read()).decode()
for code in ['u01','u02','u03','u04','u05']:
    uri=poster_uri(code)
    exp=exp.replace(f'data-ugc="{code}"', f'data-ugc="{code}" poster="{uri}"',1)
    print('poster',code,len(uri))
sr_poster=_sr_posters['s01']
for _vid in ['showreelVideo','showreelVideoB']:
    exp=re.sub(r'(<video id="'+_vid+r'"[^>]*?) poster="[^"]*"', r'\1', exp, count=1)
    exp=exp.replace(f'<video id="{_vid}"', f'<video id="{_vid}" poster="{sr_poster}"',1)
print('showreel poster',len(sr_poster))
print('len',len(exp),'remaining octet',exp.count('octet-stream'))
print(re.findall(r'src:\s*"v\d+"',exp))
print(re.findall(r'data-ugc="u\d+"',exp))

# 9) Favicon (Chrome tab icon): teal/mint HZ monogram + play triangle, theme-color #042F2E
FAVICON_URI = 'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%2064%2064%27%3E%3Crect%20width%3D%2764%27%20height%3D%2764%27%20rx%3D%2714%27%20fill%3D%27%23042F2E%27%2F%3E%3Crect%20x%3D%272%27%20y%3D%272%27%20width%3D%2760%27%20height%3D%2760%27%20rx%3D%2712%27%20fill%3D%27none%27%20stroke%3D%27%235EEAD4%27%20stroke-width%3D%273%27%2F%3E%3Ctext%20x%3D%2730%27%20y%3D%2742%27%20font-family%3D%27Arial%20Black%2CArial%2Csans-serif%27%20font-size%3D%2724%27%20font-weight%3D%27900%27%20fill%3D%27%235EEAD4%27%20text-anchor%3D%27middle%27%3EHZ%3C%2Ftext%3E%3Cpath%20d%3D%27M47%2014%20L57%2020%20L47%2026%20Z%27%20fill%3D%27%2399F6E4%27%2F%3E%3C%2Fsvg%3E'
FAVICON_LINKS = '<link rel="icon" type="image/svg+xml" href="' + FAVICON_URI + '" />\n<link rel="apple-touch-icon" href="' + FAVICON_URI + '" />'
if '<link rel="icon" href="data:," />' in exp:
    exp = exp.replace('<link rel="icon" href="data:," />', FAVICON_LINKS, 1)
elif 'rel="icon"' not in exp:
    exp = exp.replace('</head>', FAVICON_LINKS + '\n</head>', 1)
print('favicon links', exp.count('rel="icon"'), exp.count('apple-touch-icon'))


# 10) Real thumbnails + in-page play (films extracted frames, YT/Drive thumbs, small UGC play)
import json as _json
_slug_code=dict(re.findall(r'"([a-z0-9-]+)": \{ title:[^}]*?src: "(v\d+)"',exp))
_posters={slug:poster_uri(code) for slug,code in _slug_code.items()}
_inject=open('/home/hatch/workspace/github-portfolio/thumb_inject_template.html').read().replace('__POSTERS__',_json.dumps(_posters)).replace('__EMBED__',open('/home/hatch/workspace/github-portfolio/embed_thumbs.json').read())
exp=exp.replace('</body>',_inject+'</body>',1)
print('thumb fix injected',len(_posters))

# 11) MotionDock debrand safety net: personal portfolio, not MotionDock promotion.
#     Only neutral Experience-timeline entry may keep the name.
_debrand=[
 ("AI Video Editor at MotionDock in Lahore","AI Video Editor in Lahore"),
 ("AI Video Editor at MotionDock, Lahore","AI Video Editor, Lahore"),
 ("AI Video Editor at MotionDock","AI Video Editor"),
 ("AI Video Editor — MotionDock (since November 2026)","AI Video Editor (since November 2026)"),
 ("core services at MotionDock:","core services:"),
 ("ads I make at MotionDock:","ads I make:"),
 ("Before MotionDock, he was","Before that, he was"),
 ("<span>At MotionDock</span>","<span>Daily work</span>"),
 ("editor de video con IA en MotionDock en Lahore","editor de video con IA en Lahore"),
 ("editor de video con IA en MotionDock, Lahore","editor de video con IA, Lahore"),
 ("editor de video con IA en MotionDock","editor de video con IA"),
 ("Editor de video con IA en MotionDock","Editor de video con IA"),
 ("Editor de video con IA — MotionDock (desde noviembre de 2026)","Editor de video con IA (desde noviembre de 2026)"),
 ("servicios principales en MotionDock:","servicios principales:"),
 ("anuncios asistidos por IA en MotionDock, en Lahore","anuncios asistidos por IA en Lahore"),
 ("que hago en MotionDock:","que hago:"),
 ("Antes de MotionDock fue","Antes fue"),
 ('"At MotionDock": "En MotionDock"','"Daily work": "Trabajo diario"'),
 ("monteur vidéo IA chez MotionDock à Lahore","monteur vidéo IA à Lahore"),
 ("monteur vidéo IA chez MotionDock, Lahore","monteur vidéo IA, Lahore"),
 ("monteur vidéo IA chez MotionDock","monteur vidéo IA"),
 ("Monteur vidéo IA chez MotionDock","Monteur vidéo IA"),
 ("Monteur vidéo IA — MotionDock (depuis novembre 2026)","Monteur vidéo IA (depuis novembre 2026)"),
 ("services principaux chez MotionDock :","services principaux :"),
 ("publicités assistées par IA chez MotionDock à Lahore","publicités assistées par IA à Lahore"),
 ("que je réalise chez MotionDock :","que je réalise :"),
 ("Avant MotionDock, il était","Avant, il était"),
 ('"At MotionDock": "Chez MotionDock"','"Daily work": "Travail quotidien"'),
 ("KI-Videoeditor bei MotionDock in Lahore","KI-Videoeditor in Lahore"),
 ("KI-Videoeditor bei MotionDock, Lahore","KI-Videoeditor, Lahore"),
 ("KI-Videoeditor bei MotionDock","KI-Videoeditor"),
 ("KI-Videoeditor — MotionDock (seit November 2026)","KI-Videoeditor (seit November 2026)"),
 ("Kernleistungen bei MotionDock:","Kernleistungen:"),
 ("KI-gestützte Werbevideos bei MotionDock in Lahore","KI-gestützte Werbevideos in Lahore"),
 ("die ich bei MotionDock mache:","die ich mache:"),
 ("Vor MotionDock war er","Davor war er"),
 ('"At MotionDock": "Bei MotionDock"','"Daily work": "Tägliche Arbeit"'),
]
for _a,_b in _debrand: exp=exp.replace(_a,_b)
print('MotionDock remaining',exp.count('MotionDock'))
# 12) Hero showreel sharpness safety CSS (full opacity, no filter, true 16/9)
_sharp_css='<style>.hero-bg{opacity:1!important;aspect-ratio:16/9!important}.hero-bg video,.hero-bg img{filter:none!important;opacity:0}.hero-bg video.is-active{opacity:1!important}</style>'
exp=exp.replace('</head>',_sharp_css+'</head>',1)

open('/home/hatch/workspace/github-portfolio/index.html','w').write(exp)

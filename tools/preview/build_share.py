import json,os,re,sys
# e.g. "18Z October 8, 2026"; set by refresh.sh from the GEFS cycle it fetched.
RUN_LABEL=os.environ.get('RUN_LABEL','18Z October 8, 2026')
S=sys.argv[1]
d=json.load(open(S+'/cap_real.json'))
css=d['css']
# Drop self-hosted next/font faces (they point at /_next/media); Google Fonts below serves the same families.
css=re.sub(r'@font-face\{[^}]*url\([^}]*\}','',css)
assert 'url(' not in css.replace('url(#',''), re.findall(r'url\([^)]*\)',css)[:3]
# Radar loops rendered by radar_frames.py; the page can't load radar.weather.gov images itself.
RADAR=json.load(open(S+'/radar.json')) if os.path.exists(S+'/radar.json') else {}
def radar(body):
    m=re.search(r'<p[^>]*data-testid="radar-fallback"[^>]*>.*?station/([a-z0-9]+)/standard.*?</p>',body,flags=re.S)
    if not m or m.group(1).upper() not in RADAR: return body
    site=m.group(1).upper(); r=RADAR[site]
    from datetime import datetime
    from zoneinfo import ZoneInfo
    t=lambda k: datetime.fromisoformat(r[k]).astimezone(ZoneInfo(r['tz']))
    span=f"{t('first_utc'):%-I:%M} to {t('latest_utc'):%-I:%M %p %Z}"
    img=(f'<img src="data:image/gif;base64,{r["gif"]}" width="600" height="550" class="block h-auto w-full" '
         f'alt="Radar loop from NWS radar {site}, {span}">')
    body=body[:m.start()]+img+body[m.end():]
    note=f'NWS radar scans from {span}, rebuilt with each preview refresh. In the app this loop is live.'
    body,n=re.subn(r'Reflectivity loop from the National Weather Service, refreshed every 5 minutes\.',note,body,count=1)
    assert n==1
    return body
def clean(body):
    body=radar(body)
    body=re.sub(r'<button class="shrink-0 rounded-full px-3 py-1 text-sm text-muted[^"]*">\+ Add</button>','',body)
    body=re.sub(r'<button[^>]*aria-label="Units:[^"]*"[^>]*>.*?</button>','',body,flags=re.S)
    body=re.sub(r'<section class="mt-10"><button[^>]*>Manage locations.*?</section>','',body,flags=re.S)
    assert 'Manage locations' not in body and '+ Add' not in body
    return body
body=''.join(f'<div data-city="{l["id"]}"{"" if i==0 else " hidden"}>{clean(d["bodies"][l["id"]])}</div>' for i,l in enumerate(d['locs']))
fonts=("https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@400..900&family=Spline+Sans+Mono:wght@300..700"
 "&family=Instrument+Serif:ital@0;1&family=Public+Sans:wght@100..900&family=Bricolage+Grotesque:opsz,wght@12..96,200..800"
 "&family=Figtree:wght@300..900&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@400;500;600"
 "&family=Big+Shoulders:opsz,wght@10..72,100..900&family=Work+Sans:wght@100..900&family=Onest:wght@100..900"
 "&family=Literata:ital,opsz,wght@1,7..72,200..900&display=swap")
styles=[("original","Original"),("timetable","Timetable"),("letter","Letter"),("dusk","Dusk"),("recorder","Chart recorder"),("poster","Poster"),("annotated","Annotated")]
chips=''.join(f'<button type="button" data-pick="{i}">{n}</button>' for i,n in styles)
banner=f'''<div class="preview-bar" role="region" aria-label="Style preview">
<div class="preview-in"><p><b>WeatherNext style preview.</b> Pick a style to see the same forecast in each look. Light and dark follow your device, or use the Auto button.</p>
<div class="preview-chips" role="group" aria-label="Style">{chips}</div>
<p class="preview-fine">Real forecast for Orlando, FL, Kimball, SD and New York City from NOAA&rsquo;s GEFS ensemble (31 members, run {RUN_LABEL}), processed by the app&rsquo;s own forecast pipeline. Switch cities with the place names at the top. The line toggles work here; hover readouts and tapping hours and days only work in the app.</p></div></div>'''
extra_css='''
.preview-bar{background:var(--surface-2);color:var(--ink);border-bottom:1px solid var(--line);font-family:var(--font-body)}
.preview-in{max-width:var(--page-max);margin:0 auto;padding:12px 16px;display:grid;gap:8px}
.preview-in p{margin:0;font-size:14px;line-height:1.45}
.preview-fine{color:var(--muted);font-size:12.5px!important}
.preview-chips{display:flex;flex-wrap:wrap;gap:6px}
.preview-chips button{font:inherit;font-size:13px;padding:5px 11px;border-radius:999px;border:1px solid var(--line);background:var(--bg);color:var(--ink);cursor:pointer}
.preview-chips button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.preview-chips button:focus-visible{outline:2px solid var(--rain);outline-offset:2px}
'''
ids=json.dumps([i for i,_ in styles if i!='original'])
script=f'''<script>
(function(){{
var d=document.documentElement;d.className={json.dumps(d['htmlClass'])};document.body.className={json.dumps(d['bodyClass'])};
var IDS={ids},NAMES={json.dumps(dict(styles))};
function get(k){{try{{return localStorage.getItem(k)}}catch(e){{return null}}}}
function put(k,v){{try{{v==null?localStorage.removeItem(k):localStorage.setItem(k,v)}}catch(e){{}}}}
var sels=document.querySelectorAll('header select'),chips=document.querySelectorAll('[data-pick]');
function apply(s){{if(IDS.indexOf(s)<0)s='original';if(s==='original')delete d.dataset.style;else d.dataset.style=s;put('style',s==='original'?null:s);
 sels.forEach(function(x){{x.value=s}});chips.forEach(function(c){{c.setAttribute('aria-pressed',String(c.dataset.pick===s))}});}}
chips.forEach(function(c){{c.addEventListener('click',function(){{apply(c.dataset.pick)}})}});
sels.forEach(function(x){{x.addEventListener('change',function(){{apply(x.value)}})}});
var hash=(location.hash||'').slice(1);apply(IDS.indexOf(hash)>=0?hash:(get('style')||'original'));
var tbs=document.querySelectorAll('button[title="Change theme"]'),ORDER=['system','light','dark'],LBL={{system:'Auto',light:'Light',dark:'Dark'}};
function theme(t){{if(t==='system')delete d.dataset.theme;else d.dataset.theme=t;tbs.forEach(function(tb){{tb.textContent=LBL[t];tb.setAttribute('aria-label','Theme: '+t+'. Change theme')}})}}
var cur='system';theme(cur);
tbs.forEach(function(tb){{tb.addEventListener('click',function(){{cur=ORDER[(ORDER.indexOf(cur)+1)%3];theme(cur)}})}});
// Trust-view line toggles: every line was captured, so show or hide them here.
var LINES={{highs:true,lows:true,dewpoint:false,feels:false}};try{{var sv=JSON.parse(localStorage.getItem('trust-lines'));if(sv)for(var k in LINES)if(typeof sv[k]==='boolean')LINES[k]=sv[k]}}catch(e){{}}
function lines(){{document.querySelectorAll('[aria-label="Lines shown"] button').forEach(function(b){{var id=TOG[b.textContent.trim()];if(!id)return;var on=LINES[id];b.setAttribute('aria-pressed',String(on));b.className=b.className.replace(/border-line bg-surface-2 text-ink|border-dashed border-line text-faint hover:text-muted/,on?'border-line bg-surface-2 text-ink':'border-dashed border-line text-faint hover:text-muted');var sw=b.querySelector('line');if(sw){{if(!sw.dataset.c)sw.dataset.c=SW[id];sw.setAttribute('stroke',on?sw.dataset.c:'var(--faint)')}}}});
 document.querySelectorAll('svg [data-line]').forEach(function(el){{el.style.display=LINES[el.dataset.line]?'':'none'}});}}
var TOG={{'Highs':'highs','Lows':'lows','Dewpoint':'dewpoint','Feels like':'feels'}},SW={{highs:'var(--warm)',lows:'var(--rain)',dewpoint:'var(--dew)',feels:'var(--muted)'}};
document.querySelectorAll('[aria-label="Lines shown"] button').forEach(function(b){{b.addEventListener('click',function(){{var id=TOG[b.textContent.trim()];LINES[id]=!LINES[id];put('trust-lines',JSON.stringify(LINES));lines()}})}});
lines();
document.addEventListener('click',function(e){{var a=e.target.closest&&e.target.closest('a[href^="/"]');if(!a)return;e.preventDefault();var m=a.getAttribute('href').match(/^\\/weather\\/([^/]+)$/);if(!m)return;document.querySelectorAll('[data-city]').forEach(function(c){{c.hidden=c.dataset.city!==m[1]}});window.scrollTo(0,0)}});
}})();
</script>'''
html=(f'<title>WeatherNext Style Switcher</title>\n<link rel="preconnect" href="https://fonts.googleapis.com">\n'
 f'<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n<link rel="stylesheet" href="{fonts}">\n'
 f'<style>\n{css}\n{extra_css}</style>\n{banner}\n{body}\n{script}\n')
open(S+'/weathernext-style-switcher.html','w').write(html)
print(len(html))

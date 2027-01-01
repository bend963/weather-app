const { chromium } = require('playwright');const fs=require('fs');const out=process.argv[2];
(async()=>{const b=await chromium.launch();const ctx=await b.newContext({viewport:{width:1280,height:900},timezoneId:'America/New_York'});
const p=await ctx.newPage();p.on('pageerror',e=>console.log('ERR',e.message));
await p.goto('http://localhost:3100/');
// Render every trust-view line; the preview's own script switches them on and off.
await p.evaluate(()=>localStorage.setItem('trust-lines',JSON.stringify({highs:true,lows:true,dewpoint:true,feels:true})));
const locs=await p.evaluate(async()=>{
  await fetch('/api/v1/me');
  const mk=async(b)=>(await fetch('/api/v1/locations',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(b)})).json();
  const a=await mk({name:'Orlando, FL',latitude:28.5384,longitude:-81.3789});
  const k=await mk({name:'Kimball, SD',latitude:43.7461,longitude:-98.9579});
  const n=await mk({name:'New York City',latitude:40.7128,longitude:-74.0060});
  return [a,k,n];});
console.log(JSON.stringify(locs).slice(0,300));
const res={};
for(const l of locs){
  for(let i=0;i<30;i++){const st=await p.evaluate(async id=>(await (await fetch(`/api/v1/locations/${id}/forecast?hours=72`)).json()).status,l.id);if(st==='ok')break;await p.waitForTimeout(2000);}
  await p.goto('http://localhost:3100/weather/'+l.id);await p.waitForSelector('.hero-temp',{timeout:60000});await p.waitForTimeout(1200);
  await p.screenshot({path:`${out}/real-${l.name.slice(0,3)}.png`,fullPage:true});
  res[l.id]=await p.evaluate(()=>{const c=document.body.cloneNode(true);c.querySelectorAll('script,next-route-announcer,nextjs-portal').forEach(e=>e.remove());return c.innerHTML});
}
const meta=await p.evaluate(async()=>{const css=[];for(const l of document.querySelectorAll('link[rel=stylesheet]'))css.push(await (await fetch(l.href)).text());return {css:css.join('\n'),htmlClass:document.documentElement.className,bodyClass:document.body.className}});
fs.writeFileSync(out+'/cap_real.json',JSON.stringify({...meta,locs,bodies:res}));console.log('ok');await b.close()})();

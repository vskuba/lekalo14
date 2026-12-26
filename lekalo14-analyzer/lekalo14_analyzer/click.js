// A click beside the text of an open circle changes nothing: neither the slider nor the open circle.
const p=require('puppeteer-core');(async()=>{const b=await p.launch({executablePath:'/usr/bin/google-chrome',args:['--no-sandbox','--disable-dev-shm-usage']});const w=t=>new Promise(r=>setTimeout(r,t)),q=await b.newPage();q.on('pageerror',e=>console.log('ERR',e.message));await q.setViewport({width:1850,height:1000});await q.goto('file://'+__dirname+'/'+(process.argv[2]||'map.html')+'#/analyzer');await w(1800);
const st=()=>q.evaluate(()=>[document.getElementById('a').classList.contains('open'),document.querySelector('#z').value,(document.querySelector('#a h2,#a h3')||{}).textContent]);
const c=await(await q.$('#c')).boundingBox();
for(const[x,y]of[[.5,.5],[.62,.4],[.4,.6],[.75,.75]]){await q.mouse.click(c.x+c.width*x,c.y+c.height*y);await w(80);if((await st())[0])break}await w(1200);
let bad=0;const probe=async name=>{const a=await st();
 const P=await q.evaluate(()=>{const r=document.getElementById('box').getBoundingClientRect(),o=[];for(let i=1;i<16;i++)for(let j=1;j<14;j++){const x=r.left+r.width*i/16,y=r.top+Math.min(r.height,innerHeight-r.top)*j/14,e=document.elementFromPoint(x,y);if(e&&!e.closest('button,a,[data-close],summary')){const n=e.closest('[data-n]');o.push([x,y,(e.id||e.className||e.tagName)+(n?' IN '+n.tagName+'.'+n.className:'')])}}return o});
 for(const[x,y,e]of P){await q.mouse.click(x,y);await w(25);const s=await st();if(s+''!=a+''){bad++;console.log(name,'CHANGED',e,Math.round(x),Math.round(y),a,s);break}}console.log(name,P.length,'places')};
await probe('open');
await q.evaluate(()=>{const e=document.querySelector('#a button[data-n]');if(e)e.click()});await w(900);console.log('part',await st());await probe('part');
console.log(bad?'BAD '+bad:'OK');await b.close()})()

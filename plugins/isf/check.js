// Every ISF effect compiled and drawn once in the browser (feedback effects 30 frames),
// with a contact sheet. Run on any ForgeHorde page, e.g.
//   SETUP="$(cat plugins/isf/check.js)" EVAL="JSON.stringify(window.__res)" \
//   node <rpgjs>/tools/studio/game-shot.mjs "http://127.0.0.1:8765/#video" sheet.png 70000 1920 1900
// __res.bad lists what failed; failures to compile go in the pack's browser.json "skip".
(async()=>{window.__res={done:false};let cur='';const cl=console.log;console.log=(...a)=>{if(String(a[0]).includes('Compiling'))window.__log[cur]=String(a[1]).split('\n').filter(l=>l.startsWith('ERROR')).slice(0,2).join(' | ').slice(0,220);cl(...a)};window.__log={};try{
const ISF=await import('/js/fx/isf.js');const list=await ISF.catalogue();const Snd=await import('/js/fx/sound.js');const tone={sampleRate:48000,numberOfChannels:1,getChannelData:()=>tone.d};tone.d=Float32Array.from({length:144000},(_,i)=>0.3*Math.sin(i*0.03)+0.2*Math.sin(i*0.4)*(i%9000<4000));const film={tracks:[{kind:'audio',id:'a',clips:[{src:'x',at:0,length:3,offset:0}]}]},had=new Map([['x',{buffer:tone}]]);
const W=320,H=200,mk=(bg,fg)=>{const c=document.createElement('canvas');c.width=W;c.height=H;const x=c.getContext('2d');const gr=x.createLinearGradient(0,0,W,H);gr.addColorStop(0,bg);gr.addColorStop(1,'#123');x.fillStyle=gr;x.fillRect(0,0,W,H);x.fillStyle=fg;x.beginPath();x.arc(W*0.35,H*0.45,50,0,7);x.fill();x.fillRect(W*0.55,H*0.3,90,70);x.font='bold 40px sans-serif';x.fillText('ISF',W*0.1,H*0.9);return c};
const A=mk('#c84','#fd5'),B=mk('#48c','#5fd');
const rd=document.createElement('canvas');rd.width=W;rd.height=H;const g=rd.getContext('2d',{willReadFrequently:true});
const TW=120,TH=75,cols=16,order=['filter','generator','transition'];const items=[...list].sort((x,y)=>order.indexOf(x.kind)-order.indexOf(y.kind));
const sheet=document.createElement('canvas');sheet.width=cols*TW;sheet.height=Math.ceil(items.length/cols)*(TH+12);const sg=sheet.getContext('2d');sg.fillStyle='#333';sg.fillRect(0,0,sheet.width,sheet.height);sg.font='9px sans-serif';
const out={},kinds={};let k=0;
for(const p of items){kinds[p.kind]=(kinds[p.kind]||0)+1;cur=p.id;const x=(k%cols)*TW,y=Math.floor(k/cols)*(TH+12);k++;
 sg.fillStyle=p.kind==='filter'?'#9cf':p.kind==='generator'?'#fc9':'#9f9';sg.fillText(p.name.slice(0,22),x+2,y+9);
 let ok=false;try{ok=await ISF.prepare(p.id)}catch(e){out[p.id]='prepare: '+e;continue}
 if(!ok){out[p.id]='compile: '+(window.__log[p.id]||String(ISF.problem(p.id)).slice(0,160));continue}
 const pics=p.kind==='transition'?{startImage:A,endImage:B}:{inputImage:A};
 const params=p.kind==='transition'?{progress:0.5}:{};
 let o;try{for(let f=0;f<(p.persistent?30:1);f++)o=ISF.apply(p.id,params,pics,1.5+f/30,W,H,p.audio?Snd.heard(film,1.5+f/30,had):null)}catch(e){out[p.id]='draw: '+e;continue}
 if(!o){out[p.id]='no output';continue}
 g.clearRect(0,0,W,H);g.drawImage(o,0,0);sg.drawImage(o,x,y+12,TW,TH);const d=g.getImageData(0,0,W,H).data;
 let s=0,s2=0,al=0,n=0;for(let i=0;i<d.length;i+=16){const v=d[i]+d[i+1]+d[i+2];s+=v;s2+=v*v;al+=d[i+3];n++}
 const mean=s/n,sd=Math.sqrt(Math.max(0,s2/n-mean*mean));
 if(al/n<5)out[p.id]='transparent'+(p.persistent?' (persistent)':'');else if(sd<2)out[p.id]=`flat (${(mean/3).toFixed(0)})`;
}
sheet.style.cssText='position:absolute;left:0;top:0;z-index:99999';document.body.style.overflow='visible';document.body.append(sheet);
window.__res={done:true,total:list.length,kinds,bad:out,h:sheet.height};
}catch(e){window.__res={err:String(e.stack||e)}}})();

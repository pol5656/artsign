(() => {'use strict';
const $=id=>document.getElementById(id), P=openpgp, PQ='mldsa65Ed25519', CFG={v6Keys:true,aeadProtect:true,s2kType:P.enums.s2k.argon2};
const enc=s=>new TextEncoder().encode(s), dec=b=>new TextDecoder('utf-8',{fatal:true}).decode(b);
const fail=m=>{const e=new Error(m);e.user=true;throw e;};
const clean=s=>s.replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]/g,' ').replace(/\s+/g,' ').trim();
const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-512',b)),x=>x.toString(16).padStart(2,'0')).join('');
const fmt=f=>f.toUpperCase().match(/.{1,4}/g).join(' ');
const slug=s=>s.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^a-zA-Z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,60)||'art';
const el=(t,x,c)=>{const e=document.createElement(t);if(x!=null)e.textContent=x;if(c)e.className=c;return e;};
const msg=(id,t,c='bad')=>$(id).replaceChildren(...(t?[el('p',t,'note '+c)]:[]));
const today=()=>new Date().toISOString().slice(0,10);
const save=(name,d)=>{const u=URL.createObjectURL(d instanceof Blob?d:new Blob([d],{type:'application/octet-stream'})),a=el('a');a.href=u;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),30000);};
const copy=async(b,t)=>{const o=b.textContent;let ok=true;try{await navigator.clipboard.writeText(t);}catch{const x=el('textarea',t);document.body.append(x);x.select();ok=document.execCommand('copy');x.remove();}b.textContent=ok?'Copied':'Could not copy';setTimeout(()=>b.textContent=o,1800);};
const run=(id,wait,out,fn)=>$(id).addEventListener('click',async()=>{const b=$(id),o=b.textContent;b.disabled=true;b.textContent=wait;msg(out,'');await new Promise(r=>setTimeout(r,30));try{await fn();}catch(e){msg(out,e.user?e.message:'It failed: '+e.message);}finally{b.disabled=false;b.textContent=o;}});
const onfile=(id,out,fn)=>$(id).addEventListener('change',async()=>{const f=$(id).files[0];if(!f)return;msg(out,'');try{await fn(f);}catch(e){msg(out,e.user?e.message:'It failed: '+e.message);$(id).value='';}});
const qrTo=(c,t,mode)=>{const q=qrcode(0,'M');q.addData(t,mode);q.make();const n=q.getModuleCount(),s=10,x=c.getContext('2d');c.width=c.height=(n+8)*s;x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.fillStyle='#000';for(let r=0;r<n;r++)for(let k=0;k<n;k++)if(q.isDark(r,k))x.fillRect((k+4)*s,(r+4)*s,s,s);};

/* ---- .art container: a ZIP with one single valid byte layout, so two readers can never see different content ---- */
const CT=new Uint32Array(256).map((_,n)=>{for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n;});
const crc=b=>{let c=~0;for(let i=0;i<b.length;i++)c=CT[(c^b[i])&255]^(c>>>8);return~c>>>0;};
const NAME=/^(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._\/-]{0,199}$/;
const num=(...v)=>{const a=new Uint8Array(v.reduce((s,[,w])=>s+w,0)),d=new DataView(a.buffer);let o=0;for(const[x,w]of v){w===2?d.setUint16(o,x,true):d.setUint32(o,x,true);o+=w;}return a;};
const lhead=(n,c,s)=>num([0x04034b50,4],[20,2],[0,2],[0,2],[0,2],[33,2],[c,4],[s,4],[s,4],[n.length,2],[0,2]);
const tail=es=>{const parts=[];let len=0,end=0;for(const e of es){const h=num([0x02014b50,4],[20,2],[20,2],[0,2],[0,2],[0,2],[33,2],[e.crc,4],[e.size,4],[e.size,4],[e.n.length,2],[0,2],[0,2],[0,2],[0,2],[0,4],[e.off,4]);parts.push(h,e.n);len+=46+e.n.length;end=e.off+30+e.n.length+e.size;}parts.push(num([0x06054b50,4],[0,2],[0,2],[es.length,2],[es.length,2],[len,4],[end,4],[0,2]));return parts;};
const pack=files=>{const parts=[],es=[];let off=0;for(const[name,d]of files){if(!NAME.test(name))throw Error('bad name');const n=enc(name),b=typeof d==='string'?enc(d):d,c=crc(b);es.push({n,crc:c,size:b.length,off});parts.push(lhead(n,c,b.length),n,b);off+=30+n.length+b.length;}if(off>2e9)fail('This file is too large. The limit is 2 GB.');return new Blob([...parts,...tail(es)],{type:'application/octet-stream'});};
const unpack=u=>{const bad=()=>fail('This is not a .art file from Art Sign, or it is damaged.');const d=new DataView(u.buffer,u.byteOffset,u.length),m=new Map(),es=[];let o=0;
 while(o+30<=u.length&&d.getUint32(o,true)===0x04034b50){const c=d.getUint32(o+14,true),s=d.getUint32(o+18,true),nl=d.getUint16(o+26,true),e=o+30+nl+s;if(e>u.length||es.length>=3000)bad();const n=u.subarray(o+30,o+30+nl),h=lhead(n,c,s);for(let i=0;i<30;i++)if(h[i]!==u[o+i])bad();const name=Array.from(n,x=>String.fromCharCode(x)).join(''),b=u.subarray(o+30+nl,e);if(!NAME.test(name)||m.has(name)||crc(b)!==c)bad();m.set(name,b);es.push({n,crc:c,size:s,off:o});o=e;}
 if(!es.length)bad();for(const p of tail(es)){for(let i=0;i<p.length;i++)if(p[i]!==u[o+i])bad();o+=p.length;}if(o!==u.length)bad();return m;};
const KINDS=['profile','artwork','card','circle','revocation'];
const head=(k,x='')=>['art.txt',`ART 1\nKind: ${k}\nSaved: ${new Date().toISOString()}\n${x}`];

/* ---- keys, vouches and trust ---- */
const pool=()=>({share:null,owner:null,secret:null,saved:null,keys:new Map(),vouches:new Map(),mine:new Set()});
let S=pool(),dirty=false;
const entry=async armor=>{let key;try{key=await P.readKey({armoredKey:armor});}catch{fail('This file is damaged and can\'t be read.');}
 if(key.isPrivate())fail('This file contains secret data. Never share it.');if(key.getAlgorithmInfo().algorithm!==PQ)fail('This profile is too old for this page. Create a new one.');
 const fpr=key.getFingerprint(),revoked=await key.isRevoked();let name='';if(!revoked){try{name=clean((await key.getPrimaryUser()).user.userID.userID);}catch{fail('This file is damaged and can\'t be read.');}}return{fpr,key,armor,revoked,name};};
const addKey=(p,e)=>{const o=p.keys.get(e.fpr);if(!o)p.keys.set(e.fpr,e);else if(e.revoked&&!o.revoked)p.keys.set(e.fpr,{...e,name:o.name});};
const signed=async(asc,key)=>{const m=await P.readCleartextMessage({cleartextMessage:asc}),r=await P.verify({message:m,verificationKeys:key});if(r.signatures.length!==1)throw Error('signatures');await r.signatures[0].verified;const s=(await r.signatures[0].signature).packets[0];return{text:r.data,when:s.created};};
const field=(t,k)=>{const l=t.split('\n').filter(x=>x.startsWith(k+': '));return l.length===1?l[0].slice(k.length+2):null;};
const V1='ARTIST KEY VOUCH v1',VT='I checked in person, or live with someone I know, that this key belongs to this artist.';
const addVouch=async(p,asc)=>{let from;try{from=/^Voucher: ([0-9a-f]{64})$/m.exec(asc)?.[1];const k=p.keys.get(from);if(!k||k.revoked)return null;const{text}=await signed(asc,k.key);if(text.split('\n')[0]!==V1||field(text,'Voucher')!==from)return null;const to=field(text,'Key'),name=field(text,'Artist');if(!/^[0-9a-f]{64}$/.test(to)||!name||to===from)return null;const v={asc,from,to,name:clean(name),date:field(text,'Date')};p.vouches.set(from+'-'+to,v);return v;}catch{return null;}};
const open=async f=>{const u=new Uint8Array(await f.arrayBuffer());
 if(u[0]===0x50&&u[1]===0x4b){const m=unpack(u);let t;try{t=dec(m.get('art.txt'));}catch{fail('This is not a valid .art file.');}const kind=field(t,'Kind');if(!t.startsWith('ART 1\n')||!KINDS.includes(kind)||!m.has('key.asc'))fail('This .art file comes from a version this page can\'t read.');const sd=new Date(field(t,'Saved'));return{kind,share:field(t,'Share'),saved:isNaN(sd)?null:sd,m,subject:await entry(dec(m.get('key.asc')))};}
 let t='';try{t=dec(u);}catch{}if(t.includes('PRIVATE KEY'))fail('This is a secret file. Use it only under “My profile”.');if(t.includes('BEGIN PGP PUBLIC KEY'))return{kind:'key',m:new Map(),subject:await entry(t)};fail('This is not a .art file.');};
const merge=async(p,a)=>{addKey(p,a.subject);for(const[n,b]of a.m)if(n.startsWith('people/')){try{addKey(p,await entry(dec(b)));}catch{}}const got=[];for(const[n,b]of a.m)if(n.startsWith('vouches/')){let t;try{t=dec(b);}catch{continue;}const v=await addVouch(p,t);if(v)got.push(v);}return got;};
const clone=p=>({...p,keys:new Map(p.keys),vouches:new Map(p.vouches),mine:new Set(p.mine)});
const trust=(p,f)=>{if(p.keys.get(f)?.revoked)return{level:'revoked'};if(f===p.owner)return{level:'own',name:p.keys.get(f).name};const d=p.vouches.get(p.owner+'-'+f);if(p.mine.has(f)&&d)return{level:'direct',name:d.name};const via=[...p.vouches.values()].filter(v=>v.to===f&&p.mine.has(v.from)&&!p.keys.get(v.from)?.revoked);return via.length?{level:'via',name:via[0].name,by:via.map(v=>p.vouches.get(p.owner+'-'+v.from).name)}:{level:'none'};};
const about=(p,f)=>{const vs=[...p.vouches.values()].filter(v=>v.to===f&&p.keys.get(v.from)&&!p.keys.get(v.from).revoked);return[...vs.map(v=>['people/'+v.from+'.asc',p.keys.get(v.from).armor]),...vs.map(v=>[`vouches/${v.from}-${v.to}.asc`,v.asc])];};
const readListing=async(p,asc)=>{try{const fp=/^Key: ([0-9a-f]{64})$/m.exec(asc)?.[1],k=p.keys.get(fp);if(!k||k.revoked)return null;const{text}=await signed(asc,k.key),F=x=>field(text,x);if(text.split('\n')[0]!=='ARTIST LISTING v1'||F('Key')!==fp||F('Artist')!==k.name||!/^\d{10}$/.test(F('Updated')))return null;let link='';try{const u=new URL(F('Link'));if(/^https?:$/.test(u.protocol))link=u.href;}catch{}return{fp,asc,name:k.name,shown:F('Shown')==='yes',at:+F('Updated'),about:clean(F('About')||''),link};}catch{return null;}};
const host=u=>{try{const x=new URL(u);return(x.host+(x.pathname==='/'?'':x.pathname)).slice(0,60);}catch{return'';}};
const KEY=document.querySelector('meta[name=turnstile]').content,say=(t,c='')=>$('msg').replaceChildren(...(t?[el('p',t,c?'note '+c:'')]:[]));let pass=null,widget=null,n=0;
const post=async(path,body)=>{const r=await fetch('/d/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return r.ok?r.json():r.status===403?null:Promise.reject(Error(r.status));};
const gate=t=>{pass=null;$('search').hidden=true;$('gate').hidden=false;say(t||'');if(widget!==null)turnstile.reset(widget);};
const solved=async token=>{say('One moment…');try{const r=await post('open',{token});if(!r)return gate('The check did not work. Please try again.');pass=r.pass;say('');$('gate').hidden=true;$('search').hidden=false;$('dq').focus();find();}catch{gate('The website did not answer. Please try again.');}};
window.artsignReady=()=>{if(widget===null&&KEY)widget=turnstile.render('#check',{sitekey:KEY,action:'directory',callback:solved,'error-callback':()=>{say('The check could not load. Allow challenges.cloudflare.com in your browser and try again.','bad');return true;}});};
const find=async()=>{const m=++n,q=$('dq').value,L=$('list');let r;try{r=await post('search',{pass,text:q});}catch{return say('The website did not answer. Please try again.','bad');}if(m!==n)return;if(!r)return gate('Please check again to go on searching.');say('');
 const p=pool();for(const k of[...r.root_keys,...r.keys])try{addKey(p,await entry(k));}catch{}for(const v of r.vouches)await addVouch(p,v);const cards=[];
 for(const x of r.listings){const l=await readListing(p,x);if(!l||!l.shown)continue;const own=r.roots.includes(l.fp),v=r.roots.map(f=>p.vouches.get(f+'-'+l.fp)).find(Boolean);if(!own&&!v)continue;const c=el('article',null,'artist');c.append(el('h3',own?l.name:v.name));if(l.about)c.append(el('p',l.about));const t=el('p');t.append(el('span',own?'Listed by this website':'Confirmed by '+p.keys.get(v.from).name,'tag ok'));c.append(t);
  if(l.link){const a=el('a',host(l.link));a.href=l.link;a.target='_blank';a.rel='noopener noreferrer nofollow';const y=el('p');y.append(a);c.append(y);}const d=el('details');d.append(el('summary','Artist ID'),el('p',fmt(l.fp),'mono'));c.append(d);cards.push(c);}
 if(m!==n)return;L.replaceChildren(...(cards.length?cards:[el('p',q?'No artist here matches your search. This website only shows artists its owner knows.':'Nobody has shared their profile here yet.','card')]));$('note').textContent=r.total>r.listings.length?`Showing ${r.listings.length} of ${r.total}. Search to find others.`:'';};
if(!KEY)say('This website doesn\'t show its directory. You can find artists in the Art Sign app.','bad');else{let w;$('dq').oninput=()=>{clearTimeout(w);w=setTimeout(find,400);};if(window.turnstile)artsignReady();}
})();

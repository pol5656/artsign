"""The page on its own, opened as a file: signing, checking, and many kinds of forgery. Needs pysequoia, pillow and playwright."""
import os,re,zlib,struct,zipfile,subprocess
from playwright.sync_api import sync_playwright
from PIL import Image,ImageFilter
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));T='/tmp/artsign-standalone/';os.makedirs(T,exist_ok=True);PW='horse pile staple correct'
Image.effect_noise((600,400),80).save(T+'obra.png')
def unz(p):
    z=zipfile.ZipFile(p);assert z.testzip() is None;return [(i.filename,z.read(i)) for i in z.infolist()]
def mk(p,fs,trail=b''):
    o=b'';c=b''
    for n,d in fs:
        n=n.encode();cr=zlib.crc32(d);h=struct.pack('<HHHHHIIIHH',20,0,0,0,33,cr,len(d),len(d),len(n),0)
        c+=struct.pack('<IHHHHHHIIIHHHHHII',0x02014b50,20,20,0,0,0,33,cr,len(d),len(d),len(n),0,0,0,0,0,len(o))+n;o+=struct.pack('<I',0x04034b50)+h+n+d
    open(p,'wb').write(o+c+struct.pack('<IHHHHIIH',0x06054b50,0,0,len(fs),len(fs),len(c),len(o),0)+trail)
with sync_playwright() as p:
    b=p.chromium.launch();L=[]
    def page():
        c=b.new_context(viewport={'width':390,'height':844},accept_downloads=True);g=c.new_page()
        g.on('console',lambda m:L.append(m.text));g.on('pageerror',lambda e:L.append('ERR '+str(e)));g.goto('file://'+os.path.abspath(ROOT+'/web/dist/artsign.html'));return g
    def dl(g,s,f):
        with g.expect_download() as d:g.click(s)
        d.value.save_as(T+f);return d.value.suggested_filename
    def pas(g,i):g.fill(i,PW)
    def prof(g,who,pg):
        g.evaluate("p=>{location.hash=p}",pg);g.wait_for_selector('#gate',state='visible');g.set_input_files('#pfile',T+who+'.artkey');g.wait_for_selector('#p-'+pg,state='visible')
    def key(name,f):
        g=page()
        if f=='laia':g.screenshot(path=T+'s_home.png',full_page=True);g.click('.acts a.first');g.screenshot(path=T+'s_gate.png',full_page=True);g.click('#gate a.btn');g.screenshot(path=T+'s_new.png',full_page=True)
        else:g.evaluate("()=>{location.hash='new'}")
        g.fill('#kname',name);pas(g,'#kp1');pas(g,'#kp2');g.click('#dokey');g.wait_for_selector('#n2',state='visible',timeout=60000);assert g.is_disabled('#ndone')
        r=[dl(g,'#dlprof',f+'.artkey'),dl(g,'#dlrev',f+'.rev')]
        if f=='laia':print(r);g.screenshot(path=T+'s_save.png',full_page=True)
        g.click('#ndone');g.wait_for_selector('#idname',state='visible');g.click('.menu a[href="#code"]');g.wait_for_selector('#myqr2',state='visible');g.locator('#myqr2').screenshot(path=T+f+'.qr.png');dl(g,'#dlcard',f+'.card');fp=g.text_content('#myfpr');g.close();return fp
    F={f:key(n,f) for n,f in(('Laia Prova','laia'),('Jan Test','jan'),('Pol Viewer','pol'),('Laia Prova','fake'))}
    def vouch(me,card,qr,out,shot=None):
        g=page();prof(g,me,'files');g.set_input_files('#afile',T+card);g.wait_for_selector('#vouch',state='visible')
        q=Image.open(T+qr+'.qr.png').convert('RGB');bg=Image.new('RGB',(1600,1200),(90,80,70));bg.paste(q.resize((620,620)),(480,290));bg.rotate(8,fillcolor=(90,80,70)).filter(ImageFilter.GaussianBlur(1.2)).save(T+'photo.jpg',quality=70)
        g.set_input_files('#vphoto',T+'photo.jpg');g.wait_for_selector('#vmsg p');m=g.inner_text('#vmsg')
        if shot:g.screenshot(path=T+shot,full_page=True)
        pas(g,'#vpass');g.click('#dovouch');g.wait_for_selector('#vdone' if out else '#vmsg .bad',state='visible',timeout=60000)
        if out:dl(g,'#dlvouch',out);dl(g,'#saveprof',me+'.artkey')
        g.close();return m
    print('Jan>Laia',vouch('jan','laia.card','laia','laia.vouched','s_vouch.png'));print('wrong QR',vouch('jan','fake.card','laia',None));print('Pol>Jan',vouch('pol','jan.card','jan','jan.vouched'))
    g=page();prof(g,'laia','files');g.set_input_files('#afile',T+'laia.vouched');g.wait_for_selector('#amsg p');print(g.inner_text('#amsg'));dl(g,'#saveprof','laia.artkey');g.close()
    def sign(who,out,author):
        g=page();prof(g,who,'sign');g.set_input_files('#art',T+'obra.png');g.wait_for_selector('#s2',state='visible');g.click('#s2go');g.wait_for_selector('#s2msg p');g.fill('#title','Nit a Gràcia');g.fill('#author',author);g.check('#human');g.click('#p-sign details summary');g.fill('#url','https://example.com/nit')
        if who=='laia':g.screenshot(path=T+'s_s2.png',full_page=True)
        g.click('#s2go');g.fill('#spass','wrong password!!');g.click('#dosign');g.wait_for_selector('#signmsg p',timeout=60000);w=g.inner_text('#signmsg')
        pas(g,'#spass');g.press('#spass','Enter');g.wait_for_selector('#s4',state='visible',timeout=60000)
        if who=='laia':g.screenshot(path=T+'s_done.png',full_page=True);print(w,'|',g.inner_text('#caption'))
        dl(g,'#dlart',out);g.click('#again');assert g.is_visible('#s1');g.close()
    sign('laia','w.art','Laia Prova');sign('jan','j.art','Jan Test');sign('fake','f.art','Laia Prova');sign('jan','pic.art','Laia Prova')
    def chk(f,c=None,fp='',shot=None):
        g=page()
        if c:prof(g,c,'me');g.evaluate("()=>{location.hash='check'}")
        else:g.click('.acts a:nth-child(2)')
        g.set_input_files('#cfile',T+f);g.wait_for_selector('#cres .verdict')
        if fp:g.fill('#code',fp);g.click('#compare');g.wait_for_timeout(500)
        r=g.inner_text('#cres .verdict').replace('\n',' / ')
        if shot:g.wait_for_timeout(300);g.screenshot(path=T+shot,full_page=True)
        nd='Careful:' in g.inner_text('#cres');g.close();return r+(' [name differs]' if nd else '')
    def want(l,r,e):print('OK ' if e in r else 'BAD',l,'->',r)
    want('unknown',chk('w.art',shot='s_unk.png'),"don't know who");want('2 steps',chk('w.art','pol',shot='s_check.png'),'Jan Test, who you confirmed');want('direct',chk('w.art','jan'),'You confirmed this artist');want('own',chk('w.art','laia'),'You signed this')
    want('impostor',chk('f.art','pol'),"don't know who");want('name claim',chk('pic.art','pol'),'Signed by Jan Test');want('ID ok',chk('w.art',fp=F['laia']),'IDs match');want('ID wrong',chk('w.art',fp=F['jan']),"don't match")
    W=unz(T+'w.art');D=dict(W);print([n[:40] for n,_ in W]);mk(T+'same.art',W);assert open(T+'same.art','rb').read()==open(T+'w.art','rb').read()
    def alt(f,n,d):mk(T+f,[(a,d if a==n else c) for a,c in W])
    alt('a1.art','artwork/original.png',D['artwork/original.png'][:-1]+b'x');want('image changed',chk('a1.art','pol'),'artwork was changed')
    alt('a2.art','statement.asc',D['statement.asc'].replace(b'Nit',b'Dia'));want('text changed',chk('a2.art'),'not valid')
    alt('a3.art','key.asc',dict(unz(T+'f.art'))['key.asc']);want('key swapped',chk('a3.art','pol'),'not valid')
    mk(T+'a4.art',W,b'junk');want('trailing bytes',chk('a4.art'),'damaged')
    FK=unz(T+'f.art');ff=re.search(rb'Key: (\w{64})',dict(FK)['statement.asc'])[1];v=[(n,d) for n,d in W if n.startswith(('people','vouches'))];lf=F['laia'].replace(' ','').lower().encode()
    lf=re.sub(rb'\s',b'',lf)
    mk(T+'a5.art',FK+[(n.replace(lf.decode(),ff.decode()),d.replace(lf,ff) if n[0]=='v' else d) for n,d in v]);want('forged vouch',chk('a5.art','pol'),"don't know who")
    mk(T+'a6.art',FK+v);want('borrowed vouch',chk('a6.art','pol'),"don't know who")
    want('profile as art',chk('pol.artkey'),'private profile')
    g=page();prof(g,'pol','files');g.set_input_files('#afile',T+'jan.rev');g.wait_for_selector('#amsg p');print(g.inner_text('#amsg'));dl(g,'#saveprof','pol2.artkey');g.close()
    want('cancelled',chk('j.art','pol2'),"Don't trust");want('confirmer cancelled',chk('w.art','pol2'),"don't know who")
    g=page();prof(g,'laia','files');g.click('#p-files .card:last-child summary');pas(g,'#rpass')
    with g.expect_download(timeout=60000) as d:g.click('#dorev')
    print('new emergency',d.value.suggested_filename);o=[]
    for t in('home','check','sign','new','me','code','confirm','contacts','files','help'):g.evaluate("p=>{location.hash=p}",t);g.wait_for_timeout(100);o.append(g.evaluate("document.documentElement.scrollWidth"))
    print('fetch',g.evaluate("fetch('https://example.com').then(()=>'PASSED',e=>'blocked')"),o);g.screenshot(path=T+'s_help.png',full_page=True);g.go_back();print('back ->',g.evaluate('location.hash'));g.close()
    c=b.new_context(viewport={'width':1200,'height':800},color_scheme='dark');g=c.new_page();g.goto('file://'+os.path.abspath(ROOT+'/web/dist/artsign.html'));g.screenshot(path=T+'s_dark.png')
    print([x for x in L if 'example.com' not in x])
I=[Image.open(T+f's_{i}.png') for i in('home','gate','new','save','s2','done')];o=Image.new('RGB',(sum(i.width for i in I)+30,max(i.height for i in I)),'gray');x=0
for i in I:o.paste(i,(x,0));x+=i.width+10
o.save(T+'all.png')
I=[Image.open(T+f's_{i}.png') for i in('unk','check','vouch','help')];o=Image.new('RGB',(sum(i.width for i in I)+30,max(i.height for i in I)),'gray');x=0
for i in I:o.paste(i,(x,0));x+=i.width+10
o.save(T+'all2.png')
# forged revocation: graft Jan's revocation signature onto Laia's key, and independent check
import pysequoia as P
k=lambda f:dict(unz(T+f))['key.asc']
js='''const P=require('openpgp'),fs=require('fs');(async()=>{const a=await P.readKey({armoredKey:fs.readFileSync('/tmp/artsign-standalone/rk').toString()}),l=await P.readKey({armoredKey:fs.readFileSync('/tmp/artsign-standalone/lk').toString()});l.revocationSignatures=a.revocationSignatures;fs.writeFileSync('/tmp/artsign-standalone/gk',l.armor());const g=await P.readKey({armoredKey:l.armor()});console.log('forged revocation accepted:',await g.isRevoked(),'| genuine:',await a.isRevoked())})()'''
open(T+'rk','wb').write(k('jan.rev'));open(T+'lk','wb').write(k('laia.card'));subprocess.run(['node','-e',js],cwd=ROOT+'/web')
c=P.Cert.from_bytes(k('w.art'));print('Sequoia valid sigs',len(P.verify(bytes=D['statement.asc'],store=lambda i:[c]).valid_sigs));print(subprocess.run(['unzip','-tq',T+'w.art'],capture_output=True,text=True).stdout)

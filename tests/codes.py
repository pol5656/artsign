"""Codes on pictures: compression, a dishonest website and no website at all. Needs opencv-python-headless."""
from common import *
from PIL import Image,ImageDraw,ImageFilter;import math,random as R
ENT='http://127.0.0.1:6090'
def art(f,w,h,seed,bg):
    R.seed(seed);i=Image.new('RGB',(w,h),bg);d=ImageDraw.Draw(i)
    for k in range(60):
        x,y,z=R.randint(0,w),R.randint(0,h),R.randint(w//40,w//5);d.ellipse((x-z,y-z,x+z,y+z),fill=tuple(R.randint(20,235) for _ in '123'))
    i.filter(ImageFilter.GaussianBlur(1)).save(f)
art(T+'o.png',2400,1600,1,(30,60,90));art(T+'tall.jpg',1500,2600,2,(200,190,90));art(T+'other.png',2400,1600,9,(240,240,240))
def http(p):
    try:x=urllib.request.urlopen(ENT+p,timeout=20);return x.status,x.read()
    except urllib.error.HTTPError as e:return e.code,b''
try:
    rnsd('hub',5001,False);time.sleep(2)
    for n in('laia','jan','pol'):os.makedirs(T+n,exist_ok=True);open(T+n+'/entrance.txt','w').write(ENT)
    for n,p in(('laia',6001),('jan',6002),('pol',6003)):app(n,p)
    with sync_playwright() as pw:
        b=pw.chromium.launch();L=[];G={}
        def page(u):
            g=b.new_context(viewport={'width':390,'height':844},accept_downloads=True).new_page();g.on('pageerror',lambda e:L.append('ERR '+str(e)));g.on('console',lambda m:L.append(m.text));g.goto(u);return g
        def dl(g,s,f):
            with g.expect_download(timeout=60000) as d:g.click(s)
            d.value.save_as(T+f);return d.value.suggested_filename
        for n,N,p in(('laia','Laia Prova',6001),('jan','Jan Test',6002),('pol','Pol Viewer',6003)):
            until(lambda:api(p,'status'));g=G[n]=page(f'http://127.0.0.1:{p}/');g.evaluate("()=>{location.hash='new'}");g.fill('#kname',N);g.fill('#kp1',PW);g.fill('#kp2',PW);g.click('#dokey');g.wait_for_selector('#n15',state='visible',timeout=60000);g.click('#nshare');g.wait_for_selector('#n2',state='visible');dl(g,'#dlprof',n+'.artkey');dl(g,'#dlrev',n+'.rev');g.click('#ndone')
        code={n:re.sub(r'\s','',G[n].text_content('#myfpr')) for n in G}
        # Pol's server lists only Pol's own code, typed in groups of four
        os.makedirs(T+'vps');open(T+'vps/starter-nodes.txt','w').write(IP+':5001\n');open(T+'vps/artists.txt','w').write('# me\n'+G['pol'].text_content('#myfpr')+'\n')
        P['vps']=subprocess.Popen([sys.executable,APP,'--node','--web','127.0.0.1:6090'],env={**os.environ,'ARTSIGN_HOME':T+'vps','ARTSIGN_TEST':'1','ARTSIGN_LOG':'6','PYTHONUNBUFFERED':'1'},stdout=open(T+'vps/out','w'),stderr=subprocess.STDOUT)
        print('everyone connected',until(lambda:all(api(p,'status')['copies']>=3 for p in(6001,6002,6003)),240))
        def confirm(me,who):
            g=G[me];g.evaluate("()=>{location.hash='confirm'}");g.evaluate("()=>document.querySelector('#ncode').closest('details').open=true");g.fill('#ncode',code[who])
            for _ in range(8):
                g.click('#nfind');g.wait_for_selector('#vouch:visible, #nmsg .bad:visible',timeout=40000)
                if g.is_visible('#vouch'):break
                time.sleep(2)
            g.fill('#vpass',PW);g.click('#dovouch');g.wait_for_selector('#vdone',state='visible',timeout=60000)
        confirm('pol','laia')
        def sign(n,f,title,out,corner,size,shot=None):
            g=G[n];g.evaluate("()=>{location.hash='sign'}")
            if g.is_visible('#again'):g.click('#again')
            g.set_input_files('#art',T+f);g.wait_for_selector('#markbox',state='visible');g.fill('#title',title);g.check('#human');g.check('#mark')
            if shot:g.screenshot(path=T+'q1.png',full_page=True)
            g.click('#s2go');g.fill('#spass',PW);g.click('#dosign');g.wait_for_selector('#s4',state='visible',timeout=60000);g.select_option('#corner',corner);g.select_option('#msize',size)
            dl(g,'#dlmark',out);dl(g,'#dlart',out+'.art')
            return g
        g=sign('laia','o.png','Nit a Gràcia','m1.png','br','13',1);print('website has it',until(lambda:g.query_selector('#markst .ok'),120));g.screenshot(path=T+'q2.png',full_page=True)
        sign('laia','tall.jpg','Alta','m2.jpg','tl','18');sign('jan','other.png','Jan work','m3.png','br','13')
        # what Instagram-like processing does
        import cv2
        det=cv2.QRCodeDetector();urls={}
        for m in('m1.png','m2.jpg','m3.png'):
            i=Image.open(T+m).convert('RGB');
            for w,q in((1080,70),(1080,45),(800,60)):
                j=i.resize((w,round(i.height*w/i.width)),Image.LANCZOS);f=T+f'{m}-{w}-{q}.jpg';j.save(f,quality=q)
                a=cv2.imread(f);h,wd=a.shape[:2];z=int(wd*.3);r=''
                for y,x in((h-z,wd-z),(0,0)):r=r or det.detectAndDecode(cv2.resize(a[y:y+z,x:x+z],None,fx=2,fy=2,interpolation=cv2.INTER_CUBIC))[0]
                print(m,w,f'q{q}','other reader:',bool(r));urls[m]=r or urls.get(m)
        print(urls)
        u=urls['m1.png'];I=u.split('/')[-1]
        print('works on server',until(lambda:http('/r/'+urls['m2.jpg'].split('/')[-1])[0]==200,90))
        v=page(ENT+'/Q/'+I);v.wait_for_selector('#out h1');print(v.inner_text('#out h1'),'|',v.inner_text('#out .note'));v.wait_for_timeout(300);v.screenshot(path=T+'q3.png',full_page=True);ok('no wide page',v.evaluate("document.documentElement.scrollWidth")==390)
        v=page(ENT+'/q/'+urls['m3.png'].split('/')[-1].lower());v.wait_for_selector('#out h2');print('artist nobody listed confirmed:',v.inner_text('#out h2'))
        ok('unknown code',http('/r/'+'A'*52)[0]==404);ok('bad path',http('/r/../records.db')[0]==404);ok('no api on website',http('/api/status')[0]==404)
        # a dishonest website: another valid record, a changed preview, a changed text
        good=json.loads(http('/r/'+I)[1]);alt=json.loads(http('/r/'+urls['m2.jpg'].split('/')[-1])[1])
        for l,d in(('swapped record',alt),('swapped preview',{**good,'preview':alt['preview']}),('changed text',{**good,'asc':good['asc'].replace('Nit a','Dia a')}),('invented trust',{**good,'vouches':[],'roots':good['roots']})):
            c=b.new_context();g=c.new_page();g.route('**/r/*',(lambda d:(lambda rt:rt.fulfill(json=d)))(d));g.goto(ENT+'/Q/'+I);g.wait_for_selector('#out h1,#out h2');print('  ',l,'->',g.inner_text('#out h1,#out h2'),'|',g.inner_text('#out .note,#out .verdict p'));c.close()
        # the website is gone: read the picture in the app
        P['vps'].kill()
        def app_check(n,f):
            g=G[n];g.evaluate("()=>{location.hash='check'}");g.set_input_files('#cfile',[]);g.set_input_files('#cfile',f);g.wait_for_selector('#cres .verdict',timeout=60000);return g.inner_text('#cres').replace('\n',' ')[:330]
        print('without the website:',app_check('jan',T+'m1.png-1080-70.jpg'));print('confirmed by pol:',app_check('pol',T+'m1.png-1080-45.jpg')[:250]);G['pol'].wait_for_timeout(300);G['pol'].screenshot(path=T+'q4.png',full_page=True)
        print('no code:',app_check('pol',T+'o.png')[:120]);print('.art still fine:',app_check('pol',T+'m1.png.art')[:120])
        import sqlite3
        ids=lambda n:sorted(x[0][:4] for x in sqlite3.connect(T+n+'/records.db').execute('select id from works'));print('stored pictures',{n:len(ids(n)) for n in('laia','jan','pol','vps')})
        P['vps']=subprocess.Popen([sys.executable,APP,'--node','--web','127.0.0.1:6090'],env={**os.environ,'ARTSIGN_HOME':T+'vps','ARTSIGN_TEST':'1'},stdout=open(T+'vps/out2','w'),stderr=subprocess.STDOUT);until(lambda:http('/')[0]==200)
        g=G['laia'];g.evaluate("()=>{location.hash='files'}");g.set_input_files('#afile',T+'laia.rev');g.wait_for_selector('#cancelbox',state='visible');g.click('#cancelyes')
        def cancelled():
            v=page(ENT+'/Q/'+I);v.wait_for_selector('#out h1,#out h2');t=v.inner_text('#out h1,#out h2');v.close();return "Don't trust" in t
        print('website shows cancelled',until(cancelled,90));print([x for x in L if '404' not in x][:5]);b.close()
finally:
    for p in P.values():p.kill()

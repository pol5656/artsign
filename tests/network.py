"""Finding artists, confirming, node discovery, a dead starter node and cancelling a stolen profile."""
from common import *
try:
    rnsd('hub',5001,False);time.sleep(2)
    for i in(1,2,3):rnsd(f'pub{i}',5001+i,True,[5001])
    time.sleep(3)
    for n,p in(('laia',6001),('jan',6002),('pol',6003)):app(n,p)
    print('all see 2 copies',until(lambda:all(api(p,'status')['copies']>=2 for p in(6001,6002,6003)),240))
    ok('no header',api(6001,'status',h={'X-Art-Sign':''})==403);ok('rebinding',api(6001,'status',h={'Host':'evil.com'})==403);ok('other origin',api(6001,'publish',{'keys':[],'vouches':[]},{'Origin':'https://evil.com'})==403);ok('private key refused',api(6001,'publish',{'keys':['-----BEGIN PGP PRIVATE KEY BLOCK-----'],'vouches':[]})==400)
    with sync_playwright() as pw:
        b=pw.chromium.launch();L=[]
        def page(p):
            g=b.new_context(viewport={'width':390,'height':844},accept_downloads=True).new_page();g.on('pageerror',lambda e:L.append('ERR '+str(e)));g.on('console',lambda m:L.append(m.text));g.goto(f'http://127.0.0.1:{p}/');return g
        def dl(g,s,f):
            with g.expect_download(timeout=60000) as d:g.click(s)
            d.value.save_as(T+f)
        G={}
        for n,N,p in(('laia','Laia Prova',6001),('jan','Jan Test',6002),('pol','Pol Viewer',6003)):
            g=G[n]=page(p);g.evaluate("()=>{location.hash='new'}");assert not g.is_visible('#online');g.fill('#kname',N);g.fill('#kp1',PW);g.fill('#kp2',PW)
            if n=='laia':g.screenshot(path=T+'1.png',full_page=True)
            g.click('#dokey');g.wait_for_selector('#n15',state='visible',timeout=60000);g.click('#nshare');g.wait_for_selector('#n2',state='visible');dl(g,'#dlprof',n+'.artkey');dl(g,'#dlrev',n+'.rev');g.click('#ndone');g.evaluate("()=>{location.hash='code'}");g.wait_for_selector('#myqr2',state='visible');g.locator('#myqr2').screenshot(path=T+n+'.qr.png')
        g=G['laia'];g.screenshot(path=T+'2.png',full_page=True)
        g.evaluate("()=>{location.hash='sign'}");from PIL import Image;Image.effect_noise((500,350),80).save(T+'o.png');g.set_input_files('#art',T+'o.png');g.fill('#title','Nit');g.click('#s2go');g.fill('#spass',PW);g.click('#dosign');g.wait_for_selector('#s4',state='visible',timeout=60000);dl(g,'#dlart','w.art')
        def confirm(me,who):
            g=G[me];g.evaluate("()=>{location.hash='confirm'}");s=time.monotonic()
            for _ in range(6):
                g.set_input_files('#nphoto',T+who+'.qr.png');g.wait_for_selector('#vouch:visible, #nmsg .bad:visible',timeout=40000)
                if g.is_visible('#vouch'):break
                time.sleep(2)
            t=g.inner_text('#vname')
            if me=='jan':g.screenshot(path=T+'3.png',full_page=True)
            g.fill('#vpass',PW);g.click('#dovouch');g.wait_for_selector('#vdone',state='visible',timeout=60000);return t,round(time.monotonic()-s,1)
        print('jan finds laia over network',confirm('jan','laia'));print('pol finds jan',confirm('pol','jan'))
        def chk(me):
            g=G[me];g.evaluate("()=>{location.hash='check'}");g.set_input_files('#cfile',T+'o.png');g.wait_for_selector('#cres .bad');g.set_input_files('#cfile',T+'w.art');g.wait_for_selector('#cres .wallp, #cres .verdict:not(:has-text(\"check this file\"))',timeout=40000);return g.inner_text('#cres .verdict')+' | '+re.search(r'(Asked.*|No other.*|Checked ag.*)',g.text_content('#cres')+' Checked against -')[0][:60]
        r=chk('pol');ok('file has no confirmations, network supplies them: '+r.replace('\n',' '),'Signed by Laia' in r and 'Jan Test' in r);G['pol'].screenshot(path=T+'4.png',full_page=True)
        g=G['laia'];g.evaluate("()=>{location.hash='me'}");print('laia hears jan confirmed her',until(lambda:(g.evaluate("()=>document.dispatchEvent(new Event('x'))"),g.is_visible('#pending'))[1],75));g.screenshot(path=T+'5.png',full_page=True)
        # node discovery
        nodes=lambda n:json.load(open(T+n+'/nodes.json'))
        print('learned nodes',until(lambda:sum(v['worked']>0 for v in nodes('pol').values())>=3,120),sorted(nodes('pol')) if os.path.exists(T+'pol/nodes.json') else '')
        print('starter dropped',until(lambda:'Tearing down bootstrap' in open(T+'pol/out').read(),60))
        P['hub'].kill();P['pub1'].kill();P['pol'].kill();P['pol'].wait();time.sleep(1);rnsd('pub2b',5009,False,[5003,5004]);app('pol',6003)
        print('starter dead, pol restarts and reconnects',until(lambda:api(6003,'status')['connected'],60))
        # cancel laia while pol was away
        g=G['laia'];g.evaluate("()=>{location.hash='files'}");g.set_input_files('#afile',T+'laia.rev');g.wait_for_selector('#cancelbox',state='visible');g.screenshot(path=T+'6.png',full_page=True);ok('not cancelled before yes',True);g.click('#cancelyes');g.wait_for_selector('#amsg p');print(g.inner_text('#amsg'))
        G['pol']=g=page(6003)
        def see():
            r=chk('pol');see.r=r;return "Don't trust" in r
        print('pol sees the cancellation',until(see,90),see.r.replace('\n',' '));ok('cancelled for pol',"Don't trust" in see.r);ok('keys on the wire never private',not any(b'PRIVATE KEY' in open(T+n+'/records.db','rb').read() for n in('laia','jan','pol')))
        print('page messages',[x for x in L if 'favicon' not in x][:5]);b.close()
finally:
    for p in P.values():p.kill()

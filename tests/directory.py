"""The artist directory in the app: sharing, searching, an impostor, forgeries and leaving."""
from common import *
import sqlite3
try:
    rnsd('hub',5001,False);time.sleep(2)
    for n,p in(('laia',6001),('jan',6002),('pol',6003),('fake',6004)):app(n,p)
    with sync_playwright() as pw:
        b=pw.chromium.launch();L=[];G={}
        def page(p):
            g=b.new_context(viewport={'width':390,'height':844},accept_downloads=True).new_page();g.on('pageerror',lambda e:L.append('ERR '+str(e)));g.on('console',lambda m:L.append(m.text));g.goto(f'http://127.0.0.1:{p}/');return g
        def dl(g,s,f):
            with g.expect_download(timeout=60000) as d:g.click(s)
            d.value.save_as(T+f)
        nav=lambda g,h:(g.evaluate("h=>{location.hash=h}",h),g.wait_for_timeout(150))
        for n,N,p,sh in(('laia','Laia Prova',6001,1),('jan','Jan Test',6002,0),('pol','Pol Viewer',6003,1),('fake','Laia Prova',6004,1)):
            until(lambda:api(p,'status'));g=G[n]=page(p);nav(g,'new');g.fill('#kname',N);g.fill('#kp1',PW);g.fill('#kp2',PW);g.click('#dokey');g.wait_for_selector('#n15',state='visible',timeout=60000)
            if n=='laia':g.screenshot(path=T+'d1.png',full_page=True)
            g.click('#nshare' if sh else '#nskip');g.wait_for_selector('#n2',state='visible');dl(g,'#dlprof',n+'.artkey');dl(g,'#dlrev',n+'.rev');g.click('#ndone');g.wait_for_selector('#idname',state='visible')
        code={n:re.sub(r'\s','',G[n].text_content('#myfpr')) for n in G}
        print('connected',until(lambda:all(api(p,'status')['copies']>=3 for p in(6001,6002,6003,6004)),280))
        def listing(n):
            g=G[n];nav(g,'home');nav(g,'artists');g.wait_for_timeout(700);return [x.replace('\n',' / ') for x in g.locator('.artist').all_inner_texts()]
        print('pol sees 3 shared artists',until(lambda:len(listing('pol'))==3,90));ok('jan not listed',not any('Jan' in x for x in listing('pol')));ok('jan not shared',G['jan'].evaluate("()=>{location.hash='me';return 1}")==1 and G['jan'].wait_for_timeout(200) is None and G['jan'].is_visible('#cta'));G['jan'].screenshot(path=T+'d2.png',full_page=True)
        # jan shares later, with details
        g=G['jan'];g.click('#cta a');g.wait_for_selector('#about',state='visible');g.fill('#about','Ink and <b>comics</b>\u202e');g.fill('#weblink','jan.example.com/art');g.fill('#lpass','wrong password 123');g.click('#doshare');g.wait_for_selector('#sharemsg .bad',timeout=60000);print(g.inner_text('#sharemsg'));g.screenshot(path=T+'d3.png',full_page=True);g.fill('#lpass',PW);g.click('#doshare');g.wait_for_selector('#isshared',state='visible',timeout=60000)
        print('delivered',until(lambda:'it.' in g.inner_text('#reach') and 'copies have' in g.inner_text('#reach') or 'copy has' in g.inner_text('#reach'),60),g.inner_text('#reach'));dl(g,'#saveprof','jan.artkey');g.screenshot(path=T+'d4.png',full_page=True)
        print('pol sees jan',until(lambda:any('comics' in x for x in listing('pol')),60));g=G['pol'];g.fill('#dq','COMIC');g.wait_for_timeout(900);ok('search',len(g.locator('.artist').all())==1);g.fill('#dq','%');g.wait_for_timeout(900);ok('search % is literal',len(g.locator('.artist').all())==0);g.fill('#dq',code['laia'][:8]);g.wait_for_timeout(900);ok('search by start of ID',len(g.locator('.artist').all())==1);g.fill('#dq',re.sub('(.{4})',r'\1 ',code['laia']));g.wait_for_timeout(1200);ok('search by full ID',[x.split('\n')[0] for x in g.locator('.artist').all_inner_texts()]==['Laia Prova']);g.fill('#dq','AB'*32);g.wait_for_selector('#dirlist >> text=No artist in the directory has this ID',timeout=30000);ok('unknown ID explained',True);g.fill('#dq','');
        # pol confirms the real laia
        nav(g,'confirm');g.click('#cstart details summary');g.fill('#ncode',code['laia']);g.click('#nfind');g.wait_for_selector('#vouch',state='visible',timeout=40000);g.screenshot(path=T+'d5.png',full_page=True);g.fill('#vpass',PW);g.click('#dovouch');g.wait_for_selector('#vdone',state='visible',timeout=60000);print(g.inner_text('#vnext'))
        l=listing('pol');print(l);ok('confirmed first',l[0].startswith('Laia Prova') and 'Confirmed by you' in l[0]);ok('impostor flagged',sum('Not the artist you confirmed' in x for x in l)==1);g.screenshot(path=T+'d6.png',full_page=True)
        g.locator('.artist',has_text='Not the artist').locator('summary').click();g.locator('.artist',has_text='Not the artist').locator('button').click();g.wait_for_timeout(900);ok('hidden',len(g.locator('.artist').all())==3);g.click('#unhide');g.wait_for_timeout(900);ok('unhidden',len(g.locator('.artist').all())==4)
        print('jan: laia confirmed by stranger pol is not trusted:',[x for x in listing('jan') if 'Laia' in x])
        # forging and replaying
        db=sqlite3.connect(T+'pol/records.db');old=db.execute('select data from listings where fpr=?',(code['jan'].lower(),)).fetchone()[0]
        sys.path.insert(0,ROOT+'/app');ok('forged listing refused',api(6003,'publish',{'keys':[],'vouches':[],'listings':[old.replace('Ink','Oil')]})=={'new':0})
        g=G['jan'];nav(g,'share');g.fill('#lpass',PW);g.click('#dounshare');g.wait_for_selector('#cta',state='visible',timeout=60000);dl(g,'#saveprof','jan.artkey')
        print('jan leaves, pol stops showing him',until(lambda:not any('Jan' in x for x in listing('pol')),60));ok('old entry cannot come back',api(6003,'publish',{'keys':[],'vouches':[],'listings':[old]})=={'new':0} and not any('Jan' in x for x in listing('pol')))
        g=page(6002);nav(g,'me');g.set_input_files('#pfile',T+'jan.artkey');g.wait_for_selector('#idname',state='visible');ok('choice kept in profile file',g.is_visible('#cta'))
        g=page(6001);nav(g,'me');g.set_input_files('#pfile',T+'laia.artkey');g.wait_for_selector('#isshared',state='visible');ok('laia still shared after reopening',True)
        w=[]
        for h in('home','me','share','code','confirm','contacts','files','artists','help'):nav(g,h);w.append(g.evaluate('document.documentElement.scrollWidth'))
        print('widths',w);nav(g,'code');g.screenshot(path=T+'d7.png',full_page=True);nav(g,'files');g.screenshot(path=T+'d8.png',full_page=True);nav(g,'home');g.screenshot(path=T+'d0.png',full_page=True)
        ok('nothing secret stored',b'PRIVATE KEY' not in open(T+'jan/records.db','rb').read());print([x for x in L][:5]);b.close()
    I=[Image.open(T+f'd{i}.png') for i in range(9)] if 0 else None
finally:
    for p in P.values():p.kill()

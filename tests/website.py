"""The directory on the website and its Cloudflare check, with a stand-in for Cloudflare. Nothing here contacts Cloudflare."""
from common import *
import threading,urllib.parse
from http.server import BaseHTTPRequestHandler,HTTPServer
WEB='http://127.0.0.1:6090';SEEN=[]
class CF(BaseHTTPRequestHandler):
    def log_message(s,*a):pass
    def do_POST(s):
        q=urllib.parse.parse_qs(s.rfile.read(int(s.headers['Content-Length'])).decode());t=q['response'][0];SEEN.append(q)
        r={'success':t in('good','wronghost','wrongaction') and q['secret']==['test-secret'],'hostname':'evil.com' if t=='wronghost' else '127.0.0.1','action':'login' if t=='wrongaction' else 'directory'}
        b=json.dumps(r).encode();s.send_response(200);s.send_header('Content-Length',str(len(b)));s.end_headers();s.wfile.write(b)
cf=HTTPServer(('127.0.0.1',6091),CF);threading.Thread(target=cf.serve_forever,daemon=True).start()
def post(path,body,origin=WEB,raw=None):
    r=urllib.request.Request(WEB+path,data=raw if raw is not None else json.dumps(body).encode(),headers={'Origin':origin} if origin else {})
    try:x=urllib.request.urlopen(r,timeout=20);return x.status,json.load(x)
    except urllib.error.HTTPError as e:return e.code,None
def server(keys=True):
    P['vps']=subprocess.Popen([sys.executable,APP,'--node','--web','127.0.0.1:6090'],env={**os.environ,'ARTSIGN_HOME':T+'vps','ARTSIGN_TEST':'1','ARTSIGN_TEST_VERIFY':'http://127.0.0.1:6091/',**({'TURNSTILE_SITE_KEY':'test-site-key','TURNSTILE_SECRET':'test-secret'} if keys else {})},stdout=open(T+'vps/out','a'),stderr=subprocess.STDOUT)
FAKE="window.turnstile={render(e,o){window.__o=o;document.querySelector(e).textContent='[check]';return 1},reset(){window.__resets=(window.__resets||0)+1}};artsignReady();"
try:
    rnsd('hub',5001,False);time.sleep(2)
    for n,p in(('laia',6001),('pol',6003),('fake',6004)):app(n,p)
    with sync_playwright() as pw:
        b=pw.chromium.launch();L=[];G={}
        def page(u):
            g=b.new_context(viewport={'width':390,'height':844},accept_downloads=True).new_page();g.on('pageerror',lambda e:L.append('ERR '+str(e)));g.on('console',lambda m:L.append(m.text));g.route('https://challenges.cloudflare.com/**',lambda r:r.fulfill(body=FAKE,content_type='text/javascript'));g.goto(u);return g
        for n,N,p in(('laia','Laia Prova',6001),('pol','Pol Viewer',6003),('fake','Laia Prova',6004)):
            until(lambda:api(p,'status'));g=G[n]=page(f'http://127.0.0.1:{p}/');g.evaluate("()=>{location.hash='new'}");g.fill('#kname',N);g.fill('#kp1',PW);g.fill('#kp2',PW);g.click('#dokey');g.wait_for_selector('#n15',state='visible',timeout=60000);g.click('#nshare');g.wait_for_selector('#n2',state='visible')
            for i in('#dlprof','#dlrev'):
                with g.expect_download() as d:g.click(i)
            g.click('#ndone')
        code={n:re.sub(r'\s','',G[n].text_content('#myfpr')) for n in G}
        os.makedirs(T+'vps',exist_ok=True);open(T+'vps/starter-nodes.txt','w').write(IP+':5001\n');open(T+'vps/artists.txt','w').write(code['pol']+'\n');server()
        print('connected',until(lambda:all(api(p,'status')['copies']>=3 for p in(6001,6003,6004)),280))
        g=G['pol'];g.evaluate("()=>{location.hash='confirm'}");g.click('#cstart details summary');g.fill('#ncode',code['laia'])
        for _ in range(8):
            g.click('#nfind');g.wait_for_selector('#vouch:visible, #nmsg .bad:visible',timeout=40000)
            if g.is_visible('#vouch'):break
            time.sleep(2)
        g.fill('#vpass',PW);g.click('#dovouch');g.wait_for_selector('#vdone',state='visible',timeout=60000)
        ok('no token',post('/d/open',{})[0]==403);ok('bad token',post('/d/open',{'token':'bad'})[0]==403);ok('token for another website',post('/d/open',{'token':'wronghost'})[0]==403);ok('token for another action',post('/d/open',{'token':'wrongaction'})[0]==403)
        ok('search without a pass',post('/d/search',{'text':''})[0]==403);ok('invented pass',post('/d/search',{'pass':'x'*32,'text':''})[0]==403);ok('other website',post('/d/open',{'token':'good'},'https://evil.com')[0]==403);ok('no origin',post('/d/open',{'token':'good'},None)[0]==403);ok('too big',post('/d/open',None,raw=b'x'*5000)[0]==403);ok('not json',post('/d/open',None,raw=b'x')[0]==400);ok('odd types',post('/d/search',{'pass':['a'],'text':{}})[0]==403)
        p=post('/d/open',{'token':'good'})[1]['pass'];names=lambda t='':sorted(re.search('^Key: (.*)$',x,re.M)[1] for x in post('/d/search',{'pass':p,'text':t})[1]['listings'])
        print('both known artists arrive',until(lambda:len(names())==2,90));ok('impostor and strangers not shown',names()==sorted([code['pol'].lower(),code['laia'].lower()]));ok('search by ID',names(code['laia'][:10])==[code['laia'].lower()]);ok('unknown artist by ID',names(code['fake'])==[])
        q=post('/d/open',{'token':'good'})[1]['pass'];r=[post('/d/search',{'pass':q,'text':''})[0] for _ in range(61)];ok('a pass runs out',r[:60]==[200]*60 and r[60]==403)
        ok('secret never sent to visitors',b'test-secret' not in urllib.request.urlopen(WEB+'/artists').read())
        g=page(WEB+'/artists');g.wait_for_selector('text=[check]');ok('locked before the check',not g.is_visible('#search'));g.evaluate("()=>__o.callback('bad')");g.wait_for_selector('text=did not work');ok('failed check stays locked',not g.is_visible('#search') and g.evaluate('__resets')==1)
        g.evaluate("()=>__o.callback('good')");g.wait_for_selector('.artist');ok('shows who confirmed',sorted(x.replace('\n',' ').strip() for x in g.locator('.artist').all_inner_texts())==['Laia Prova  Confirmed by Pol Viewer  Artist ID','Pol Viewer  Listed by this website  Artist ID'] or print(g.locator('.artist').all_inner_texts()) or False);ok('no wide page',g.evaluate('document.documentElement.scrollWidth')==390);g.screenshot(path=T+'site.png',full_page=True)
        g=G['laia'];g.evaluate("()=>{location.hash='files'}");ok('address shown',g.input_value('#ent').startswith('https://'));g.fill('#ent','https://x.org/path');g.click('#entgo');g.wait_for_selector('#entmsg .bad');g.fill('#ent','Art.Example.ORG/');g.click('#entgo');g.wait_for_selector('#entmsg .ok');g.reload();ok('address kept',g.evaluate("()=>document.querySelector('meta[name=entrance]').content")=='https://art.example.org');ok('saved on disk',open(T+'laia/entrance.txt').read().strip()=='https://art.example.org')
        P['vps'].kill();P['vps'].wait();server(False);until(lambda:urllib.request.urlopen(WEB+'/artists').status==200)
        ok('off without keys',post('/d/open',{'token':'good'})[0]==403);g=page(WEB+'/artists');g.wait_for_selector("text=doesn't show its directory");ok('says so',True)
        print('page messages',[x for x in L if '403' not in x][:5]);b.close()
finally:
    for p in P.values():p.kill()

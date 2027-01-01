"""Copies with no shared Reticulum network at all: they must meet through a website, and survive losing it."""
from common import *
def site(n,web,port,entrance,own):
    d=T+n;os.makedirs(d,exist_ok=True);open(d+'/starter-nodes.txt','w').write('127.0.0.1:1\n');open(d+'/entrance.txt','w').write(entrance);open(d+'/address.txt','w').write(own)
    P[n]=subprocess.Popen([sys.executable,APP,'--node','--web',f'127.0.0.1:{web}','--port',str(port)],env={**os.environ,'ARTSIGN_HOME':d,'ARTSIGN_TEST':'1','ARTSIGN_LOG':'3','PYTHONUNBUFFERED':'1'},stdout=open(d+'/out','a'),stderr=subprocess.STDOUT)
A,B='http://127.0.0.1:6090','http://127.0.0.1:6095'
node=lambda u:json.load(urllib.request.urlopen(u+'/node',timeout=5))

try:
    with sync_playwright() as pw:
        b=pw.chromium.launch();L=[];G={}
        for n in('laia','pol'):
            os.makedirs(T+n);open(T+n+'/entrance.txt','w').write(A)
        dead='\n'.join(f'127.0.0.1:{i}' for i in range(1,8));app('laia',6001,dead);app('pol',6003,dead)
        for n,N,p in(('laia','Laia Prova',6001),('pol','Pol Viewer',6003)):
            until(lambda:api(p,'status'));g=G[n]=b.new_context(accept_downloads=True).new_page();g.on('pageerror',lambda e:L.append(str(e)));g.goto(f'http://127.0.0.1:{p}/');g.evaluate("()=>{location.hash='new'}");g.fill('#kname',N);g.fill('#kp1',PW);g.fill('#kp2',PW);g.click('#dokey');g.wait_for_selector('#n15',state='visible',timeout=60000);g.click('#nshare');g.wait_for_selector('#n2',state='visible')
            for i in('#dlprof','#dlrev'):
                with g.expect_download():g.click(i)
            g.click('#ndone')
        ids={n:re.sub(r'\s','',G[n].text_content('#myfpr')).lower() for n in G}
        time.sleep(15);ok('still running when no starter node answers',P['laia'].poll() is None and P['pol'].poll() is None);ok('apart, nobody is found',api(6001,'status')['near']==0)
        for n in('a','b'):os.makedirs(T+n);open(T+n+'/artists.txt','w').write(ids['pol'])
        site('a',6090,5990,A,A);site('b',6095,5995,A,B)
        sees=lambda p,x:x in ''.join(api(p,'directory',{'text':'','trusted':[]})['listings'])
        print('pol sees laia',until(lambda:sees(6003,ids['laia']),90));print('laia sees pol',until(lambda:sees(6001,ids['pol']),60));ok('found each other',sees(6003,ids['laia']) and sees(6001,ids['pol']))
        time.sleep(1);print(api(6001,'status'),node(A));ok('website counts them',node(A)['copies']>=1)
        print('second website known',until(lambda:B in open(T+'laia/hosts.json').read() and json.load(open(T+'laia/hosts.json'))[B]['worked']>0 and json.load(open(T+'pol/hosts.json')).get(B,{}).get('worked',0)>0,90))
        g=G['laia'];g.evaluate("()=>{location.hash='home'}");g.wait_for_timeout(7000)
        # the first website closes for good, and laia changes her entry
        P['a'].kill();time.sleep(2);g=G['laia'];g.evaluate("()=>{location.hash='share'}");g.fill('#about','after the first website closed');g.fill('#lpass',PW);g.click('#doshare');g.wait_for_selector('#isshared',state='visible',timeout=60000)
        print('news arrives through the second website',until(lambda:sees(6003,'after the first website closed'),90));ok('works without the first website',sees(6003,'after the first website closed'));ok('no page errors',not L);b.close()
finally:
    for p in P.values():p.kill()
print('log:',[x[28:] for x in open(T+'b/out').read().split('\n') if 'Status' in x][-1:])

"""Shared helpers: a private Reticulum network on this computer, and the pages in a real browser."""
import os,tempfile,socket,subprocess,time,json,shutil,re,sys,urllib.request,urllib.error
from playwright.sync_api import sync_playwright
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));APP=ROOT+'/app/artsign.py'
T=(os.environ.get('ARTSIGN_TMP') or tempfile.mkdtemp(prefix='artsign-test-'))+'/';os.makedirs(T,exist_ok=True);PW='horse pile staple correct';P={}
def own_ip():
    """Reticulum does not discover nodes on 127.0.0.1, so the tests need this computer's network address. Nothing is sent."""
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:s.connect(('192.0.2.1',9));return s.getsockname()[0]
IP=os.environ.get('ARTSIGN_TEST_IP') or own_ip()
def rnsd(n,port,disc,up=None):
    d=T+n;os.makedirs(d,exist_ok=True);c=f"[reticulum]\nenable_transport = Yes\nshare_instance = No\n[logging]\nloglevel = 4\n[interfaces]\n[[{n}]]\ntype = BackboneInterface\nenabled = Yes\nlisten_ip = 0.0.0.0\nlisten_port = {port}\nmode = gateway\n"
    if disc:c+=f"discoverable = Yes\ndiscovery_name = {n}\nreachable_on = {IP}\ndiscovery_stamp_value = 1\nannounce_interval = 5\n"
    for i,u in enumerate(up or []):c+=f"[[up{i}]]\ntype = TCPClientInterface\nenabled = Yes\ntarget_host = {IP}\ntarget_port = {u}\n"
    open(d+'/config','w').write(c);P[n]=subprocess.Popen(['rnsd','--config',d],stdout=open(d+'/out','w'),stderr=subprocess.STDOUT)
def app(n,port,star=None,page=APP,extra=()):
    d=T+n;os.makedirs(d,exist_ok=True);open(d+'/starter-nodes.txt','w').write((star or IP+':5001')+'\n')
    P[n]=subprocess.Popen([sys.executable,page,'--no-browser',*extra],env={**os.environ,'ARTSIGN_HOME':d,'ARTSIGN_PORT':str(port),'ARTSIGN_TEST':'1','ARTSIGN_LOG':'7','PYTHONUNBUFFERED':'1'},stdout=open(d+'/out','a'),stderr=subprocess.STDOUT)
def api(port,path,body=None,h=None):
    r=urllib.request.Request(f'http://127.0.0.1:{port}/api/{path}',data=json.dumps(body).encode() if body is not None else None,headers={'X-Art-Sign':'1',**(h or {})})
    try:return json.load(urllib.request.urlopen(r,timeout=30))
    except urllib.error.HTTPError as e:return e.code
def until(f,t=90):
    e=time.monotonic()+t;s=time.monotonic()
    while time.monotonic()<e:
        try:
            if f():return round(time.monotonic()-s,1)
        except Exception:pass
        time.sleep(.5)
    return 'TIMEOUT'
def ok(l,c):print('OK ' if c else 'BAD',l,c if c is not True else '')

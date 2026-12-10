"""ReliefSwarm local pilot. Python 3.10+, no third-party dependencies."""
import argparse, csv, datetime, hashlib, hmac, io, json, os, secrets, sqlite3, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit
BASE=Path(__file__).resolve().parent
ZONES=['Hebbal','Whitefield','Silk Board','JP Nagar']
PRIORITIES=['Critical','High','Normal']
DB=Path(os.environ.get('RELIEFSWARM_DB',str(BASE/'data'/'reliefswarm.sqlite3')))
PASSWORD=os.environ.get('RELIEFSWARM_PASSWORD') or secrets.token_urlsafe(12)
SALT=secrets.token_bytes(16)
PASSWORD_HASH=hashlib.pbkdf2_hmac('sha256',PASSWORD.encode(),SALT,600_000)
class Problem(Exception):
    def __init__(self,msg,status=400): self.msg=msg; self.status=status

def connect():
    if os.environ.get('RELIEFSWARM_STORE','sqlite')=='firestore':
        from cloud_store import connect
        return connect(DB)
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; return c

def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with connect() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('CREATE TABLE IF NOT EXISTS workspace(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, version INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, expires REAL NOT NULL); CREATE TABLE IF NOT EXISTS attempts(ip TEXT NOT NULL, at REAL NOT NULL);')
        if not c.execute('SELECT 1 FROM workspace').fetchone():
            s=json.loads((BASE/'seed.json').read_text()); s['log']=[]; s['orders'][0]['route']='Primary demo corridor'
            for o in s['orders']: o.update(created=now(),source='Seed',note='',tracking=secrets.token_urlsafe(18))
            log(s,'System','Training workspace initialized. All operational conditions are simulated.')
            c.execute('INSERT INTO workspace VALUES(1,?,1)',(json.dumps(s),))
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def log(s,agent,msg,type='',actor='system'):
    s['log'].insert(0,dict(agent=agent,msg=msg,time=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5,minutes=30))).strftime('%H:%M'),at=now(),type=type,actor=actor))
def read(c):
    r=c.execute('SELECT body,version FROM workspace WHERE id=1').fetchone(); return json.loads(r['body']),r['version']
def public_state(s,v):
    # Never expose private tracking tokens via the operator API.
    return dict(s,orders=[{k:x for k,x in o.items() if k!='tracking'} for o in s['orders']],version=v)
def require(cond,msg,status=400):
    if not cond: raise Problem(msg,status)
def integer(x,lo=1,hi=100000):
    require(type(x) is int and lo<=x<=hi,f'Enter a whole number between {lo} and {hi}.'); return x
def create(s,d,actor):
    zone=d.get('zone'); supply=d.get('supply'); qty=integer(d.get('qty')); priority=d.get('priority'); note=d.get('note','')
    require(zone in ZONES,'Choose a supported pilot zone.'); require(any(x['name']==supply for x in s['stock']),'Choose a listed supply.'); require(priority in PRIORITIES,'Choose a valid priority.'); require(isinstance(note,str) and len(note)<=300,'Notes must be at most 300 characters.')
    o=dict(id='RS-'+str(max([100]+[int(x['id'][3:]) for x in s['orders']])+1),zone=zone,supply=supply,qty=qty,priority=priority,status='Pending',vehicle='',route='',created=now(),source=actor,note=note.strip(),tracking=secrets.token_urlsafe(18)); s['orders'].insert(0,o); log(s,'Intake',f"{o['id']}: {qty} {supply} requested for {zone}.",actor=actor); return o

def route(s,o): return 'Alternate demo corridor' if s['blocked'] and o['zone']=='Whitefield' else 'Primary demo corridor'
def order(s,id):
    o=next((o for o in s['orders'] if o['id']==id),None); require(o is not None,'Request not found.',404); return o
def stock(s,o): return next(x for x in s['stock'] if x['name']==o['supply'])
def vehicle(s,o): return next((v for v in s['vehicles'] if v['id']==o['vehicle']),None)
def plan(s,o):
    require(o['status']=='Pending','Only pending requests can be planned.',409)
    a=stock(s,o); vs=sorted([v for v in s['vehicles'] if v['status']=='Available' and v['cap']>=o['qty']],key=lambda v:v['cap'])
    require(a['qty']>=o['qty'],'Insufficient available inventory.',409); require(bool(vs),'No available vehicle has sufficient demo capacity.',409)
    v=vs[0]; o.update(status='Proposed',vehicle=v['id'],route=route(s,o));
    for agent,msg in [('Weather intelligence','Simulated hazard flags reviewed'),('Supply discovery',f"{o['qty']} units available at {a['hub']}"),('Route intelligence',o['route']+' proposed'),('Fleet coordinator',v['name']+' proposed'),('Safety supervisor','Awaiting human release; stock and vehicle not yet reserved')]: log(s,agent,f"{o['id']}: {msg}.")
def mutate(s,d):
    action=d.get('action'); msg='Changes saved.'
    if action=='create': create(s,d,'Operator'); return 'Request created.'
    if action=='auto':
        count=0
        for o in sorted([x for x in s['orders'] if x['status']=='Pending'],key=lambda x:PRIORITIES.index(x['priority'])):
            try: plan(s,o); count+=1
            except Problem as e: log(s,'Relief orchestrator',f"{o['id']}: {e.msg}",'warning')
        return f'{count} plans proposed. Review each before release.'
    if action=='scenario':
        sc=d.get('scenario'); require(sc in ['flood','surge','clear'],'Unknown scenario.')
        if sc=='surge': create(s,dict(zone='Whitefield',supply='Medical kits',qty=60,priority='Critical',note='Simulated demand surge'),'Scenario'); return 'Demand surge created.'
        s.update(blocked=sc=='flood',scenario='flood' if sc=='flood' else 'baseline'); log(s,'Weather intelligence','Simulated Whitefield primary corridor '+('closed.' if s['blocked'] else 'reopened. Verify blocked missions manually.'),'warning' if s['blocked'] else '',actor='Operator')
        if not s['blocked']:
            for o in s['orders']:
                if o['status']=='Proposed' and o['zone']=='Whitefield': o['route']=route(s,o)
        if s['blocked']:
            for o in s['orders']:
                if o['zone']=='Whitefield' and o['status'] in ['Proposed','En route'] and o['route']!='Alternate demo corridor':
                    if o['status']=='En route': o['status']='Blocked'; vehicle(s,o)['status']='Blocked'
                    o['route']='Alternate demo corridor'; log(s,'Route intelligence',f"{o['id']}: alternate corridor requires review.",'warning')
        return 'Scenario applied.'
    if action=='restock':
        a=next((a for a in s['stock'] if a['name']==d.get('supply')),None); require(a is not None,'Unknown supply.'); qty=integer(d.get('qty')); require(a['qty']+qty<=a['cap'],'Addition exceeds nominal hub capacity.',409); a['qty']+=qty; log(s,'Supply discovery',f"Added {qty} {a['name']} to {a['hub']}.",actor='Operator'); return 'Inventory updated.'
    require(action in ['plan','replan','release','deliver','reroute','cancel'],'Unknown action.'); o=order(s,d.get('id')); v=vehicle(s,o); a=stock(s,o)
    if action in ['plan','replan']:
        if action=='replan':
            require(o['status']=='Proposed','Only proposed requests can be replanned.',409); o.update(status='Pending',vehicle='',route='')
        plan(s,o); msg='Plan generated. Review before release.'
    elif action=='release':
        require(o['status']=='Proposed','Only proposed requests can be released.',409); require(o['route']==route(s,o),'Hazard changed. Review the updated plan.',409); require(v and v['status']=='Available' and v['cap']>=o['qty'] and a['qty']>=o['qty'],'Resources changed. Cancel or replan this proposal.',409); a['qty']-=o['qty']; v.update(status='En route',mission=o['id']); o['status']='En route'; msg='Simulated delivery released.'
    elif action=='deliver':
        require(o['status']=='En route' and v and v['mission']==o['id'],'Delivery cannot be confirmed in this state.',409); v.update(status='Available',mission='',location=o['zone']); o['status']='Delivered'; msg='Delivery confirmed.'
    elif action=='reroute':
        require(o['status']=='Blocked' and v and v['mission']==o['id'],'Only blocked missions can resume.',409); o.update(status='En route',route=route(s,o)); v['status']='En route'; msg='Simulated route approved.'
    elif action=='cancel':
        require(o['status'] in ['Pending','Proposed'],'Only undispatched requests can be cancelled.',409); o.update(status='Cancelled',vehicle='',route=''); msg='Request cancelled.'
    if action!='plan': log(s,'Safety supervisor',f"{o['id']}: {msg}",actor='Operator')
    return msg

class Handler(BaseHTTPRequestHandler):
    def response(self,status,body,ctype='application/json; charset=utf-8',cookie=None,extra=None):
        if not isinstance(body,bytes): body=json.dumps(body).encode() if not isinstance(body,str) else body.encode()
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        if cookie: self.send_header('Set-Cookie',cookie)
        if extra:
            for k,v in extra.items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def session(self,c):
        try: t=SimpleCookie(self.headers.get('Cookie','')).get('rs_session'); token=t.value if t else ''
        except Exception: token=''
        require(bool(token) and c.execute('SELECT 1 FROM sessions WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone(),'Sign in as operator first.',401); return token
    def do_GET(self): self.handle_request('GET')
    def do_POST(self): self.handle_request('POST')
    def handle_request(self,method):
        p=urlsplit(self.path).path
        try:
            if method=='GET' and p in ['/', '/operator','/app.js']:
                f={'/':'portal.html','/operator':'operator.html','/app.js':'app.js'}[p]; self.response(200,(BASE/'static'/f).read_bytes(),'text/javascript; charset=utf-8' if f.endswith('.js') else 'text/html; charset=utf-8'); return
            if method=='GET' and p=='/api/health': self.response(200,{'status':'ok','mode':'training'}); return
            if method=='POST':
                require(self.headers.get('X-ReliefSwarm')=='1' and self.headers.get('Content-Type','').split(';')[0]=='application/json','Use same-origin JSON requests.',403)
                n=int(self.headers.get('Content-Length','0')); require(0<n<=16000,'Invalid request size.',413); d=json.loads(self.rfile.read(n)); require(isinstance(d,dict),'JSON object required.')
            with connect() as c:
                if method=='POST' and p=='/api/login':
                    c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM attempts WHERE at<?',(time.time()-300,)); ip=self.client_address[0]; require(c.execute('SELECT COUNT(*) FROM attempts WHERE ip=?',(ip,)).fetchone()[0]<8,'Too many attempts. Retry in five minutes.',429)
                    supplied=d.get('password',''); valid=isinstance(supplied,str) and len(supplied)<=200 and hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',supplied.encode(),SALT,600_000),PASSWORD_HASH)
                    if not valid:
                        c.execute('INSERT INTO attempts VALUES(?,?)',(ip,time.time())); c.commit(); raise Problem('Incorrect operator password.',401)
                    c.execute('DELETE FROM attempts WHERE ip=?',(ip,)); c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),)); t=secrets.token_urlsafe(32); c.execute('INSERT INTO sessions VALUES(?,?)',(hashlib.sha256(t.encode()).hexdigest(),time.time()+28800)); c.commit(); self.response(200,{'ok':True},cookie=f'rs_session={t}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800'); return
                if method=='POST' and p=='/api/track':
                    s,_=read(c); code=d.get('code',''); require(isinstance(code,str) and len(code)<=100,'Invalid tracking code.'); o=next((x for x in s['orders'] if hmac.compare_digest(x['tracking'],code)),None); require(o is not None,'Tracking code not found.',404); self.response(200,{k:o[k] for k in ['id','zone','supply','qty','priority','status','created']}); return
                if method=='POST' and p=='/api/request':
                    c.execute('BEGIN IMMEDIATE'); s,v=read(c); o=create(s,d,'Community'); c.execute('UPDATE workspace SET body=?,version=? WHERE id=1',(json.dumps(s),v+1)); c.commit(); self.response(201,{'id':o['id'],'code':o['tracking'],'status':o['status']}); return
                self.session(c)
                if method=='POST' and p=='/api/logout':
                    t=self.session(c); c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(t.encode()).hexdigest(),)); c.commit(); self.response(200,{'ok':True},cookie='rs_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0'); return
                if method=='GET' and p=='/api/state':
                    s,v=read(c); self.response(200,public_state(s,v)); return
                if method=='GET' and p=='/api/export':
                    s,v=read(c); buf=io.StringIO(); w=csv.writer(buf); w.writerow(['ID','Zone','Supply','Quantity','Priority','Status','Created UTC']); w.writerows([[o[k] for k in ['id','zone','supply','qty','priority','status','created']] for o in s['orders']]); self.response(200,buf.getvalue(),'text/csv; charset=utf-8',extra={'Content-Disposition':'attachment; filename="relief-requests.csv"'}); return
                if method=='POST' and p=='/api/action':
                    c.execute('BEGIN IMMEDIATE'); s,v=read(c); require(d.get('version')==v,'Workspace changed. Refresh and review before retrying.',409); msg=mutate(s,d); c.execute('UPDATE workspace SET body=?,version=? WHERE id=1',(json.dumps(s),v+1)); c.commit(); self.response(200,{'message':msg,'state':public_state(s,v+1)}); return
                raise Problem('Not found.',404)
        except Problem as e: self.response(e.status,{'error':e.msg})
        except (ValueError,TypeError,KeyError) as e: self.response(400,{'error':'Invalid request data.'})
        except Exception as e: print('Server error:',repr(e),flush=True); self.response(500,{'error':'Server could not complete the operation. No success was recorded.'})
if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=8000); args=parser.parse_args(); init(); print(f'ReliefSwarm: http://127.0.0.1:{args.port}\nOperator password: {PASSWORD}\nLOCAL TRAINING MODE — not for real emergency response.',flush=True); ThreadingHTTPServer(('127.0.0.1',args.port),Handler).serve_forever()

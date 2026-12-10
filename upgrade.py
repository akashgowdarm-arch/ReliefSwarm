"""Role accounts and live integrations layered onto the tested v2 workflow."""
import hashlib,hmac,json,math,os,re,secrets,time,sqlite3
from http.cookies import SimpleCookie
from urllib.parse import urlsplit
import server as core
import integrations as live
PROD=os.environ.get('RELIEFSWARM_PRODUCTION')=='1'
ORIGIN=os.environ.get('PUBLIC_ORIGIN','').rstrip('/')
SESSION_SECONDS=8*3600

def init():
    core.init()
    with core.connect() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS accounts(username TEXT PRIMARY KEY,role TEXT NOT NULL CHECK(role IN ('driver','ngo')),label TEXT NOT NULL,vehicle TEXT UNIQUE,salt TEXT NOT NULL,digest TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS partner_sessions(token TEXT PRIMARY KEY,username TEXT NOT NULL,expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS gps(vehicle TEXT PRIMARY KEY,mission TEXT NOT NULL,lat REAL NOT NULL,lon REAL NOT NULL,accuracy REAL NOT NULL,updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS delivery_reports(mission TEXT PRIMARY KEY,driver TEXT NOT NULL,at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS rate_limits(bucket TEXT NOT NULL,at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS rate_limits_bucket ON rate_limits(bucket,at);''')

def digest(p,salt): return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(salt),600_000).hex()
def tokhash(t): return hashlib.sha256(t.encode()).hexdigest()
def partner(c,handler):
    try:
        t=SimpleCookie(handler.headers.get('Cookie','')).get('rs_partner'); token=t.value if t else ''
    except Exception: token=''
    row=c.execute('SELECT a.* FROM accounts a JOIN partner_sessions p ON p.username=a.username WHERE p.token=? AND p.expires>? AND a.enabled=1',(tokhash(token),time.time())).fetchone()
    core.require(row is not None,'Sign in to your partner account.',401); return row,token

def cookie(name,t,age=SESSION_SECONDS): return f'{name}={t}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'+('; Secure' if PROD else '')
def rate(c,bucket,maxn,window):
    c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM rate_limits WHERE at<?',(time.time()-86400,)); n=c.execute('SELECT COUNT(*) FROM rate_limits WHERE bucket=? AND at>?',(bucket,time.time()-window)).fetchone()[0]
    if n>=maxn: c.rollback(); raise core.Problem('Too many requests. Retry later.',429)
    c.execute('INSERT INTO rate_limits VALUES(?,?)',(bucket,time.time())); c.commit()
def account_public(a): return {k:a[k] for k in ('username','role','label','vehicle','enabled')}
def create_account(c,d):
    u=d.get('username',''); p=d.get('password',''); role=d.get('role'); label=d.get('label',''); vehicle=d.get('vehicle') or None
    core.require(isinstance(u,str) and re.fullmatch('[a-z0-9_.-]{3,40}',u),'Username: 3–40 lowercase letters, numbers, dots or hyphens.'); core.require(isinstance(p,str) and 12<=len(p)<=128,'Use a password of 12–128 characters.'); core.require(role in ('ngo','driver'),'Select a valid role.'); core.require(isinstance(label,str) and 1<=len(label.strip())<=80,'Enter a display name.'); s,_=core.read(c)
    core.require((role=='ngo' and vehicle is None) or (role=='driver' and vehicle in [v['id'] for v in s['vehicles']]),'Select a valid vehicle for a driver only.')
    salt=secrets.token_hex(16)
    try: c.execute('INSERT INTO accounts(username,role,label,vehicle,salt,digest) VALUES(?,?,?,?,?,?)',(u,role,label.strip(),vehicle,salt,digest(p,salt)))
    except sqlite3.IntegrityError: raise core.Problem('Username or vehicle already assigned.',409) from None

def active_mission(s,a):
    return next((o for o in s['orders'] if o['vehicle']==a['vehicle'] and o['status'] in ('En route','Blocked')),None)
def gps_public(c,s):
    missions={o['id']:o for o in s['orders'] if o['status'] in ('En route','Blocked')}
    return [dict(r,age_seconds=max(0,int(time.time()-r['updated'])),status='fresh' if time.time()-r['updated']<90 else 'stale') for r in c.execute('SELECT * FROM gps') if r['mission'] in missions and missions[r['mission']]['vehicle']==r['vehicle'] and time.time()-r['updated']<86400]

class Handler(core.Handler):
    def setup(self):
        super().setup(); self.connection.settimeout(35)
    def response(self,status,body,ctype='application/json; charset=utf-8',cookie=None,extra=None):
        extra=dict(extra or {}); extra['Permissions-Policy']='geolocation=(self), camera=(), microphone=()'
        if PROD:
            extra['Strict-Transport-Security']='max-age=31536000';
            if cookie and 'Secure' not in cookie: cookie+='; Secure'
        return super().response(status,body,ctype,cookie,extra)
    def post_data(self):
        core.require(self.headers.get('X-ReliefSwarm')=='1' and self.headers.get('Content-Type','').split(';')[0]=='application/json','Use same-origin JSON requests.',403)
        origin=self.headers.get('Origin'); expected=ORIGIN if PROD else 'http://'+self.headers.get('Host','')
        core.require(not origin or origin==expected,'Origin mismatch.',403)
        n=int(self.headers.get('Content-Length','0')); core.require(0<n<=16000,'Invalid request size.',413); d=json.loads(self.rfile.read(n)); core.require(isinstance(d,dict),'JSON object required.'); return d
    def live_provider_request(self, path, method, data):
        """Authorize and capture a snapshot before network I/O.

        Firestore's SQL bridge serializes DB access. Never hold its global lock
        while waiting for weather, route, or model services.
        """
        expected = 'GET' if path in ('/api/live/weather','/api/live/config') else 'POST'
        core.require(method == expected, 'Method not allowed.', 405)
        context = None
        with core.connect() as c:
            self.session(c)
            if path == '/api/live/ai':
                rate(c, 'ai', 5, 3600)
                state, version = core.read(c)
                context = {
                    'inventory': state['stock'],
                    'fleet': [{k: x[k] for k in ('id','cap','status')} for x in state['vehicles']],
                    'demand': [{k: o[k] for k in ('zone','supply','qty','priority','status')} for o in state['orders'][:50]],
                    'data_mode': 'training inventory and demand; route safety unknown',
                }
            elif path == '/api/live/route':
                core.require(data.get('hub') in live.HUBS and data.get('zone') in live.ZONES,
                             'Choose a valid hub and zone.')
                rate(c, 'route', 20, 3600)
        if path == '/api/live/weather':
            return self.response(200, live.weather())
        if path == '/api/live/config':
            return self.response(200, {'ai_configured': live.ai_configured(),
                                       'routing_configured': live.routing_configured()})
        if path == '/api/live/ai':
            context['weather'] = live.weather()
            return self.response(200, dict(live.ai_review(context), workspace_version=version))
        try:
            result = live.route_candidate(data['hub'], data['zone'])
        except RuntimeError as exc:
            # Adapter exceptions contain user-safe, fixed messages only.
            raise core.Problem(str(exc), 503) from None
        return self.response(200, result)

    def handle_request(self,method):
        p=urlsplit(self.path).path
        try:
            if PROD and not ORIGIN: raise core.Problem('Deployment origin missing.',503)
            if method=='GET' and p in ('/partners','/intelligence','/workspace.js','/workspace.css','/map','/route-map.js'):
                f={'/partners':'partners.html','/intelligence':'intelligence.html','/workspace.js':'workspace.js','/workspace.css':'workspace.css','/map':'route-map.html','/route-map.js':'route-map.js'}[p]
                self.response(200,(core.BASE/'static'/f).read_bytes(),{'js':'text/javascript','css':'text/css','html':'text/html'}[f.split('.')[-1]]+'; charset=utf-8');return
            if method=='POST':
                origin=self.headers.get('Origin'); expected=ORIGIN if PROD else 'http://'+self.headers.get('Host','')
                core.require(not origin or origin==expected,'Origin mismatch.',403)
            # Global intake and tracking throttle, independent of base login throttling.
            if method=='POST' and p in ('/api/request','/api/track','/api/login'):
                with core.connect() as c: rate(c,'public:'+p+':'+self.client_address[0],{'/api/request':25,'/api/track':60,'/api/login':20}[p],300)
            if not (p.startswith('/api/partner/') or p.startswith('/api/live/') or p.startswith('/api/accounts')):
                return super().handle_request(method)
            d=self.post_data() if method=='POST' else {}
            if p in ('/api/live/weather','/api/live/config','/api/live/ai','/api/live/route'):
                return self.live_provider_request(p, method, d)
            with core.connect() as c:
                if p=='/api/partner/login' and method=='POST':
                    rate(c,'partner-login:'+self.client_address[0],15,300); u=d.get('username'); pw=d.get('password'); core.require(isinstance(u,str) and len(u)<=40 and isinstance(pw,str) and len(pw)<=128,'Invalid credentials.',401)
                    rate(c,'partner-user:'+u,8,300); a=c.execute('SELECT * FROM accounts WHERE username=? AND enabled=1',(u,)).fetchone(); salt=a['salt'] if a else '0'*32; candidate=digest(pw,salt); core.require(a and hmac.compare_digest(a['digest'],candidate),'Invalid credentials.',401)
                    t=secrets.token_urlsafe(32); c.execute('DELETE FROM partner_sessions WHERE expires<?',(time.time(),)); c.execute('INSERT INTO partner_sessions VALUES(?,?,?)',(tokhash(t),u,time.time()+SESSION_SECONDS)); c.commit(); self.response(200,account_public(a),cookie=cookie('rs_partner',t)); return
                if p.startswith('/api/partner/'):
                    a,t=partner(c,self); s,v=core.read(c); mission=active_mission(s,a) if a['role']=='driver' else None
                    if p=='/api/partner/me' and method=='GET':
                        own=[{k:o[k] for k in ('id','zone','supply','qty','priority','status','created')} for o in s['orders'] if o.get('source')=='NGO:'+a['username']]
                        m={k:mission[k] for k in ('id','zone','supply','qty','status','route')} if mission else None
                        reported=bool(mission and c.execute('SELECT 1 FROM delivery_reports WHERE mission=?',(mission['id'],)).fetchone()); self.response(200,dict(account=account_public(a),requests=own,mission=m,reported=reported));return
                    if p=='/api/partner/logout' and method=='POST':
                        c.execute('DELETE FROM partner_sessions WHERE token=?',(tokhash(t),));
                        if a['role']=='driver': c.execute('DELETE FROM gps WHERE vehicle=?',(a['vehicle'],))
                        c.commit();self.response(200,{'ok':True},cookie=cookie('rs_partner','',0));return
                    if p=='/api/partner/request' and method=='POST':
                        core.require(a['role']=='ngo','NGO account required.',403); rate(c,'ngo:'+a['username'],30,3600); c.execute('BEGIN IMMEDIATE');s,v=core.read(c);o=core.create(s,d,'NGO:'+a['username']);c.execute('UPDATE workspace SET body=?,version=? WHERE id=1',(json.dumps(s),v+1));c.commit();self.response(201,{'id':o['id'],'status':o['status'],'code':o['tracking']});return
                    core.require(a['role']=='driver','Driver account required.',403)
                    if p=='/api/partner/gps/stop' and method=='POST':
                        c.execute('DELETE FROM gps WHERE vehicle=?',(a['vehicle'],));c.commit();self.response(200,{'ok':True});return
                    if p in ('/api/partner/gps','/api/partner/report') and method=='POST':
                        rate(c,'driver:'+a['username'],120,300);c.execute('BEGIN IMMEDIATE');s,v=core.read(c);mission=active_mission(s,a);core.require(mission and d.get('mission')==mission['id'],'No matching active mission.',409)
                        if p.endswith('/gps'):
                            vals=[d.get(k) for k in ('lat','lon','accuracy')];core.require(all(type(x) in (int,float) and math.isfinite(x) for x in vals),'Invalid coordinates.');lat,lon,acc=vals;core.require(-90<=lat<=90 and -180<=lon<=180 and 0<=acc<=100000,'Invalid location range.');c.execute('INSERT OR REPLACE INTO gps VALUES(?,?,?,?,?,?)',(a['vehicle'],mission['id'],lat,lon,acc,time.time()))
                        else:
                            core.require(mission['status']=='En route','Mission is not ready for confirmation.',409);inserted=c.execute('INSERT OR IGNORE INTO delivery_reports VALUES(?,?,?)',(mission['id'],a['username'],core.now()));
                            if inserted.rowcount:
                                core.log(s,'Driver report',mission['id']+': Driver reported arrival; operator verification required.',actor=a['username']);c.execute('UPDATE workspace SET body=?,version=? WHERE id=1',(json.dumps(s),v+1))
                        c.commit();self.response(200,{'ok':True});return
                    raise core.Problem('Not found.',404)
                self.session(c) # only operator cookie, never partner cookie
                if p=='/api/accounts' and method=='GET': self.response(200,[account_public(a) for a in c.execute('SELECT * FROM accounts ORDER BY username')]);return
                if p=='/api/accounts' and method=='POST':
                    c.execute('BEGIN IMMEDIATE');create_account(c,d);c.commit();self.response(201,{'ok':True});return
                if p=='/api/accounts/revoke' and method=='POST':
                    u=d.get('username');core.require(isinstance(u,str),'Invalid username.');c.execute('BEGIN IMMEDIATE');a=c.execute('SELECT * FROM accounts WHERE username=?',(u,)).fetchone();core.require(a,'Account not found.',404);c.execute('UPDATE accounts SET enabled=0 WHERE username=?',(u,));c.execute('DELETE FROM partner_sessions WHERE username=?',(u,));c.execute('DELETE FROM gps WHERE vehicle=?',(a['vehicle'],));c.commit();self.response(200,{'ok':True});return
                if p=='/api/accounts/reset' and method=='POST':
                    u=d.get('username');pw=d.get('password');core.require(isinstance(u,str) and isinstance(pw,str) and 12<=len(pw)<=128,'Use a 12–128 character password.');c.execute('BEGIN IMMEDIATE');a=c.execute('SELECT * FROM accounts WHERE username=?',(u,)).fetchone();core.require(a,'Account not found.',404);salt=secrets.token_hex(16);c.execute('UPDATE accounts SET salt=?,digest=?,enabled=1 WHERE username=?',(salt,digest(pw,salt),u));c.execute('DELETE FROM partner_sessions WHERE username=?',(u,));c.execute('DELETE FROM gps WHERE vehicle=?',(a['vehicle'],));c.commit();self.response(200,{'ok':True});return
                if p=='/api/live/gps' and method=='GET':
                    s,_=core.read(c);c.execute('DELETE FROM gps WHERE updated<?',(time.time()-86400,));c.commit();self.response(200,{'locations':gps_public(c,s),'reports':[dict(r) for r in c.execute('SELECT * FROM delivery_reports ORDER BY at DESC LIMIT 50')]});return
                raise core.Problem('Not found.',404)
        except core.Problem as e: self.response(e.status,{'error':e.msg})
        except RuntimeError: self.response(503,{'error':'Service unavailable. Retry shortly.'})
        except (ValueError,TypeError,KeyError): self.response(400,{'error':'Invalid request data.'})
        except Exception: self.response(500,{'error':'Operation failed. Retry or contact the operator.'})

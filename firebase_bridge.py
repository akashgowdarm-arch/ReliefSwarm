"""Firebase identity bridge for the ReliefSwarm training pilot."""
import base64, json, os, time, secrets, hmac, sqlite3
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
import server as core
import upgrade

PROJECT='reliefswarm-5548f'
WEB_KEY='AIzaSyD28GpsDmsc48aCvL0u_RWGDHpXBxWbw4k'

def init():
    upgrade.init()
    with core.connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS firebase_links(uid TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL REFERENCES accounts(username))')

def verify(token):
    core.require(isinstance(token,str) and 0<len(token)<=8192,'Sign in again.',401)
    try:
        part=token.split('.')[1]
        claims=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)))
        uid=claims['sub']
        core.require(claims['aud']==PROJECT and claims['iss']=='https://securetoken.google.com/'+PROJECT and claims['exp']>time.time() and isinstance(uid,str) and 0<len(uid)<=128,'Invalid or expired identity.',401)
    except (ValueError,KeyError,IndexError,TypeError):
        raise core.Problem('Invalid identity token.',401) from None
    # Untrusted claims above are only a prefilter. Google verifies the token.
    req=Request('https://identitytoolkit.googleapis.com/v1/accounts:lookup?'+urlencode({'key':WEB_KEY}),data=json.dumps({'idToken':token}).encode(),headers={'Content-Type':'application/json'})
    try:
        with urlopen(req,timeout=8) as response:
            users=json.load(response).get('users',[])
    except HTTPError as e:
        raise core.Problem('Identity rejected or provider configuration unavailable.',401 if e.code in (400,401,403) else 503) from None
    except (URLError,TimeoutError,ValueError):
        raise core.Problem('Identity provider unavailable. Retry later.',503) from None
    core.require(len(users)==1 and users[0].get('localId')==uid and not users[0].get('disabled'),'Invalid account.',401)
    user=users[0]
    core.require(claims.get('auth_time',0)>=int(user.get('validSince') or 0),'Sign in again.',401)
    core.require(user.get('emailVerified') is True and isinstance(user.get('email'),str),'Verify your email, then sign in again.',403)
    return uid,user['email'],claims['exp']

class Handler(upgrade.Handler):
    def send_header(self,k,v):
        if k.lower()=='content-security-policy' and urlsplit(self.path).path=='/auth':
            v="default-src 'self'; script-src 'self' https://www.gstatic.com https://apis.google.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://*.googleusercontent.com; connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com https://www.googleapis.com https://www.gstatic.com https://reliefswarm-5548f.firebaseapp.com; frame-src https://reliefswarm-5548f.firebaseapp.com https://accounts.google.com; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        if urlsplit(self.path).path=='/map':
            if k.lower()=='content-security-policy':
                v="default-src 'self'; script-src 'self' https://unpkg.com; style-src 'self' 'unsafe-inline' https://unpkg.com; img-src 'self' data: https://tile.openstreetmap.org https://unpkg.com; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
            if k.lower()=='referrer-policy': v='strict-origin-when-cross-origin'
        return super().send_header(k,v)
    def handle_request(self,method):
        p=urlsplit(self.path).path
        if method=='GET' and p=='/api/health':
            mode=os.environ.get('RELIEFSWARM_STORE','sqlite')
            try:
                if mode=='firestore':
                    with core.connect() as c:
                        core.read(c)
                self.response(200,{'status':'ok','mode':'training','storage':mode})
            except Exception:
                self.response(503,{'status':'unavailable','mode':'training','storage':mode})
            return
        if method=='GET' and p in ('/auth','/firebase-auth.js'):
            f='auth.html' if p=='/auth' else 'firebase-auth.js'
            self.response(200,(core.BASE/'static'/f).read_bytes(),'text/html; charset=utf-8' if p=='/auth' else 'text/javascript; charset=utf-8')
            return
        if not p.startswith('/api/firebase/'):
            return super().handle_request(method)
        try:
            core.require(method=='POST','Method not allowed.',405)
            d=self.post_data()
            with core.connect() as c: upgrade.rate(c,'firebase:'+self.client_address[0],60,300)
            uid,email,expiry=verify(d.get('idToken'))
            with core.connect() as c:
                link=c.execute('SELECT a.* FROM firebase_links f JOIN accounts a ON a.username=f.username WHERE f.uid=?',(uid,)).fetchone()
                if p=='/api/firebase/me':
                    s,_=core.read(c)
                    own=[{k:o[k] for k in ('id','zone','supply','qty','priority','status','created')} for o in s['orders'] if o.get('source')=='Citizen:'+uid]
                    self.response(200,{'email':email,'role':link['role'] if link and link['enabled'] else 'citizen','linked':bool(link),'partner_enabled':bool(link and link['enabled']),'requests':own});return
                if p=='/api/firebase/request':
                    upgrade.rate(c,'firebase-request:'+uid,20,3600)
                    c.execute('BEGIN IMMEDIATE');s,v=core.read(c);o=core.create(s,d,'Citizen:'+uid)
                    c.execute('UPDATE workspace SET body=?,version=? WHERE id=1',(json.dumps(s),v+1));c.commit()
                    self.response(201,{'id':o['id'],'code':o['tracking'],'status':o['status']});return
                if p=='/api/firebase/link':
                    upgrade.rate(c,'firebase-link:'+uid,5,3600)
                    u=d.get('username');pw=d.get('password')
                    core.require(isinstance(u,str) and len(u)<=40 and isinstance(pw,str) and len(pw)<=128,'Invalid credentials.',401)
                    a=c.execute('SELECT * FROM accounts WHERE username=? AND enabled=1',(u,)).fetchone()
                    calculated=upgrade.digest(pw,a['salt'] if a else '0'*32)
                    core.require(a and hmac.compare_digest(a['digest'],calculated),'Invalid partner credentials.',401)
                    try:
                        c.execute('INSERT INTO firebase_links VALUES(?,?)',(uid,u));c.commit()
                    except sqlite3.IntegrityError:
                        raise core.Problem('Identity or partner already linked. Contact operator.',409) from None
                    self.response(200,{'ok':True});return
                if p=='/api/firebase/partner':
                    core.require(link and link['enabled'],'Approved and linked partner account required.',403)
                    t=secrets.token_urlsafe(32);age=max(0,min(3600,int(expiry-time.time())))
                    core.require(age>0,'Sign in again.',401)
                    c.execute('INSERT INTO partner_sessions VALUES(?,?,?)',(upgrade.tokhash(t),link['username'],time.time()+age));c.commit()
                    self.response(200,{'ok':True},cookie=upgrade.cookie('rs_partner',t,age));return
                raise core.Problem('Not found.',404)
        except core.Problem as e: self.response(e.status,{'error':e.msg})
        except (ValueError,TypeError,KeyError): self.response(400,{'error':'Invalid request.'})
        except Exception: self.response(500,{'error':'Authentication operation failed.'})

import {initializeApp} from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-app.js';
import {getAuth,setPersistence,inMemoryPersistence,signInWithEmailAndPassword,createUserWithEmailAndPassword,sendEmailVerification,sendPasswordResetEmail,GoogleAuthProvider,signInWithPopup,signOut} from 'https://www.gstatic.com/firebasejs/11.10.0/firebase-auth.js';
const auth=getAuth(initializeApp({apiKey:'AIzaSyD28GpsDmsc48aCvL0u_RWGDHpXBxWbw4k',authDomain:'reliefswarm-5548f.firebaseapp.com',projectId:'reliefswarm-5548f',appId:'1:423981604130:web:daaf7bf0f80624697ad97b'}));
const $=id=>document.getElementById(id);
const msg=(s,error=false)=>{$('status').textContent=s;$('status').dataset.error=String(error)};
let registering=false;
function setMode(value){registering=value;$('formTitle').textContent=value?'Create your account':'Welcome back';$('formIntro').textContent=value?'Create a verified citizen account to access ReliefSwarm.':'Sign in to access your ReliefSwarm workspace.';$('submitLogin').textContent=value?'Create account':'Sign in';$('switchPrompt').textContent=value?'Already have an account?':'New to ReliefSwarm?';$('register').textContent=value?'Sign in':'Create an account';$('reset').hidden=value;$('pw').autocomplete=value?'new-password':'current-password';$('pw').minLength=value?8:6;$('pw').placeholder=value?'At least 8 characters':'Enter your password';$('pw').value='';$('pw').type='password';$('togglePw').setAttribute('aria-pressed','false');$('togglePw').setAttribute('aria-label','Show password');msg('');}

async function api(path,data={}){const idToken=await auth.currentUser.getIdToken(true);const r=await fetch('/api/firebase/'+path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-ReliefSwarm':'1'},body:JSON.stringify({...data,idToken})});const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j}
function panels(view){for(const x of ['signin','verify','account'])$(x).hidden=x!==view}
async function refresh(){let user=auth.currentUser;if(!user){panels('signin');return}await user.reload();if(!user.emailVerified){panels('verify');return}const r=await api('me');panels('account');$('who').textContent=r.email;$('role').textContent=r.role;$('linkBox').hidden=r.linked;$('openPartner').hidden=!r.partner_enabled;$('requests').replaceChildren();for(const o of r.requests){let el=document.createElement('p');el.textContent=o.id+' · '+o.zone+' · '+o.qty+' '+o.supply+' · '+o.status;$('requests').append(el)}if(!r.requests.length)$('requests').textContent='No personal requests yet.'}
function bind(id,fn,form=false){$(id)[form?'onsubmit':'onclick']=async e=>{e.preventDefault();const b=form?$(id).querySelector('button[type="submit"]')||$(id).querySelector('button:not([type])'):$(id);b.disabled=true;try{await fn()}catch(e){msg(e.message||'Operation failed',true)}finally{b.disabled=false}}}
try{await setPersistence(auth,inMemoryPersistence);msg('')}catch(e){msg('Authentication initialization failed. Reload.');throw e}
bind('login',async()=>{if(registering){const r=await createUserWithEmailAndPassword(auth,$('email').value,$('pw').value);$('pw').value='';panels('verify');await sendEmailVerification(r.user);msg('Verification email sent.')}else{await signInWithEmailAndPassword(auth,$('email').value,$('pw').value);$('pw').value='';await refresh();msg('Signed in. Verify email if requested.')}},true);
bind('google',async()=>{await signInWithPopup(auth,new GoogleAuthProvider());await refresh();msg('Google sign-in complete.')});
bind('register',async()=>{setMode(!registering)});
bind('togglePw',async()=>{const show=$('pw').type==='password';$('pw').type=show?'text':'password';$('togglePw').setAttribute('aria-pressed',String(show));$('togglePw').setAttribute('aria-label',show?'Hide password':'Show password')});
bind('verifyLogout',async()=>{await signOut(auth);setMode(false);panels('signin');msg('Signed out.')});
bind('reset',async()=>{if(!$('email').reportValidity())return;await sendPasswordResetEmail(auth,$('email').value);msg('If eligible, password reset instructions will be sent.')});
bind('resend',async()=>{await sendEmailVerification(auth.currentUser);msg('Verification email requested.')});
bind('checked',async()=>{await refresh();msg(auth.currentUser.emailVerified?'Email verified.':'Email not verified yet.')});
bind('logout',async()=>{await signOut(auth);setMode(false);panels('signin');$('requests').replaceChildren();msg('Signed out.')});
bind('refresh',refresh);
bind('link',async()=>{await api('link',{username:$('username').value,password:$('partnerpw').value});$('partnerpw').value='';await refresh();msg('Partner account linked.')},true);
bind('openPartner',async()=>{await api('partner');await signOut(auth);location.assign('/partners')});
bind('request',async()=>{const r=await api('request',{zone:$('zone').value,supply:$('supply').value,qty:Number($('qty').value),priority:$('priority').value,note:''});await refresh();msg('Request saved. Private tracking code: '+r.code)},true);

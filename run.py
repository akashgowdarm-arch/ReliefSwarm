import argparse, os, threading
from http.server import ThreadingHTTPServer
import server, upgrade, firebase_bridge
class BoundedServer(ThreadingHTTPServer):
    daemon_threads=True
    slots=threading.BoundedSemaphore(24)
    def process_request(self,request,address):
        if not self.slots.acquire(False): self.shutdown_request(request);return
        try: super().process_request(request,address)
        except BaseException: self.slots.release();raise
    def process_request_thread(self,request,address):
        try: super().process_request_thread(request,address)
        finally: self.slots.release()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=int(os.environ.get('PORT','8000')));args=p.parse_args()
    if upgrade.PROD:
        if not os.environ.get('RELIEFSWARM_PASSWORD') or len(server.PASSWORD)<16 or not upgrade.ORIGIN.startswith('https://') or not os.environ.get('RELIEFSWARM_DB'): raise SystemExit('Hosted mode requires a strong RELIEFSWARM_PASSWORD, HTTPS PUBLIC_ORIGIN and persistent RELIEFSWARM_DB path.')
    if os.environ.get('RELIEFSWARM_STORE')=='firestore':
        from check_firestore import main as firestore_preflight
        firestore_preflight()
    firebase_bridge.init()
    print("Storage mode: "+os.environ.get('RELIEFSWARM_STORE','sqlite'),flush=True)
    print('ReliefSwarm training pilot — not a real emergency dispatch service.',flush=True)
    if not upgrade.PROD: print(f'http://127.0.0.1:{args.port}\nOperator password: {server.PASSWORD}',flush=True)
    BoundedServer(('0.0.0.0' if upgrade.PROD else '127.0.0.1',args.port),firebase_bridge.Handler).serve_forever()

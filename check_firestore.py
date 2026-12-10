"""Run inside Render after dependency installation. Never prints credential contents."""
import secrets
from cloud_store import client

def main():
    db=client()
    ref=db.collection("reliefswarm_meta").document("probe-"+secrets.token_hex(12))
    marker=secrets.token_hex(16)
    try:
        ref.create({"marker":marker},timeout=10)
        if ref.get(timeout=10).to_dict().get("marker") != marker:
            raise RuntimeError("Probe read did not match.")
    finally:
        ref.delete(timeout=10)
    print("Firestore read/write/delete preflight: PASS",flush=True)

if __name__=="__main__":
    main()

"""Bounded, transactional Firestore persistence bridge for the training pilot.
SQLite remains an in-memory SQL execution engine; Firestore is authoritative.
Not a scalable native Firestore schema. Do not use for real emergency records.
"""
import os
import sqlite3
import threading
import zlib
from pathlib import Path

PROJECT = "reliefswarm-5548f"
KEY_PATH = "/etc/secrets/firebase-service-account.json"
MAX_RAW = 8 * 1024 * 1024
MAX_PACKED = 700 * 1024
_LOCK = threading.RLock()
_BACKEND = None

def fail(message, status=503):
    from server import Problem
    return Problem(message, status)

def client():
    from google.cloud import firestore
    from google.oauth2 import service_account
    path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", KEY_PATH)
    credentials = service_account.Credentials.from_service_account_file(path)
    if credentials.project_id != PROJECT:
        raise fail("Wrong Firestore credential project.")
    return firestore.Client(project=PROJECT, database="(default)", credentials=credentials)

class FirestoreBackend:
    def __init__(self):
        self.db = client()
        self.ref = self.db.collection("reliefswarm_pilot").document("state")
    def read(self):
        snap = self.ref.get(timeout=10)
        if not snap.exists:
            return None, None
        d = snap.to_dict()
        if d.get("format") != 1 or type(d.get("revision")) is not int or not isinstance(d.get("payload"), bytes):
            raise fail("Unknown cloud storage format. No overwrite attempted.")
        return d["revision"], d["payload"]
    def save(self, expected, payload):
        from google.cloud import firestore
        @firestore.transactional
        def update(tx):
            snap = self.ref.get(transaction=tx, timeout=10)
            current = snap.to_dict() if snap.exists else None
            actual = current.get("revision") if current is not None else None
            if actual != expected or (current is not None and current.get("format") != 1):
                raise fail("Cloud state changed. Refresh and retry.", 409)
            revision = 1 if expected is None else expected + 1
            tx.set(self.ref, {"format":1,"revision":revision,"payload":payload,"updated_at":firestore.SERVER_TIMESTAMP})
            return revision
        return update(self.db.transaction(max_attempts=3))

def dump(db):
    raw = "\n".join(db.iterdump()).encode("utf-8")
    if len(raw) > MAX_RAW:
        raise fail("Pilot database capacity reached. Contact operator.")
    return raw

def pack(raw):
    payload = zlib.compress(raw, 6)
    if len(payload) > MAX_PACKED:
        raise fail("Pilot database capacity reached. Contact operator.")
    return payload

def restore(payload):
    if len(payload) > MAX_PACKED:
        raise fail("Cloud snapshot exceeds pilot capacity.")
    decoder = zlib.decompressobj()
    raw = decoder.decompress(payload, MAX_RAW + 1)
    if len(raw) > MAX_RAW or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise fail("Cloud snapshot is invalid or too large.")
    return raw

class Connection:
    def __init__(self, backend, local_path):
        self.backend = backend
        self.closed = False
        self.db = None
        self.aborted = False
        _LOCK.acquire()
        try:
            self.revision, payload = backend.read()
            self.db = sqlite3.connect(":memory:", timeout=10)
            self.db.row_factory = sqlite3.Row
            if payload is not None:
                self.db.executescript(restore(payload).decode("utf-8"))
            elif os.environ.get("RELIEFSWARM_ALLOW_BOOTSTRAP") == "1":
                # A local database can be imported only if still present in this instance.
                p = Path(local_path)
                if p.is_file():
                    source = sqlite3.connect(p.resolve().as_uri()+"?mode=ro", uri=True)
                    try:
                        source.backup(self.db)
                    finally:
                        source.close()
            else:
                raise fail("Cloud state missing. Bootstrap must be explicitly enabled.")
            self.baseline = dump(self.db)
        except Exception:
            self.close()
            raise
    def execute(self, *args, **kwargs):
        return self.db.execute(*args, **kwargs)
    def executescript(self, *args, **kwargs):
        return self.db.executescript(*args, **kwargs)
    def commit(self):
        if self.aborted:
            raise fail("Cloud commit failed. Retry operation.")
        self.db.commit()
        raw = dump(self.db)
        if self.revision is not None and raw == self.baseline:
            return
        try:
            self.revision = self.backend.save(self.revision, pack(raw))
            self.baseline = raw
        except Exception:
            self.aborted = True
            raise
    def rollback(self):
        self.db.rollback()
    def close(self):
        if not self.closed:
            self.closed = True
            try:
                if self.db is not None:
                    self.db.close()
            finally:
                _LOCK.release()
    def __enter__(self):
        return self
    def __exit__(self, kind, value, tb):
        try:
            if kind is None:
                self.commit()
            else:
                self.rollback()
        finally:
            self.close()
        return False

def connect(local_path):
    global _BACKEND
    try:
        with _LOCK:
            if _BACKEND is None:
                _BACKEND = FirestoreBackend()
        return Connection(_BACKEND, local_path)
    except Exception as exc:
        from server import Problem
        if isinstance(exc, Problem):
            raise
        raise fail("Firestore unavailable. No local fallback is permitted.") from None

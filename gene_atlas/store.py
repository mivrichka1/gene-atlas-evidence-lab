import json
import sqlite3
import time
import uuid
from .settings import RUNTIME
from .safety import clean

class Store:
    def __init__(self):
        self.path=RUNTIME/'atlas.sqlite'
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT,created REAL)')
            db.execute('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,chat_id TEXT,data TEXT)')
    def db(self):return sqlite3.connect(self.path,timeout=10)
    def create_chat(self,title='Новый диалог'):
        value={'id':uuid.uuid4().hex,'title':title,'created':time.time()}
        with self.db() as db:db.execute('INSERT INTO chats VALUES(:id,:title,:created)',value)
        return value
    def chats(self):
        with self.db() as db:return [dict(zip(('id','title','created'),r)) for r in db.execute('SELECT * FROM chats ORDER BY created DESC')]
    def save(self,run):
        with self.db() as db:db.execute('INSERT INTO runs VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(run.id,run.chat_id,json.dumps(clean(run.public()),ensure_ascii=False)))
    def get(self,run_id):
        with self.db() as db:row=db.execute('SELECT data FROM runs WHERE id=?',(run_id,)).fetchone()
        return clean(json.loads(row[0])) if row else None
    def history(self,chat_id):
        with self.db() as db:rows=db.execute('SELECT data FROM runs WHERE chat_id=? ORDER BY rowid',(chat_id,)).fetchall()
        return sorted([clean(json.loads(r[0])) for r in rows],key=lambda r:(r.get('created_at',0),r['id']))

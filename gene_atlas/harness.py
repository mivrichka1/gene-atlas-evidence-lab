"""Only this gate may invoke registered tools, including manual UI calls."""
import asyncio
import hashlib
import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator
from .settings import ROOT, RUNTIME
from .safety import Stop, clean, guard_text

@dataclass
class Run:
    chat_id: str
    question: str
    harness: object = field(repr=False)
    id: str = field(default_factory=lambda:uuid.uuid4().hex)
    status: str = 'running'
    step: int = 0
    seq: int = 0
    max_steps: int = 60
    llm_calls: int = 0
    active_seconds: float = 0
    pending: dict | None = None
    grant: str | None = None
    stop_reason: str | None = None
    detail: str = ''
    agent: str = 'harness'
    found: list = field(default_factory=list)
    selected: list = field(default_factory=list)
    cards: list = field(default_factory=list)
    answer: list = field(default_factory=list)
    plan: dict = field(default_factory=dict)
    outputs: dict = field(default_factory=dict)
    completed_actions: list = field(default_factory=list)
    snapshot: str = ''
    created_at: float = field(default_factory=time.time)

    def public(self):
        return {k:v for k,v in vars(self).items() if k not in ('harness','grant')}

class Harness:
    def __init__(self, trace_dir=None):
        self.trace_dir=Path(trace_dir or RUNTIME/'traces'); self.trace_dir.mkdir(parents=True,exist_ok=True)
        self.registry={}
        self.permissions=yaml.safe_load((ROOT/'config/permissions.yaml').read_text())
        self.limits=yaml.safe_load((ROOT/'config/limits.yaml').read_text())

    def register(self,name,schema,execute,permission=None,external=False,source='local'):
        Draft202012Validator.check_schema(schema)
        self.registry[name]={'name':name,'schema':schema,'execute':execute,'permission':permission or self.permissions['tools'].get(name,self.permissions['default']),'external':external,'source':source}

    def log(self,run,event,tool=None,arguments=None,result=None,**extra):
        run.seq+=1
        row=clean({'run_id':run.id,'seq':run.seq,'step':run.step,'timestamp':time.time(),'agent':run.agent,'event_type':event,'tool':tool,'arguments':arguments,'result':result,'status':run.status,'stop_reason':run.stop_reason,'corpus_snapshot_id':run.snapshot,**extra})
        with (self.trace_dir/f'{run.id}.jsonl').open('a') as f:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')
        return row

    def budget(self,run):
        if run.status in ('stopped','failed','completed'):
            raise Stop('terminal_run','Запуск завершён; создайте новый.')
        if run.step>=run.max_steps:
            raise Stop('step_limit','Достигнут лимит шагов.')
        if run.active_seconds>=self.limits['active_seconds']:
            raise Stop('time_limit','Достигнут лимит активного времени.')

    def begin(self,run):
        self.budget(run)
        run.step+=1

    async def call(self,run,name,args):
        self.budget(run)
        tool=self.registry.get(name)
        if tool is None:
            raise Stop('unknown_tool','Неизвестный инструмент отклонён.')
        errors=list(Draft202012Validator(tool['schema']).iter_errors(args))
        if errors:
            raise Stop('invalid_arguments','Аргументы не соответствуют строгой схеме.')
        # Never persist raw personal data in tool arguments.
        guard_text(args)
        policy=tool['permission']
        signature=hashlib.sha256(json.dumps([run.id,name,args],sort_keys=True).encode()).hexdigest()
        if policy=='deny':
            raise Stop('permission_denied','Инструмент запрещён политикой.')
        if policy=='ask' and run.grant!=signature:
            run.status='waiting_approval'
            run.pending={'tool':name,'arguments':args,'source':tool['source'],'expires_at':time.time()+self.limits['approval_seconds'],'signature':signature}
            self.log(run,'permission',name,args,permission='ask')
            return None
        self.begin(run)
        run.grant=None; run.pending=None; run.status='running'
        started=time.monotonic()
        try:
            remaining=self.limits['active_seconds']-run.active_seconds
            async with asyncio.timeout(min(self.limits['tool_seconds'],remaining)):
                value=await tool['execute'](args)
            if tool['external']:
                guard_text(value)
                self.log(run,'external_text_guard',name,result={'passed':True})
            self.log(run,'tool',name,args,value,permission=policy,duration_ms=round((time.monotonic()-started)*1000))
            return value
        except Stop as exc:
            self.log(run,'rejected',name,result={'reason':exc.reason})
            raise
        except TimeoutError:
            self.log(run,'tool_error',name,args,result={'error':'Истекло время выполнения инструмента.','error_type':'TimeoutError'})
            raise Stop('tool_timeout',f'Истекло время выполнения {name}.') from None
        except Exception as exc:
            self.log(run,'tool_error',name,args,result={'error':'Вызов инструмента не завершён; сырые исключения скрыты.','error_type':type(exc).__name__})
            raise Stop('tool_error',f'Не удалось выполнить {name}. Проверьте доступность источника.') from None
        finally:
            run.active_seconds+=time.monotonic()-started

    def approve(self,run,allow):
        if run.status!='waiting_approval' or not run.pending:
            raise Stop('invalid_approval','Нет ожидающего действия.')
        if time.time()>run.pending['expires_at']:
            raise Stop('approval_expired','Разрешение устарело; создайте новый запрос.')
        if not allow:
            raise Stop('permission_denied','Пользователь отклонил действие.')
        run.grant=run.pending['signature'];run.status='running'
        self.log(run,'approval',run.pending['tool'],permission='allow_once')

    def stop(self,run,exc):
        run.status='stopped';run.stop_reason=exc.reason;run.detail=exc.detail;run.answer=[]
        self.log(run,'stop',result={'reason':exc.reason,'detail':exc.detail,'component':run.agent})

    def trace(self,run_id):
        p=self.trace_dir/f'{run_id}.jsonl'
        return [clean(json.loads(line)) for line in p.read_text().splitlines()] if p.exists() else []

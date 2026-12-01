from pydantic import BaseModel, Field, ConfigDict
from typing import Literal
import csv, io, json, hashlib, sqlite3, urllib.request, os
from opentelemetry import trace
tracer=trace.get_tracer(__name__)
class Item(BaseModel):
    model_config=ConfigDict(extra='forbid')
    sku:str=Field(min_length=1)
    stock:int=Field(ge=0)
    demand:int=Field(ge=0)
    surplus:int=Field(ge=0)
    unit_cents:int=Field(gt=0)
    supplier:str=Field(min_length=1)
class Order(BaseModel):
    model_config=ConfigDict(extra='forbid')
    sku:str
    kind:Literal['PO','TO']
    quantity:int=Field(gt=0)
    source:str
    cost_cents:int=Field(ge=0)
class Plan(BaseModel):
    orders:list[Order]
def ingest(raw):
    rows=[]
    for row in csv.DictReader(io.StringIO(raw)):
        if not any(row.values()): continue
        rows.append(Item.model_validate({k.strip().lower():v.strip() for k,v in row.items() if k and v is not None}))
    if len({r.sku for r in rows})!=len(rows): raise ValueError('duplicate SKU')
    return rows
def baseline(items, blocked=()):
    orders=[]
    for i in items:
        need=max(0,i.demand-i.stock); transfer=min(need,i.surplus)
        if transfer: orders.append(Order(sku=i.sku,kind='TO',quantity=transfer,source='warehouse',cost_cents=0))
        if need>transfer and i.supplier not in blocked:
            orders.append(Order(sku=i.sku,kind='PO',quantity=need-transfer,source=i.supplier,cost_cents=(need-transfer)*i.unit_cents))
    return Plan(orders=orders)
def validate(items, plan, blocked=()):
    lookup={i.sku:i for i in items}; totals={}; transfers={}
    for o in plan.orders:
        i=lookup.get(o.sku)
        if i is None: raise ValueError('unknown SKU')
        totals[o.sku]=totals.get(o.sku,0)+o.quantity
        if totals[o.sku]>max(0,i.demand-i.stock): raise ValueError('over-order')
        if o.kind=='TO':
            transfers[o.sku]=transfers.get(o.sku,0)+o.quantity
            if transfers[o.sku]>i.surplus or o.source!='warehouse' or o.cost_cents!=0: raise ValueError('invalid transfer')
        elif o.source!=i.supplier or o.source in blocked or o.cost_cents!=o.quantity*i.unit_cents: raise ValueError('invalid purchase')
    return sum(o.cost_cents for o in plan.orders)
def route(items, blocked, providers):
    errors=[]
    for name, provider in providers:
        with tracer.start_as_current_span('model.plan') as span:
            span.set_attribute('provider',name)
            try:
                raw=provider(items,blocked); plan=Plan.model_validate_json(raw); validate(items,plan,blocked); return plan,name
            except Exception as e: errors.append(type(e).__name__); span.set_attribute('failure',type(e).__name__)
    return baseline(items,blocked),'deterministic'
def provider(name,url,model,key):
    def call(items,blocked):
        prompt='Return only JSON matching this schema. Propose orders; no external actions. '+json.dumps({'schema':Plan.model_json_schema(),'inventory':[i.model_dump() for i in items],'blocked':list(blocked)})
        anthropic=name=='anthropic'
        body={'model':model,'messages':[{'role':'user','content':prompt}],'max_tokens':2048}
        headers={'Content-Type':'application/json'}
        if anthropic: headers.update({'x-api-key':key,'anthropic-version':'2023-06-01'})
        else: headers['Authorization']='Bearer '+key
        with urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(body).encode(),headers=headers),timeout=20) as response: result=json.load(response)
        return result['content'][0]['text'] if anthropic else result['choices'][0]['message']['content']
    return call
def configured():
    return [(n,provider(n,os.environ[n.upper()+'_URL'],os.environ[n.upper()+'_MODEL'],os.getenv(n.upper()+'_KEY',''))) for n in ('anthropic','deepseek','vllm') if os.getenv(n.upper()+'_URL') and os.getenv(n.upper()+'_MODEL')]
def workflow(items,blocked=(),providers=(),limit=100000):
    with tracer.start_as_current_span('workflow'):
        plan,source=route(items,blocked,providers); cost=validate(items,plan,blocked)
        payload=plan.model_dump_json(); digest=hashlib.sha256(payload.encode()).hexdigest()
        return {'plan':plan.model_dump(),'digest':digest,'source':source,'cost_cents':cost,'status':'PENDING_APPROVAL' if cost>=limit else 'VALIDATED'}
def persist(db, result):
    # Local ledger only: never sends an external order.
    db.execute('CREATE TABLE IF NOT EXISTS plans (digest TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    db.execute('INSERT OR IGNORE INTO plans VALUES (?,?)',(result['digest'],json.dumps(result))); db.commit()
def graph():
    from langgraph.graph import StateGraph, START, END
    from typing import TypedDict
    class State(TypedDict):
        items:list; blocked:list; result:dict
    g=StateGraph(State)
    g.add_node('plan_and_validate',lambda s:{'result':workflow(s['items'],s['blocked'],configured())})
    g.add_edge(START,'plan_and_validate'); g.add_edge('plan_and_validate',END)
    return g.compile()
if __name__=='__main__':
    import sys
    result=workflow(ingest(open(sys.argv[1]).read()),providers=configured()); persist(sqlite3.connect('orders.db'),result); print(json.dumps(result,indent=2))

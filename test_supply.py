import pytest, sqlite3
from supply import *
@pytest.fixture
def items(): return [Item(sku='A',stock=2,demand=12,surplus=4,unit_cents=200,supplier='S')]
def test_plan(items):
    p=baseline(items); assert [o.quantity for o in p.orders]==[4,6]; assert validate(items,p)==1200
def test_blocked(items): assert len(baseline(items,['S']).orders)==1
def test_overorder(items):
    p=baseline(items); p.orders[0].quantity=11
    with pytest.raises(ValueError): validate(items,p)
def test_wrong_cost(items):
    p=baseline(items); p.orders[1].cost_cents=1
    with pytest.raises(ValueError): validate(items,p)
def test_fallback(items): assert workflow(items,providers=[('bad',lambda *_:'not json')])['source']=='deterministic'
def test_approval(items): assert workflow(items,limit=100)['status']=='PENDING_APPROVAL'
def test_ledger(items):
    db=sqlite3.connect(':memory:'); r=workflow(items); persist(db,r); persist(db,r); assert db.execute('select count(*) from plans').fetchone()[0]==1
def test_duplicate():
    with pytest.raises(ValueError): ingest('sku,stock,demand,surplus,unit_cents,supplier\nA,0,1,0,1,S\nA,0,1,0,1,S')
def test_valid_provider(items): assert workflow(items,providers=[('mock',lambda *_:baseline(items).model_dump_json())])['source']=='mock'

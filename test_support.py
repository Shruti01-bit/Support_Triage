import json
import pytest
import db, support

@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "test.db"))
    db.init()

def refund(order_id, customer="asha"):
    def fake(system, user, json_mode=False):
        if system == support.ROUTER:
            return json.dumps({"route": "billing", "confidence": 0.9, "angry": False})
        return json.dumps({"action": "refund", "order_id": order_id})
    return support.handle("refund", customer, call=fake)

def test_refund_once():
    assert "created" in refund("A101")["reply"]
    assert "already" in refund("A101")["reply"]

def test_large_refund_opens_ticket():
    assert "ticket number is 1" in refund("A102")["reply"]

def test_old_order():
    assert "past" in refund("A103")["reply"]

def test_other_customers_order():
    assert "can't find" in refund("A101", "ravi")["reply"]

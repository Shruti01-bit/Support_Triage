import json
import pytest
import db, support

@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "test.db"))
    db.init()

def router(*routes):
    def call(system, user, json_mode=False):
        if json_mode:
            return json.dumps({"routes": list(routes), "confidence": 0.9, "angry": False})
        return "Check the cable."
    return call

def model(name, **args):
    """A fake agent that uses one tool, then answers."""
    def step(messages):
        if messages[-1]["role"] == "tool":
            return {"role": "assistant", "content": messages[-1]["content"]}
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
    return step

def refund(order_id, customer="asha"):
    return support.handle("refund", customer, call=router("billing"),
                          chat_step=model("request_refund", order_id=order_id))

def test_refund_once():
    assert "created" in refund("A101")["reply"]
    assert "already" in refund("A101")["reply"]

def test_rules():
    assert "waiting for staff approval" in refund("A102")["reply"]
    assert "past" in refund("A103")["reply"]
    assert "can't find" in refund("A101", "ravi")["reply"]

def test_mixed_request_uses_two_agents():
    r = support.handle("no signal, refund A101", call=router("technical", "billing"),
                       chat_step=model("request_refund", order_id="A101"))
    assert r["agent"] == "technical + billing"
    assert "cable" in r["reply"] and "created" in r["reply"]

def test_wrong_order_id():
    r = support.handle("a2o2", call=router("billing"), chat_step=model("get_order"))
    assert "not a valid" in r["reply"]

def test_ok_does_not_open_ticket():
    r = support.handle("OK", call=router("chat"))
    assert r["agent"] == "chat" and db.all_rows("tickets") == []

def test_accounts_are_private():
    assert db.register("meena", "secret1")
    assert not db.register("meena", "other12")
    assert db.check_login("meena", "secret1")
    assert not db.check_login("meena", "wrong12")
    db.save_message("meena", "user", "hi")
    assert db.get_messages("ravi") == []

def test_staff_approval():
    refund("A102")
    assert db.decide_refund("A102", True)
    assert not db.decide_refund("A102", False)  # cannot be changed twice
    assert db.refund_status("A102") == "approved"
    assert "approved" in db.get_messages("asha")[-1]["text"]

def test_ticket_reply():
    ticket = db.add_ticket("asha", "change my address", "needs a person")
    assert db.reply_ticket(ticket, "Done.")
    assert not db.reply_ticket(ticket, "Again")
    assert db.open_tickets() == []
    assert "Done." in db.get_messages("asha")[-1]["text"]

def test_requests_are_logged():
    support.handle("hi", call=router("chat"))
    log = db.recent_logs()[0]
    assert log["agents"] == "chat" and log["error"] == ""

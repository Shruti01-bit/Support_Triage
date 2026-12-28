"""Customer support triage: a router sends each message to a specialist agent."""
import json, os, re
from openai import OpenAI
import db

MODEL = os.getenv("MODEL", "openai/gpt-oss-20b")
REFUND_LIMIT, RETURN_DAYS = 5000, 7

db.init()

HELP = """Headphones not pairing: hold the power button 5 seconds until the light blinks, then pair again.
Monitor shows no signal: check the cable and select the correct input source.
Keyboard or mouse not responding: replace the batteries and reconnect the USB receiver.
App login problem: use 'Forgot password' on the login page."""

ROUTER = """Classify the customer's message. Reply with JSON only:
{"route": "billing|technical|human", "confidence": 0 to 1, "angry": true or false}
billing: orders, delivery, payments, refunds. technical: product or app problems.
human: asks for a person, legal or safety issues, or anything else."""

BILLING = """Read the billing message. Reply with JSON only:
{"action": "status" or "refund" or "other", "order_id": "such as A101, or empty"}"""

TECH = f"""You are a technical support agent. Answer only from these notes:
{HELP}
If the notes do not cover the problem, reply with exactly: ESCALATE"""

_client = None

def llm(system, user, json_mode=False):
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["GROQ_API_KEY"],
                         base_url="https://api.groq.com/openai/v1", max_retries=5)
    extra = {"response_format": {"type": "json_object"}} if json_mode else {}
    r = _client.chat.completions.create(
        model=MODEL, max_tokens=1500,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}], **extra)
    return r.choices[0].message.content.strip()

def handoff(reason):
    return {"agent": "human", "reply": f"I'm passing this to our support team ({reason})."}

def billing(message, customer, call):
    req = json.loads(call(BILLING, message, json_mode=True))
    if req.get("action") not in ("status", "refund"):
        return handoff("billing question needs a person")
    order_id = str(req.get("order_id", "")).upper()
    if not re.fullmatch(r"A\d{3}", order_id):
        return {"agent": "billing", "reply": "Please send your request again with the order ID, such as A101."}
    order = db.get_order(order_id, customer)
    if not order:
        return {"agent": "billing", "reply": "I can't find that order on your account."}
    name = f"{order['item']} ({order_id})"
    if req["action"] == "status":
        return {"agent": "billing", "reply": f"Your {name} is {order['status']}."}
    # Refund rules live in code, so a prompt cannot override them
    if order["status"] != "delivered":
        return handoff("order not yet delivered")
    if order["days_ago"] > RETURN_DAYS:
        return {"agent": "billing", "reply": f"{name} is past the {RETURN_DAYS}-day return window."}
    if order["amount"] > REFUND_LIMIT:
        return handoff("refund needs manager approval")
    if not db.add_refund(order_id, order["amount"]):
        return {"agent": "billing", "reply": f"A refund for {name} was already requested."}
    return {"agent": "billing", "reply": f"Refund request created for {name}: Rs {order['amount']}."}

def handle(message, customer="asha", call=llm):
    route = json.loads(call(ROUTER, message, json_mode=True))
    if route.get("angry"):
        result = handoff("you sound upset and deserve a person")
    elif route.get("confidence", 0) < 0.6:
        result = handoff("I'm not sure how to help")
    elif route.get("route") == "billing":
        result = billing(message, customer, call)
    elif route.get("route") == "technical":
        answer = call(TECH, message)
        result = handoff("no help article found") if "ESCALATE" in answer else {"agent": "technical", "reply": answer}
    else:
        result = handoff("this needs a person")
    if result["agent"] == "human":
        ticket = db.add_ticket(customer, message, result["reply"])
        result["reply"] += f" Your ticket number is {ticket}."
    return {**result, "route": route}

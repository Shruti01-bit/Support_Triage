"""Multi-agent support: a supervisor routes each message to one or more specialists."""
import json, operator, os, re, time, uuid
from typing import Annotated, TypedDict
from openai import OpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
import db

MODEL = os.getenv("MODEL", "openai/gpt-oss-20b")
REFUND_LIMIT, RETURN_DAYS = 5000, 7
db.init()

HELP = """Headphones not pairing: hold the power button 5 seconds until the light blinks, then pair again.
Monitor shows no signal: check the cable and select the correct input source.
Keyboard or mouse not responding: replace the batteries and reconnect the USB receiver.
App login problem: use 'Forgot password' on the login page."""

ROUTER = """You are a support supervisor. Reply with JSON only:
{"routes": ["chat", "billing", "technical" or "human"], "confidence": 0 to 1, "angry": true or false}
billing: orders, delivery, payments, refunds. technical: product or app problems.
chat: greetings, thanks, 'ok', small talk, general questions, or unclear messages.
human: only if they ask for a person, or for legal, safety, fraud or account security issues.
List every route the latest message needs, for example ["technical", "billing"]."""

BILLING = """You are a billing agent. Use the tools to get facts and never guess.
You can only list orders, check one order, request a refund or escalate. Never offer anything else.
Amounts are in Indian rupees; copy them exactly. Reply in plain lines, no tables.
Call request_refund only if the customer asked for a refund.
If you need an order ID, ask for it or call list_my_orders.
Call escalate if the tools cannot solve it. Reply briefly, about billing only."""

CHAT = """You are a friendly store support assistant. Reply naturally and briefly, using the earlier chat.
You may answer general questions from general knowledge. If a message is unclear, ask what they need.
You can help with orders, refunds and product problems. Never invent store policies, prices or order details,
and never offer actions you cannot do."""

TECH = f"""You are a technical support agent. Answer only the technical part, only from these notes:
{HELP}
If the notes do not cover the problem, reply with exactly: ESCALATE"""

def tool(name, description, arg=None):
    params = {"type": "object", "properties": {arg: {"type": "string"}} if arg else {},
              "required": [arg] if arg else []}
    return {"type": "function", "function": {"name": name, "description": description, "parameters": params}}

TOOLS = [tool("list_my_orders", "List this customer's orders"),
         tool("get_order", "Get one order", "order_id"),
         tool("request_refund", "Request a refund for one order", "order_id"),
         tool("escalate", "Hand over to a human", "reason")]

_client = None

def client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.environ["GROQ_API_KEY"],
                         base_url="https://api.groq.com/openai/v1", max_retries=5)
    return _client

def llm(system, user, json_mode=False):
    extra = {"response_format": {"type": "json_object"}} if json_mode else {}
    r = client().chat.completions.create(
        model=MODEL, max_tokens=1500,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **extra)
    return r.choices[0].message.content.strip()

def chat(messages):
    """One step of a tool-using agent."""
    m = client().chat.completions.create(
        model=MODEL, max_tokens=1500, messages=messages, tools=TOOLS).choices[0].message
    reply = {"role": "assistant", "content": m.content or ""}
    if m.tool_calls:
        reply["tool_calls"] = [c.model_dump() for c in m.tool_calls]
    return reply

def show(order):
    return {**dict(order), "amount": f"Rs {order['amount']}",
            "refund_status": db.refund_status(order["id"]) or "none"}

def run_tool(name, args, customer):
    """The customer comes from the app, never from the model. Refund rules live here."""
    if name == "list_my_orders":
        return [show(o) for o in db.all_rows("orders") if o["customer"] == customer]
    order_id = str(args.get("order_id", "")).upper()
    order = db.get_order(order_id, customer)
    if not order:
        return f"I can't find order {order_id} on your account. Please check the ID."
    if name == "get_order":
        return show(order)
    label = f"{order['item']} ({order_id})"
    if order["status"] != "delivered":
        return f"{label} has not been delivered yet, so it can't be refunded now."
    if order["days_ago"] > RETURN_DAYS:
        return f"{label} is past the {RETURN_DAYS}-day return window."
    status = db.refund_status(order_id)
    if status:
        return f"A refund for {label} was already requested. Status: {status}."
    status = "pending" if order["amount"] > REFUND_LIMIT else "approved"
    db.add_refund(order_id, order["amount"], status)
    if status == "pending":
        return f"Your refund for {label} is waiting for staff approval."
    return f"Refund request created and approved for {label}: Rs {order['amount']}."

def bad_order_id(message):
    words = message.strip(" .!?").split()
    for i, word in enumerate(words):
        if len(words) == 1 or (i and words[i - 1].lower() == "order"):
            word = word.strip(" .,!?#")
            if any(c.isdigit() for c in word) and not re.fullmatch(r"[Aa]\d{3}", word):
                return f"'{word}' is not a valid order ID. Use A followed by 3 digits, such as A101."

def billing_agent(context, customer, chat_step):
    messages = [{"role": "system", "content": BILLING}, {"role": "user", "content": context}]
    used, refunds, escalate = [], [], False
    for _ in range(5):
        reply = chat_step(messages)
        messages.append(reply)
        if not reply.get("tool_calls"):
            # refund outcomes are worded by code, so the model cannot misstate them
            return {"reply": " ".join(refunds) or reply["content"], "human": escalate, "tools": used}
        for c in reply["tool_calls"]:
            name = c["function"]["name"]
            used.append(name)
            if name == "escalate":
                escalate, out = True, "Escalated. Tell the customer you cannot do this yourself."
            elif name in ("list_my_orders", "get_order", "request_refund"):
                out = run_tool(name, json.loads(c["function"]["arguments"] or "{}"), customer)
                if name == "request_refund":
                    refunds.append(out)
            else:
                out = "Unknown tool."
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(out)})
    return {"reply": "I couldn't complete this.", "human": True, "tools": used}

class State(TypedDict):
    message: str
    customer: str
    history: Annotated[list, operator.add]
    route: dict
    result: dict

def context(state):
    past = "\n".join(state.get("history", [])[-6:])
    return f"Earlier chat:\n{past}\n\nLatest message: {state['message']}"

def router_node(state, config):
    text = config["configurable"]["call"](ROUTER, context(state), json_mode=True)
    return {"route": json.loads(text)}

def specialists_node(state, config):
    cfg, route = config["configurable"], state["route"]
    routes = route.get("routes") or ["chat"]
    if route.get("angry"):
        routes = ["human"]
    elif route.get("confidence", 0) < 0.6:
        routes = ["chat"]
    agents, replies, tools, human = [], [], [], False
    for name in dict.fromkeys(routes):
        if name == "chat":
            replies.append(cfg["call"](CHAT, context(state)))
        elif name == "technical":
            answer = cfg["call"](TECH, context(state))
            if "ESCALATE" in answer:
                human = True
            else:
                replies.append(answer)
        elif name == "billing":
            wrong = bad_order_id(state["message"])
            out = {"reply": wrong, "human": False, "tools": []} if wrong else \
                billing_agent(context(state), state["customer"], cfg["chat"])
            replies.append(out["reply"])
            tools += out["tools"]
            human = human or out["human"]
        else:
            name, human = "human", True
        agents.append(name)
    if human:
        ticket = db.add_ticket(state["customer"], state["message"], "needs a person")
        replies.append(f"I've passed this to our support team. Your ticket number is {ticket}.")
    reply = "\n\n".join(r for r in replies if r)
    return {"result": {"agent": " + ".join(agents), "reply": reply, "tools": tools},
            "history": [f"Customer: {state['message']}", f"Support: {reply}"]}

builder = StateGraph(State)
builder.add_node("router", router_node)
builder.add_node("specialists", specialists_node)
builder.add_edge(START, "router")
builder.add_edge("router", "specialists")
builder.add_edge("specialists", END)
graph = builder.compile(checkpointer=InMemorySaver())

def run_graph(message, customer="asha", call=llm, chat_id=None, chat_step=chat):
    config = {"configurable": {"thread_id": f"{customer}:{chat_id or uuid.uuid4()}",
                               "call": call, "chat": chat_step}}
    state = graph.invoke({"message": message, "customer": customer}, config)
    return {**state["result"], "route": state["route"]}

def handle(message, customer="asha", call=llm, chat_id=None, chat_step=chat):
    """Runs the agents and logs what happened. Message text is not logged."""
    start = time.time()
    try:
        result = run_graph(message, customer, call, chat_id, chat_step)
    except Exception as e:
        db.add_log("", "", time.time() - start, type(e).__name__)
        raise
    db.add_log(result["agent"], ", ".join(result["tools"]), time.time() - start, "")
    return result

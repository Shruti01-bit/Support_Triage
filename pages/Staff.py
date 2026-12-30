import os, re
import streamlit as st
import db

db.init()
st.title("Staff")
password = os.getenv("STAFF_PASSWORD")
if not password:
    st.error("Set STAFF_PASSWORD to use this page.")
    st.stop()
if st.text_input("Password", type="password") != password:
    st.stop()

st.subheader("Refunds waiting for approval")
pending = db.pending_refunds()
if not pending:
    st.caption("Nothing to approve.")
for r in pending:
    st.write(f"{r['order_id']}: {r['item']}, Rs {r['amount']}, customer {r['customer']}")
    yes, no = st.columns(2)
    if yes.button("Approve", key=f"yes-{r['order_id']}"):
        db.decide_refund(r["order_id"], True)
        st.rerun()
    if no.button("Reject", key=f"no-{r['order_id']}"):
        db.decide_refund(r["order_id"], False)
        st.rerun()

st.subheader("Open tickets")
tickets = db.open_tickets()
if not tickets:
    st.caption("No open tickets.")
for t in tickets:
    st.text(f"Ticket {t['id']} from {t['customer']}: {t['message']}")
    answer = st.text_input("Reply", key=f"reply-{t['id']}")
    if st.button("Send and close", key=f"send-{t['id']}"):
        if answer.strip():
            db.reply_ticket(t["id"], answer.strip())
            st.rerun()
        else:
            st.error("Write a reply first.")

st.subheader("Find or add an order")
order_id = st.text_input("Order ID (A followed by 3 digits)").strip().upper()
if order_id and not re.fullmatch(r"A\d{3}", order_id):
    st.error("Not a valid order ID.")
elif order_id:
    order = db.find_order(order_id)
    if order:
        st.success("Order found")
        st.table(dict(order))
    else:
        st.info("New order. Fill in the details to save it.")
        customer = st.text_input("Customer name")
        item = st.text_input("Item")
        amount = st.number_input("Amount (Rs)", min_value=1, value=500)
        status = st.selectbox("Status", ["shipped", "delivered"])
        days = st.number_input("Days since delivery", min_value=0, value=0) if status == "delivered" else 0
        if st.button("Save order"):
            if customer.strip() and item.strip():
                db.save_order(order_id, customer, item, amount, status, days)
                st.rerun()
            else:
                st.error("Enter the customer name and item.")

for title in ("orders", "refunds", "tickets"):
    st.subheader(title.title())
    st.dataframe(db.all_rows(title))

st.subheader("Agent logs (last 100)")
logs = db.recent_logs()
if logs:
    ok = [r["seconds"] for r in logs if not r["error"]]
    a, b, c = st.columns(3)
    a.metric("Requests", len(logs))
    b.metric("Errors", len(logs) - len(ok))
    c.metric("Avg seconds", round(sum(ok) / len(ok), 2) if ok else "-")
    st.dataframe(logs)
else:
    st.caption("No requests yet.")

import os, re
import streamlit as st
import db

db.init()
st.title("Staff: Manage Orders")
st.caption("For store employees. Enter an order ID to view it or add a new order.")
password = os.getenv("STAFF_PASSWORD")
if password and st.text_input("Password", type="password") != password:
    st.stop()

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
        customer = st.text_input("Customer who placed this order")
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

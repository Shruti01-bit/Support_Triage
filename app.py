import uuid
import streamlit as st
import db
from support import handle

st.set_page_config(page_title="Store Support")
db.init()
st.title("Store Support")
user = st.session_state.get("user")

if not user:
    mode = st.radio("Account", ["Log in", "Sign up"], horizontal=True)
    name = st.text_input("Username").strip().lower()
    password = st.text_input("Password", type="password")
    if st.button(mode):
        if not name or len(password) < 6:
            st.error("Enter a username and a password of at least 6 characters.")
        elif mode == "Sign up" and not db.register(name, password):
            st.error("That username is taken.")
        elif mode == "Log in" and not db.check_login(name, password):
            st.error("Wrong username or password.")
        else:
            st.session_state.user = name
            st.session_state.chat_id = str(uuid.uuid4())
            st.rerun()
    st.stop()

with st.sidebar:
    st.write(f"Logged in as **{user}**")
    if st.button("Log out"):
        st.session_state.clear()
        st.rerun()
    st.subheader("My orders")
    mine = [o for o in db.all_rows("orders") if o["customer"] == user]
    for o in mine:
        st.text(f"{o['id']}  {o['item']}  Rs {o['amount']}  ({o['status']})")
        if refund := db.refund_status(o["id"]):
            st.caption(f"Refund: {refund}")
    if not mine:
        st.caption("No orders yet.")

for m in db.get_messages(user):
    with st.chat_message(m["role"]):
        st.text(m["text"])

if message := st.chat_input("How can we help?"):
    try:
        with st.spinner("Checking..."):
            r = handle(message, user, chat_id=st.session_state.chat_id)
        db.save_message(user, "user", message)
        db.save_message(user, "assistant", r["reply"])
        st.rerun()
    except Exception as e:
        st.error(f"Something went wrong: {e}")

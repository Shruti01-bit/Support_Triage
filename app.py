import uuid
import streamlit as st
from support import handle

st.set_page_config(page_title="Store Support")
st.title("Store Support")
st.caption("Demo data. Try: refund for order A101")
customer = st.sidebar.text_input("Signed in as (demo)", "asha").strip().lower()
if not customer:
    st.info("Enter your name in the sidebar.")
    st.stop()
st.info(f"Signed in as {customer}. Change the name in the sidebar.")
chat_id = st.session_state.setdefault("chat_id", str(uuid.uuid4()))
chats = st.session_state.setdefault("chats", {})
history = chats.setdefault(customer, [])

for role, text, trace in history:
    with st.chat_message(role):
        st.text(text)
        if trace:
            st.caption(trace)

if message := st.chat_input("How can we help?"):
    try:
        with st.spinner("Checking..."):
            r = handle(message, customer, chat_id=chat_id)
        trace = f"agents: {r['agent']} | tools: {', '.join(r['tools']) or 'none'}"
        history += [("user", message, ""), ("assistant", r["reply"], trace)]
        st.rerun()
    except Exception as e:
        st.error(f"Something went wrong: {e}")

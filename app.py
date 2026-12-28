import streamlit as st
from support import handle

st.set_page_config(page_title="Store Support")
st.title("Store Support")
st.caption("Demo data. Try: refund for order A101")
customer = st.sidebar.selectbox("Signed in as (demo)", ["asha", "ravi"])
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
            r = handle(message, customer)
        trace = f"router: {r['route'].get('route')} ({r['route'].get('confidence')}) > handled by: {r['agent']}"
        history += [("user", message, ""), ("assistant", r["reply"], trace)]
        st.rerun()
    except Exception as e:
        st.error(f"Something went wrong: {e}")

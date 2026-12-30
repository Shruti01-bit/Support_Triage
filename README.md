# Customer Support Triage

A router agent sends each message to a billing agent, a technical agent or a human.
Refund rules and order ownership are checked in code.

## Run (PowerShell)
    pip install -r requirements.txt
    $env:GROQ_API_KEY="your_key"
    streamlit run app.py

`python evaluate.py` tests the router on 30 messages (takes a few minutes).

## Results
Add your evaluation output here.

## Limitations
Sample data only, no real login or refunds, and chat memory is lost when the app restarts.

live URL LINK: https://supporttriage-dan2kde4ysqpzhfsj5qvfz.streamlit.app/

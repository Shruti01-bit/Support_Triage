"""Measure how often the router picks the right agent."""
import json, time
from support import llm, ROUTER

CASES = {
    "billing": ["Where is order A101?", "I want a refund for A103", "Was I charged twice?",
                "Has my mouse shipped?", "Can I return the keyboard?", "I need my invoice",
                "My payment failed", "When will A104 arrive?", "Money not credited yet", "Refund A102 please"],
    "technical": ["My headphones won't pair", "Monitor says no signal", "Keyboard keys do nothing",
                  "I can't log in to the app", "Mouse cursor is frozen", "The app crashes on opening",
                  "No sound from headphones", "Screen is flickering", "Password reset isn't working",
                  "USB receiver is not detected"],
    "human": ["Let me talk to a person", "I am going to take legal action", "The charger caught fire",
              "Do you have job openings?", "I want to speak to your manager", "What's the weather today?",
              "Someone hacked my account", "I got an electric shock from the monitor",
              "Can we discuss a business partnership?", "I'd like to file a formal complaint"],
}

correct = total = 0
for expected, messages in CASES.items():
    for m in messages:
        got = json.loads(llm(ROUTER, m, json_mode=True)).get("routes")
        total += 1
        correct += got == [expected]
        if got != [expected]:
            print(f"MISS: {m!r} expected {expected}, got {got}")
        time.sleep(7)  # stay under free-tier rate limits
print(f"Router accuracy: {correct}/{total}")

"""Measure routing accuracy and speed. Writes evaluation.md."""
import json, time
from support import llm, ROUTER

CASES = {
    "billing": ["Where is order A101?", "I want a refund for A103", "Has my mouse shipped?",
                "Can I return the keyboard?", "What have I ordered?", "Refund A102 please"],
    "technical": ["My headphones won't pair", "Monitor says no signal", "Keyboard keys do nothing",
                  "I can't log in to the app", "Mouse cursor is frozen", "USB receiver is not detected"],
    "chat": ["hi", "OK thanks", "What can you help me with?", "Good morning", "asdfgh", "That was helpful"],
    "human": ["Let me talk to a person", "I am going to take legal action", "Someone hacked my account",
              "I got an electric shock from the monitor", "I want to speak to your manager",
              "I was charged by fraud"],
    "billing+technical": ["My monitor shows no signal and I want a refund for A102",
                          "Headphones won't pair, can I return A101?",
                          "Where is my mouse and how do I connect it?"],
}

passed = errors = total = 0
times, misses = [], []
for label, messages in CASES.items():
    for message in messages:
        total += 1
        start = time.time()
        try:
            text = llm(ROUTER, f"Latest message: {message}", json_mode=True)
            got = set(json.loads(text).get("routes", []))
            times.append(time.time() - start)
            if got == set(label.split("+")):
                passed += 1
            else:
                misses.append(f"- {message!r}: expected {label}, got {sorted(got)}")
        except Exception as e:
            errors += 1
            misses.append(f"- {message!r}: error {type(e).__name__}")
        time.sleep(7)  # stay under free-tier rate limits

average = sum(times) / len(times) if times else 0
report = (f"Routing accuracy: {passed}/{total}\nErrors: {errors}\n"
          f"Average router time: {average:.2f}s\n\nMisses:\n" + "\n".join(misses or ["- none"]))
print(report)
with open("evaluation.md", "w", encoding="utf-8") as f:
    f.write(report + "\n")

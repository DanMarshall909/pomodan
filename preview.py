"""Quick browser preview of break.html with mock data. No pywebview, no Claude.

Usage:
    python preview.py [short|long|plan|startup]

Opens break.html in the default browser with a mock pywebview API injected via JS.
"""

import http.server
import json
import os
import sys
import threading
import webbrowser
from pathlib import Path

BREAK_TYPE = sys.argv[1] if len(sys.argv) > 1 else "long"
PORT = 8742
REPO = Path(__file__).resolve().parent

MOCK_DATA = {
    "break_type": BREAK_TYPE,
    "time": "14:07",
    "nudge": "Stand up and stretch — arms overhead, hold for 10 seconds.",
    "main_goal": "Ship the Stripe booking integration end-to-end",
    "plan_loaded": True,
    "progress": {"done": 5, "total": 12, "on_plan": 4, "drifted": 1},
    "blocks": [
        {"number": 1, "time": "09:00–09:30", "task": "Re-orient — review branch state", "status": "✅", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 2, "time": "09:30–10:00", "task": "Stripe webhook handler", "status": "✅", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 3, "time": "10:00–10:30", "task": "booking-flow.spec.ts green", "status": "✅", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 4, "time": "10:30–11:00", "task": "FLEX", "status": "🔀", "quadrant": "Q3", "quadrant_color": "#f59e0b"},
        {"number": 5, "time": "11:15–11:45", "task": "Error handling edge cases", "status": "✅", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 6, "time": "11:45–12:15", "task": "API endpoint tests", "status": "✅", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 7, "time": "12:15–12:45", "task": "LUNCH", "status": "🔲", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 8, "time": "12:45–13:15", "task": "PR review + docs", "status": "🔲", "quadrant": "Q2", "quadrant_color": "#10b981"},
        {"number": 9, "time": "13:30–14:00", "task": "Merge to dev", "status": "🔲", "quadrant": "Q1", "quadrant_color": "#ef4444"},
        {"number": 10, "time": "14:00–14:30", "task": "Deploy staging", "status": "🔲", "quadrant": "Q1", "quadrant_color": "#ef4444"},
        {"number": 11, "time": "14:30–15:00", "task": "FLEX", "status": "🔲", "quadrant": "Q3", "quadrant_color": "#f59e0b"},
        {"number": 12, "time": "15:00–15:30", "task": "Wind-down + notes", "status": "🔲", "quadrant": "Q2", "quadrant_color": "#10b981"},
    ],
    "supporting_tasks": [
        "Keep booking-flow.spec.ts green",
        "Review open PRs on tour-store before EOD",
        "⚠ Don't forget to update CHANGELOG",
    ],
    "briefing": (
        "You've been deep in the Stripe webhook handler on ralph/booking-integration all morning. "
        "Around 10:05 you got booking-flow.spec.ts running green against the API project — that was the key unlock. "
        "After the short break you pushed straight through to get the error handling solid.\n\n"
        "Solid Q2 throughout. The core flow is now tested end-to-end, which is exactly where this needs to be before merge.\n\n"
        "The win: feat(booking): Stripe webhook handler with full E2E test coverage. That's real, shippable progress.\n\n"
        "After the break, head back to the PR and do a final diff review before pushing to dev."
        "\n---TREAT---\n"
        "Why Stripe's Idempotency Keys Are a Masterclass in Distributed Systems\n\n"
        "Most developers use Stripe's idempotency keys without thinking much about why they exist. "
        "The answer is a beautiful lesson in the limits of distributed systems. When your server sends a "
        "charge request and the network drops before you get a response, you face the classic 'two generals problem' — "
        "you don't know if the request landed or not. Retrying naively risks double-charging.\n\n"
        "Stripe's solution is elegant: the client generates a unique key for each intended operation, "
        "and the server remembers the result for 24 hours. If the same key arrives twice, the second "
        "call returns the stored result instead of executing again. This transforms a non-idempotent "
        "HTTP POST into a safe retry. The key insight is that safety comes from the server, not the client — "
        "the client just needs to be consistent.\n\n"
        "This pattern shows up everywhere in distributed systems under different names: exactly-once delivery, "
        "deduplication tokens, fencing tokens. Leslie Lamport's work on distributed clocks and his later "
        "Paxos paper are worth a look if this kind of problem interests you — 'Time, Clocks, and the Ordering "
        "of Events in a Distributed System' (1978) is still readable and full of insight."
    ),
    "coach_error": "",
    "user_short_name": "Dan",
    "ended_block": {
        "task": "API endpoint tests",
        "quadrant": "Q2",
        "quadrant_label": "Important, not urgent",
        "quadrant_color": "#10b981",
    },
}

INJECT = f"""
<script>
window.pywebview = {{
  api: {{
    get_data: () => Promise.resolve(JSON.stringify({json.dumps(MOCK_DATA)})),
    respond: (choice) => {{ console.log('respond:', choice); window.close(); return Promise.resolve(); }},
    dismiss: () => {{ console.log('dismiss'); window.close(); return Promise.resolve(); }},
  }}
}};
</script>
"""

html = (REPO / "break.html").read_text(encoding="utf-8")
INJECTED = html.replace("<script>", INJECT + "\n<script>", 1)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(INJECTED.encode("utf-8"))


server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
url = f"http://127.0.0.1:{PORT}/"
print(f"Preview at {url}  (Ctrl+C to stop)")
threading.Timer(0.3, lambda: webbrowser.open(url)).start()
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass

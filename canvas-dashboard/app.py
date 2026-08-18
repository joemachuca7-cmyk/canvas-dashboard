"""
Canvas Dashboard — a cleaner view of your upcoming Canvas assignments.

Setup:
  1. Copy config.example.json to config.json
  2. Fill in your Canvas domain (e.g. "yourschool.instructure.com")
  3. Generate a personal access token in Canvas:
     Account > Settings > + New Access Token
     Paste it into config.json as "access_token"
  4. Run: python3 app.py
  5. Open http://localhost:5050
"""

import json
import os
import urllib.request
import urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")
PORT = 5050


def load_config():
    if not os.path.exists(CONFIG_PATH):
        return None
    with open(CONFIG_PATH) as f:
        return json.load(f)


def canvas_get(domain, token, path):
    url = f"https://{domain}{path}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode())


def get_courses(domain, token):
    return canvas_get(domain, token, "/api/v1/courses?enrollment_state=active&per_page=100")


def get_assignments(domain, token, course_id):
    return canvas_get(
        domain, token, f"/api/v1/courses/{course_id}/assignments?per_page=100&order_by=due_at"
    )


def short_course_name(course):
    code = (course.get("course_code") or "").split("-")[0].strip()
    if code:
        return code
    name = (course.get("name") or "Course").split("-")[0].strip()
    return name or "Course"


def fetch_dashboard_data(domain, token):
    courses = get_courses(domain, token)
    items = []
    errors = []
    for course in courses:
        if not isinstance(course, dict) or "id" not in course:
            continue
        course_name = short_course_name(course)
        try:
            assignments = get_assignments(domain, token, course["id"])
        except urllib.error.HTTPError as e:
            errors.append(f"{course_name}: {e.code}")
            continue
        for a in assignments:
            due_at = a.get("due_at")
            if not due_at:
                continue
            items.append(
                {
                    "course": course_name,
                    "title": a.get("name", "Untitled"),
                    "due_at": due_at,
                    "url": a.get("html_url", "#"),
                    "submitted": (a.get("submission") or {}).get("workflow_state")
                    in ("submitted", "graded"),
                }
            )
    now = datetime.now(timezone.utc)
    items = [i for i in items if not i["submitted"]]
    for i in items:
        i["due_dt"] = datetime.fromisoformat(i["due_at"].replace("Z", "+00:00"))
    items.sort(key=lambda i: i["due_dt"])
    upcoming = [i for i in items if i["due_dt"] >= now]
    overdue = [i for i in items if i["due_dt"] < now]
    overdue.sort(key=lambda i: i["due_dt"], reverse=True)
    return upcoming, overdue, errors


def days_until(due_dt, now):
    delta = due_dt - now
    days = delta.days
    if days < 0:
        return "overdue"
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return f"in {days} days"


def render_item(item, now, overdue=False):
    due_local = item["due_dt"].astimezone().strftime("%a %b %-d, %-I:%M %p")
    badge = days_until(item["due_dt"], now)
    urgency_class = "overdue" if overdue else ("soon" if badge in ("today", "tomorrow") else "")
    return f"""
    <a class="item {urgency_class}" href="{item['url']}" target="_blank" rel="noopener">
      <div class="item-main">
        <div class="course">{escape(item['course'])}</div>
        <div class="title">{escape(item['title'])}</div>
      </div>
      <div class="item-meta">
        <div class="badge">{escape(badge)}</div>
        <div class="due">{escape(due_local)}</div>
      </div>
    </a>
    """


def escape(s):
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


PAGE_TEMPLATE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Canvas Dashboard</title>
<style>
  :root {{
    color-scheme: light dark;
    --bg: #0f1115;
    --card: #1a1d24;
    --text: #e8e9ec;
    --muted: #9498a3;
    --accent: #7c9cff;
    --overdue: #ff6b6b;
    --soon: #ffb454;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    padding: 32px 16px 64px;
  }}
  .wrap {{ max-width: 720px; margin: 0 auto; }}
  h1 {{ font-size: 22px; margin: 0 0 4px; }}
  .subtitle {{ color: var(--muted); font-size: 13px; margin-bottom: 28px; }}
  h2 {{ font-size: 14px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); margin: 32px 0 12px; }}
  .item {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    background: var(--card);
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 8px;
    text-decoration: none;
    color: var(--text);
    border-left: 3px solid transparent;
    transition: transform 0.1s ease;
  }}
  .item:hover {{ transform: translateX(2px); }}
  .item.soon {{ border-left-color: var(--soon); }}
  .item.overdue {{ border-left-color: var(--overdue); }}
  .course {{ font-size: 11px; color: var(--accent); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 2px; }}
  .title {{ font-size: 15px; }}
  .item-meta {{ text-align: right; flex-shrink: 0; }}
  .badge {{ font-size: 12px; font-weight: 600; color: var(--muted); }}
  .item.soon .badge {{ color: var(--soon); }}
  .item.overdue .badge {{ color: var(--overdue); }}
  .due {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
  .empty {{ color: var(--muted); font-size: 14px; padding: 8px 0; }}
  .errors {{ color: var(--overdue); font-size: 12px; margin-top: 24px; }}
  .refresh {{ position: fixed; top: 20px; right: 20px; font-size: 12px; color: var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Canvas Dashboard</h1>
  <div class="subtitle">Generated {generated_at}</div>
  {overdue_section}
  <h2>Upcoming</h2>
  {upcoming_html}
  {errors_html}
</div>
</body>
</html>
"""

SETUP_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Canvas Dashboard — Setup</title>
<style>
body { font-family: -apple-system, sans-serif; background: #0f1115; color: #e8e9ec; padding: 48px; max-width: 600px; margin: 0 auto; line-height: 1.6; }
code { background: #1a1d24; padding: 2px 6px; border-radius: 4px; }
pre { background: #1a1d24; padding: 16px; border-radius: 8px; overflow-x: auto; }
</style></head>
<body>
<h1>Setup needed</h1>
<p>No <code>config.json</code> found yet. To connect your Canvas account:</p>
<ol>
<li>In Canvas, go to <strong>Account &gt; Settings</strong> and click <strong>+ New Access Token</strong>.</li>
<li>Copy the token it gives you (you only see it once).</li>
<li>In the <code>canvas-dashboard</code> folder, copy <code>config.example.json</code> to <code>config.json</code>.</li>
<li>Edit <code>config.json</code> and fill in your Canvas domain and the token.</li>
</ol>
<pre>{
  "canvas_domain": "yourschool.instructure.com",
  "access_token": "your-token-here"
}</pre>
<p>Then refresh this page.</p>
</body></html>
"""

ERROR_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Canvas Dashboard — Error</title>
<style>body {{ font-family: -apple-system, sans-serif; background: #0f1115; color: #e8e9ec; padding: 48px; max-width: 600px; margin: 0 auto; }}
pre {{ background: #1a1d24; padding: 16px; border-radius: 8px; white-space: pre-wrap; }}</style></head>
<body><h1>Something went wrong</h1><pre>{message}</pre></body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        config = load_config()
        if not config:
            self.respond(SETUP_PAGE)
            return
        domain = config.get("canvas_domain", "").strip()
        token = config.get("access_token", "").strip()
        if not domain or not token or "paste-your" in token:
            self.respond(SETUP_PAGE)
            return
        try:
            upcoming, overdue, errors = fetch_dashboard_data(domain, token)
        except urllib.error.HTTPError as e:
            self.respond(ERROR_PAGE.format(message=f"Canvas API error {e.code}: {e.reason}\n\nCheck your domain and token in config.json."))
            return
        except urllib.error.URLError as e:
            self.respond(ERROR_PAGE.format(message=f"Could not reach Canvas: {e.reason}"))
            return

        now = datetime.now(timezone.utc)
        upcoming_html = (
            "".join(render_item(i, now) for i in upcoming)
            if upcoming
            else '<div class="empty">Nothing upcoming. You\'re caught up.</div>'
        )
        overdue_section = ""
        if overdue:
            overdue_html = "".join(render_item(i, now, overdue=True) for i in overdue)
            overdue_section = f'<h2>Overdue</h2>{overdue_html}'
        errors_html = ""
        if errors:
            errors_html = "<div class='errors'>Couldn't load some courses: " + escape(", ".join(errors)) + "</div>"

        page = PAGE_TEMPLATE.format(
            generated_at=now.astimezone().strftime("%-I:%M %p"),
            overdue_section=overdue_section,
            upcoming_html=upcoming_html,
            errors_html=errors_html,
        )
        self.respond(page)

    def respond(self, html):
        body = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = HTTPServer(("localhost", PORT), Handler)
    print(f"Canvas Dashboard running at http://localhost:{PORT}")
    server.serve_forever()

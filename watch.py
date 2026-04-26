"""Spam Telegram every 10s once May 2 CSK vs MI tickets open on district.in.

Cron this every minute. It exits immediately if (a) tickets aren't open yet,
or (b) we already entered the alert loop on a prior run (sentinel flag).

Stop: pkill -f watch.py     # halt alerts
Retry: rm alerted.flag       # clear sentinel"""
import html, json, os, re, subprocess, urllib.parse, urllib.request
from time import sleep

URL = "https://www.district.in/events/chennai-super-kings-team"
TARGET = {"may", "2"}  # tokens of date_string head, e.g. "May 2 | 2:00 PM"
TOKEN = ""
CHATS = []
FLAG = os.path.join(os.path.dirname(__file__), "alerted.flag")


def send(msg):
    for cid in CHATS:
        try:
            urllib.request.urlopen(
                f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                data=urllib.parse.urlencode({"chat_id": cid, "text": msg}).encode(),
                timeout=10,
            )
        except Exception as e:
            print(f"send to {cid} failed: {e}")


def date_tokens(s):
    head = (s or "").split("|")[0].lower()
    head = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", head)
    return {t.lstrip("0") or t for t in re.findall(r"[a-z]+|\d+", head)}


def walk(o):
    if isinstance(o, dict):
        if "event_state_config" in o and isinstance(o["event_state_config"], dict):
            yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)


if os.path.exists(FLAG):
    exit()

page = subprocess.run(
    ["curl", "-sS", "--compressed", "--max-time", "20", URL],
    capture_output=True, text=True,
).stdout
i = page.find('<meta content="{')
j = page.find('"', i + len('<meta content="'))
state = json.loads(html.unescape(page[i + len('<meta content="'):j]))

for e in walk(state):
    if date_tokens((e.get("venue") or {}).get("date_string")) != TARGET:
        continue
    if (e.get("event_state_config") or {}).get("event_state") != "available":
        exit()  # match found but tickets not open yet
    slug = e.get("slug") or ""
    url = f"https://www.district.in/events/{slug}-buy-tickets" if slug else URL
    open(FLAG, "w").write("alerted")
    # drain pending Telegram updates so an old /stop doesn't kill us instantly
    r = json.loads(urllib.request.urlopen(
        f"https://api.telegram.org/bot{TOKEN}/getUpdates", timeout=10).read())
    offset = (r.get("result") or [{}])[-1].get("update_id", -1) + 1
    while True:
        send(f"CSK vs MI tickets are OPEN!\n{url}")
        sleep(10)
        try:
            r = json.loads(urllib.request.urlopen(
                f"https://api.telegram.org/bot{TOKEN}/getUpdates?offset={offset}",
                timeout=5).read())
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                m = u.get("message") or {}
                if str((m.get("chat") or {}).get("id")) in CHATS and \
                   (m.get("text") or "").strip().lower().startswith("/stop"):
                    send("Watcher stopped.")
                    exit()
        except Exception as e:
            print(f"poll failed: {e}")

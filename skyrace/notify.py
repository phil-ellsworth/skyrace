"""Where race commentary goes. stdout always; a webhook too if SKYRACE_WEBHOOK_URL is set.

The webhook gets a JSON POST of {"content": text, "text": text}, which Discord
("content") and Slack-style incoming webhooks ("text") both accept.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime


class Stdout:
    def __call__(self, t, text):
        print(f"[{datetime.fromtimestamp(t).strftime('%H:%M:%S')}] {text}", flush=True)


class Webhook:
    def __init__(self, url):
        self.url = url

    def __call__(self, t, text):
        body = json.dumps({"content": text, "text": text}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": "skyrace/0.1"})
        try:
            urllib.request.urlopen(req, timeout=10).close()
        except Exception as e:
            print(f"webhook failed: {e}", file=sys.stderr)


def from_env(env=os.environ):
    sinks = [Stdout()]
    if env.get("SKYRACE_WEBHOOK_URL"):
        sinks.append(Webhook(env["SKYRACE_WEBHOOK_URL"]))

    def notify(t, text):
        for sink in sinks:
            sink(t, text)
    return notify

"""Slack messages through an incoming webhook. Tested against a stub, not a live workspace."""
import logging

import httpx

log = logging.getLogger("gsc.slack")


class SlackNotifier:
    simulated = False

    def __init__(self, url):
        self.url = url

    def send(self, text):
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        try:
            httpx.post(self.url, json={"text": safe}, timeout=10).raise_for_status()
        except httpx.HTTPError as e:
            log.warning("Slack message failed: %s", type(e).__name__)  # never log the webhook address

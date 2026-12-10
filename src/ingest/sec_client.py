import time

import requests

from src.config import SEC_USER_AGENT

_session = requests.Session()


def sec_get(url: str) -> requests.Response:
    if not SEC_USER_AGENT or "example.com" in SEC_USER_AGENT:
        raise RuntimeError("Set SEC_USER_AGENT in .env (name + email) before calling SEC.")
    time.sleep(0.2)  # SEC fair-access limit is 10 req/s
    resp = _session.get(url, headers={"User-Agent": SEC_USER_AGENT}, timeout=60)
    resp.raise_for_status()
    return resp

# SPDX-License-Identifier: AGPL-3.0-only
"""Fixed HTTPS targets only. Never include remote bodies, URLs or credentials in errors."""
import http.client
import json
from urllib.parse import urlencode

HOSTS = {"auth.openai.com", "api.openai.com", "generativelanguage.googleapis.com",
         "aiplatform.googleapis.com", "api.anthropic.com", "api.deepseek.com", "openrouter.ai"}
MAX_BYTES = 8 * 1024 ** 2


def stream_text(response):
    chunks, total = [], 0
    while True:
        line = response.readline(MAX_BYTES + 1)
        if not line:
            break
        total += len(line)
        if total > MAX_BYTES:
            raise ValueError("Response too large")
        if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
            continue
        ev = json.loads(line[5:])
        typ = ev.get("type")
        if typ == "response.output_text.delta":
            chunks.append(ev["delta"])
        if typ == "response.completed":
            if ev.get("response", {}).get("status", "completed") != "completed":
                break
            return "".join(chunks)
        if typ in ("response.incomplete", "response.failed", "error"):
            raise ValueError("Generation failed. Check your selected plan, model, quota and input size.")
    raise ValueError("Incomplete model response")


def https(host, path, headers=None, *, body=None, form=None, stream=False, timeout=160):
    if host not in HOSTS or not path.startswith("/") or path.startswith("//"):
        raise ValueError("Unknown provider endpoint")
    conn = http.client.HTTPSConnection(host, timeout=timeout)
    headers = dict(headers or {})
    payload = None
    if form is not None:
        payload = urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        payload = json.dumps(body, ensure_ascii=False).encode()
        headers["Content-Type"] = "application/json"
    try:
        conn.request("GET" if payload is None else "POST", path, payload, headers)
        res = conn.getresponse()
        if not 200 <= res.status < 300:
            hint = {400:"Check the selected model, input or authorization.",
                    401:"Sign in again or check the API key.",
                    402:"Review your credits.", 403:"Check permissions and billing.",
                    404:"Check model access and project.", 429:"Check rate limits and quota."}
            raise ValueError(f"{host} HTTP {res.status}. "+hint.get(res.status,"Request refused."))
        if stream:
            return stream_text(res)
        data = res.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Response too large")
        return json.loads(data) if data else {}
    except (OSError, http.client.HTTPException):
        raise ValueError("Cannot reach "+host+". Check the network and TLS.") from None
    except (UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise ValueError("Unexpected provider response") from None
    finally:
        conn.close()

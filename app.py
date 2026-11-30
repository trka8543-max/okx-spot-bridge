import os
import json
import time
import hmac
import base64
import hashlib

from datetime import datetime, timezone
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests

app = Flask(__name__)
CORS(app)

API_KEY = os.environ.get("OKX_API_KEY", "")
SECRET_KEY = os.environ.get("OKX_SECRET_KEY", "")
PASSPHRASE = os.environ.get("OKX_PASSPHRASE", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
OKX_BASE_URL = os.environ.get("OKX_BASE_URL", "https://www.okx.com")
SIMULATED_TRADING = os.environ.get("OKX_SIMULATED_TRADING", "1")
TD_MODE = os.environ.get("OKX_TD_MODE", "cash")


def okx_iso_timestamp() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{int(now.microsecond / 1000):03d}Z"


def sign_request(timestamp: str, method: str, request_path: str, body_str: str = "") -> str:
    prehash = f"{timestamp}{method.upper()}{request_path}{body_str}"
    digest = hmac.new(SECRET_KEY.encode("utf-8"), prehash.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def okx_request(method: str, path: str, payload: dict | None = None) -> dict:
    request_path = path
    body_str = json.dumps(payload, separators=(",", ":")) if payload is not None else ""
    ts = okx_iso_timestamp()
    sig = sign_request(ts, method, request_path, body_str)

    headers = {
        "Content-Type": "application/json",
        "OK-ACCESS-KEY": API_KEY,
        "OK-ACCESS-SIGN": sig,
        "OK-ACCESS-TIMESTAMP": ts,
        "OK-ACCESS-PASSPHRASE": PASSPHRASE,
        "x-simulated-trading": SIMULATED_TRADING,
    }

    url = f"{OKX_BASE_URL}{request_path}"
    if method.upper() == "GET":
        resp = requests.get(url, headers=headers, timeout=15)
    else:
        resp = requests.post(url, headers=headers, data=body_str, timeout=15)

    try:
        data = resp.json()
    except Exception:
        data = {"raw": resp.text}

    return {"status_code": resp.status_code, "okx_response": data}


@app.get("/health")
def health():
    return jsonify({"ok": True, "simulated": SIMULATED_TRADING == "1"})


@app.post("/order/spot")
def place_spot_order():
    data = request.get_json(silent=True) or {}

    if WEBHOOK_SECRET and data.get("secret") != WEBHOOK_SECRET:
        return jsonify({"code": "401", "msg": "Unauthorized secret"}), 401

    inst_id = data.get("instId")
    side = data.get("side")
    ord_type = data.get("ordType", "market")
    sz = str(data.get("sz", "")).strip()

    if not inst_id or not side or not sz:
        return jsonify({"code": "400", "msg": "instId, side, and sz are required"}), 400

    payload = {
        "instId": inst_id,
        "tdMode": TD_MODE,
        "side": side,
        "ordType": ord_type,
        "sz": sz,
    }

    result = okx_request("POST", "/api/v5/trade/order", payload)
    return jsonify(result), result["status_code"]


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

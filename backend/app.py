"""
app.py — BankGuard Flask API server
"""

from flask import Flask, request, jsonify, session
from flask_cors import CORS
from datetime import datetime, timedelta
import uuid
import hashlib
import random
import threading

from database import (
    init_db, get_conn,
    save_transaction, get_all_transactions, get_transaction,
    update_transaction_status, get_dashboard_stats,
    set_pending_token_txn, clear_pending_token_txn,
    get_pending_token_txn, mark_hardware_seen, get_token_status,
    schedule_transaction, cancel_scheduled_transaction,
    get_scheduled_transaction, get_due_scheduled_transactions,
    delete_scheduled_transaction,
    get_user_auth, upsert_user_auth, update_login_risk,
    increment_failed_attempts, reset_failed_attempts,
)
from risk_engine import score_transaction

app = Flask(__name__)
app.secret_key = "bankguard-secret-dev"
CORS(app, supports_credentials=True)

init_db()

# ── Login risk scorer ─────────────────────────────────────────────────────────

def compute_login_risk(user_id: str, device_id: str, location: str) -> float:
    """
    Simple login-time behavioral risk score (0-100).
    Factors: failed attempts, unknown device, unusual location.
    """
    auth = get_user_auth(user_id)
    failed = auth["failed_attempts"] if auth else 0

    from database import get_known_devices, get_user
    known_devices = get_known_devices(user_id)
    user = get_user(user_id)
    user_location = user["home_location"] if user else ""

    score = 0
    # Failed attempts raise suspicion
    score += min(50, failed * 15)
    # Unknown device
    if device_id and device_id not in known_devices:
        score += 30
    # Unknown location
    all_locs = {v.lower() for v in known_devices.values()}
    if location and location.lower() not in all_locs and user_location.lower() != location.lower():
        score += 20

    return min(100, score)


# Temp store for login OTPs: {user_id: (otp_code, expires_at)}
_login_otps: dict = {}

# ── POST /api/auth/login ──────────────────────────────────────────────────────

@app.route("/api/auth/login", methods=["POST"])
def login():
    body = request.get_json(force=True)
    user_id   = body.get("user_id", "").strip()
    password  = body.get("password", "")
    device_id = body.get("device_id", "").strip()
    location  = body.get("location", "").strip()

    if not user_id or not password:
        return jsonify({"error": "user_id and password required"}), 400

    auth = get_user_auth(user_id)
    if not auth:
        return jsonify({"error": "Invalid credentials"}), 401

    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    if pw_hash != auth["password_hash"]:
        increment_failed_attempts(user_id)
        return jsonify({"error": "Invalid credentials"}), 401

    # Compute login risk
    risk = compute_login_risk(user_id, device_id, location)
    failed = auth["failed_attempts"]
    update_login_risk(user_id, risk, failed)

    # High login risk (score >= 40 or 2+ failed attempts) → send OTP to OLED
    if risk >= 40:
        otp = str(random.randint(100000, 999999))
        _login_otps[user_id] = (otp, datetime.now() + timedelta(seconds=30))
        # Queue OTP display on hardware token (reuses token_status table)
        # The ESP32 will show "LOGIN OTP: xxxxxx" on OLED
        set_pending_token_txn(f"LOGIN_OTP:{user_id}:{otp}")
        return jsonify({
            "status": "otp_required",
            "login_risk": risk,
            "message": "High-risk login detected. OTP sent to your hardware token. Valid for 30 seconds.",
        }), 200

    # Low risk — approve directly
    reset_failed_attempts(user_id)
    session["user_id"] = user_id
    return jsonify({"status": "success", "user_id": user_id, "login_risk": risk}), 200


# ── POST /api/auth/verify-otp ─────────────────────────────────────────────────

@app.route("/api/auth/verify-otp", methods=["POST"])
def verify_login_otp():
    body    = request.get_json(force=True)
    user_id = body.get("user_id", "").strip()
    otp     = body.get("otp", "").strip()

    expected, expires_at = _login_otps.get(user_id, (None, None))
    if not expected or otp != expected or datetime.now() > expires_at:
        _login_otps.pop(user_id, None)
        return jsonify({"error": "Invalid or expired OTP"}), 401

    del _login_otps[user_id]
    reset_failed_attempts(user_id)
    session["user_id"] = user_id
    clear_pending_token_txn()
    return jsonify({"status": "success", "user_id": user_id}), 200


# ── POST /api/auth/logout ─────────────────────────────────────────────────────

@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


# ── Delayed release: background executor ─────────────────────────────────────

def _run_scheduled_executor():
    """Background thread: fires approved status for due scheduled transactions."""
    import time
    while True:
        try:
            due = get_due_scheduled_transactions()
            for row in due:
                txn_id = row["transaction_id"]
                update_transaction_status(txn_id, "approved")
                delete_scheduled_transaction(txn_id)
        except Exception:
            pass
        time.sleep(5)

_executor_thread = threading.Thread(target=_run_scheduled_executor, daemon=True)
_executor_thread.start()


# ── POST /api/transaction ─────────────────────────────────────────────────────

@app.route("/api/transaction", methods=["POST"])
def create_transaction():
    body = request.get_json(force=True)

    required = ["amount", "recipient_upi", "user_id", "device_id", "location"]
    missing = [f for f in required if not body.get(f)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    try:
        amount = float(body["amount"])
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({"error": "amount must be a positive number"}), 400

    txn_id = "txn_" + uuid.uuid4().hex[:10]
    hour   = datetime.now().hour

    result = score_transaction({
        "user_id":       body["user_id"],
        "amount":        amount,
        "recipient_upi": body["recipient_upi"].strip().lower(),
        "device_id":     body["device_id"].strip(),
        "location":      body["location"].strip(),
        "hour":          hour,
    })

    decision = result["decision"]

    # Delayed Release Mode: medium-risk → schedule instead of instant execute
    if decision == "otp_challenge":
        status    = "scheduled"
        execute_at = (datetime.now() + timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S")
    elif decision == "approved":
        status = "approved"
        execute_at = None
    else:
        status = "pending"
        execute_at = None

    txn = {
        "transaction_id": txn_id,
        "user_id":        body["user_id"],
        "amount":         amount,
        "recipient_upi":  body["recipient_upi"].strip().lower(),
        "device_id":      body["device_id"].strip(),
        "location":       body["location"].strip(),
        "hour":           hour,
        "risk_score":     result["score"],
        "decision":       decision,
        "status":         status,
        "reason":         result["reason"],
        "factors":        result["factors"],
    }
    save_transaction(txn)

    if decision == "otp_challenge":
        schedule_transaction(txn_id, execute_at)

    # [HARDWARE] Queue high-risk alert for ESP32 polling
    if decision == "pending_token":
        set_pending_token_txn(txn_id)

    response = {
        "transaction_id": txn_id,
        "decision":       decision,
        "score":          result["score"],
        "factors":        result["factors"],
        "reason":         result["reason"],
    }
    if decision == "otp_challenge":
        response["scheduled"] = True
        response["execute_at"] = execute_at
        response["cancel_window_seconds"] = 60

    return jsonify(response), 201


# ── POST /api/transaction/<id>/cancel ────────────────────────────────────────

@app.route("/api/transaction/<txn_id>/cancel", methods=["POST"])
def cancel_transaction(txn_id):
    sched = get_scheduled_transaction(txn_id)
    if not sched:
        return jsonify({"error": "Transaction not found or not cancellable"}), 404
    if sched["cancelled"]:
        return jsonify({"error": "Already cancelled"}), 400

    execute_at = datetime.strptime(sched["execute_at"], "%Y-%m-%d %H:%M:%S")
    if datetime.now() >= execute_at:
        return jsonify({"error": "Cancel window has expired"}), 400

    cancel_scheduled_transaction(txn_id)
    update_transaction_status(txn_id, "cancelled")
    return jsonify({"ok": True, "transaction_id": txn_id, "status": "cancelled"})


# ── GET /api/transaction/<id>/timer ──────────────────────────────────────────

@app.route("/api/transaction/<txn_id>/timer", methods=["GET"])
def transaction_timer(txn_id):
    sched = get_scheduled_transaction(txn_id)
    if not sched:
        return jsonify({"scheduled": False})
    execute_at = datetime.strptime(sched["execute_at"], "%Y-%m-%d %H:%M:%S")
    seconds_left = max(0, (execute_at - datetime.now()).total_seconds())
    return jsonify({
        "scheduled":    True,
        "cancelled":    bool(sched["cancelled"]),
        "execute_at":   sched["execute_at"],
        "seconds_left": round(seconds_left),
    })


# ── GET /api/transactions ─────────────────────────────────────────────────────

@app.route("/api/transactions", methods=["GET"])
def list_transactions():
    return jsonify(get_all_transactions())


# ── GET /api/dashboard/stats ──────────────────────────────────────────────────

@app.route("/api/dashboard/stats", methods=["GET"])
def dashboard_stats():
    return jsonify(get_dashboard_stats())


# ── GET /api/token/pending ────────────────────────────────────────────────────

@app.route("/api/token/pending", methods=["GET"])
def token_pending():
    mark_hardware_seen()
    pending_id = get_pending_token_txn()
    if not pending_id:
        return jsonify({"pending": False, "transaction": None})

    # Handle login OTP queued for OLED
    if pending_id.startswith("LOGIN_OTP:"):
        _, uid, otp = pending_id.split(":", 2)
        return jsonify({
            "pending": True,
            "type": "login_otp",
            "transaction": {"user_id": uid, "otp": otp},
        })

    txn = get_transaction(pending_id)
    if not txn:
        clear_pending_token_txn()
        return jsonify({"pending": False, "transaction": None})

    return jsonify({
        "pending": True,
        "type": "transaction",
        "transaction": {
            "transaction_id": txn["transaction_id"],
            "amount":         txn["amount"],
            "recipient_upi":  txn["recipient_upi"],
            "risk_score":     txn["risk_score"],
            "reason":         txn["reason"],
        }
    })


# ── POST /api/token/response ──────────────────────────────────────────────────

@app.route("/api/token/response", methods=["POST"])
def token_response():
    body = request.get_json(force=True)
    txn_id   = body.get("transaction_id")
    decision = body.get("decision")

    if not txn_id or decision not in ("approved", "rejected"):
        return jsonify({"error": "transaction_id and decision (approved|rejected) required"}), 400

    txn = get_transaction(txn_id)
    if not txn:
        return jsonify({"error": "Transaction not found"}), 404

    new_status = "approved" if decision == "approved" else "rejected"
    update_transaction_status(txn_id, new_status)
    clear_pending_token_txn()

    return jsonify({"ok": True, "transaction_id": txn_id, "status": new_status})


# ── GET /api/token/status ─────────────────────────────────────────────────────

@app.route("/api/token/status", methods=["GET"])
def token_status():
    status = get_token_status()
    hardware_online = False
    if status.get("last_seen"):
        try:
            last = datetime.strptime(status["last_seen"], "%Y-%m-%d %H:%M:%S")
            hardware_online = (datetime.now() - last).total_seconds() < 10
        except Exception:
            pass

    return jsonify({
        "hardware_connected": hardware_online,
        "pending_txn_id":     status.get("pending_txn_id"),
    })


# ── GET /api/users ────────────────────────────────────────────────────────────

@app.route("/api/users", methods=["GET"])
def list_users():
    with get_conn() as conn:
        rows = conn.execute("SELECT user_id, name, avg_amount, home_location FROM users").fetchall()
    return jsonify([dict(r) for r in rows])


if __name__ == "__main__":
    print("BankGuard backend starting on http://localhost:5000")
    app.run(host="0.0.0.0", port=5000, debug=True)

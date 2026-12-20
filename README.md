# Sentinel

AI-powered fraud prevention system for digital banking. Every transaction is scored in real time — low risk gets approved instantly, high risk is sent to a physical hardware token for manual approval.


---

## Authentication & Login Security

Sentinel uses a risk-aware login flow. Every sign-in is scored before access is granted.

### Login form

The login page (`LoginPage.jsx`) collects four fields:
- **User ID** — selected from a dropdown (user_001, user_002, user_003)
- **Password**
- **Device ID** — string identifying the browser/device
- **Location** — city or location string

### Login risk scoring

The backend computes a **login risk score** (0–100) from three factors:

| Factor | Points added |
|---|---|
| Each prior failed login attempt | +15 (capped at 50) |
| Device ID not seen before for this user | +30 |
| Location doesn't match any known device location or home location | +20 |

### Decision based on score

- **Score < 40** → Session created immediately, user is logged in
- **Score ≥ 40** → OTP challenge triggered; session withheld until OTP is verified

### OTP challenge (high-risk login)

When the risk score is 40 or above:

1. A random **6-digit OTP** is generated server-side
2. It is pushed to the **ESP32 hardware token**, which displays `LOGIN OTP: xxxxxx` on the OLED screen
3. The browser switches to an OTP entry screen that shows the detected risk score and a 30-second expiry warning
4. The user reads the OTP off the hardware token and types it in the browser
5. On success: session is created, failed attempt counter resets, OLED is cleared
6. On wrong/expired OTP: user must restart the login flow from the beginning

The OTP expires after **30 seconds**. There is no retry within the same OTP session.

### Failed attempt tracking

Every wrong password increments a per-user failed attempt counter in the database. This counter feeds directly into the login risk score (+15 per attempt, max +50), making brute-force attempts progressively more likely to trigger OTP. The counter resets to zero on any successful login.

### Demo credentials

| User ID | Password |
|---|---|
| user_001 (Arjun) | demo123 |
| user_002 (Priya) | demo123 |
| user_003 (Rahul) | demo123 |

### Login API endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/auth/login` | POST | Validate credentials, compute login risk score, return session or `otp_required` |
| `/api/auth/verify-otp` | POST | Submit 6-digit OTP; creates session on success |
| `/api/auth/logout` | POST | Clears server-side session |

**`/api/auth/login` response when OTP is required:**
```json
{
  "status": "otp_required",
  "login_risk": 70,
  "message": "High-risk login detected. OTP sent to your hardware token. Valid for 30 seconds."
}
```

**`/api/auth/login` response on direct approval:**
```json
{
  "status": "success",
  "user_id": "user_001",
  "login_risk": 0
}
```

---


## How it works

1. A transaction is submitted via the dashboard
2. The risk engine scores it across 4 factors: transaction pattern, device fingerprint, recipient intelligence, and velocity
3. Based on the score:
   - **0–40** → Auto approved
   - **41–70** → Toast notification; option to cancel
   - **71–100** → Alert sent to ESP32 hardware token
4. The ESP32 beeps and displays the transaction on an OLED screen
5. The user taps the button to approve or holds it for 2 seconds to reject
6. The dashboard updates in real time

---


## Project Structure

```
bankguard/
├── backend/
│   ├── app.py            Flask API server
│   ├── risk_engine.py    4-factor risk scoring engine
│   ├── explainer.py      Local NLP reason generator
│   ├── database.py       SQLite helpers
│   ├── seed_data.py      Demo data seeder
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── App.jsx
│       ├── LoginPage.jsx
│       ├── Dashboard.jsx
│       ├── TransactionForm.jsx
│       ├── RiskBadge.jsx
│       └── TokenWidget.jsx
└── esp32/
    ├── main.py           MicroPython firmware
    ├── config.py         WiFi + server config
    ├── ssd1306.py        OLED driver
    └── flash_instructions.md
```

---

## Running the software

**Backend**
```bash
cd bankguard/backend
pip install -r requirements.txt
python seed_data.py      # first time only
python app.py
```

**Frontend**
```bash
cd bankguard/frontend
npm install              # first time only
npm run dev
```

Open http://localhost:3000

---

## Hardware (ESP32 Token)

**Components**
- NodeMCU ESP32 (CP2102, 30-pin)
- SSD1306 0.96" OLED display (I2C)
- 1x tactile push button

**Wiring**
```
OLED VCC  →  ESP32 3V3
OLED GND  →  ESP32 GND
OLED SCL  →  ESP32 GPIO 22
OLED SDA  →  ESP32 GPIO 21
Button    →  ESP32 GPIO 13 + GND
```

**Button behaviour**
- Short press → Approve
- Hold 2 seconds → Reject
- No press in 60 seconds → Auto-rejected

**Setup**
1. Flash MicroPython onto ESP32 (see `esp32/flash_instructions.md`)
2. Upload `ssd1306.py`, `config.py`, `main.py` via Thonny
3. Edit `config.py` with your WiFi credentials and laptop IP (`ipconfig`)
4. Press EN to boot — OLED shows "BankGuard / Ready"

---

## Risk Scoring

| Factor | Weight | What it checks |
|---|---|---|
| Transaction pattern | 30% | Amount vs user average, time of day |
| Device fingerprint | 25% | Known device, known location |
| Recipient intelligence | 30% | New recipient, flagged recipient, recency |
| Velocity | 15% | Number of transactions in last hour |

---

## Demo Scenarios

| Scenario | Settings | Expected result |
|---|---|---|
| Normal | Amount=500, recipient=mom@ybl, device=device_abc, location=Kolkata | Approved |
| Medium | Amount=6000, recipient=newshop@hdfc, device=device_abc, location=Kolkata | OTP Challenge |
| High risk | Amount=75000, recipient=fraud99@ybl, device=new_device, location=Delhi | Hardware token alert |

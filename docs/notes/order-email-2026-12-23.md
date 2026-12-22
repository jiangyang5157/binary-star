# Order-intent email alerts (2026-12-23)

## Trigger

Email is sent when a Paper Live or Live loop produces a new **ENTER decision / order intent**.
It is intentionally **not** a TP/SL/fill email and does **not** wait for Binance fill.

- both modes: subject `[PAPER LIVE] ...` / `[LIVE] ...`
- one alert per `(mode, symbol, decision_ref)` in the server process
- async sending; SMTP failure is logged as component `email` and never blocks a loop
- body states "not a fill confirmation"; Paper body says no real order was sent
- if runner already has an open/pending order, body includes `RUNNER CONTEXT` warning

## Content

Subject: `[PAPER LIVE] ORDER ENTER BTCUSDT LONG — btc_pdva_r1`

Body includes:

- mode, symbol, side, release, strategy, priority
- decision time (UTC), decision_ref
- entry reference, stop loss, take profit
- order type, risk override/intent %, reward/risk R, pending timeout
- sizing: risk base/source, risk %, 1R USDT, qty, notional, notional cap
- reason codes + selected evidence notes
- runner context (open/pending/blocked) when applicable

## SMTP config (.env)

```text
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_account@gmail.com
SMTP_PASS=your_smtp_app_password
SMTP_FROM=your_account@gmail.com
SMTP_TO=you@example.com
# optional:
SMTP_SSL=0            # 1 for implicit TLS (usually port 465)
SMTP_STARTTLS=1       # 0 to disable STARTTLS
```

- No SMTP config → notifier is a no-op; no errors in the loop.
- `.env` is loaded by dashboard server; **restart dashboard** after adding values.
- Do not commit `.env` / passwords. `.env.example` contains commented placeholders.
- For Gmail use an app password, not the normal account password.

## Code

- `src/notifications/order_email.py` — renderer + SMTP sender + idempotent async notify
- `LiveLoop._notify_order_intent` hook is called for both paper and live cycles after an
  ENTER `DecisionView` is read; sizing is computed from `ExecutionRunner.sizing(intent)`.
- `tests/unit/test_order_email.py` — renderer + fake SMTP send.

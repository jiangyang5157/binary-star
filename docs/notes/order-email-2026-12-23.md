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


## HTML email + old main-branch env compatibility

- Sends `multipart/alternative`: plain text + polished inline-CSS HTML (Gmail-friendly tables,
  no external images/scripts, no `<style>` dependency).
- HTML shows mode badge (blue PAPER LIVE / red LIVE), symbol+side hero, stop/entry/target cards,
  R:R, risk %, sizing grid (qty/notional/risk base), evidence, runner context, and a clear
  "not a fill confirmation" notice.
- Old main-branch env names are supported as fallback:
  `EMAIL_ADDRESS`, `EMAIL_APP_PASSWORD`, `EMAIL_SMTP_SERVER`, `EMAIL_SMTP_PORT`.
  Recipient fallback (if SMTP_TO/EMAIL_TO absent): `jiangyang5157@gmail.com` (old main config).
- Search result (2026-12-23): old main history `a24ae910b` had
  `notifications.recipient_email: jiangyang5157@gmail.com` and smtp.gmail.com:587; actual
  `EMAIL_APP_PASSWORD` is not in git or current `.env` (old env keys were removed earlier),
  so a real send still needs the Gmail app password in `.env`.

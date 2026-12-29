# Email Notifications & Daily Health Digest

> Synced: **2026-12-30** · Code: `src/notifications/order_email.py`, `src/notifications/order_email_html.py`, `src/notifications/trade_lifecycle_email.py`, `scripts/ops_daily_digest.py`.

## 1. Notification Types

All emails are sent asynchronously as `multipart/alternative` (plain text + inline-CSS mobile-friendly HTML). SMTP failures are logged under `component=email` and **never block trading loops**.

| Event | Trigger | Module |
|---|---|---|
| **ENTER Intent** | New `ENTER` decision (`LIMIT` or `MARKET`) in Live or Paper Live (idempotent per `mode, symbol, decision_ref`; clearly labeled not a fill confirmation) | `order_email.py` + `order_email_html.py` |
| **FILLED** | Entry order fills and OCO protection is armed | `trade_lifecycle_email.py` |
| **ONE-SHOT +1R** | `+1.0R` partial close (`70%`), SL moved to `+0.15R` BE, runner TP lifted | `trade_lifecycle_email.py` |
| **CLOSED** | Final exit (`TP`, `BE`, `SL`, `MANUAL`) with realized `Net R` & `Net USDT` | `trade_lifecycle_email.py` |
| **Daily Health Digest** | Scheduled macOS `launchd` morning summary (`08:30` daily via `scripts/ops_schedule.py`) | `scripts/ops_daily_digest.py` |

- Subject prefixes clearly separate environments: `[LIVE]` vs `[PAPER LIVE]`.
- Visual HTML previews live in `docs/samples/`.

## 2. SMTP Configuration (`.env`)

```text
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_account@gmail.com
SMTP_PASS=your_gmail_app_password
SMTP_FROM=your_account@gmail.com
SMTP_TO=your_recipient@gmail.com
SMTP_SSL=0
SMTP_STARTTLS=1
```

- If SMTP env vars are unset, notifications are a clean no-op.
- Gmail requires an **App Password** (not account login password).
- Never commit `.env` or credentials; restart the dashboard server after editing `.env`.
- Test rendering/delivery manually: `python3 scripts/ops_daily_digest.py --preview --send-email`.

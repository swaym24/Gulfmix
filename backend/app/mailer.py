"""Sends emails (sign-in codes).

Two ways, in this order:
1. Brevo's email API over HTTPS (BREVO_API_KEY + EMAIL_FROM). Use this on Render: free Render web services block
   every SMTP port (25, 465, 587), so Gmail SMTP times out there. Brevo's free plan sends 300 emails a day;
   EMAIL_FROM must be a sender you've verified in Brevo (your Gmail address works).
2. Any SMTP service (fine on your laptop or a paid server). Free options that need no card:
- Gmail: turn on 2-step verification, create an App Password (Google Account > Security > App passwords),
  then SMTP_HOST=smtp.gmail.com, SMTP_PORT=587, SMTP_USER=you@gmail.com, SMTP_PASSWORD=<app password>.
- Brevo or Resend: create a free account and use the SMTP details they give you.
Without SMTP settings (on your laptop), codes are printed in the backend terminal instead.
"""
import os
import smtplib
import ssl
from email.message import EmailMessage


def _brevo() -> bool:
    return bool(os.getenv("BREVO_API_KEY", "").strip() and os.getenv("EMAIL_FROM", "").strip())


def _smtp() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))


def enabled() -> bool:
    return _brevo() or _smtp()


def _send_brevo(to: str, subject: str, text: str, html: str):
    import httpx
    r = httpx.post("https://api.brevo.com/v3/smtp/email", timeout=20,
                   headers={"api-key": os.environ["BREVO_API_KEY"].strip(), "accept": "application/json"},
                   json={"sender": {"email": os.environ["EMAIL_FROM"].strip(), "name": os.getenv("EMAIL_FROM_NAME", "GulfMix")},
                         "to": [{"email": to}], "subject": subject, "textContent": text, "htmlContent": html})
    if r.status_code >= 300:
        raise RuntimeError(f"Brevo answered {r.status_code}: {r.text[:200]}")


def send_code(to: str, code: str) -> bool:
    """True if the email was sent, False if SMTP isn't set up (the code is printed for local testing)."""
    if not enabled():
        print(f"\n*** GulfMix sign-in code for {to}: {code} (email isn't set up, so it's printed here) ***\n", flush=True)
        return False
    subject = f"{code} is your GulfMix code"
    text = f"Your GulfMix sign-in code is {code}\n\nIt works for 10 minutes. If you didn't ask for it, ignore this email."
    html = f"""<div style="font-family:Arial,sans-serif;font-size:16px;color:#26403a">
        <p>Your GulfMix sign-in code is</p>
        <p style="font-size:32px;font-weight:bold;letter-spacing:6px">{code}</p>
        <p>It works for 10 minutes. If you didn't ask for it, ignore this email.</p></div>"""
    if _brevo():
        _send_brevo(to, subject, text, html)
        return True
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM") or os.environ["SMTP_USER"]
    msg["To"] = to
    msg.set_content(f"Your GulfMix sign-in code is {code}\n\nIt works for 10 minutes. If you didn't ask for it, ignore this email.")
    msg.add_alternative(
        f"""<div style="font-family:Arial,sans-serif;font-size:16px;color:#26403a">
        <p>Your GulfMix sign-in code is</p>
        <p style="font-size:32px;font-weight:bold;letter-spacing:6px">{code}</p>
        <p>It works for 10 minutes. If you didn't ask for it, ignore this email.</p></div>""", subtype="html")
    port = int(os.getenv("SMTP_PORT", "587"))
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], port, context=ctx, timeout=20) as s:
            s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]); s.send_message(msg)
    else:
        with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=20) as s:
            s.starttls(context=ctx); s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]); s.send_message(msg)
    return True


def explain(err: Exception) -> str:
    """A message that says what to fix, for the common setup mistakes (never includes the key itself)."""
    t = str(err).lower()
    if "unrecognised ip" in t or "unrecognized ip" in t or "authorised ip" in t or "authorized ip" in t:
        return ("Brevo blocked this computer's IP address. In Brevo, open Security > Authorised IPs and add this IP "
                "or turn the IP block off, then try again.")
    if "key not found" in t or "401" in t:
        return ("Brevo didn't accept BREVO_API_KEY. Use an API key (it starts with xkeysib-), not the SMTP key, "
                "and restart the backend after changing backend/.env.")
    if "sender" in t or "not valid" in t or "not activated" in t:
        return ("Brevo won't send from EMAIL_FROM yet. Verify that address under Senders in Brevo "
                "(and activate your Brevo account if it asks), then try again.")
    if "timed out" in t or "timeout" in t or "unreachable" in t:
        return "The email service didn't answer in time. Try again in a minute."
    return "Couldn't send the email just now. Check the address, or try again in a minute."

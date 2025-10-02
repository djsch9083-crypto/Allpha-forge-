from flask import Flask, request, jsonify, Response
import os, time, json, threading, datetime
import news_hub

app = Flask(__name__)

STATE = {
    "news": {
        "auto_enabled": True,
        "interval_sec": 600,          # every 10 min
        "last_run": None,
        "min_alert_importance": 0.7,  # email alerts threshold
    },
}

def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# Core basket we monitor even without broker connection
CORE_WATCH = ["SPY","QQQ","DIA","IWM","XLF","XLK","XLE","XLY","XLV","XLP","XLI","XLU","XLB","XLRE","XLC"]

def current_watchlist():
    return CORE_WATCH

def send_email(subject, body):
    host = os.getenv("SMTP_HOST"); port = int(os.getenv("SMTP_PORT","0") or 0)
    to = os.getenv("SMTP_TO")
    if not (host and port and to):
        return False
    import smtplib
    from email.mime.text import MIMEText
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_USER", to)
    msg["To"] = to
    try:
        s = smtplib.SMTP(host, port, timeout=10)
        if os.getenv("SMTP_TLS","true").lower() in ("1","true","yes"):
            s.starttls()
        user = os.getenv("SMTP_USER"); pwd = os.getenv("SMTP_PASS")
        if user and pwd:
            s.login(user, pwd)
        s.sendmail(msg["From"], [to], msg.as_string())
        s.quit()
        return True
    except Exception:
        return False

def news_worker():
    news_hub.init_db()
    while True:
        try:
            wl = current_watchlist()
            news_hub.ingest_once(watchlist=wl)
            STATE["news"]["last_run"] = now_str()

            # high-impact alerts
            recent = news_hub.search_news(limit=30)
            hits = [r for r in recent if float(r.get("importance",0)) >= float(STATE["news"]["min_alert_importance"])]
            for r in hits[:6]:
                subject = "[AlphaForge] {} {} :: {}".format(
                    (r.get("stance") or "").upper(),
                    r.get("event_type") or "",
                    r.get("title") or ""
                )
                body = "{} • {}\n{}\n{}".format(
                    r.get("source") or "",
                    r.get("tickers",""),
                    r.get("why",""),
                    r.get("url","")
                )
                send_email(subject, body)
        except Exception as e:
            print("news worker error:", e, flush=True)

        time.sleep(max(120, int(STATE["news"]["interval_sec"])))


@app.route("/")
def index():
    return Response("""<!doctype html><html><head><meta charset='utf-8'>
<title>AlphaForge — Auto News</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{font-family:-apple-system,system-ui; background:#0b0f14; color:#e5e7eb; margin:0}
header{padding:14px 20px; border-bottom:1px solid #1f2937}
.card{background:#111827; border:1px solid #1f2937; border-radius:12px; padding:16px; margin:16px}
.muted{color:#94a3b8}
.ncard{border:1px solid #1f2937; border-radius:10px; padding:10px; margin:10px 0; background:#0f172a}
a{color:#93c5fd; text-decoration:none}
</style></head><body>
<header><b>AlphaForge — Auto News</b> <span style='color:#94a3b8'>Render deploy</span></header>
<div class='card'><h3>Status</h3><div id='st' class='muted'>Loading…</div></div>
<div class='card'><h3>Latest News</h3><div id='digest'>Loading…</div></div>
<script>
async function loadSt(){
  const r = await fetch('/api/news/auto'); const j = await r.json();
  document.getElementById('st').innerText = 'Auto: '+(j.auto_enabled?'ON':'OFF')+' • every '+j.interval_sec+'s • last run '+(j.last_run||'—');
}
async function loadDigest(){
  const r = await fetch('/api/news/digest');
  document.getElementById('digest').innerHTML = await r.text();
}
loadSt(); loadDigest(); setInterval(loadSt,60000); setInterval(loadDigest,300000);
</script></body></html>""", mimetype="text/html")

@app.route("/api/news/auto", methods=["GET","POST"])
def api_news_auto():
    if request.method == "GET":
        return jsonify({
            "auto_enabled": STATE["news"]["auto_enabled"],
            "interval_sec": STATE["news"]["interval_sec"],
            "last_run": STATE["news"]["last_run"],
            "min_alert_importance": STATE["news"]["min_alert_importance"],
        })
    body = request.get_json(force=True) if request.is_json else {}
    if "auto_enabled" in body: STATE["news"]["auto_enabled"] = bool(body["auto_enabled"])
    if "interval_sec" in body: STATE["news"]["interval_sec"] = int(body["interval_sec"])
    if "min_alert_importance" in body: STATE["news"]["min_alert_importance"] = float(body["min_alert_importance"])
    return jsonify({"ok": True})

@app.route("/api/news/digest")
def api_news_digest():
    return Response(news_hub.latest_digest_html(limit=50), mimetype="text/html")

if __name__ == "__main__":
    t = threading.Thread(target=news_worker, daemon=True)
    t.start()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT","10000")), debug=False)

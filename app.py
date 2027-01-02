import io, contextlib, re, builtins, os
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS
from supabase import create_client

app = Flask(__name__)
CORS(app)

PAGESPEED_API_KEY = os.environ.get("PAGESPEED_API_KEY", "")
SUPABASE_URL = "https://oclnhhupmgiupefdtNPF.supabase.co"
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

supa = None
try:
    if SUPABASE_SERVICE_KEY:
        supa = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        print("DEBUG: Supabase client initialized")
    else:
        print("DEBUG: SUPABASE_SERVICE_KEY is missing!")
except Exception as e:
    print("DEBUG: Supabase init failed:", e)


def run_engine(url):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            orig_input = builtins.input
            builtins.input = lambda prompt="": url
            try:
                ns = {}
                engine_path = "/opt/render/project/src/engine.py"
                with open(engine_path, "r", encoding="utf-8") as f:
                    code = f.read()
                exec(compile(code, engine_path, "exec"), ns)
            finally:
                builtins.input = orig_input
    except Exception as e:
        return None, str(e)
    return buf.getvalue(), None


def run_pagespeed(url, strategy="mobile"):
    if not PAGESPEED_API_KEY:
        return {"error": "PageSpeed API key not configured"}
    api = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
    params = {"url": url, "strategy": strategy, "key": PAGESPEED_API_KEY}
    try:
        r = requests.get(api, params=params, timeout=60)
        data = r.json()
        if "error" in data:
            return {"error": data["error"].get("message", "PageSpeed error")}
        lighthouse = data.get("lighthouseResult", {})
        cats = lighthouse.get("categories", {})
        perf = cats.get("performance", {}).get("score")
        audits = lighthouse.get("audits", {})
        return {
            "performance_score": round(perf * 100) if perf is not None else None,
            "lcp": audits.get("largest-contentful-paint", {}).get("displayValue"),
            "cls": audits.get("cumulative-layout-shift", {}).get("displayValue"),
            "fcp": audits.get("first-contentful-paint", {}).get("displayValue"),
            "tbt": audits.get("total-blocking-time", {}).get("displayValue"),
            "speed_index": audits.get("speed-index", {}).get("displayValue"),
        }
    except Exception as e:
        return {"error": str(e)}


def get_client_ip():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    if ip and "," in ip:
        ip = ip.split(",")[0].strip()
    return ip or "unknown"


def get_user_from_token(token):
    if not supa or not token:
        return None
    try:
        res = supa.auth.get_user(token)
        if res and res.user:
            return res.user
    except Exception as e:
        print("DEBUG: Token verify error:", e)
    return None


def get_ip_usage(ip):
    try:
        res = supa.table("ip_usage").select("*").eq("ip", ip).single().execute()
        return res.data
    except Exception:
        return None


def create_ip_usage(ip):
    try:
        res = supa.table("ip_usage").insert({"ip": ip}).execute()
        return res.data
    except Exception as e:
        print("DEBUG: Create ip_usage error:", e)
        return None


def update_ip_usage(ip, payload):
    try:
        supa.table("ip_usage").update(payload).eq("ip", ip).execute()
        return True
    except Exception as e:
        print("DEBUG: Update ip_usage error:", e)
        return False


def get_usage(user_id):
    try:
        res = supa.table("usage_limits").select("*").eq("user_id", user_id).single().execute()
        return res.data
    except Exception:
        return None


def create_usage(user_id):
    try:
        res = supa.table("usage_limits").insert({"user_id": user_id}).execute()
        return res.data
    except Exception as e:
        print("DEBUG: Create usage error:", e)
        return None


def update_usage(user_id, payload):
    try:
        supa.table("usage_limits").update(payload).eq("user_id", user_id).execute()
        return True
    except Exception as e:
        print("DEBUG: Update usage error:", e)
        return False


@app.route("/scan", methods=["GET"])
def scan_endpoint():
    url = request.args.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL required"}), 400
    if not url.startswith("http"):
        url = "https://" + url

    ip = get_client_ip()
    print("DEBUG: IP =", ip)

    auth_header = request.headers.get("Authorization", "")
    token = auth_header.replace("Bearer ", "").strip() if auth_header else ""
    user = get_user_from_token(token) if token else None
    print("DEBUG: user =", user.id if user else None)

    if user:
        usage = get_usage(user.id)
        if usage is None:
            create_usage(user.id)
            usage = get_usage(user.id) or {"free_scan_used": False, "paid_scans_limit": 0, "paid_scans_used": 0}
        if not usage.get("free_scan_used"):
            update_usage(user.id, {"free_scan_used": True})
        else:
            limit = usage.get("paid_scans_limit", 0) or 0
            used = usage.get("paid_scans_used", 0) or 0
            if used < limit:
                update_usage(user.id, {"paid_scans_used": used + 1})
            else:
                return jsonify({
                    "error": "Free scan used. Upgrade to Starter ($59) for 10 scans/month.",
                    "limit_reached": True,
                    "needs_upgrade": True
                }), 403
    else:
        ipu = get_ip_usage(ip)
        if ipu is None:
            create_ip_usage(ip)
            ipu = get_ip_usage(ip) or {"free_scan_used": False}
        if ipu.get("free_scan_used"):
            return jsonify({
                "error": "Free scan used. Please Sign In to continue.",
                "limit_reached": True,
                "needs_login": True
            }), 403
        update_ip_usage(ip, {"free_scan_used": True})

    output, err = run_engine(url)
    if err:
        return jsonify({"error": err}), 500

    score_match = re.search(r"Website Health Score:\s*(\d+)", output)
    score = int(score_match.group(1)) if score_match else None

    mobile_ps = run_pagespeed(url, "mobile")
    desktop_ps = run_pagespeed(url, "desktop")

    return jsonify({
        "url": url,
        "health_score": score,
        "pagespeed": {
            "mobile": mobile_ps,
            "desktop": desktop_ps
        },
        "engine_raw_output": output,
        "demo": False
    })


@app.route("/")
def home():
    return "LeakFix AI Backend is running. Use /scan?url=https://example.com"


if __name__ == "__main__":
    app.run()

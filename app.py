import io, contextlib, re, builtins, os
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

PAGESPEED_API_KEY = os.environ.get("PAGESPEED_API_KEY", "")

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

@app.route("/scan", methods=["GET"])
def scan_endpoint():
    url = request.args.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL required"}), 400
    if not url.startswith("http"):
        url = "https://" + url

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

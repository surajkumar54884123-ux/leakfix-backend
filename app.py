import io, contextlib, json, re, builtins
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route("/scan", methods=["GET"])
def scan_endpoint():
    url = request.args.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL required"}), 400

    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            orig_input = builtins.input
            builtins.input = lambda prompt="": url
            try:
                ns = {}
                with open("engine.py", "r", encoding="utf-8") as f:
                    code = f.read()
                exec(compile(code, "engine.py", "exec"), ns)
            finally:
                builtins.input = orig_input
    except Exception as e:
        return jsonify({"error": str(e), "output": buf.getvalue()}), 500

    output = buf.getvalue()
    score_match = re.search(r"Website Health Score:\s*(\d+)", output)
    score = int(score_match.group(1)) if score_match else None

    return jsonify({"url": url, "score": score, "raw_output": output, "demo": True})

@app.route("/")
def home():
    return "LeakFix AI Backend is running. Use /scan?url=https://example.com"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)

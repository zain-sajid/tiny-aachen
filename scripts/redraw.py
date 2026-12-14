"""Redraw renders with an OpenAI image-edit model.

usage: redraw.py [--model gpt-image-2.6-flare] --prompt prompts/style_v1.txt renders/test/*.png
Writes art/<prompt-name>/<model>/<name>.png and appends a line per call to art/log.jsonl.
Reads OPENAI_API_KEY from .env (never printed).
"""
import argparse, base64, json, os, time
from concurrent.futures import ThreadPoolExecutor
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def api_key():
    if os.environ.get("OPENAI_API_KEY"):
        return os.environ["OPENAI_API_KEY"]
    for line in open(os.path.join(ROOT, ".env")):
        if line.startswith("OPENAI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit("OPENAI_API_KEY missing in .env")


def redraw(path, model, prompt, outdir, key, extra):
    name = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(outdir, name + ".png")
    data = {"model": model, "prompt": prompt, "size": "1024x1024", "quality": "high", "n": "1", **extra}
    t = time.time()
    for attempt in range(3):
        with open(path, "rb") as f:
            r = requests.post("https://api.openai.com/v1/images/edits",
                              headers={"Authorization": f"Bearer {key}"},
                              data=data, files={"image": (os.path.basename(path), f, "image/png")}, timeout=600)
        if r.status_code == 400 and "input_fidelity" in r.text and "input_fidelity" in data:
            data.pop("input_fidelity"); continue   # model doesn't support it
        if r.status_code in (429, 500, 502, 503) and attempt < 2:
            time.sleep(10 * (attempt + 1)); continue
        break
    if not r.ok:
        return {"file": name, "model": model, "error": r.status_code, "msg": r.text[:400]}
    j = r.json()
    with open(out, "wb") as f:
        f.write(base64.b64decode(j["data"][0]["b64_json"]))
    rec = {"file": name, "model": model, "secs": round(time.time() - t, 1), "usage": j.get("usage"),
           "input_fidelity": data.get("input_fidelity"), "out": os.path.relpath(out, ROOT)}
    with open(os.path.join(ROOT, "art", "log.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("--model", default="gpt-image-2.6-flare")  # flare keeps layout far better than sunburst (tested)
    ap.add_argument("--prompt", default=os.path.join(ROOT, "prompts", "style_v3.txt"))
    ap.add_argument("--tag", default="", help="suffix for the output folder, e.g. lifted")
    ap.add_argument("--fidelity", default="high", help="input_fidelity (dropped automatically if unsupported)")
    args = ap.parse_args()
    prompt = open(args.prompt).read().strip()
    pname = os.path.splitext(os.path.basename(args.prompt))[0]
    outdir = os.path.join(ROOT, "art", pname, args.model + (f"_{args.tag}" if args.tag else ""))
    os.makedirs(outdir, exist_ok=True)
    key = api_key()
    extra = {"input_fidelity": args.fidelity} if args.fidelity else {}
    with ThreadPoolExecutor(4) as ex:
        for rec in ex.map(lambda p: redraw(p, args.model, prompt, outdir, key, dict(extra)), args.images):
            print(json.dumps(rec))


if __name__ == "__main__":
    main()

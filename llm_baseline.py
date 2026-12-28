import json, math, random, re, time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import numpy as np
import lightgbm as lgb
import find_channels  # applies the IPv4 fix
from baseline import build_rows
from model import features, history, times
from bisect import bisect_right
from datetime import timedelta

SPLIT = "tune"  # change to "test" only after freezing the code
MODEL = "openai/gpt-oss-20b"
KEY = next(l.split("=", 1)[1].strip().strip("\"'") for l in open(".env", encoding="utf-8") if l.startswith("GROQ_API_KEY="))
SYSTEM = 'Predict the views a new YouTube video will get. Return only JSON {"views": integer}.'

rows = [r for r in build_rows() if r["split"] == SPLIT]
rng = random.Random(42)
sample = rng.sample([r for r in rows if not r["unseen"]], 100) + rng.sample([r for r in rows if r["unseen"]], 100)
path = f"llm_baseline_{SPLIT}.json"
try:
    done = json.load(open(path, encoding="utf-8"))
except FileNotFoundError:
    done = {}

def ask(prompt):
    body = {"model": MODEL, "temperature": 0, "reasoning_effort": "low", "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    req = Request("https://api.groq.com/openai/v1/chat/completions", json.dumps(body).encode(),
                  {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "User-Agent": "spend-it-right"})
    for _ in range(6):
        try:
            return json.load(urlopen(req, timeout=60))["choices"][0]["message"]["content"]
        except HTTPError as e:
            print("Waiting:", e.code, e.read().decode()[:150])
            time.sleep(60)
        except URLError:
            time.sleep(10)
    raise SystemExit("Stopped (limit or network); rerun later to resume.")

for i, r in enumerate(sample, 1):
    key = r["video_id"]
    if key in done:
        continue
    c = r["channel_id"]
    n = bisect_right(times[c], r["time"] - timedelta(days=7))
    earlier = [v for _, v in history[c][n - 10:n]]
    prompt = f'Title: {r["title"]}\nDate: {r["published_at"][:10]}\nViews of 10 earlier videos, oldest first: {earlier}'
    answer = ask(prompt)
    views = int(json.loads(answer)["views"])
    done[key] = {"system": SYSTEM, "prompt": prompt, "answer": answer, "pred": math.log((max(views, 0) + 1) / (r["usual"] + 1))}
    json.dump(done, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    print(i, "/ 200", flush=True)
    time.sleep(3)

booster = lgb.Booster(model_file="intel_q50.txt")
y = np.array([r["target"] for r in sample])
ours = booster.predict(np.array([features(r) for r in sample]))
lm = np.array([done[r["video_id"]]["pred"] for r in sample])
for name, part in (("seen", slice(0, 100)), ("unseen", slice(100, 200))):
    print(name, "| model:", round(float(np.abs(ours[part] - y[part]).mean()), 4),
          "| LLM:", round(float(np.abs(lm[part] - y[part]).mean()), 4),
          "| usual:", round(float(np.abs(y[part]).mean()), 4))
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from chat import respond, plan, dropped

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class Chat(BaseModel):
    message: str
    budget: int = 1000000
    excluded: list[str] = []

@app.get("/plan")
def get_plan(budget: int = 1000000):
    return plan(budget, set(dropped))

@app.post("/chat")
def chat(body: Chat):
    return respond(body.message, body.budget, body.excluded)
import json

@app.get("/extras")
def extras():
    return {"disagreements": json.load(open("disagreements.json", encoding="utf-8")),
            "what_would_change": json.load(open("flips.json", encoding="utf-8"))}
import chat as engine
ALL = list(engine.cands)

class Brief(BaseModel):
    text: str

@app.post("/brief")
def brief(body: Brief):
    info = json.loads(engine.llm(
        'Read a campaign brief. Return JSON {"budget": integer or null, "topics": [20 lowercase single English words likely '
        'in matching video titles], "avoid": [lowercase single words that clearly signal content to avoid]}.Also return "in_scope": true only if gaming or tech-review YouTube channels are a sensible place to advertise this product, else false.', body.text, True))
    if not info.get("in_scope"):
        return {"error": "Our data covers only gaming and tech-review creators, so we can't plan this brief reliably.", "understood": info}
    topics, avoid = set(info["topics"]), set(info["avoid"])
    fit = {c["name"] for c in ALL if topics & set(c["words"]) and not avoid & set(c["words"])}
    if len(fit) < 4:
        return {"error": "Fewer than four creators in our data fit this brief.", "understood": info}
    excluded = sorted(({c["name"] for c in ALL} - fit) | set(engine.dropped))
    budget = info.get("budget") or 1000000
    return {"understood": info, "creators_considered": len(fit), "budget": budget, "excluded": excluded,
            "plan": engine.plan(budget, set(excluded))}
from fastapi.staticfiles import StaticFiles
app.mount("/", StaticFiles(directory="static", html=True), name="static")
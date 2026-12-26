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
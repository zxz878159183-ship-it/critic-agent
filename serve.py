from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from pipeline import generate
from render import render, render_html


class GenerateRequest(BaseModel):
    question: str


app = FastAPI(title="Constructive Critic Agent")


@app.post("/generate")
@app.post("/analyze")
def generate_endpoint(request: GenerateRequest) -> dict:
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="question 不能为空")

    contract = generate(question)
    return {
        "text": render(contract),
        "html": render_html(contract),
        "contract": contract.model_dump(),
    }


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")


if __name__ == "__main__":
    uvicorn.run("serve:app", host="127.0.0.1", port=8000, reload=False)

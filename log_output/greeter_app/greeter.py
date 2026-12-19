import os

import uvicorn
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

app = FastAPI()

VERSION = os.environ.get("VERSION", "1")


@app.get("/")
def greet() -> PlainTextResponse:
    return PlainTextResponse(f"Hello from version {VERSION}")


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)

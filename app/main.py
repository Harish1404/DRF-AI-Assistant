from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def landing_page():
    return {
        "message": "Hi this is backend"
    }

@app.get("/health")
def health():
    return{
        "status": "ok"
    }

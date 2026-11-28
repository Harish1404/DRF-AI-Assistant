from fastapi import APIRouter


router = APIRouter()


@router.post("/chat")
async def chat(prompt: str):
    pass


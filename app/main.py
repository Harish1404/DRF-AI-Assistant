import logging
from fastapi import FastAPI
from contextlib import asynccontextmanager
from infra.db.session import connect_to_db, close_db

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:

        logger.info("App startup: connecting to PostgreSQL...")
        await connect_to_db()

        # # Ensure Atlas Vector Search index exists before ingesting
        # from app.ai.rag.vector_store import vector_store
        # await vector_store.ensure_vector_index()


        yield

    finally:
        
        await close_db()
        logger.info("App shutdown")


app = FastAPI(lifespan=lifespan)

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




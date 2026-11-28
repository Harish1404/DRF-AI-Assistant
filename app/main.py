from fastapi import FastAPI
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:

        logger.info("App startup: connecting to MongoDB...")
        await connect_to_pg()

        # Ensure Atlas Vector Search index exists before ingesting
        from app.ai.rag.vector_store import vector_store
        await vector_store.ensure_vector_index()

        logger.info("App startup: data ingestion is running...")
        await rag_pipeline.data_ingestion(UPLOADS_DIR)

        yield

    finally:
        
        await close_pg()
        logger.info("App shutdown")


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




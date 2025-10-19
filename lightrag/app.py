import os
import asyncio
from fastapi import FastAPI, HTTPException, File, UploadFile, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from lightrag import LightRAG, QueryParam
from lightrag.llm import gpt_4o_mini_complete, gpt_4o_complete
from lightrag.embedding import openai_embedding

app = FastAPI(
    title="LightRAG API",
    description="Fund Performance Analysis - LightRAG Service",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

rag_instance = None

class QueryRequest(BaseModel):
    query: str
    mode: str = "hybrid"
    only_need_context: bool = False
    top_k: int = 5

class InsertRequest(BaseModel):
    text: str
    description: Optional[str] = None

class InsertResponse(BaseModel):
    status: str
    message: str
    chunks_created: Optional[int] = None

@app.on_event("startup")
async def startup_event():
    global rag_instance

    working_dir = os.getenv("LIGHTRAG_WORKING_DIR", "/app/data")
    os.makedirs(working_dir, exist_ok=True)

    print(f"Initializing LightRAG with working_dir: {working_dir}")

    rag_instance = LightRAG(
        working_dir=working_dir,
        llm_model_func=gpt_4o_mini_complete,
        embedding_func=openai_embedding
    )

    print("LightRAG initialized successfully")

@app.get("/")
async def root():
    return HTMLResponse(content="""
    <!DOCTYPE html>
    <html>
    <head>
        <title>LightRAG - Fund Analysis</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 1200px; margin: 50px auto; padding: 20px; }
            h1 { color: #2563eb; }
            .card { background: #f8fafc; padding: 20px; margin: 20px 0; border-radius: 8px; border-left: 4px solid #2563eb; }
            .endpoint { background: #fff; padding: 15px; margin: 10px 0; border-radius: 6px; border: 1px solid #e2e8f0; }
            .method { display: inline-block; padding: 4px 12px; border-radius: 4px; font-weight: bold; margin-right: 10px; }
            .get { background: #10b981; color: white; }
            .post { background: #3b82f6; color: white; }
            code { background: #1e293b; color: #e2e8f0; padding: 2px 6px; border-radius: 3px; }
            a { color: #2563eb; text-decoration: none; }
            a:hover { text-decoration: underline; }
        </style>
    </head>
    <body>
        <h1>🚀 LightRAG Service - Fund Performance Analysis</h1>

        <div class="card">
            <h2>📊 Status: Running</h2>
            <p>This is a dedicated LightRAG instance for Fund Performance Analysis System.</p>
        </div>

        <div class="card">
            <h2>📚 API Documentation</h2>
            <p>
                <a href="/docs" target="_blank">Swagger UI Documentation →</a><br>
                <a href="/redoc" target="_blank">ReDoc Documentation →</a>
            </p>
        </div>

        <div class="card">
            <h2>🔌 Available Endpoints</h2>

            <div class="endpoint">
                <span class="method get">GET</span>
                <code>/health</code>
                <p>Health check endpoint</p>
            </div>

            <div class="endpoint">
                <span class="method post">POST</span>
                <code>/insert</code>
                <p>Insert text into RAG storage</p>
            </div>

            <div class="endpoint">
                <span class="method post">POST</span>
                <code>/query</code>
                <p>Query the RAG system</p>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <code>/stats</code>
                <p>Get RAG storage statistics</p>
            </div>

            <div class="endpoint">
                <span class="method get">GET</span>
                <code>/graph</code>
                <p>Get graph visualization data</p>
            </div>
        </div>

        <div class="card">
            <h2>🔧 Configuration</h2>
            <p>
                <strong>Working Directory:</strong> <code>{working_dir}</code><br>
                <strong>LLM Model:</strong> GPT-4o-mini<br>
                <strong>Embedding Model:</strong> OpenAI text-embedding-3-small
            </p>
        </div>
    </body>
    </html>
    """.replace("{working_dir}", os.getenv("LIGHTRAG_WORKING_DIR", "/app/data")))

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "lightrag",
        "working_dir": os.getenv("LIGHTRAG_WORKING_DIR", "/app/data")
    }

@app.post("/insert", response_model=InsertResponse)
async def insert_text(request: InsertRequest):
    if not rag_instance:
        raise HTTPException(status_code=500, detail="RAG instance not initialized")

    try:
        await rag_instance.ainsert(request.text)

        return InsertResponse(
            status="success",
            message="Text inserted successfully into RAG storage"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Insert failed: {str(e)}")

@app.post("/insert/file")
async def insert_file(file: UploadFile = File(...)):
    if not rag_instance:
        raise HTTPException(status_code=500, detail="RAG instance not initialized")

    try:
        content = await file.read()
        text = content.decode('utf-8')

        await rag_instance.ainsert(text)

        return {
            "status": "success",
            "message": f"File '{file.filename}' inserted successfully",
            "filename": file.filename
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File insert failed: {str(e)}")

@app.post("/query")
async def query_rag(request: QueryRequest):
    if not rag_instance:
        raise HTTPException(status_code=500, detail="RAG instance not initialized")

    try:
        result = await rag_instance.aquery(
            request.query,
            param=QueryParam(
                mode=request.mode,
                only_need_context=request.only_need_context,
                top_k=request.top_k
            )
        )

        return {
            "query": request.query,
            "mode": request.mode,
            "result": result,
            "status": "success"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")

@app.get("/stats")
async def get_stats():
    if not rag_instance:
        raise HTTPException(status_code=500, detail="RAG instance not initialized")

    try:
        working_dir = os.getenv("LIGHTRAG_WORKING_DIR", "/app/data")

        stats = {
            "working_dir": working_dir,
            "storage_initialized": os.path.exists(working_dir),
        }

        graph_file = os.path.join(working_dir, "graph_chunk_entity_relation.graphml")
        if os.path.exists(graph_file):
            stats["graph_file_size"] = os.path.getsize(graph_file)

        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Stats retrieval failed: {str(e)}")

@app.get("/graph")
async def get_graph():
    if not rag_instance:
        raise HTTPException(status_code=500, detail="RAG instance not initialized")

    try:
        working_dir = os.getenv("LIGHTRAG_WORKING_DIR", "/app/data")
        graph_file = os.path.join(working_dir, "graph_chunk_entity_relation.graphml")

        if not os.path.exists(graph_file):
            return {
                "status": "no_graph",
                "message": "No graph data available yet. Insert some documents first."
            }

        return {
            "status": "available",
            "graph_file": graph_file,
            "message": "Graph data is available. Use visualization tools to view."
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Graph retrieval failed: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=os.getenv("LIGHTRAG_HOST", "0.0.0.0"),
        port=int(os.getenv("LIGHTRAG_PORT", 9621))
    )

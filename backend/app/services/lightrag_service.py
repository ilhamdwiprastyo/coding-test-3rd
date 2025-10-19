import os
from lightrag import LightRAG, QueryParam
from lightrag.llm import gpt_4o_mini_complete
from lightrag.embedding import openai_embedding

_lightrag_instance = None

async def get_lightrag_instance() -> LightRAG:
    global _lightrag_instance

    if _lightrag_instance is None:
        working_dir = os.getenv("LIGHTRAG_WORKING_DIR", "./rag_storage")

        _lightrag_instance = LightRAG(
            working_dir=working_dir,
            llm_model_func=gpt_4o_mini_complete,
            embedding_func=openai_embedding
        )

        await _lightrag_instance.initialize_storages()

    return _lightrag_instance

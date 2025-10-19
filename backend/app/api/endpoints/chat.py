"""
Chat API endpoints with SSE streaming support
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, AsyncIterator
import uuid
import json
from datetime import datetime
from app.db.session import get_db
from app.schemas.chat import (
    ChatQueryRequest,
    ChatQueryResponse,
    ConversationCreate,
    Conversation,
    ChatMessage
)
from app.agents.fund_agent import get_fund_agent
from app.tools.lightrag_tool import LightRAGTools
from app.tools.metrics_tool import MetricsTools
from app.tools.sql_query_tool import SQLQueryTools
from app.services.intent_classifier import IntentClassifier
from app.services.query_orchestrator import QueryOrchestrator
from app.core.auth import get_current_user
from app.core.rate_limit import user_limiter

router = APIRouter()


@router.post("/query/stream")
@user_limiter.limit("20/minute")
async def stream_chat_query(
    http_request: Request,
    request: ChatQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Stream chat query response using SSE with intent classification.

    Improvements:
    - Pre-classify query intent for better tool routing
    - Provide routing hints to agent
    - Support complex queries via QueryOrchestrator
    """

    async def event_generator() -> AsyncIterator[str]:
        try:
            session_id = request.conversation_id or str(uuid.uuid4())
            fund_id = request.fund_id or 1
            user_id = current_user.get("user_id", "unknown")

            yield f"data: {json.dumps({'type': 'session', 'session_id': session_id})}\n\n"

            # Pre-classify query intent
            classifier = IntentClassifier()
            classification = classifier.classify(request.query, fund_id=fund_id)

            yield f"data: {json.dumps({'type': 'intent', 'classification': classification})}\n\n"

            # Get routing instructions
            routing_hint = classifier.get_routing_instructions(classification)

            # Enhance query with routing hint for agent
            enhanced_input = f"{routing_hint}\n\nUser Query: {request.query}"

            agent = get_fund_agent(fund_id=fund_id, session_id=session_id, user_id=user_id)

            full_response = ""
            async for chunk in agent.arun(input=enhanced_input, stream=True):
                if hasattr(chunk, 'content') and chunk.content:
                    content = chunk.content
                    full_response += content
                    yield f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"

            yield f"data: {json.dumps({'type': 'done', 'full_response': full_response})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


@router.post("/query", response_model=ChatQueryResponse)
@user_limiter.limit("20/minute")
async def process_chat_query(
    http_request: Request,
    request: ChatQueryRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Process a chat query with intent classification and smart routing.

    Improvements:
    - Pre-classify query intent
    - Use QueryOrchestrator for complex queries
    - Provide routing hints to agent
    """
    import traceback

    try:
        session_id = request.conversation_id or str(uuid.uuid4())
        fund_id = request.fund_id or 1
        user_id = current_user.get("user_id", "unknown")

        # Pre-classify query intent
        classifier = IntentClassifier()
        classification = classifier.classify(request.query, fund_id=fund_id)

        # For very complex queries, use QueryOrchestrator directly
        if classification["query_type"] == "complex" and classification["confidence"] > 0.7:
            orchestrator = QueryOrchestrator(db, fund_id=fund_id)
            result = await orchestrator.execute_query(request.query)
            answer = result["answer"]
        else:
            # Use agent with routing hints
            routing_hint = classifier.get_routing_instructions(classification)
            enhanced_input = f"{routing_hint}\n\nUser Query: {request.query}"

            agent = get_fund_agent(fund_id=fund_id, session_id=session_id, user_id=user_id)

            response = await agent.arun(
                input=enhanced_input,
                stream=False
            )

            answer = response.content if hasattr(response, 'content') else str(response)

    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR] Unexpected error: {str(e)}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Unexpected error: {str(e)}")

    return ChatQueryResponse(
        answer=answer,
        conversation_id=session_id,
        sources=[]
    )


@router.get("/sessions")
async def list_sessions(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    limit: int = 20
):
    """List all chat sessions for current user"""
    try:
        user_id = str(current_user.get("user_id", "unknown"))

        query = """
            SELECT
                session_id,
                user_id,
                created_at,
                updated_at,
                runs
            FROM ai.agent_sessions
            WHERE user_id = :user_id
            ORDER BY updated_at DESC
            LIMIT :limit
        """

        from sqlalchemy import text
        import json as json_lib
        result = db.execute(text(query), {"user_id": user_id, "limit": limit})
        rows = result.fetchall()

        sessions = []
        for row in rows:
            session_id, user_id, created_at, updated_at, runs = row

            message_count = 0
            if runs:
                try:
                    runs_data = runs if isinstance(runs, list) else json_lib.loads(runs) if isinstance(runs, str) else []
                    message_count = len(runs_data)
                except:
                    message_count = 0

            sessions.append({
                "session_id": session_id,
                "created_at": datetime.fromtimestamp(created_at).isoformat() if isinstance(created_at, int) else created_at.isoformat() if hasattr(created_at, 'isoformat') else str(created_at),
                "updated_at": datetime.fromtimestamp(updated_at).isoformat() if isinstance(updated_at, int) else updated_at.isoformat() if hasattr(updated_at, 'isoformat') else str(updated_at),
                "message_count": message_count
            })

        return {"sessions": sessions}

    except Exception as e:
        print(f"Error listing sessions: {e}")
        import traceback
        traceback.print_exc()
        return {"sessions": [], "error": str(e)}


@router.get("/sessions/{session_id}")
async def get_session_messages(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get messages from a specific session using Agno agent"""
    try:
        user_id = str(current_user.get("user_id", "unknown"))

        # Create temporary agent to access session
        agent = get_fund_agent(fund_id=1, session_id=session_id, user_id=user_id)

        # Get chat history using agent method
        chat_history = agent.get_chat_history()

        # Convert to message format
        messages = []
        if chat_history:
            for msg in chat_history:
                timestamp = None
                if hasattr(msg, 'created_at') and msg.created_at:
                    if isinstance(msg.created_at, int):
                        from datetime import datetime
                        timestamp = datetime.fromtimestamp(msg.created_at).isoformat()
                    elif hasattr(msg.created_at, 'isoformat'):
                        timestamp = msg.created_at.isoformat()

                messages.append({
                    "role": msg.role if hasattr(msg, 'role') else 'unknown',
                    "content": msg.content if hasattr(msg, 'content') else str(msg),
                    "timestamp": timestamp
                })

        # Get session info
        session = agent.get_session(session_id=session_id)

        session_created_at = None
        session_updated_at = None
        if session:
            if hasattr(session, 'created_at') and session.created_at:
                if isinstance(session.created_at, int):
                    from datetime import datetime
                    session_created_at = datetime.fromtimestamp(session.created_at).isoformat()
                elif hasattr(session.created_at, 'isoformat'):
                    session_created_at = session.created_at.isoformat()

            if hasattr(session, 'updated_at') and session.updated_at:
                if isinstance(session.updated_at, int):
                    from datetime import datetime
                    session_updated_at = datetime.fromtimestamp(session.updated_at).isoformat()
                elif hasattr(session.updated_at, 'isoformat'):
                    session_updated_at = session.updated_at.isoformat()

        return {
            "session_id": session_id,
            "messages": messages,
            "created_at": session_created_at,
            "updated_at": session_updated_at
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting session messages: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Delete a chat session - temporary stub"""
    try:
        # Note: Agno session deletion may require different approach
        # This is a placeholder
        return {"message": "Session deletion not fully implemented"}

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error deleting session: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

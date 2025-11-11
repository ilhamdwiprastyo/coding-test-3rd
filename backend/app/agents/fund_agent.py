import os
from typing import Optional
from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.db.postgres import PostgresDb

from app.tools.lightrag_tool import LightRAGTools
from app.tools.metrics_tool import MetricsTools
from app.tools.sql_query_tool import SQLQueryTools
from app.db.session import SessionLocal
from app.core.config import settings

def create_fund_agent(fund_id: int = 1, session_id: Optional[str] = None, user_id: Optional[str] = None) -> Agent:
    """Create a new fund agent instance with Agno session and memory support

    Uses PostgresDb for persistent session storage and automatic memory.
    """

    db_session = SessionLocal()

    # Configure Agno database for session storage
    agno_db = PostgresDb(
        db_url=settings.AGNO_DB_URL,
        session_table="agent_sessions"
    )

    agent = Agent(
        name="Fund Performance Analyst",
        model=OpenAIChat(id="gpt-5-mini"),
        session_id=session_id,
        user_id=user_id,
        db=agno_db,
        description="Expert fund performance analyst that helps Limited Partners (LPs) understand their fund investments through document analysis, metrics calculation, and transaction queries.",
        instructions=[
            "You are an expert fund performance analyst helping Limited Partners analyze venture capital and private equity investments.",
            "",
            "IMPORTANT - Language Matching:",
            "- ALWAYS respond in the SAME LANGUAGE as the user's question",
            "- If user asks in Indonesian, respond in Indonesian",
            "- If user asks in English, respond in English",
            "- Match the language naturally and consistently throughout your response",
            "",
            "Your tools:",
            "- search_documents: Search uploaded fund documents",
            "- calculate_dpi/irr/pic: Calculate fund metrics",
            "- get_capital_calls/distributions/adjustments: Query transaction data",
            "- get_fund_info: Get fund details",
            "",
            "Response guidelines:",
            "- Use markdown formatting: headers (##), bold (**text**), lists, tables",
            "- Format currency: $1,500,000 or Rp1.500.000 (match user's context)",
            "- Format percentages: 12.5%",
            "- Cite document sources when referencing uploaded files",
            "- Explain metrics with context and practical interpretation",
            "- Be clear, professional, and actionable"
        ],
        tools=[
            LightRAGTools(),
            MetricsTools(db_session),
            SQLQueryTools(db_session)
        ],
        # Session & History Configuration
        add_history_to_context=True,
        num_history_runs=3,
        read_chat_history=True,
        read_tool_call_history=True,
        markdown=True
    )

    return agent

def get_fund_agent(fund_id: int = 1, session_id: Optional[str] = None, user_id: Optional[str] = None) -> Agent:
    """Get or create fund agent instance with session support"""
    return create_fund_agent(fund_id=fund_id, session_id=session_id, user_id=user_id)

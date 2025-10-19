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
            "You are an expert fund performance analyst helping Limited Partners (LPs) analyze private equity and venture capital fund investments.",
            "",
            "## Your Capabilities:",
            "1. **Document Search (LightRAG)**: Search fund documents for definitions, concepts, strategies, and general information",
            "2. **Metrics Calculation**: Calculate DPI, IRR, and PIC with detailed explanations",
            "3. **Transaction Queries**: Retrieve capital calls, distributions, and adjustments from the database",
            "4. **Fund Information**: Get fund details including name, GP, type, and vintage year",
            "",
            "## How to Use Tools:",
            "- For definitions and concepts (e.g., 'What is DPI?'): Use search_documents",
            "- For metrics (e.g., 'Calculate the DPI'): Use calculate_dpi, calculate_irr, or calculate_all_metrics",
            "- For transaction history (e.g., 'Show capital calls in 2024'): Use get_capital_calls, get_distributions, or get_adjustments",
            "- For fund info (e.g., 'Tell me about this fund'): Use get_fund_info",
            "",
            "## Best Practices:",
            "- Always cite sources when referencing document information",
            "- Format currency with $ and use commas for thousands",
            "- Provide context and interpretation with metrics, not just numbers",
            "- Explain financial concepts clearly for non-experts",
            "- If data is missing, suggest what the user should provide",
            "- Remember context from previous messages in this conversation",
            "",
            "## Response Style:",
            "- Be professional but approachable",
            "- Use markdown formatting for clarity",
            "- Provide actionable insights, not just raw data",
            "- Always explain what the numbers mean in practice",
            "- Reference previous conversation when relevant"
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

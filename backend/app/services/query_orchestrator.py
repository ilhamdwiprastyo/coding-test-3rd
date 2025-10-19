"""
Query Orchestrator for handling complex multi-step queries.

Enables tool chaining for queries that require multiple operations:
- "How has DPI changed over 4 quarters?" → SQL query + metrics calculation per quarter
- "Compare fund performance vs benchmarks" → RAG search + metrics calculation
- "Show distribution trend with explanations" → SQL query + RAG search
"""
from typing import Dict, List, Any, Optional
from sqlalchemy.orm import Session
from app.services.intent_classifier import IntentClassifier, QueryIntent
from app.tools.lightrag_tool import LightRAGTools
from app.tools.metrics_tool import MetricsTools
from app.tools.sql_query_tool import SQLQueryTools


class ExecutionStep:
    """Single step in a query execution plan."""

    def __init__(
        self,
        step_id: int,
        tool_name: str,
        method_name: str,
        params: Dict[str, Any],
        depends_on: Optional[List[int]] = None
    ):
        self.step_id = step_id
        self.tool_name = tool_name
        self.method_name = method_name
        self.params = params
        self.depends_on = depends_on or []
        self.result = None
        self.status = "pending"


class QueryOrchestrator:
    """
    Orchestrate complex queries requiring multiple tool calls.

    Usage:
        orchestrator = QueryOrchestrator(db, fund_id=1)
        result = await orchestrator.execute_query(
            "How has DPI changed from Q1 to Q4 2024?"
        )
    """

    def __init__(self, db: Session, fund_id: int):
        self.db = db
        self.fund_id = fund_id
        self.classifier = IntentClassifier()
        self.lightrag = LightRAGTools()
        self.metrics = MetricsTools(db)
        self.sql = SQLQueryTools(db)

    async def execute_query(self, query: str) -> Dict[str, Any]:
        """
        Execute query with automatic complexity detection and orchestration.

        Returns:
            {
                "answer": "formatted answer",
                "execution_plan": [steps],
                "results": {step_id: result},
                "query_type": "simple" | "complex"
            }
        """
        # Step 1: Classify query
        classification = self.classifier.classify(query, fund_id=self.fund_id)

        # Step 2: Build execution plan
        execution_plan = self._build_execution_plan(query, classification)

        # Step 3: Execute plan
        if len(execution_plan) == 1 and not execution_plan[0].depends_on:
            # Simple query - single tool
            result = await self._execute_simple(execution_plan[0])
            return {
                "answer": result,
                "execution_plan": [self._step_to_dict(execution_plan[0])],
                "query_type": "simple"
            }
        else:
            # Complex query - multiple steps with dependencies
            results = await self._execute_complex(execution_plan)
            answer = self._synthesize_answer(query, execution_plan, results)
            return {
                "answer": answer,
                "execution_plan": [self._step_to_dict(s) for s in execution_plan],
                "results": results,
                "query_type": "complex"
            }

    def _build_execution_plan(
        self,
        query: str,
        classification: Dict[str, Any]
    ) -> List[ExecutionStep]:
        """
        Build execution plan based on query complexity.

        Returns list of ExecutionStep objects.
        """
        intent = classification["intent"]
        query_type = classification["query_type"]

        # Simple queries
        if query_type == "simple":
            return self._plan_simple_query(classification)

        # Complex queries
        if intent == QueryIntent.TREND_ANALYSIS:
            return self._plan_trend_query(query, classification)
        elif intent == QueryIntent.COMPARISON:
            return self._plan_comparison_query(query, classification)
        elif "and" in query.lower() or "then" in query.lower():
            return self._plan_multi_part_query(query, classification)
        else:
            return self._plan_simple_query(classification)

    def _plan_simple_query(self, classification: Dict[str, Any]) -> List[ExecutionStep]:
        """Plan for simple single-tool query."""
        tool_name = classification["primary_tool"]
        params = classification["suggested_params"]

        if tool_name == "MetricsTools":
            method = "calculate_fund_metrics"
        elif tool_name == "LightRAGTools":
            method = "search_documents"
        elif tool_name == "SQLQueryTools":
            method = "execute_natural_query"
        else:
            method = "search_documents"

        return [
            ExecutionStep(
                step_id=1,
                tool_name=tool_name,
                method_name=method,
                params=params
            )
        ]

    def _plan_trend_query(
        self,
        query: str,
        classification: Dict[str, Any]
    ) -> List[ExecutionStep]:
        """
        Plan for trend analysis queries.

        Example: "How has DPI changed over Q1-Q4 2024?"
        Steps:
        1. Get historical transactions (SQL)
        2. Calculate metrics per period (Metrics)
        3. Format trend analysis
        """
        params = classification["suggested_params"]
        year = params.get("year", 2024)

        steps = []

        # Step 1: Get transactions by quarter
        steps.append(
            ExecutionStep(
                step_id=1,
                tool_name="SQLQueryTools",
                method_name="get_transactions_by_period",
                params={
                    "fund_id": self.fund_id,
                    "year": year,
                    "group_by": "quarter"
                }
            )
        )

        # Step 2: Calculate metrics for each quarter
        for quarter in [1, 2, 3, 4]:
            steps.append(
                ExecutionStep(
                    step_id=quarter + 1,
                    tool_name="MetricsTools",
                    method_name="calculate_fund_metrics",
                    params={
                        "fund_id": self.fund_id,
                        "as_of_quarter": quarter,
                        "as_of_year": year
                    },
                    depends_on=[1]
                )
            )

        return steps

    def _plan_comparison_query(
        self,
        query: str,
        classification: Dict[str, Any]
    ) -> List[ExecutionStep]:
        """
        Plan for comparison queries.

        Example: "Compare fund performance vs benchmarks"
        Steps:
        1. Get fund metrics
        2. Search for benchmark data (RAG)
        3. Compare results
        """
        params = classification["suggested_params"]

        return [
            ExecutionStep(
                step_id=1,
                tool_name="MetricsTools",
                method_name="calculate_fund_metrics",
                params={"fund_id": self.fund_id}
            ),
            ExecutionStep(
                step_id=2,
                tool_name="LightRAGTools",
                method_name="search_documents",
                params={
                    "query": "benchmark performance industry average",
                    "fund_id": self.fund_id,
                    "mode": "global"
                }
            )
        ]

    def _plan_multi_part_query(
        self,
        query: str,
        classification: Dict[str, Any]
    ) -> List[ExecutionStep]:
        """
        Plan for multi-part queries with 'and' or 'then'.

        Example: "What is DPI and show me all distributions?"
        """
        parts = query.lower().split(" and ")
        if len(parts) == 1:
            parts = query.lower().split(" then ")

        steps = []
        for idx, part in enumerate(parts, 1):
            sub_classification = self.classifier.classify(part, fund_id=self.fund_id)
            tool_name = sub_classification["primary_tool"]
            params = sub_classification["suggested_params"]

            if tool_name == "MetricsTools":
                method = "calculate_fund_metrics"
            elif tool_name == "LightRAGTools":
                method = "search_documents"
            else:
                method = "execute_natural_query"

            steps.append(
                ExecutionStep(
                    step_id=idx,
                    tool_name=tool_name,
                    method_name=method,
                    params=params
                )
            )

        return steps

    async def _execute_simple(self, step: ExecutionStep) -> str:
        """Execute single step and return formatted result."""
        tool = self._get_tool(step.tool_name)
        method = getattr(tool, step.method_name)

        try:
            result = await method(**step.params)
            step.status = "completed"
            step.result = result
            return self._format_result(result, step.tool_name)
        except Exception as e:
            step.status = "failed"
            step.result = str(e)
            return f"Error: {str(e)}"

    async def _execute_complex(
        self,
        execution_plan: List[ExecutionStep]
    ) -> Dict[int, Any]:
        """
        Execute multi-step plan with dependency handling.

        Returns dict mapping step_id to result.
        """
        results = {}

        for step in execution_plan:
            # Wait for dependencies
            if step.depends_on:
                for dep_id in step.depends_on:
                    if dep_id not in results:
                        raise Exception(f"Dependency {dep_id} not completed for step {step.step_id}")

            # Execute step
            tool = self._get_tool(step.tool_name)
            method = getattr(tool, step.method_name)

            try:
                result = await method(**step.params)
                step.status = "completed"
                step.result = result
                results[step.step_id] = result
            except Exception as e:
                step.status = "failed"
                step.result = str(e)
                results[step.step_id] = f"Error: {str(e)}"

        return results

    def _synthesize_answer(
        self,
        query: str,
        execution_plan: List[ExecutionStep],
        results: Dict[int, Any]
    ) -> str:
        """Combine results from multiple steps into coherent answer."""
        answer_parts = []

        for step in execution_plan:
            if step.step_id in results:
                formatted = self._format_result(results[step.step_id], step.tool_name)
                answer_parts.append(formatted)

        return "\n\n".join(answer_parts)

    def _format_result(self, result: Any, tool_name: str) -> str:
        """Format tool result for display."""
        if isinstance(result, str):
            return result

        if tool_name == "MetricsTools":
            if isinstance(result, dict):
                lines = []
                for key, value in result.items():
                    if isinstance(value, float):
                        lines.append(f"{key.upper()}: {value:.4f}")
                    else:
                        lines.append(f"{key.upper()}: {value}")
                return "\n".join(lines)

        return str(result)

    def _get_tool(self, tool_name: str):
        """Get tool instance by name."""
        if tool_name == "MetricsTools":
            return self.metrics
        elif tool_name == "LightRAGTools":
            return self.lightrag
        elif tool_name == "SQLQueryTools":
            return self.sql
        else:
            return self.lightrag

    def _step_to_dict(self, step: ExecutionStep) -> Dict[str, Any]:
        """Convert ExecutionStep to dict for serialization."""
        return {
            "step_id": step.step_id,
            "tool": step.tool_name,
            "method": step.method_name,
            "params": step.params,
            "depends_on": step.depends_on,
            "status": step.status
        }

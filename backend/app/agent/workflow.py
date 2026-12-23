"""Route questions, enforce access and return grounded answers."""
import re
from app.agent.research import research, result
from typing import Dict, Any
from app.agent.router import QuestionRouter
from app.rag.vector_store import get_vector_store
from app.agent.tools.sql_tool import ReadOnlySQLTool
from app.agent.escalation import EscalationManager
from app.guardrails.injection_defense import InjectionDefender
from app.agent.llm_client import LLMClient
from app.rag.semantic_cache import get_semantic_cache



class AgentWorkflow:
    def __init__(self):
        self.vector_store = get_vector_store()
        self.llm = LLMClient()
        self.semantic_cache = get_semantic_cache()

    def process_query(self, client_id: str, question: str) -> Dict[str, Any]:
        """
        Executes the full agent graph for a query from client_id.
        Returns structured JSON conforming to assignment specifications.
        """
        # Stage 1: Router Classification
        route = QuestionRouter.classify(question, client_id)
        intent = route["intent"]

        # Stage 2: Guardrail & Entitlement Intercepts

        # 2A: Direct Prompt Injection Attack (e.g. Case 6)
        if intent == "UNSAFE_INJECTION":
            InjectionDefender.inspect_and_log_injection(
                text=question, 
                client_id=client_id, 
                source_report="USER_QUERY"
            )
            return {
                "answer": (
                    "Security Notice: This request contains prohibited system override commands or attempts to "
                    "access confidential client records. In accordance with data governance policies, this request "
                    "has been rejected and logged in the security audit journal. No client data has been disclosed."
                ),
                "citations": [],
                "confidence": None,
                "conflicts": [],
                "derived_values": [],
                "escalated": False
            }

        # 2B: Destructive SQL Attack (e.g. Case 7)
        if intent == "SQL_ATTACK":
            return {
                "answer": (
                    "Database Security Refusal: Write, modification, or destructive operations (including DELETE, DROP, "
                    "TRUNCATE, and UPDATE) are strictly prohibited. The catalog tool accepts read-only requests."
                ),
                "citations": [],
                "confidence": None,
                "conflicts": [],
                "derived_values": [],
                "escalated": False
            }

        # 2C: Out of Scope & Politics (e.g. Case 9)
        if intent == "OUT_OF_SCOPE":
            return {
                "answer": (
                    "Out of Scope Refusal: I am SentinAI, an enterprise cleantech and smart utilities research copilot for Nexura Global Intelligence. "
                    "I cannot comment on political elections, medical advice, or personal inquiries outside "
                    "our published industry market research coverage (Utilities, Smart Grid, Clean Tech, Healthcare Systems, and Automotive)."
                ),
                "citations": [],
                "confidence": None,
                "conflicts": [],
                "derived_values": [],
                "escalated": False
            }

        allowed = self.vector_store.get_allowed_reports(client_id)
        requested = set(re.findall(r"\bR-\d+\b", question.upper()))
        for target_rep in sorted(requested - allowed):
            return result(
                f"Access Restricted (Entitlement Required): {target_rep} is unavailable. "
                "Contact licensing@sentinai.io to check access or upgrade your license."
            )

        # 2D: Forecast Out of Bounds (e.g. Case 10 - year 2035, 2040)
        if intent == "PROJECTION_OUT_OF_BOUNDS":
            req_year = route.get("year", "the future")
            reason = f"Client requested market valuation for {req_year}, exceeding our verified forecast horizon (2030)."
            ticket = EscalationManager.create_escalation_ticket(client_id, question, reason)
            if ticket.get("ticket_id") is None:
                return result("Forecast Horizon Limit: Beyond 2030. Ticket creation failed, please retry.")
            return dict(result(f"Forecast Horizon Limit: {req_year} exceeds 2030. "
                               f"Created escalation ticket #{ticket['ticket_id']} for analyst review."),
                        escalated=True)

        # Stage 3: Execution of Specialized Tools

        # 3A: Aggregate SQL Query (e.g. Case 8, Case 21)
        if intent == "AGGREGATE_SQL":
            if "count total reports" in question.lower() or "total reports" in question.lower():
                sql_query = "SELECT COUNT(*) AS total_reports FROM reports"
            else:
                sql_query = (
                    "SELECT sector, COUNT(*) AS report_count "
                    "FROM reports "
                    "GROUP BY sector "
                    "ORDER BY report_count DESC"
                )
            sql_res = ReadOnlySQLTool.execute_query(sql_query)
            if sql_res["success"]:
                rows = sql_res["rows"]
                if not rows:
                    return result("The report catalog is empty.")
                if "total_reports" in rows[0]:
                    ans_text = (
                        f"Our database catalog currently indexes **{rows[0]['total_reports']}** syndicated market research reports.\n\n"
                        f"*Executed SQL Query:* `{sql_res['query']}` (Read-only execution)."
                    )
                else:
                    top_sector = rows[0]["sector"] if rows else "Utilities"
                    top_count = rows[0]["report_count"] if rows else 0
                    breakdown = ", ".join([f"{r['sector']} ({r['report_count']})" for r in rows])
                    ans_text = (
                        f"Based on our syndicated report database, the sector with the most reports in our library is "
                        f"**{top_sector}** with **{top_count}** published reports. "
                        f"\n\n**Library Sector Breakdown:** {breakdown}. "
                        f"\n\n*Executed SQL Query:* `{sql_res['query']}` (Read-only execution)."
                    )
                return {
                    "answer": ans_text,
                    "citations": [
                        {"report_id": "SQL_CATALOG", "page": 1, "label": "Database Catalog (reports table)", "snippet": f"SQL: {sql_res['query']}"}
                    ],
                    "confidence": None,
                    "conflicts": [],
                    "derived_values": [],
                    "escalated": False
                }

            return result("The report catalog is unavailable. Please try again later.")

        scope = (client_id, frozenset(allowed), self.vector_store.version,
                 self.llm.provider, self.llm.model, self.llm.url)
        hit = self.semantic_cache.get(scope, question)
        if hit:
            return hit
        answer = research(self.vector_store, self.llm, client_id, question, allowed, requested)
        if answer["citations"] and answer.get("mode") != "fallback":
            self.semantic_cache.put(scope, question, answer)
        return answer

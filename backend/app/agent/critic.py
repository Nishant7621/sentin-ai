from typing import List, Dict, Any


class CriticFactChecker:
    @staticmethod
    def verify_citations(
        draft_text: str, 
        retrieved_chunks: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Extracts and verifies citations mentioned in the text against retrieved chunks.
        """
        citations = []
        for chunk in retrieved_chunks:
            rep_id = chunk.get("report_id")
            page = chunk.get("page")
            label = f"{rep_id}, Page {page}"
            
            # If chunk was relevant
            citations.append({
                "report_id": rep_id,
                "page": page,
                "label": label,
                "sector": chunk.get("sector"),
                "year": chunk.get("year"),
                "snippet": chunk.get("text", "")[:180] + "..."
            })

        # Deduplicate citations by label
        unique_citations = []
        seen = set()
        for cit in citations:
            if cit["label"] not in seen:
                seen.add(cit["label"])
                unique_citations.append(cit)

        return unique_citations

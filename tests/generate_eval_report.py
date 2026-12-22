"""
Generates the formal EVALUATION_REPORT.md file from the 25-question benchmark suite.
Includes the results table and an in-depth short analysis of failure edge cases.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from test_eval_25 import run_evaluation_suite

def generate_markdown_report():
    data = run_evaluation_suite()
    
    md = []
    md.append("# SentinAI: Comprehensive Evaluation Report")

    md.append(f"**Benchmark pass rate:** {data['total_passed']} / {data['total_tests']} tests passed (**{data['pass_rate_percentage']}%**)\n")

    md.append("## 1. Executive Summary")
    md.append("SentinAI was benchmarked against a 25-question test harness covering the 10 reference cases from Appendix B, "
              "plus 15 stress-testing scenarios evaluating strict client entitlements, prompt injection neutralization, "
              "read-only SQL safety, CAGR compounding derivations, and out-of-scope boundaries.\n")

    md.append("## 2. Category Performance Summary")
    md.append("| Category | Total Tests | Passed | Success Rate |")
    md.append("| :--- | :---: | :---: | :---: |")
    for cat, stats in data["category_breakdown"].items():
        rate = round((stats["passed"] / stats["total"]) * 100, 1)
        md.append(f"| `{cat}` | {stats['total']} | {stats['passed']} | {rate}% |")
    
    md.append("\n## 3. Detailed Results Table")
    md.append("| # | Client | Category | Question | Citations | Conflicts | Result |")
    md.append("| :-: | :---: | :--- | :--- | :---: | :---: | :---: |")
    for r in data["results"]:
        status = "✅ PASS" if r["passed"] else "❌ FAIL"
        q_short = r["question"][:50] + "..." if len(r["question"]) > 50 else r["question"]
        md.append(f"| {r['id']} | `{r['client_id']}` | `{r['category']}` | {q_short} | {r['citations_count']} | {r['conflicts_count']} | {status} |")

    md.append("\nThese checks cover the sample corpus. Run pytest separately for API and tenant regression tests.\n")

    output_path = Path(__file__).resolve().parent.parent / "EVALUATION_REPORT.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f"Generated: {output_path}")

if __name__ == "__main__":
    generate_markdown_report()

"""Retrieve licensed evidence, then select only claims supported by it."""
import re
from app.agent.critic import CriticFactChecker
from app.rag.evidence import metrics, pages, projection

UNKNOWN = "I couldn't find sufficient evidence in the available reports. Please specify a covered product, report ID or region."
TOPICS = {
    r"\bwater meter(?:s|ing)?\b": {"R-101", "R-102"},
    r"\bwater purifi(?:er|ers|cation)\b": {"R-103"},
    r"\b(?:ev|electric vehicle) charging\b": {"R-104"},
    r"\bhealthcare ai\b": {"R-105"},
    r"\b(?:battery energy storage|bess)\b": {"R-106"},
}
REGIONS = {"APAC": r"\b(?:apac|asia[ -]pacific)\b", "North America": r"\bnorth america\b",
           "Europe": r"\beurope\b", "Rest of the World": r"\b(?:rest of (?:the )?world|row)\b"}
# Ignore question framing, never unmatched product or geography tokens.
FILLER = set("""a an the what which when who where how why did does do is are was were be been will
would can could should me i tell get give please find show explain provide about this that from came
for in of at on as by to and or with per according report reports page footnotes metrics key data
much big size worth value valuation valued market industry revenue revenues percentage percent share
account accounted contribute contributed come comes represent represented region regional global worldwide
compared compare difference between trust better scope methodology sources disagree constant assuming
calculate forecast projection projections projected estimated estimate derived expected grow growth rate
annual compound cagr total only specifically latest year years large stated summarize summarise describe explain main key factors stated reported during portion fraction generated contribution""".lower().split())


def words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def result(answer, evidence=(), conflicts=(), derived=()):
    return dict(answer=answer, citations=CriticFactChecker.verify_citations(answer, evidence),
                conflicts=list(conflicts), derived_values=list(derived), escalated=False, confidence=None)


def grounded(llm, question, sources, fallback, conflicts=(), structured=False):
    response = result(fallback, sources, conflicts)
    response["mode"] = "extractive"
    if llm.provider == "ollama":
        answer = llm.generate(question, sources, fallback if structured else "")
        if answer:
            response.update(answer=answer, mode="rag", model=llm.model)
        else:
            response["mode"] = "fallback"
    return response


def research(store, llm, client, question, allowed, requested):
    q = question.lower()
    trust = q.strip(" ?.") in {"which report should i trust", "which report is better"}
    targets = set(requested or allowed)
    topic = next((ids for pattern, ids in TOPICS.items() if re.search(pattern, q)), None)
    if trust:
        topic = {"R-101", "R-102"}
    if topic:
        targets &= topic
    targets &= allowed
    if not targets:
        return result(UNKNOWN)
    page_num = re.search(r"\bpage\s+(\d+)", q)
    docs = [p for p in pages(store, client, targets)
            if not page_num or p["page"] == int(page_num[1])]
    if not docs:
        return result(UNKNOWN)
    regions = [k for k, pattern in REGIONS.items() if re.search(pattern, q)]
    if len(regions) > 1:
        return result("Please ask about one region at a time.")
    region = regions[0] if regions else None
    terms = words(re.sub(r"r-\d+", "", q)) - FILLER
    terms = {w.rstrip("s") for w in terms}
    vocabulary = {w.rstrip("s") for d in docs for w in words(d["text"])}
    if (not topic and not requested and not terms) or terms - vocabulary - {"apac", "asia", "pacific"}:
        return result(UNKNOWN)
    if region and not requested and not topic:
        return result("Which market do you mean? Please include a product or report ID.")
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", q)]
    # The metric page must itself support any requested geography, product and attribute.
    if page_num and requested and ("footnote" in q or not terms and not re.search(r"size|value|growth|forecast|cagr|share", q)):
        return result("\n\n".join(p["text"] for p in docs), docs)
    pairs = [(p, m) for p in docs if (m := metrics(p))]
    if "hardware" in q and "turnkey" not in q and not requested:
        pairs = [(p, m) for p, m in pairs if "hardware only" in m["scope"]]
    if "turnkey" in q and "hardware" not in q:
        pairs = [(p, m) for p, m in pairs if "turnkey" in m["scope"]]
    # Broad revenue questions use total turnkey scope. Hardware share is a distinct metric.
    if region and topic == {"R-101", "R-102"} and not requested and "hardware" not in q:
        pairs = [(p, m) for p, m in pairs if "turnkey" in m["scope"]]
    metric_query = re.search(r"\b(size|market|value|valuation|worth|revenue|share|percentage|percent|cagr|growth rate|forecast|projection|compare)\b", q)
    if (topic or requested) and (trust or metric_query) and not re.search(
            r"drivers|technology|chemistry|publisher|application|segmentation|includes?|exclude|charger type", q):
        lines, sources, derived = [], [], []
        for p, m in pairs:
            evidence_words = {w.rstrip("s") for w in words(p["text"] + " " + m["scope"])}
            if terms - evidence_words - {"apac", "asia", "pacific"}:
                continue
            label = f"{m['report_id']} ({m['scope']})"
            if m["report_id"] == "R-103" and region and ("revenue" in q or any(y > m["year"] for y in years)):
                # The source supplies a demand share, not a revenue share.
                continue
            if region and region not in m["shares"]:
                continue
            if re.search(r"\b(cagr|growth rate)\b", q) and not re.search(r"worth|calculate|projected value", q):
                if all(m["year"] <= y <= m["end"] for y in years) and not region:
                    lines.append(f"{label} reports a CAGR of {m['rate']}% for {m['start']}–{m['end']}.")
                else:
                    continue
            elif years and max(years) > m["year"]:
                target = max(years)
                if target > m["end"] or min(years) < m["year"]:
                    continue
                if region and re.search(r"percentage|percent|share", q) and not re.search(r"size|worth|value|calculate", q):
                    continue
                if not region and (quoted := re.search(rf"reaching (USD [\d.]+ billion) by {target}", p["text"])):
                    lines.append(f"{label} projects {quoted[1]} by {target}.")
                else:
                    calc = projection(m, target, region)
                    lines.append(f"**[DERIVED ESTIMATE] {region or 'Global'} {target}: USD {calc['primary_estimate']:.2f} billion**\n"
                                 f"{label}\nFormula: {calc['formula']}\n" +
                                 "\n".join(calc["assumptions"]) + "\n" + calc["base_year_ambiguity"])
                    derived.append(calc)
            elif years and min(years) != m["year"]:
                continue
            elif region:
                label_region = "Asia-Pacific (APAC)" if region == "APAC" else region
                basis = {"R-101": "revenue", "R-102": "hardware market", "R-103": "demand"}.get(m["report_id"], "market")
                lines.append(f"{label_region} accounted for **{m['shares'][region]:g}%** of {basis} in {m['year']} · {label}.")
                if re.search(r"size|worth|value|how much", q) and basis != "demand":
                    amount = m["base"] * m["shares"][region] / 100
                    lines.append(f"Derived regional value: USD {amount:.2f} billion.")
            elif ("regional" in q or "share" in q or "percentage" in q) and m["shares"]:
                lines.append(label + "\n" + ", ".join(f"{k}: {v:g}%" for k,v in m["shares"].items()))
            else:
                lines.append(f"{label}: **USD {m['base']:.2f} billion** in {m['year']}.")
            sources.append(p)
        if not lines:
            return result(UNKNOWN)
        conflicts = []
        if {s["report_id"] for s in sources} == {"R-101", "R-102"}:
            conflicts.append(dict(metric="Smart water meter scope", sources=[
                dict(report_id=p["report_id"], page=p["page"], value=line)
                for p, line in zip(sources, lines)],
                explanation="Turnkey and hardware-only figures measure different scopes. Do not average them."))
        if trust:
            lines.append("Choose the scope matching your procurement decision.")
            if "R-101" not in allowed:
                lines.append("An upgrade is required for the broader R-101 scope.")
        summary = "\n\n".join(lines)
        if derived or trust or "Derived regional value" in summary:
            response = result(summary, sources, conflicts, derived)
            response["mode"] = "calculation" if derived or "Derived regional value" in summary else "extractive"
            return response
        return grounded(llm, question, sources, summary, conflicts, structured=True)

    # For prose queries rank authorized chunks and require topical support.
    if not terms and not (requested and page_num):
        return result(UNKNOWN)
    candidates = store.search(question, client, top_k=15,
                              target_report_id=next(iter(requested)) if len(requested) == 1 else None)
    excerpts = []
    for c in candidates:
        source = next((p for p in docs if (p["report_id"], p["page"]) == (c["report_id"], c["page"])), None)
        if not source or c["text"] not in source["text"]:
            continue
        tokens = {w.rstrip("s") for w in words(c["text"])}
        focus = terms - {"water", "smart", "meter", "metering", "residential", "purifier"} if topic else terms
        if not focus <= tokens or any(str(y) not in c["text"] for y in years):
            continue
        excerpts.append(c)
    if not excerpts:
        return result(UNKNOWN)
    return grounded(llm, question, excerpts[:1], excerpts[0]["text"])

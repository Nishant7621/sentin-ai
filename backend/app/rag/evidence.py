"""Extract structured evidence from the licensed, page-tagged demo corpus."""
from collections import defaultdict
import re

from app.agent.tools.calculator_tool import CalculatorTool
from app.guardrails.injection_defense import InjectionDefender


def pages(store, client, allowed):
    groups = defaultdict(list)
    for chunk in store.chunks:
        if chunk["report_id"] in allowed:
            groups[chunk["report_id"], chunk["page"]].append(chunk["text"])
    for (rid, page), parts in groups.items():
        yield InjectionDefender.sanitize_retrieved_chunk(
            {"report_id": rid, "page": page, "text": "\n\n".join(parts)}, client
        )


def metrics(page):
    """Parse the baseline paragraph, keeping its page for provenance."""
    text = page["text"]
    match = re.search(
        r"The global (.+?) market was valued at USD (\d+(?:\.\d+)?) billion in (\d{4})"
        r"|Global (.+?) shipments reached a market value of USD (\d+(?:\.\d+)?) billion in (\d{4})"
        r"|The global (.+?) market (?:stood at|was estimated at) USD (\d+(?:\.\d+)?) billion in (\d{4})"
        r"|The (.+?) market reached USD (\d+(?:\.\d+)?) billion in (\d{4})", text, re.I
    )
    rate = re.search(r"CAGR of (\d+(?:\.\d+)?)%[^\n]*?(\d{4})\s*(?:to|and|-)\s*(\d{4})", text)
    if not match or not rate:
        return None
    name, amount, year = [v for v in match.groups() if v]
    shares = {}
    for region, pattern in {
        "APAC": r"(?:Asia-Pacific \(APAC\)|APAC Share of Physical Hardware \(2024\)|Asia-Pacific accounts for|Asia-Pacific)",
        "North America": "North America",
        "Europe": "Europe",
        "Rest of the World": r"Rest of the World \(RoW\)"
    }.items():
        share = re.search(pattern + r"[:* (]+(\d+(?:\.\d+)?)%", text)
        if share:
            shares[region] = float(share[1])
    scope = name
    if "Turnkey Scope" in text:
        scope = "Smart water meters · turnkey hardware, software and services"
    elif "Hardware Only" in text:
        scope = "Smart water meters · physical hardware only"
    return dict(report_id=page["report_id"], page=page["page"], scope=scope,
                base=float(amount), year=int(year), rate=float(rate[1]),
                start=int(rate[2]), end=int(rate[3]), shares=shares)


def projection(metric, target, region=None):
    return CalculatorTool.calculate_cagr_projection(
        metric["base"], metric["rate"], metric["year"], target,
        metric["start"], metric["shares"][region] if region else 100
    )


def forecasts(store, client):
    allowed = store.get_allowed_reports(client)
    rows = []
    for page in pages(store, client, allowed):
        m = metrics(page)
        if m:
            m["series"] = [projection(m, y)["primary_estimate"]
                           for y in range(m["year"], m["end"] + 1)]
            if "APAC" in m["shares"] and m["report_id"] != "R-103":
                m["apac_estimate"] = projection(m, m["end"], "APAC")["primary_estimate"]
            rows.append(m)
    return rows

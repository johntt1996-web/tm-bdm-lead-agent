#!/usr/bin/env python3
"""Check an AI lead record against the raw source text before it reaches the BDM.

Usage:
  python3 check_lead.py LEAD.json RAW.txt [--profile company_profile.json]

Exit code 0 = OK for the BDM's queue, 1 = errors (send back to the AI or to a person).
Python standard library only.
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).parent
SCHEMA = json.loads((HERE / "lead.schema.json").read_text())

OPT_OUT = "If this isn't relevant, just reply and I won't contact you again."
BANNED = ["hope this email finds you", "leading", "best-in-class", "best in class", "solutions", "synergy",
          "\u2705", "\u2192", "->", "!", "\u00a3", "artificial intelligence", " ai ", "a.i.", "chatgpt"]
CLAIM_WORDS = ["nhss", "chapter 8", "24/7", "iso ", "chas", "constructionline", "accredit", "certified", "registered",
               "safecontractor", "years' experience", "years experience"]
ALLOWED_PLACEHOLDERS = {"{{bdm_name}}", "{{company_name}}", "{{bdm_phone}}"}


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9£ ]", " ", (s or "").lower())).strip()


# ---------- small JSON Schema subset validator ----------
def resolve(node):
    while "$ref" in node:
        node = SCHEMA["$defs"][node["$ref"].split("/")[-1]]
    return node


def validate(value, node, path, errs):
    node = resolve(node)
    if "const" in node and value != node["const"]:
        errs.append(f"{path}: must be {node['const']!r}")
    if "enum" in node and value not in node["enum"]:
        errs.append(f"{path}: {value!r} not one of {node['enum']}")
        return
    t = node.get("type")
    if t:
        types = t if isinstance(t, list) else [t]
        ok = any((tt == "string" and isinstance(value, str)) or (tt == "integer" and isinstance(value, int) and not isinstance(value, bool))
                 or (tt == "number" and isinstance(value, (int, float)) and not isinstance(value, bool))
                 or (tt == "boolean" and isinstance(value, bool)) or (tt == "null" and value is None)
                 or (tt == "array" and isinstance(value, list)) or (tt == "object" and isinstance(value, dict)) for tt in types)
        if not ok:
            errs.append(f"{path}: wrong type ({type(value).__name__}, expected {t})")
            return
    if isinstance(value, str):
        if len(value) < node.get("minLength", 0):
            errs.append(f"{path}: too short")
        if "maxLength" in node and len(value) > node["maxLength"]:
            errs.append(f"{path}: longer than {node['maxLength']} characters")
    if isinstance(value, int) and not isinstance(value, bool) and "minimum" in node and value < node["minimum"]:
        errs.append(f"{path}: below {node['minimum']}")
    if isinstance(value, dict):
        for k in node.get("required", []):
            if k not in value:
                errs.append(f"{path}: missing field '{k}'")
        props = node.get("properties", {})
        for k, v in value.items():
            if k in props:
                validate(v, props[k], f"{path}.{k}", errs)
            elif node.get("additionalProperties") is False:
                errs.append(f"{path}: unexpected field '{k}'")
    if isinstance(value, list) and "items" in node:
        for i, v in enumerate(value):
            validate(v, node["items"], f"{path}[{i}]", errs)



def check(lead, raw, profile):
    errs = []
    validate(lead, SCHEMA, "lead", errs)
    if errs:
        return errs
    R = norm(raw)

    def verbatim(src, where):
        if src and norm(src) not in R:
            errs.append(f"{where}: source_text is not in the raw text: \"{src}\"")

    # L1 every quoted fact is really in the source
    for i, r in enumerate(lead["relevance_reasons"]):
        verbatim(r["source_text"], f"relevance_reasons[{i}]")
    for i, t in enumerate(lead["project"]["tm_needs"]):
        if t["inferred"]:
            if not t.get("reason"):
                errs.append(f"tm_needs[{i}] {t['need']}: inferred but no reason given")
        elif not t["source_text"]:
            errs.append(f"tm_needs[{i}] {t['need']}: marked as stated but has no source_text")
        else:
            verbatim(t["source_text"], f"tm_needs[{i}] {t['need']}")
    for i, p in enumerate(lead["parties"]):
        if norm(p["name"]) not in R:
            errs.append(f"parties[{i}]: '{p['name']}' does not appear in the raw text (invented?)")
        verbatim(p["source_text"], f"parties[{i}]")
    for field in ("source_ref",):
        v = lead[field]
        if v and norm(v) not in R:
            errs.append(f"{field} '{v}' does not appear in the raw text")
    pc = lead["project"]["postcode"]
    if pc and norm(pc) not in R:
        errs.append(f"postcode '{pc}' does not appear in the raw text")
    for road in lead["project"]["road_names"]:
        if norm(road) not in R:
            errs.append(f"road '{road}' does not appear in the raw text")

    # L2 dates and money: stated means quoted
    tl, sz = lead["timeline"], lead["size"]
    if tl["basis"] == "stated":
        if not tl["source_text"]:
            errs.append("timeline: basis 'stated' but no source_text")
        else:
            verbatim(tl["source_text"], "timeline")
    if tl["basis"] == "estimated" and not any(re.search(r"start|date|timeline|programme|when", f, re.I) for f in lead["facts_to_verify"]):
        errs.append("timeline is estimated but facts_to_verify doesn't ask the BDM to check it")
    if sz["basis"] == "stated":
        verbatim(sz["source_text"], "size")
        digits_raw = re.sub(r"[^0-9]", " ", raw).split()
        for k in ("value_gbp_low", "value_gbp_high"):
            v = sz[k]
            if v is not None and str(v) not in "".join(re.sub(r"[^0-9]", "", raw)) :
                errs.append(f"size.{k} {v} is not in the raw text")
    elif sz["value_gbp_low"] or sz["value_gbp_high"]:
        errs.append("size has a value but basis is not 'stated'; values must come from the record")

    # L3 relevance and next action hang together
    act = lead["next_action"]
    if lead["relevant"] != (act != "reject"):
        errs.append(f"relevant={lead['relevant']} does not match next_action '{act}'")
    if act == "reject" and not lead["reject_reason"]:
        errs.append("rejected without a reject_reason")
    if lead["relevant"] and not lead["relevance_reasons"]:
        errs.append("relevant lead with no relevance_reasons")
    if lead["relevant"] and lead["relevance_score"] < 40:
        errs.append(f"relevance_score {lead['relevance_score']} is under 40 but the lead isn't rejected")
    if not lead["relevant"] and lead["relevance_score"] >= 70:
        errs.append(f"relevance_score {lead['relevance_score']} says clear TM need but the lead is rejected")

    # L4 who we contact
    parties = {p["name"]: p for p in lead["parties"]}
    if lead["relevant"] and lead["parties"] and all(p["entity_type"] == "individual" for p in lead["parties"]):
        errs.append("the only parties are individuals; this must be rejected")
    ct = lead["contact_target"]
    if ct:
        if ct["entity_type"] == "individual" or parties.get(ct["party_name"], {}).get("entity_type") == "individual":
            errs.append(f"contact_target '{ct['party_name']}' is an individual; never market to individuals")
        if ct["party_name"] not in parties:
            errs.append(f"contact_target '{ct['party_name']}' is not one of the parties")
    contractors = [p for p in lead["parties"] if p["role"] == "principal_contractor" and p["entity_type"] == "company"]
    if act == "email_contractor":
        if not contractors:
            errs.append("next_action is email_contractor but no company principal contractor is named in the record")
        if not ct or ct["role"] != "principal_contractor":
            errs.append("email_contractor must target the principal contractor")
        if not lead["email_draft"]:
            errs.append("email_contractor but no email_draft")
    elif lead["email_draft"]:
        errs.append(f"email drafted but next_action is '{act}'; only email_contractor gets an email")
    if contractors and act == "research_contractor":
        errs.append("a principal contractor is named, so the contractor doesn't need researching")
    if lead["source_type"] == "tender_notice" and act == "email_contractor":
        errs.append("tender notice: the contractor isn't appointed yet (monitor_award or bid_direct)")

    # L5 the email itself
    em = lead["email_draft"]
    if em:
        if ct and em["to_party"] != ct["party_name"]:
            errs.append(f"email is to '{em['to_party']}' but contact_target is '{ct['party_name']}'")
        body, low = em["body"], " " + em["body"].lower() + " "
        n = len(re.findall(r"[A-Za-z0-9'’/-]+", body.replace(OPT_OUT, "")))
        if not 70 <= n <= 130:
            errs.append(f"email body is {n} words (70-130, not counting the opt-out line)")
        if OPT_OUT not in body:
            errs.append("email is missing the opt-out line")
        for b in BANNED:
            if b in low or b in em["subject"].lower():
                errs.append(f"email uses banned word or symbol: '{b.strip()}'")
        if re.search(r"^\s*([-*•]|\d+\.)\s", body, re.M):
            errs.append("email uses bullet points")
        for ph in set(re.findall(r"\{\{[^}]+\}\}", body)) - ALLOWED_PLACEHOLDERS:
            errs.append(f"email has an unfilled placeholder {ph}")
        if not all(p in body for p in ("{{bdm_name}}", "{{company_name}}")):
            errs.append("email must be signed with {{bdm_name}} and {{company_name}}")
        if len(em["subject"].split()) > 8:
            errs.append("subject is over 8 words")
        hooks = [lead["source_ref"], lead["project"]["postcode"], *lead["project"]["road_names"]]
        if not any(h and h.lower() in (em["subject"] + " " + body).lower() for h in hooks):
            errs.append("email doesn't mention the site (road, postcode or reference); too generic")
        claims = [c for c in profile["claims"] if c.lower() in low]
        if len(claims) > 1:
            errs.append(f"email makes {len(claims)} claims (max 1): {claims}")
        stripped = low
        for c in profile["claims"]:
            stripped = stripped.replace(c.lower(), " ")
        for w in CLAIM_WORDS:
            if w in stripped:
                errs.append(f"email makes a claim not in the company profile: '{w.strip()}'")
        nums = set(re.findall(r"\d+", stripped)) - {"1", "2", "3", "4"}
        raw_nums = set(re.findall(r"\d+", raw))
        for x in sorted(nums - raw_nums):
            errs.append(f"email states the number {x}, which isn't in the record")
        if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", body):
            errs.append("email body contains an email address; the BDM adds addresses by hand")
    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lead")
    ap.add_argument("raw")
    ap.add_argument("--profile", default=str(HERE / "company_profile.json"))
    a = ap.parse_args()
    lead = json.loads(Path(a.lead).read_text())
    raw = Path(a.raw).read_text()
    profile = json.loads(Path(a.profile).read_text())
    errs = check(lead, raw, profile)
    print(f"{a.lead}: {'PASS' if not errs else 'FAIL'}  ({len(errs)} error(s))  next_action={lead.get('next_action')}")
    for e in errs:
        print("  ERROR ", e)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()

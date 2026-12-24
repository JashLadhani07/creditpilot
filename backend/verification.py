"""A user or lender saying 'resolved' is never proof. Only a later-dated report is."""

def check(account, dispute, rows):
    base, field, expected = dispute.get("baseline"), dispute.get("field"), str(dispute.get("expected", "")).strip().lower()
    if not base:
        return "Needs review: no starting report"
    later = [r for r in rows if r.report_date > base["date"]]
    if not later:
        return "Awaiting a newer report"
    found = next((a for a in later[-1].data["accounts"] if a["name"].strip().casefold() == account.strip().casefold()), None)
    if not found:
        return "Needs review: account not in the newer report"
    if not field or not expected:
        return "Needs review: no correct value recorded"
    if found.get(field) is None:
        return "Needs review: value missing in the newer report"
    return "Correction verified in report" if str(found[field]).lower() == expected else "Not corrected in the latest report"

NEXT = {"draft": "Prepare and file the dispute", "filed": "Follow up on the dispute", "rejected": "Review the rejection of the dispute",
        "resolved": "Check your next report: you marked resolved", "lender_resolved": "Check your next report: lender confirmed"}

def roadmap(actions, disputes, rows):
    """Each saved dispute replaces the plain 'verify' action for its account."""
    for d in disputes:
        actions = [a for a in actions if a["key"] != f"verify:{d.account}"]
        result = check(d.account, d.data, rows)
        done = result.startswith("Correction verified")
        actions.insert(len([a for a in actions if a["severity"] == 1]), {"key": f"dispute:{d.account}", "kind": "dispute",
            "name": d.account, "severity": 1, "dispute": True, "done": done,
            "title": f"{'Correction verified' if done else NEXT[d.data['status']]} ({d.account})", "why": f"Report check: {result}."})
    return actions

"""Draft extraction. Unknown values stay None and the user reviews everything."""
import re

def money(block, label):
    m = re.search(label + r"\s*[:\-]?\s*(?:₹|Rs\.?)?\s*(\d[\d,]*)", block, re.I)
    return int(m[1].replace(",", "")) if m else None

NAMES = r"(?:Member|Lender|Subscriber|Institution|Credit Grantor)(?: Name)?\s*:"

def extract(text):
    if re.search(r"^(card|loan)\s*\|", text, re.M):
        from main import parse_lines
        return parse_lines(text)
    accounts, seen = [], {}
    for block in re.split(f"(?={NAMES})", text, flags=re.I):
        name = re.match(NAMES + r"\s*(.+?)(?:\s{2,}|\s+Account |\n|$)", block, re.I)
        if not name:
            continue
        n = name[1].strip()[:50]
        seen[n] = seen.get(n, 0) + 1
        overdue = money(block, r"(?:Amount Overdue|Overdue Amount|Past Due Amount|Amount Past Due)")
        closed = re.search(r"Date Closed\s*[:\-]?\s*\d", block, re.I)
        accounts.append({"name": n if seen[n] == 1 else f"{n} ({seen[n]})",
            "type": "card" if re.search(r"Account Type\s*[:\-]?\s*.*Credit Card", block, re.I) else "loan",
            "status": "closed" if closed else "overdue" if overdue else "active",
            "limit": money(block, r"(?:Credit Limit|Sanctioned Limit)"), "balance": money(block, r"(?:Current Balance|Outstanding Balance|Current Bal\.?)"),
            "overdue": overdue, "min_due": money(block, r"(?:EMI Amount|Instal?lment Amount|Minimum Amount Due)")})
    if not accounts:
        raise ValueError("Unrecognised")
    wanted = ["limit", "balance", "overdue", "min_due"]
    gaps = [f"{a['name']}: not extracted: " + ", ".join(k.replace("_", " ") for k in wanted if a[k] is None) for a in accounts if any(a[k] is None for k in wanted)]
    found = sum(a[k] is not None for a in accounts for k in wanted)
    return {"accounts": accounts, "enquiries": [], "warnings": [
        "Experimental extraction: compare every value with your report.",
        f"Extraction quality: {found} of {len(accounts) * 4} key values found. Repayment history was not extracted.", *gaps,
        "Enquiries were not extracted. Add them yourself, along with any missing accounts and minimum dues."]}

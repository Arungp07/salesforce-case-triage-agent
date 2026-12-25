"""Compare keyword search with vector search on questions written in different words.

Run:  python retrieval_evals.py        (free: no Claude API calls)
Prints, for every question, the article each method returned first, then a summary.
"""
import rag

# (question, expected article id). Questions deliberately avoid the article's own wording.
QUESTIONS = [
    ("I got a new phone and can't get the verification code", "KA-4"),
    ("we keep getting thrown back to the sign in screen after SSO", "KA-5"),
    ("my weekly report email stopped arriving after the owner left", "KA-6"),
    ("integration returns request limit exceeded error", "KA-7"),
    ("after uploading the spreadsheet we have the same customer twice", "KA-8"),
    ("emails sent to the support address are not turning into cases", "KA-9"),
    ("automation threw an error and nobody was notified", "KA-10"),
    ("salesperson says the contract value box is missing on the opportunity", "KA-11"),
    ("changes made on the plane are still pending on my phone", "KA-12"),
    ("executive dashboard takes forever to open", "KA-13"),
    ("new customer never received their welcome email for the portal", "KA-14"),
    ("I can't log in, my account is locked", "KA-1"),
    ("month-end invoices are not arriving in SAP", "KA-2"),
    ("the exported Excel file has no data", "KA-3"),
]
# Questions with no good article: the search should return nothing above MIN_SCORE.
OUT_OF_SCOPE = [
    "what is on the cafeteria menu today",
    "how do I change the toner in the office printer",
    "handheld scanner app freezes or closes unexpectedly when scanning",
    "barcode scanner firmware crashes on boot after an update",
]


def keyword_search(query: str, k: int = 3) -> list:
    """The old approach: any word longer than 3 letters that appears in the article."""
    words = [w for w in query.lower().split() if len(w) > 3]
    hits = [a for a in rag.load_articles() if any(w in (a["title"] + " " + a["body"]).lower() for w in words)]
    return [a["id"] for a in hits[:k]]


def main():
    rag.build_index()
    kw1 = kw3 = vec1 = vec3 = 0
    print(f"{'expected':8} {'keyword top-3':26} {'vector top-3 (score)':40} question")
    for question, expected in QUESTIONS:
        kw = keyword_search(question)
        vec = rag.search(question, k=3, min_score=0)  # min_score 0: see every score
        vec_ids = [h["id"] for h in vec]
        kw1 += kw[:1] == [expected]
        kw3 += expected in kw
        vec1 += vec_ids[:1] == [expected]
        vec3 += expected in vec_ids
        shown = ", ".join(f"{h['id']} ({h['score']})" for h in vec)
        print(f"{expected:8} {', '.join(kw) or '-':26} {shown:40} {question[:45]}")

    print("\nOut-of-scope questions (best score should be below MIN_SCORE =", rag.MIN_SCORE, ")")
    wrong = 0
    for question in OUT_OF_SCOPE:
        best = rag.search(question, k=1, min_score=0)[0]
        ok = best["score"] < rag.MIN_SCORE
        wrong += not ok
        print(f"  {'OK  ' if ok else 'FAIL'} best {best['id']} ({best['score']})  {question}")

    n = len(QUESTIONS)
    print(f"\nKeyword: top-1 {kw1}/{n}, top-3 {kw3}/{n}")
    print(f"Vector:  top-1 {vec1}/{n}, top-3 {vec3}/{n}")
    print(f"Out-of-scope handled: {len(OUT_OF_SCOPE) - wrong}/{len(OUT_OF_SCOPE)}")


if __name__ == "__main__":
    main()

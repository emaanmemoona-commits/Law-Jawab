"""
Day 7 (Person B): seed the demo accounts and a ready-to-show case workspace.

Creates, if they do not exist yet:
  * 3 demo users, one per role:  admin@lawjawab.pk / lawyer@lawjawab.pk / student@lawjawab.pk
  * 1 workspace owned by the lawyer: a post-arrest bail case under
    Sections 420/468/471 PPC, with facts, the governing provisions and
    matching Supreme Court judgments from OUR corpus already attached.

Built on Person A's models (app.models.user / role / legal_corpus) and his
password rules (app.auth.passwords.hash_password: 12+ chars, upper, lower, digit).
Safe to run twice: existing users / the existing demo workspace are left alone.

The case facts are FICTIONAL (demo only). The law and judgments it points to
are real entries from the corpus (run scripts/load_corpus.py first so the
workspace can link to their database ids).

Usage (from the repo root, with the database migrated):
    $env:DATABASE_URL = "postgresql+psycopg://lawjawab:lawjawab_dev_pass@localhost:5432/lawjawab"
    $env:SECRET_KEY   = "<the same secret the backend uses>"
    python scripts/seed_demo.py
Optional: $env:DEMO_PASSWORD = "YourOwnDemoPass2026"  (else a default demo password is used)
"""

from __future__ import annotations

import os
import sys

import _paths  # noqa: F401

try:
    from sqlalchemy import select

    from app.auth.passwords import hash_password
    from app.db.session import SessionLocal
    from app.models.legal_corpus import Judgment, Law, Provision, Workspace, WorkspaceItem
    from app.models.role import Role
    from app.models.user import User
except Exception as exc:  # settings validation, missing driver, etc.
    sys.exit(f"Could not load the backend ({exc}).\n"
             "Set DATABASE_URL and SECRET_KEY first (see the top of this file).")

DEFAULT_PASSWORD = "LawJawab@Demo2026"  # demo only - meets Person A's password rules

DEMO_USERS = [
    # (role keyword to match an existing role, email, full name)
    ("admin", "admin@lawjawab.pk", "Demo Admin"),
    ("lawyer", "lawyer@lawjawab.pk", "Ayesha Khan (Demo Lawyer)"),
    ("student", "student@lawjawab.pk", "Bilal Ahmed (Demo Student)"),
]

WORKSPACE_TITLE = "Demo: Post-arrest bail - FIR 42/2026 (Sections 420/468/471 PPC)"

CASE_FACTS = (
    "FICTIONAL DEMO CASE. The client, Mr. Imran Saeed, was arrested on 02.11.2026 in FIR No. 42/2026, "
    "Police Station Shalimar, Islamabad, under Sections 420, 468 and 471 PPC. The complainant alleges "
    "the client sold him two residential plots on the basis of forged allotment letters. Investigation is "
    "complete and the challan has been submitted; the client is no longer required for investigation. "
    "The documents are in police custody, the offences under Sections 420 and 471 PPC fall outside the "
    "prohibitory clause of Section 497(1) CrPC, and a co-accused has already been granted bail. "
    "Goal: post-arrest bail under Section 497(2) CrPC (further inquiry)."
)

KEY_PROVISIONS = [("CrPC", "497"), ("CrPC", "496"), ("PPC", "420"), ("PPC", "468"),
                  ("PPC", "471"), ("Constitution", "10A")]
KEY_JUDGMENTS = [
    # (case, part of its official scp.gov.pk URL from data/sources.csv, why it matters)
    ("Crl.P. 813/2026", "crl.p._813_2026", "Same offences (420/468/471 PPC); post-arrest bail granted."),
    ("Crl.P. 709/2026", "crl.p._709_2026", "Post-arrest bail granted by the Supreme Court."),
    ("Crl.P. 251-P/2026", "crl.p._251_p_2026", "Contrary outcome: leave refused, petition dismissed."),
]


def find_role(db, keyword: str) -> Role:
    """Use Person A's existing role whose name contains the keyword; create it if missing."""
    for role in db.scalars(select(Role)).all():
        if keyword in role.name.lower():
            return role
    role = Role(name=keyword)
    db.add(role)
    db.flush()
    print(f"  created role '{keyword}' (none existed)")
    return role


def main() -> int:
    password = os.getenv("DEMO_PASSWORD", DEFAULT_PASSWORD)
    password_hash = hash_password(password)  # raises if it breaks Person A's rules

    with SessionLocal() as db:
        users: dict[str, User] = {}
        print("Demo users")
        for keyword, email, name in DEMO_USERS:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(email=email, full_name=name, password_hash=password_hash,
                            role_id=find_role(db, keyword).id, is_active=True)
                db.add(user)
                db.flush()
                print(f"  + {email:24} role={keyword}")
            else:
                print(f"  = {email:24} already exists (left unchanged)")
            users[keyword] = user

        print("Demo workspace")
        owner = users["lawyer"]
        ws = db.scalar(select(Workspace).where(Workspace.owner_id == owner.id,
                                               Workspace.title == WORKSPACE_TITLE))
        if ws is not None:
            print(f"  = already exists (id {ws.id}), left unchanged")
        else:
            ws = Workspace(owner_id=owner.id, title=WORKSPACE_TITLE)
            db.add(ws)
            db.flush()
            items: list[tuple[str, object]] = [
                ("facts", {"text": CASE_FACTS}),
                ("note", "Grounds: (1) further inquiry under s.497(2) CrPC; (2) 420/471 PPC outside the "
                         "prohibitory clause; (3) investigation complete, documents with police; "
                         "(4) rule of consistency with the co-accused; (5) Article 10A - fair trial."),
            ]
            linked = 0
            for short, number in KEY_PROVISIONS:
                prov = db.scalar(select(Provision).join(Law, Law.id == Provision.law_id)
                                 .where(Law.short_name == short, Provision.number == number))
                items.append(("provision", {
                    "label": f"{'Article' if short == 'Constitution' else 'Section'} {number} {short}",
                    "provision_id": prov.id if prov else None,
                    "heading": prov.heading if prov else None,
                    "status": prov.status if prov else None,
                }))
                linked += prov is not None
            for case_ref, url_part, why in KEY_JUDGMENTS:
                # The official URL comes from our sources sheet, so it is an exact match.
                judg = db.scalar(select(Judgment).where(Judgment.official_url.contains(url_part)))
                items.append(("judgment", {
                    "case": case_ref,
                    "title": judg.title if judg else None,
                    "judgment_id": judg.id if judg else None,
                    "official_url": judg.official_url if judg else None,
                    "relevance": why,
                }))
                linked += judg is not None
            for item_type, content in items:
                db.add(WorkspaceItem(workspace_id=ws.id, item_type=item_type, content=content))
            total = len(KEY_PROVISIONS) + len(KEY_JUDGMENTS)
            print(f"  + created '{WORKSPACE_TITLE}' (id {ws.id}) with {len(items)} items; "
                  f"{linked}/{total} linked to library records")
            if linked < total:
                print("    (run scripts/load_corpus.py first, then delete this workspace and re-run, "
                      "to link the rest)")
        db.commit()

    print("\nLogin with any demo account using the demo password"
          + (" from DEMO_PASSWORD." if os.getenv("DEMO_PASSWORD") else f": {password}"))
    print("Demo-only credentials: change or remove them before any real deployment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

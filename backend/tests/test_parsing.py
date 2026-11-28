"""Tests for the statute and judgment parsers."""

from app.services.parsing import parse_judgment, parse_statute

# Looks like a Pakistan Code PDF: table of contents first, then the real text.
STATUTE = """THE CODE OF CRIMINAL PROCEDURE, 1898
CONTENTS
SECTIONS
496. In what cases bail to be taken.
497. When bail may be taken in case of non-bailable offence.
498. Power to direct admission to bail or reduction of bail.
Page 1 of 300

496. In what cases bail to be taken. When any person other than a person accused
of a non-bailable offence is arrested or detained without warrant by an officer in
charge of a police station, such person shall be released on bail.
497. When bail may be taken in case of non-bailable offence. (1) When any person
accused of any non-bailable offence is arrested he may be released on bail, but he
shall not be so released if there appear reasonable grounds for believing that he has
been guilty of an offence punishable with death or imprisonment for life:
Provided that the Court may direct that any person under the age of sixteen years
or any woman or any sick or infirm person be released on bail.
(2) If it appears to such officer or Court that there are not reasonable grounds
for believing that the accused has committed a non-bailable offence, the accused
shall be released on bail.
Explanation. An offence punishable with imprisonment for ten years is not covered.
498. Power to direct admission to bail or reduction of bail. The amount of every
bond shall be fixed with due regard to the circumstances of the case.
2
SCHEDULE II
Tabular statement of offences.
"""

CONSTITUTION = """10. Safeguards as to arrest and detention.- (1) No person who is arrested shall
be detained in custody without being informed of the grounds for such arrest.
10A. Right to fair trial.- For the determination of his civil rights and
obligations or in any criminal charge against him a person shall be entitled to a
fair trial and due process.
11. Slavery, forced labour, etc., prohibited.- (1) Slavery is non-existent and
forbidden.
"""

JUDGMENT = """IN THE SUPREME COURT OF PAKISTAN
(Appellate Jurisdiction)
PRESENT:
Mr. Justice Umar Ata Bandial, CJ
Mr. Justice Syed Mansoor Ali Shah, J

Criminal Petition No. 1234 of 2021
(Against the order dated 05.03.2021 of the Lahore High Court)

Muhammad Ali ... Petitioner
versus
The State ... Respondent

Date of hearing: 12.04.2022

JUDGMENT
Bail is a rule and refusal an exception, as held in PLD 1995 SC 34 and
reaffirmed in 2020 SCMR 1234. See also 2019 YLR 456.
"""


def test_statute_skips_table_of_contents_and_keeps_real_sections():
    provisions = parse_statute(STATUTE, "CrPC")
    assert [p.number for p in provisions] == ["496", "497", "498"]
    s497 = provisions[1]
    assert s497.heading == "When bail may be taken in case of non-bailable offence"
    assert "reasonable grounds" in s497.text  # body is the real text, not the TOC line
    assert len(s497.provisos) == 1 and s497.provisos[0].startswith("Provided that")
    assert len(s497.explanations) == 1
    assert s497.subsection_count == 2
    assert s497.status == "unverified"


def test_statute_stops_at_schedule_and_drops_page_numbers():
    last = parse_statute(STATUTE, "CrPC")[-1]
    assert "Tabular statement" not in last.text
    assert "Page 1 of" not in last.text


def test_constitution_articles_with_letters():
    provisions = parse_statute(CONSTITUTION, "Constitution")
    assert [p.number for p in provisions] == ["10", "10A", "11"]
    assert provisions[1].heading == "Right to fair trial"
    assert provisions[1].label == "Article 10A Constitution"


def test_judgment_metadata():
    meta = parse_judgment(JUDGMENT)
    assert meta.court == "Supreme Court of Pakistan"
    assert meta.case_number == "Criminal Petition No. 1234 of 2021"
    assert meta.decision_date == "2022-04-12"  # labelled date wins over the earlier one
    assert meta.petitioner == "Muhammad Ali"
    assert meta.respondent == "The State"
    assert meta.title == "Muhammad Ali v. The State"
    assert len(meta.bench) == 2
    assert meta.cited_cases == ["PLD 1995 SC 34", "2020 SCMR 1234", "2019 YLR 456"]


def test_judgment_never_guesses_missing_fields():
    meta = parse_judgment("Some random text with no court and no date.")
    assert meta.court is None and meta.decision_date is None and meta.title is None


def test_amendment_markers_from_pakistan_code():
    text = (
        "10. Safeguards as to arrest and detention.- (1) No person who is arrested shall be detained.\n"
        "1[10A. Right to fair trial.- For the determination of his civil rights a person shall be entitled to a fair trial.]\n"
        "11. Slavery, forced labour, etc., prohibited.- (1) Slavery is non-existent and forbidden.\n"
    )
    assert [p.number for p in parse_statute(text, "Constitution")] == ["10", "10A", "11"]


def test_supreme_court_website_header_style():
    text = """IN THE SUPREME COURT OF PAKISTAN
(Appellate Jurisdiction)
PRESENT:
Mr. Justice Qazi Faez Isa, CJ
Mr. Justice Athar Minallah, J

Criminal Petition No.1234-L of 2021
(Against the order dated 5th March, 2021 of the Lahore High Court)

Muhammad Ali ...Petitioner(s)
Versus
The State etc. ...Respondent(s)

Date of Hearing: 7th April, 2022
JUDGMENT
"""
    meta = parse_judgment(text)
    assert meta.case_number == "Criminal Petition No.1234-L of 2021"
    assert meta.petitioner == "Muhammad Ali"
    assert meta.respondent.startswith("The State")
    assert meta.decision_date == "2022-04-07"
    assert meta.citation is None  # not printed in the header, so we do not invent one


# ---- real layouts seen in the team's downloaded PDFs (Nov 27) ----

CONSTITUTION_MARGIN_STYLE = """CONTENTS
9. Security of person.
9A. Clean and healthy environment.
10. Safeguards as to arrest and detention.
10A. Right to fair trial.
11. Slavery, forced labour, etc., prohibited.
(i)
Security of 9. No person shall be deprived of life or liberty save in
person. accordance with law.
Clean and 9A. Every person shall be entitled to a clean and
healthy environment. healthy sustainable environment.]
Safeguards as 10. (1) No person who is arrested shall be detained in
to arrest and custody without being informed, as soon as may be, of the
detention.
grounds for such arrest, nor shall he be denied the right to consult
and be defended by a legal practitioner of his choice.
Right to fair 10A. For the determination of his civil rights and obligations
trial. or in any criminal charge against him a person shall be entitled
to a fair trial and due process. The rights under Article 10. The State shall protect them.
Slavery, forced 11. (1) Slavery is non-existent and forbidden.
labour, etc.,
prohibited.
"""


def test_constitution_margin_headings():
    provs = parse_statute(CONSTITUTION_MARGIN_STYLE, "Constitution")
    assert [p.number for p in provs] == ["9", "9A", "10", "10A", "11"]
    art10 = provs[2]
    assert art10.heading == "Safeguards as to arrest and detention"  # from the contents page
    assert art10.text.startswith("(1) No person who is arrested shall be detained in")
    assert "to arrest and custody" not in art10.text  # leaked margin words removed
    assert "custody without being informed" in art10.text
    assert "detention.\n" not in art10.text
    assert provs[3].heading == "Right to fair trial"
    assert "fair trial and due process" in provs[3].text  # "under Article 10." is not a header
    assert provs[4].heading == "Slavery, forced labour, etc., prohibited"


CRPC_GLUED_FOOTNOTE = """54. When police may arrest without warrant
55. Arrest of vagabonds, habitual robbers, etc
56. Procedure when police officer deputes subordinate to arrest without warrant
54. When police may arrest without warrant.__ (1) Any police officer may, without an order
from a Magistrate and without a warrant, arrest any person.
(2) 5[* * * * * * *]
655. Arrest of vagabonds, habitual robbers, etc.__ (1) Any officer in charge of a police station
may, in like manner, arrest or cause to be arrested__
56. Procedure when police officer deputes subordinate to arrest without warrant.__ (1) When
any officer in charge of a police station requires any officer subordinate to him to arrest.
"""


def test_glued_footnote_number_is_repaired():
    provs = parse_statute(CRPC_GLUED_FOOTNOTE, "CrPC")
    assert [p.number for p in provs] == ["54", "55", "56"]
    assert provs[1].heading == "Arrest of vagabonds, habitual robbers, etc"
    assert provs[1].text.startswith("(1) Any officer in charge of a police station")
    assert provs[0].heading == "When police may arrest without warrant"  # "__" ends the heading


PPC_STYLE = """6. Definitions in the Code to be understood subject to exceptions
7. Sense of expression once explained
8. Gender
9. Number
7. Sense of expression once explained. Every expression which is explained in any part
of this Code is used in every part of this Code in conformity with the explanation.
8. Gender. The pronoun "he" and its derivatives are used of any person, whether male or
female.
9. Number. Unless the contrary appears from the context, words importing the singular
number include the plural number.
"""


def test_ppc_short_sections_kept():
    provs = parse_statute(PPC_STYLE, "PPC")
    assert [p.number for p in provs] == ["7", "8", "9"]
    assert provs[1].heading == "Gender"
    assert provs[1].text.startswith('The pronoun "he"')


def test_margin_title_ending_with_full_stop():
    text = """5. Loyalty to State and obedience to Constitution and law.
6. High treason.
7. Definition of the State.
Loyalty to 5. (1) Loyalty to the State is the basic duty of every citizen.
State and (2) Obedience to the Constitution and law is the inviolable obligation.
obedience to
Constitution and law.
High treason. 6. (1) Any person who abrogates or subverts or suspends or holds in
abeyance the Constitution shall be guilty of high treason.
Definition of 7. In this Part, unless the context otherwise requires, "the State"
the State. means the Federal Government.
"""
    provs = parse_statute(text, "Constitution")
    assert [p.number for p in provs] == ["5", "6", "7"]
    assert provs[1].heading == "High treason"
    assert provs[1].text.startswith("(1) Any person who abrogates")


LIMITATION_STYLE = """CONTENTS
1. Short title, extent and commencement.
2. Definitions.
3. Dismissal of suits, etc., instituted, etc., after period of limitation.
4. Proceedings where Court is closed.
5. Extension of period in certain cases.
1. Short title, extent and commencement. This Act may be called the Limitation Act, 1908.
2. Definitions. In this Act, unless there is anything repugnant in the subject or context.
3. Dismissal of suits. Subject to the provisions contained in sections 4 to 25, every suit
instituted after the period of limitation prescribed shall be dismissed.
4. Proceedings where Court is closed. Where the period of limitation expires on a day when
the Court is closed, the suit may be instituted on the day the Court reopens.
5. Extension of period in certain cases. Any appeal may be admitted after the period.
THE FIRST SCHEDULE
FIRST DIVISION: SUITS
1. For the balance of money advanced in payment of goods. Three years.
2. For compensation for doing an act alleged to be in pursuance of an enactment. Ninety days.
3. For the price of food or drink sold by the keeper of a hotel. One year.
6. Suit for compensation for an act which would, if done, not be actionable. One year.
7. For the wages of a household servant. Three years from when the wages accrue due.
8. For the price of lodging. One year.
"""


def test_schedule_rows_are_not_sections():
    provs = parse_statute(LIMITATION_STYLE, "Limitation Act")
    assert [p.number for p in provs] == ["1", "2", "3", "4", "5"]
    assert "FIRST SCHEDULE" not in provs[-1].text  # the last section stops at the schedule
    assert "household servant" not in provs[-1].text


def test_last_section_is_kept_when_no_schedule():
    text = LIMITATION_STYLE.split("THE FIRST SCHEDULE")[0]
    assert [p.number for p in parse_statute(text, "Limitation Act")] == ["1", "2", "3", "4", "5"]


def test_early_schedule_mention_does_not_cut_the_law():
    body = "\n".join(
        f"{n}. Heading number {n}. The text of article {n} is long enough to be a real provision."
        for n in range(3, 21)
    )
    text = (
        "1. Name of country. Pakistan shall be a Federal Republic to be known as Pakistan.\n"
        "2. State religion. Islam shall be the State religion of Pakistan.\n"
        "SCHEDULE\n"
        "1. A short list item that restarts the numbering early on.\n" + body + "\n"
    )
    numbers = [p.number for p in parse_statute(text, "Constitution")]
    assert numbers == [str(n) for n in range(1, 21)]

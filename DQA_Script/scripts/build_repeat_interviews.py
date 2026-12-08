"""
D.I. Khan repeat interviews: status of the 19 Nov 2026 removal / correction / confirmation review,
plus later cases of the same kind found in the data (duplicates, wrong girl, different household).

The case list is curated (it carries decisions, not just detections). Running this after a new
SurveyCTO export refreshes the "Status in current data" column: whether each form to remove is
still there, and whether each form to correct is still under the wrong girl ID.

Usage (from DQA_Script/):
    python scripts/build_repeat_interviews.py "<fabrication workbook.xlsx>"
Adds or replaces the sheet "Repeat interviews" in that workbook.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SURVEYS = ROOT / "Surveys"

# action, source, girl id (as recorded), girl, village, KEY prefix, form, enumerator/date, reason, correct id
CASES = [
    # ---- 19 Nov review, section 1: remove
    ("Remove", "19 Nov review", "1-14187-24-019fabd1-5", "Hareem Fatima", "Diyal", "uuid:6073cb74", "Mother", "Irum Ikram, 21 Sep",
     "Extra interview; Javairia's interview of the same household is kept.", ""),
    ("Remove", "19 Nov review", "1-14187-24-019fabd1-5", "Hareem Fatima", "Diyal", "uuid:250b8e94", "Father", "Irum Ikram, 21 Sep",
     "Extra interview.", ""),
    ("Remove", "19 Nov review", "1-14187-24-019fabd1-5", "Hareem Fatima", "Diyal", "uuid:21deb248", "Girls", "21 Sep",
     "Extra Girls form (the two forms give the girl's age as 12 and 10).", ""),
    ("Remove", "19 Nov review", "1-29114-23-a1316620-3", "Fidak Zahra", "Thatha Baloch", "uuid:6b2a38b6", "Father", "Shafaq Zahra, 17 Sep",
     "Extra interview.", ""),
    ("Remove", "19 Nov review", "1-29114-23-a1316620-3", "Fidak Zahra", "Thatha Baloch", "uuid:a1576632", "Girls", "17 Sep",
     "Extra Girls form.", ""),
    ("Remove", "19 Nov review", "1-29139-23-9495cdbe-11", "Saira Bibi", "Basti Raham Ali Shah", "uuid:dc9e237c", "Father", "Shafaq Zahra, 15 Sep",
     "Extra interview.", ""),
    ("Remove", "19 Nov review", "1-39399-24-2dcb684d-19", "Areeba Shokat", "Chah Faqeer", "uuid:0e26bc36", "Mother", "Aisha Aman, 5 Nov",
     "Second interview of the same household.", ""),
    ("Remove", "19 Nov review", "1-39399-24-2dcb684d-19", "Areeba Shokat", "Chah Faqeer", "uuid:4a72e9fe", "Father", "Aisha Aman, 5 Nov",
     "Second interview of the same household.", ""),
    ("Remove", "19 Nov review", "1-39399-24-2dcb684d-19", "Areeba Shokat", "Chah Faqeer", "uuid:430752ed", "Girls", "Aisha Aman, 5 Nov",
     "Second Girls form.", ""),
    ("Remove", "19 Nov review", "1-39399-24-d2eb4db7-12", "Aisha", "Chah Faqeer", "uuid:8ca0f900", "Mother", "Naureen Khan, 10 Sep",
     "Extra interview (the two Girls forms give the girl's age as 14 and 10).", ""),
    ("Remove", "19 Nov review", "1-39399-24-d2eb4db7-12", "Aisha", "Chah Faqeer", "uuid:3dea74b9", "Girls", "10 Sep",
     "Extra Girls form.", ""),
    ("Remove", "19 Nov review", "1381", "Asma", "Chah Faqeer", "uuid:4dc28237", "Father", "Irum Ikram, 9 Sep",
     "Extra interview.", ""),
    ("Remove", "19 Nov review", "1381", "Asma", "Chah Faqeer", "uuid:f95728dd", "Girls", "9 Sep",
     "Extra Girls form.", ""),
    # ---- 19 Nov review, section 2: correct
    ("Correct", "19 Nov review", "1-41791-24-3460d8ec-2", "Shumaila Bibi", "Sardari Wala Shumal", "uuid:c11716a4", "Mother", "Aisha Aman, 30 Oct",
     "Wrong girl selected; phone matches tracking data for ID 1540. The two Girls forms give ages 11 and 15, so they are two different girls.", "1540"),
    ("Correct", "19 Nov review", "1-41791-24-3460d8ec-2", "Shumaila Bibi", "Sardari Wala Shumal", "uuid:327cb649", "Father", "Aisha Aman, 30 Oct",
     "Wrong girl selected (father's name still to be confirmed: Muhammad Ahmad or Manzoor Ahmad).", "1540"),
    ("Correct", "19 Nov review", "1-41791-24-3460d8ec-2", "Shumaila Bibi", "Sardari Wala Shumal", "uuid:c141d364", "Girls", "Aisha Aman, 30 Oct",
     "Wrong girl selected.", "1540"),
    ("Correct", "19 Nov review", "1205", "Shehnila (form is for Iqra Bibi)", "Gomal Khurd", "uuid:517e3caf", "Mother", "Shazia Bibi, 5 Nov",
     "Wrong girl selected; the roster lists Iqra Bibi first. A complete father form for Iqra under the correct ID already exists (uuid:74e22ed7, Shazia Bibi, 5 Nov).",
     "1-14343-24-9194deb6-1"),
    # ---- 19 Nov review, section 3: confirm in the field
    ("Confirm", "19 Nov review", "1-29139-24-48de284e-1", "Kiran", "Basti Raham Ali Shah", "uuid:fe004abc", "Mother", "Shazia begum, 15 Sep",
     "Mother Amna bibi; siblings Kiran, Irum, Asiya, Bushra, Bukhtawer. Both interviews recorded phone 03468721947. Girls form: age 14.", ""),
    ("Confirm", "19 Nov review", "1-29139-24-48de284e-1", "Kiran", "Basti Raham Ali Shah", "uuid:85af3c40", "Mother", "Irum Ikram, 16 Sep",
     "Mother Robina bibi; siblings Kiran, Nadia, Noman. Girls form: age 12. Irum's father form says the father lives in another country, yet Shazia begum completed a father interview the day before.", ""),
    ("Confirm", "19 Nov review", "1775", "Aleena", "Himmat", "uuid:fbe4d34f", "Mother", "Shazia Bibi, 11 Sep",
     "Mother Nusrat; siblings Aleena, Ayesha, Muhammad Ahsan, Muhammad Rehman. Phone matches the listing (03467869230).", ""),
    ("Confirm", "19 Nov review", "1775", "Aleena", "Himmat", "uuid:271bf8b1", "Mother", "Irum Ikram, 13 Sep",
     "Mother Kosar bibi; siblings Aleena, Mehreen, Waqas. The same listing phone is recorded here too.", ""),
    ("Confirm", "19 Nov review", "1776", "Kinza", "Himmat", "uuid:5e406c56", "Mother", "Javairia, 11 Sep",
     "Mother Malokan bibi; siblings Kinza, Uzma bibi. Phone does NOT match the listing. Girls form: age 16. Says the father lives in another city, yet Shazia Bibi completed a father interview two days later.", ""),
    ("Confirm", "19 Nov review", "1776", "Kinza", "Himmat", "uuid:d086344b", "Mother", "Shazia Bibi, 13 Sep",
     "Mother Razia bibi; siblings Kinza, Aisha, Anas, Misbah, Rehan. Phone matches the listing (03467840510). Girls form: age 13. Likely the correct household.", ""),
    ("Confirm", "19 Nov review", "1540 (filed as 1-41791-24-3460d8ec-2)", "Shumaila Bibi", "Sardari Wala Shumal", "uuid:327cb649", "Father", "Aisha Aman, 30 Oct",
     "Father's name: form says Muhammad ahmad; other sources say Muhammad Ahmad or Manzoor Ahmad.", ""),
    # ---- new cases of the same kind (not in the 19 Nov list)
    ("Correct", "New", "1-14268-23-62b6c5d5-4", "Aiman (form is for Kainat)", "Lachra", "uuid:bbfe5c56", "Girls", "Shafaq Zahra, 24 Nov",
     "Second Girls form under Aiman's ID; the girl gave her name as Kainat. Kainat (1-14268-24-7963a428-1, father Abdullah Jan) is listed in Lachra, Shafaq did her mother form at 12:45 the same day, and she has no Girls form of her own.",
     "1-14268-24-7963a428-1"),
    ("Remove", "New", "1-14188-23-240d5720-5", "Mamoona (form is for Mahnoor)", "Dhalla", "uuid:22504a29", "Girls", "Irum Ikram, 3 Oct",
     "Girls form under Mamoona's ID; the girl gave her name as Mahnoor. Mahnoor (1-14188-24-0debc138-1) has her own complete Girls form (Irum Ikram, 4 Oct) and Mamoona has hers (Shafaq Zahra, 3 Oct).", ""),
    ("Remove", "New", "1-14188-23-71cb633f-10", "Kinza", "Dhalla", "uuid:8479f78f", "Girls", "Irum Ikram, 1 Oct",
     "Same Girls form sent twice (both started 12:19, sent a minute apart). Keep uuid:497d0bc8.", ""),
    ("Remove", "New", "148", "Hafsa", "Dahotar Jadeed", "uuid:29ea5f2a", "Girls", "Irum Ikram, 30 Sep",
     "Same Girls form sent twice (both started 11:57). Keep uuid:d5a97985.", ""),
    ("Remove", "New", "1-14188-23-d38e89fa-9", "Saira", "Dhalla", "uuid:20030e61", "Girls", "Shafaq Zahra, 3 Oct",
     "Second Girls form, started 17:23 after the first (12:33, 26 min) was sent; took 12 min. Keep uuid:2088b6ec.", ""),
    ("Remove", "New", "1-14268-24-7e33df7f-2", "Misbah", "Lachra", "uuid:09ea65cf", "Father", "Asma Bibi, 24 Nov",
     "Second father interview 24 min after the first (11:20, 23 min). Keep one; supervisor to say which (first one suggested: uuid:ed6b5d3e).", ""),
    ("Confirm", "New", "1-14364-24-4596cde6-4", "Anjum Aziz", "Wanda Balochan", "uuid:0663fe74", "Girls", "Naureen Khan, 22 Oct",
     "The girl gave her name as Iqra Aziz. The listed Iqra Bibi of this village is another girl (father Allah Wasaya), interviewed separately an hour earlier. The mother form has a dummy phone (03000000000). Anjum may not have been interviewed.", ""),
    ("Confirm", "New", "1-29159-23-397b2a8f-12", "Aiman Rani", "Dera Township", "uuid:ebc741e3", "Mother", "Asma Bibi, 14 Sep",
     "Roster father is Muskin; listing father is Niamatullah. The girl gave her name as Amina (Girls form uuid:45208623). Possibly a different household.", ""),
    ("Confirm", "New", "1-29159-23-2d610394-10", "Aliza Rani", "Dera Township", "uuid:6cd3c07d", "Mother", "Javairia, 14 Sep",
     "Roster father is Muhammad Jahangir; listing father is Naseer Ahmed. No listing phone to compare.", ""),
    ("Confirm", "New", "1-29159-23-dd0b97e0-8", "Wajiha Bibi", "Dera Township", "uuid:d8391e71", "Mother", "Asma Bibi, 16 Sep",
     "The roster records a girl named Naila as the listed girl.", ""),
    ("Confirm", "New", "1-29157-23-e9bf8867-5", "Misbah", "Jhoke Karloo", "uuid:fa35d11a", "Mother", "Asma Bibi, 25 Nov",
     "Roster father is Hidyait Ullah; listing father is Abdul Majeed. No listing phone to compare.", ""),
    ("Confirm", "New", "1-14327-23-0f0684ff-9", "Fatima", "Roda", "uuid:6ac43185", "Mother", "Javairia, 27 Nov",
     "Roster father is Muhammad Imran; listing father is Atttaullah. No phone number recorded at all.", ""),
    ("Confirm", "New", "379", "Ume Rashim", "Khana Sharif", "uuid:afb71c97", "Mother", "Javairia, 28 Nov",
     "Roster father is Rashid Akbar; listing father is Mushtaq. The listing phone (03484429323) is not among the phones recorded.", ""),
]

COLUMNS = ["Action", "Source", "Girl ID in form", "Girl", "Village", "Form", "Enumerator, date", "Form KEY",
           "Correct girl ID", "Why", "Status in current data"]


def load_keys() -> pd.DataFrame:
    frames = []
    for name in ("Household_Survey.csv", "Girls_Survey.csv"):
        d = pd.read_csv(SURVEYS / name, low_memory=False, usecols=["KEY", "girl", "SubmissionDate"])
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    d["girl"] = d["girl"].astype(str).str.strip()
    return d


def build() -> pd.DataFrame:
    data = load_keys()
    rows = []
    for action, source, gid, girl, village, kpre, form, who, why, correct in CASES:
        hit = data[data["KEY"].str.startswith(kpre)]
        key = hit["KEY"].iloc[0] if len(hit) else kpre
        now_gid = hit["girl"].iloc[0] if len(hit) else None
        if action == "Remove":
            status = "Still in the data: not removed yet" if len(hit) else "Removed"
        elif action == "Correct":
            if not len(hit):
                status = "Form not found"
            elif now_gid == correct:
                status = "Corrected"
            else:
                status = f"Still under {now_gid}: not corrected yet"
        else:
            status = "Waiting for supervisor and team confirmation"
        rows.append([action, source, gid, girl, village, form, who, key, correct, why, status])
    return pd.DataFrame(rows, columns=COLUMNS)


def write_sheet(xlsx: Path, df: pd.DataFrame) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(xlsx)
    if "Repeat interviews" in wb.sheetnames:
        del wb["Repeat interviews"]
    ws = wb.create_sheet("Repeat interviews")
    ws.append(COLUMNS)
    for row in df.itertuples(index=False):
        ws.append(list(row))
    fills = {"Remove": "FCE4D6", "Correct": "DDEBF7", "Confirm": "FFF2CC"}
    widths = {"Action": 10, "Source": 14, "Girl ID in form": 24, "Girl": 22, "Village": 18, "Form": 9,
              "Enumerator, date": 20, "Form KEY": 44, "Correct girl ID": 22, "Why": 80, "Status in current data": 30}
    for k, c in enumerate(ws[1], 1):
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3864")
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = widths.get(c.value, 14)
    for r in ws.iter_rows(min_row=2):
        for c in r:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        r[0].fill = PatternFill("solid", fgColor=fills.get(r[0].value, "FFFFFF"))
    ws.freeze_panes = "A2"
    wb.save(xlsx)


if __name__ == "__main__":
    out = Path(sys.argv[1])
    table = build()
    write_sheet(out, table)
    print(table.groupby(["Source", "Action", "Status in current data"]).size().to_string())

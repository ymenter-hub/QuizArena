# UML 5: Activity diagram (cleaning and validation of an imported file)

What happens to an uploaded CSV or JSON file, from the upload to the import report. The 9 row rules are checked in this exact order and the first failing rule wins (see section 6 of `docs/API_CONTRACT.md`).

![Activity diagram: CSV or JSON import](img/05-activity-import.svg)

Source: [src/05-activity-import.puml](src/05-activity-import.puml). Edit the `.puml`, run `./docs/uml/render.sh`, commit both files.

## How to read it

- Whole-file problems stop everything (400, nothing saved). Row problems never stop the import: the row is rejected with one reason code and the loop goes on.
- The rows are validated one by one in memory. Nothing is written to the database or to Render's disk until the single final transaction.
- The report is returned with **201** even when every row is rejected; the teacher sees `imported: 0` and the reasons.
- Cleaning is silent (it never rejects). Only validation rejects.

## Expected results on the sample files

| File | total_rows | imported | rejected |
| --- | --- | --- | --- |
| `sample_data/questions_dirty.csv` | 16 | 6 | 10 (all 9 reasons appear, `invalid_correct` twice) |
| `sample_data/questions_dirty.json` | 9 | 3 | 6 |

## Where it lives in the code

- Cleaning and validation are pure functions `normalize_row` and `validate_row` in `imports/services.py` (BE11, tested in TS3).
- The endpoint, file checks and the transaction are in `imports/views.py` and the import service (BE12, tested in TS6).

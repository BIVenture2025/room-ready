# Room Ready: build record

Combined solution (phone app, flows, report, agent), sample data, portfolio. Tujuh Serai Hotels is a fictional company and all data is synthetic.
Built and checked on 26 December 2026. Each line names the check that proves it.

## Components (16 in the brief)

| # | Component | Built? | Proof |
|---|---|---|---|
| 1 | Design package: screens, pages, model, tests | Built | Approved before the build |
| 2 | Data generator and independent recount | Built | Same seed gives the same files; 89 facts recounted from the raw files |
| 3 | SharePoint site, lists and library from one schema file | Built | 59,353 list values read back, 0 different from the source files |
| 4 | Phone app, 7 screens, also laid out for a desk | Built | Compiles with 0 errors and 0 accessibility findings; every screen walked at phone width in a browser. On an Android phone on 26 December 2026: one fault reported, accepted, fixed and released |
| 5 | English and Malay from one word list | Built | Checked against published Malaysian sources. Not read by a hotel worker |
| 6 | Photo on a fault | Built | A 2 MB file sent from the published app and read back equal, in a desktop browser. On an Android phone, a photo taken with the camera in the app was saved on the fault and shown on the job |
| 7 | Flow: urgent alert, then the duty manager | Built | Tested on test data |
| 8 | Flow: daily list of late rooms | Built | Run once on demand. Its scheduled runs were not watched |
| 9 | Flow: mark a block set by someone without the role | Built | One allowed change stayed clean, one other was marked |
| 10 | Calendar with holidays, school groups and last-year links | Built | Three ways to line up last year, each recounted |
| 11 | Semantic model | Built, one part turned down | 102 measures. The calculation group was tried and rejected: 45 of 65 results were wrong for "same event" |
| 12 | Report, 7 pages | Built | Official validator 0 errors; every page looked at |
| 13 | Agent kept as files | Built, last text not published | 5 of 5 test questions right. Answers in English only |
| 14 | Browser test with a planted fault | Built | Passes on the app and fails when the lists are emptied, as it should |
| 15 | Package and install rehearsal | Built, in part | See below |
| 16 | Publish | Built | This repository, the guide and a public report link, opened signed out |

## Checks

| Check | Read | Result |
|---|---|---|
| Facts, published model against the recount | 89 | 89 equal |
| List values in the model against the source files | 31,050 | 0 different |
| Report titles for every hotel and year choice | 225 | 0 empty, 0 wrong plural after three fixes |
| Generate twice and compare the model and report | 102 files | identical |
| One fault through the whole chain | app, lists, report | 3,082 faults became 3,083; open faults 14, 15, then 14 after release |

## Install rehearsal

The managed package was imported into a second environment from the zip alone. The app and all four flows arrived, with the flows off.
Not done there: signing in the three connections, opening the app, and creating a fresh SharePoint site. The site scripts have run on one site only.

## Known limits

- Used on one Android phone, in English, for one fault. Not tried on an iPhone. The Blocked rooms screen was not used on the phone.
- The app hides the block button from people who may not use it. It does not stop someone editing the list; a flow marks it afterwards.
- "Attach file" in the photo box stays in English in the Malay view. The control has no setting for it.
- The report is refreshed by hand. No daily refresh is set, so the public link shows the data as at 26 December 2026.
- Hotel nights and bookings come from files that stand in for a hotel system. There is no live link to one.
- Repair targets are the fictional company's own. There is no industry standard for the cost of a blocked room, so the report shows three figures.
- The model's AI access setting is left at its default, On, because the data is synthetic.

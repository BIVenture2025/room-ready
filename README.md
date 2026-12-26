# Room Ready: a hotel fault app and the report on what blocked rooms cost

A room attendant finds a fault and reports it on a phone in three taps. A technician fixes it, a supervisor checks the room
and releases it for sale. A room comes off sale only with a reason and a return date, and stays on a list until it is back.
A seven-page Power BI report shows what blocked rooms really cost, where the time goes, which rooms break again and which coming
nights are quiet enough for planned work.

**Tujuh Serai Hotels is a fictional Malaysian hotel group and all data is synthetic.** There are no guest names, and staff are
numbered roles such as "KL Technician 3".

**[Open the live report](https://app.powerbi.com/view?r=eyJrIjoiZTg5ZjUzNGMtNTQ4Yy00MmNlLTkwYzAtMWM3YWYzODBjY2IyIiwidCI6IjQ5MDk0YTAyLTRjNzktNGEyYy1iZDdmLThlZTBmMjgzN2Y0MSJ9)**, no sign-in needed. It shows the sample data as at 26 December 2026.

**Rebuild guide:** https://biventure2025.github.io/room-ready/docs/guide.html

![Four screens of the phone app](docs/img/app_screens.jpg)

![Overview page of the report](docs/img/report_overview.jpg)

## How it works

| Step | Part | What happens |
|---|---|---|
| Report | Phone app, English and Malay | Kind, item, Send. The priority is set from the fault. A photo is optional |
| Alert | Cloud flow | An urgent fault goes to the hotel's technicians in Teams. If nobody accepts it in time, the duty manager is told |
| Fix | Phone app | The technician accepts, fixes, or waits for parts |
| Release | Phone app | A supervisor inspects the room and releases it, or sends it back with a note |
| Block | Phone app, two flows | Only a duty manager or chief engineer is offered the button. A daily email lists rooms past their return date |
| Decide | Power BI | Seven pages: overview, cost, report to ready, repeat faults, last year, quiet nights, and what each figure means |

No premium licence is needed: the app, the flows and the report use SharePoint lists and standard connectors.

## What the sample data shows

- Blocked rooms cost **RM51,851** in lost sales over two years, on 47 nights when a hotel was full. The usual estimate, blocked nights
  times revenue per room, says RM625,555. The report shows both and explains the gap.
- An urgent repair takes 1.1 hours. The wait for inspection takes 2.4, and 4.5 in Melaka.
- March looks 29% better than last year by date, and 2% better once Hari Raya is compared with Hari Raya.

## How it was checked

- 89 of 89 figures in the published model equal an independent recount from the raw files.
- 31,050 values read back from the SharePoint lists equal the source files.
- One fault went from report to repair, inspection and release in the published app, and showed in the report after a refresh.
- The same steps were done on a real Android phone, with a photo taken in the app.
- The installable package was imported into a second environment, with nothing else copied.

## What is in the repository

| Folder | What is in it |
|---|---|
| `data/` | The seeded generator, the independent recount and the 89 facts |
| `sharepoint/` | One schema file for the lists, and the script that creates, loads and reads them back |
| `solution/` | Create, export and clean the Power Platform solution, by the Dataverse Web API |
| `flows/` | Four cloud flows, as a generator and as JSON |
| `app/` | The phone app as `.pa.yaml`, its generator and the word list in English and Malay |
| `model/` | The semantic model (TMDL, 102 measures) and the report (PBIR), with the scripts that write both |
| `agent/` | A small Copilot Studio agent that answers questions on the room rules, kept as files |
| `checks/`, `tests/` | The DAX that checks the model, and the browser test of the app |
| `kit/` | Helpers the builders use |
| `docs/` | Rebuild guide, build record and next version |

The solution package is not here. An exported canvas app carries the address of the site it came from, so the repository ships
the source and `solution/export_solution.py`, which makes the package in your own environment.

## Known limits

The app has been used on **one Android phone**, for one fault from report to release with a photo from its camera. It has not been
tried on an iPhone. Nobody who works in a Malaysian hotel has read the Malay
wording. The app hides the block button from people who may not use it, but does not stop someone editing the SharePoint list;
a flow marks such a change afterwards. The full list is in [docs/BUILD_RECORD.md](docs/BUILD_RECORD.md).

## Licence

MIT. Built by Yeong Wai Son, Kuala Lumpur. Contact: waisonyeong@gmail.com

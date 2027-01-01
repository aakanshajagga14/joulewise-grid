# Grid benchmarks

[Run on GitHub Actions](https://github.com/aakanshajagga14/joulewise-grid/actions/workflows/benchmark.yml) using **Run workflow** on main. The jobs run on GitHub-hosted Linux machines. Read the job summaries directly or download the small Markdown and JSON artifacts within 30 days. The workflow keeps PDFs and extracted text in runner memory. It runs on demand and when benchmark files change on main. The weekly importer is independent.

## How closely did the official connection schedule hold?

The reviewed sample covers 13 Western Region capacity blocks (7,260.8 MW). The next bulletin confirmed six, totaling 5,100 MW. Four became effective 21 days later than scheduled and two on time. Mean absolute error was **14 days across six confirmed blocks**. Six revised dates and one conditional case remain unscored.

All four late blocks shared a developer and effective date. A single shared event can dominate this sample. The score measures the official schedule and offers no evidence of a predictive advantage for Joulewise.

1. Freeze the explicit likely operationalization dates in [WR50](https://www.ctuil.in/uploads/ists_joint_coordination_meetings/minutes/177078949838MoM_50th%20JCC_WR.pdf), table A1, after 10 February through 31 March 2026. The cutoff uses the circulation letter cited on page 14 of WR51 as a proxy for availability. The exact web posting time is unknown. Conditional dates and past targets are out of scope. The table has one selected tranche per application in this sample. [View the frozen entries](wr50.csv).
2. Match the same application, capacity block and station in [WR51](https://www.ctuil.in/uploads/ists_joint_coordination_meetings/minutes/177695445167MoM_51st%20JCC_WR.pdf), with an observation cutoff of 30 April 2026. [View reviewed evidence](wr51.csv). Page numbers refer to PDF viewer pages. A capacity grant, a generation milestone or a new estimate cannot establish effective connectivity. The 417 MW block is included despite the conflicting contractual date and remains unscored.
3. For confirmed cases, subtract the WR50 target from the effective date, then average absolute values with equal weight per block. Keep unresolved cases in the coverage denominator. The runner checks the source fingerprints and scores the transcribed evidence. It independently compares automatic WR50 extraction against reviewed IDs, dates, MW and station.
4. [WR52](https://www.ctuil.in/uploads/ists_joint_coordination_meetings/minutes/178489915499MoM_52nd%20JCC_WR.pdf) and [WR53](https://www.ctuil.in/uploads/ists_joint_coordination_meetings/minutes/179241493513MoM_53rd%20JCC_WR.pdf) provide separate review queues. A matching ID can refer to a different tranche. These automated leads never change the frozen result. Missing matches do not prove delays. WR52 is discovery-only and records its digest at runtime.

## How often had future transmission targets already moved?

The [CEA transmission schemes report](https://cea.nic.in/reports/dashboardView?headingId=107&lang=en&subHeadingId=1003&subSubHeadingId=10053&title=Transmission+Schemes) for November 2026 lists 96 TBCB schemes under construction. The parser checks the cover, summary count and consecutive numbered project headers. It compares original and anticipated target months once per scheme, excluding component rows.

Of the 57 schemes originally due after November, **13 already had later targets**, including eight shifted by at least six months. The full portfolio includes unfinished projects whose original targets had already passed. These figures describe schedule revisions in this report. They cannot estimate completion delays or an individual connection's risk. Project serials apply only within this edition. The two datasets are scored separately.

## Reproduce the small ledger offline

Run these from the repository root with Python 3.9 or later. Neither command downloads data.

```sh
python3 -m benchmarks.review
python3 -m unittest discover -s benchmarks -v
```

Keep test fixtures synthetic. To update a reviewed entry, cite the bulletin, PDF page, exact application and capacity tranche, plus the effective letter when available. Retain older snapshots. Do not commit raw reports or contact details.

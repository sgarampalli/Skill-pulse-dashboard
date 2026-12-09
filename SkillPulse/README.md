# SkillPulse

A bilingual district and trade planning dashboard. The deployed pilot uses eight calendar quarters of deterministic synthetic observations and three forecast quarters. All-states totals cover nine pilot districts. No live source agreements or feeds are configured.

## Quarterly refresh

Serve `dist/` as a static site. Generate the bundled example with `python pipeline/build.py`. For an authorised replacement snapshot, supply data using the schema in `dist/api/observations.json`, or first normalise de-identified source extracts:

```sh
python pipeline/normalise.py /path/to/completed-quarter-extracts observations.json
python pipeline/build.py --input observations.json
```

Run after each completed quarterly release and publish the regenerated static directory as one version. Use an immutable validated input and a single build job per release. Only aggregated non-personal data belongs in the published directory. The as-of date and provenance are supplied by the data custodian. An ingestion schedule must be tied to the availability and completeness of the source extracts.

## Extract contracts

Provide UTF-8 comma-separated files with headers and metadata.json containing as_of (ISO date) and provenance. All quarter fields use YYYY-Q1 through YYYY-Q4. Record job locations at the district of work. The custodian must certify complete channel coverage for each quarter before import. A complete extract with no events for a cell means zero. A missing extract is an error.

| File | Columns |
|---|---|
| districts.csv | district_code,state,district |
| crosswalk.csv | scheme,code,sector,trade |
| vacancies.csv | vacancy_id,channel,quarter,district_code,scheme,code,openings |
| industry.csv | plan_id,quarter,district_code,scheme,code,planned_hires |
| reference.csv | district_code,scheme,code,reference_openings |
| seats.csv | centre_id,quarter,district_code,scheme,code,annual_seats,quarter_share,annual_capacity (optional) |
| workers.csv (optional) | quarter,district_code,scheme,code,registered_workers |

The crosswalk maps reviewed classification-code pairs to one planning trade. NCO occupation codes and qualification identifiers can be different schemes. An NSQF level alone is insufficient to identify a trade. Resolve ambiguous occupations and boundary changes upstream. Crosswalk and source identifiers must be stable for a snapshot. Vacancies use channel values portal or ncs. Cross-postings require a reconciled common vacancy ID, with shared multiplicities for multi-opening postings. Earliest posting wins, with NCS precedence on ties. The adapter rejects conflicting duplicate vacancies and duplicate employer plans. Employer plans should be incremental, reconciled by the custodian, and assigned once to a planning cell. Counts are indexed separately rather than added across channels.

Reference openings calibrate one absolute base-period demand estimate per district and trade. Use an independently reviewed hiring estimate for production. Provide explicit zero capacity for covered cells without a centre. Each centre's quarter share apportions its annual allocation. Optional annual installed capacity limits the effective quarterly seats at the district–trade level, using its allocation-weighted quarter share. If capacity is absent, allocated seats are used. Optional e-Shram aggregate registrations appear as dated context in trade details. They are never projected or added to openings. Avoid importing personal worker records. PLFS benchmarks and e-Shram worker profiles are contextual sources. They are excluded from the openings index.

## Forecast and thresholds

Methodology is available in English and Hindi in the dashboard. The three base-normalised signals have weights 0.45, 0.25 and 0.30 for portal, NCS and industry, respectively. The index is 100 in the base quarter. Forecasts project the mean change of the latest three intervals with a zero lower bound. Future seats carry forward the latest quarterly allocation. Each cell is forecast before aggregation. Quarterly inputs must align across cells with at least four consecutive quarters and positive source baselines. Weights are illustrative and no predictive accuracy is claimed. Before operational use, backtest rolling origins by district and trade against realised hiring and compare with a carry-forward baseline.

## Integration

GET /api/forecasts.json returns schema version, as-of date, source provenance, last observed quarter and records. Each record identifies state, district, sector and trade and contains a quarterly series. Each point includes quarter, demand, capacity, index, forecast, gap, gap_rate and status. Gap rate is null for a zero denominator. Status is one of acute, shortage, surplus or balanced. The static endpoint returns the complete snapshot. Filter it in the consuming workflow, or use the dashboard's filtered CSV or JSON export. Private site access applies to the feed.

Both language views share identical data, ranks and thresholds. Use Data view for an exact table alternative to the chart. Warning and export dialogs support keyboard focus and Escape.

# Carbon Intelligence

A local, evidence-first research tool for carbon credit supply, allowance auction prices and policy. Personal project by XLWave Labs. Version 0.3.0; see the [changelog](CHANGELOG.md).

## Screens

On Windows, double-click `start.bat`. The first start installs the needed packages in `.venv`. The screens run only on this computer, at http://127.0.0.1:8501, in Chinese or English.

Close the screens before you import data.

## Try it without any download

On Windows, double-click `start-demo.bat`. Elsewhere, install the packages and run one command:

    pip install -e ".[app]"
    python -m carbon_intelligence demo

All six pages open with a small sample. **Every project, price and policy in it is invented.** The screens, the brief and the CSV files say so. The sample has its own file, `data/demo.duckdb`, and never mixes with real data.

## Command line

    pip install duckdb pandas openpyxl pdfplumber python-calamine pytest
    python -m pytest
    python -m carbon_intelligence ingest S01 FILE.xlsx SOURCE_URL
    python -m carbon_intelligence ingest S03 REPORT.pdf SOURCE_URL
    python -m carbon_intelligence ingest S01R REGISTRY_FILES.xlsx SOURCE_URL
    python -m carbon_intelligence ingest POLICY config/policy_events.csv REPOSITORY_URL
    python -m carbon_intelligence check
    python -m carbon_intelligence status
    python -m carbon_intelligence brief

Source files are not included. `config/sources.csv` lists each source, its address and what is allowed.

## Tests, security and changes

The tests run on Linux and Windows after every change, with invented figures and read-only access. Tests that need the original reports are skipped there. See [how to report a problem](SECURITY.md) and [how to contribute](CONTRIBUTING.md).

## Sources and credit

Pamela Quartson, Barbara K Haya, Tyler Bernard, Aline Abayo, Xinyun Rong, Ivy S So, Micah Elias. (2026). Voluntary Registry Offsets Database v2026-10, Berkeley Carbon Trading Project, University of California, Berkeley. CC BY 4.0. This project selects columns, adds topic tags and reshapes the year columns.

Auction results: California Air Resources Board and Quebec MELCCFP.

`check_evidence.py` is copied from the carbon-market-research skill (MIT).

## Not supported

Shared EU allowance data (`brief --private` is for personal use only), price forecasts, trading, investment advice, credit quality ratings.

## License

[MIT](LICENSE) for the code. The data keeps the terms of its publishers; see [source terms](docs/SOURCE_TERMS.md).

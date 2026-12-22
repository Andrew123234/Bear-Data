# Bear Data README · Tempe bus stop planning

This project asks where new bus stops and extra trips could improve access in Tempe, Arizona. The recommended plan adds nine boarding positions and nine weekday trips. These are modeled proposals. No stop closure has been approved.

**Choose your goal.** To read the results, follow “Review the plan” below. To recreate the final report and spreadsheets from the saved model runs, follow “Run the report”. To change the underlying data or rerun the optimization, follow the [full pipeline](PIPELINE.md). Only the last route requires external data and a solver license for a complete rebuild.

## Review the plan

1. Download and open the [HTML summary](consolidated/final_implementation/final_implementation_summary.html) in a browser, or open the [executed notebook](consolidated/notebooks/final_implementation_summary.ipynb) in Jupyter. Interactive maps need internet access. The PNGs work offline.
2. Filter the [stop decisions CSV](consolidated/data/bus_stop_decisions_enriched.csv) by action to inspect each stop’s benefit. Paired directions share group counts. Count each group once and keep first access and shorter walks separate because residents can qualify for both.
3. Follow the [pipeline](PIPELINE.md) from the full repository root for setup, inputs, execution, validation and packaging.

## Run the report

**If you only have the Git submission folder**, install Python 3.12 and open a terminal inside `submission`. Run `python3.12 restore_project.py` on macOS or Linux, or `py -3.12 restore_project.py` on Windows. Then run `cd report-workspace` and continue at step 4. This restores the saved report inputs and code. Original competition data, credentials, solver licenses and the actual Kaggle upload are excluded. This shortcut applies to the Git folder only.

1. Get the **full repository**. On GitHub choose **Code → Download ZIP**, then extract it. Work in a fresh copy because the run updates generated files in `outputs/`. The review folder and competition ZIP alone do not contain all the inputs.
2. Install [Python 3.12](https://www.python.org/downloads/) including pip and the Python launcher on Windows. On Linux install the Python 3.12 venv package if your distribution provides it separately.
3. Open the folder containing **scripts**, **outputs** and **submission** together. On Windows right-click inside it and choose **Open in Terminal**. On macOS open Terminal, type `cd ` with a trailing space, drag the folder into Terminal and press Return. On Linux right-click the folder and open a terminal there.
4. Run the three lines for your system in order. Wait for each to finish. The first creates a private Python environment. The second downloads packages, so keep internet access on. The third generates the report. Stop if a command fails.

**macOS or Linux**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r submission/report-requirements.txt
.venv/bin/python scripts/run_report.py
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r submission/report-requirements.txt
.\.venv\Scripts\python.exe scripts\run_report.py
```

## Check your run

Wait for **Report ready**. Open the new `review-copy` folder next to `outputs`. These files are inside it.

| Open | What to check |
|---|---|
| `final_implementation/final_implementation_summary.html` | Open in a browser. Look for three maps and seven figures. Zoom or click a marker to explore a map. |
| `data/bus_stop_decisions_enriched.csv` | Open in Excel or another spreadsheet app. Filter the action column for 906 KEEP, 9 ADD and 1 REVIEW. Review means the stop stays in service pending checks. |
| `data/before_after_summary.csv` | The reference run goes from 90,738 to 91,222 residents within 400 m of service. The increase of 484 represents potential access, not predicted riders. |
| `notebooks/final_implementation_summary.ipynb` | The executed notebook contains the calculations and saved visuals. No further execution is needed. |

The command reuses saved scenarios, earlier notebooks and map assets. It recalculates comparisons, stop decisions and benefits, executes the final notebook, exports HTML and collects the files for review. It does not upload anything.

## If something goes wrong

- **Python command missing** — reopen the terminal after installation. Check `python3.12 --version` or `py -3.12 --version`.
- **File missing** — run `dir` on Windows or `ls` elsewhere. All three project folders from step 3 must appear. Extract the entire download before running commands.
- **Missing module** — run the package install line again with the same environment used to run the report.
- **Blank map** — open the HTML in a browser with internet access. The PNG files in `final_implementation` are available offline.
- **Rerunning** — rename any existing `review-copy` first, then repeat just the last command. To refresh the official submission instead, back up any edits in `submission/consolidated` and append ` --replace` to the last command. That replaces the entire consolidated folder.

## Competition submission only

Run `scripts/build_verification_package.py` with the exact CSV submitted to Kaggle and the required team metadata to create `submission_packages/<TeamName>_Code.zip`. The builder checks final artifacts, preserves the supplied prediction file byte-for-byte, records its SHA-256 hash, excludes raw/supplied data and historical duplicate outputs, and rejects a ZIP larger than 50 MB.

See [PIPELINE.md](PIPELINE.md) for the end-to-end environment setup, external inputs, run order, validation, staging, and ZIP-building commands. See [REPRODUCIBILITY.md](REPRODUCIBILITY.md) for rerun limitations. Do not use a regenerated prediction file: pass the exact CSV that was submitted to Kaggle.

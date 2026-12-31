# Supplier Risk Intelligence | SQITK 5043

Use a new folder. Run the commands below in Windows PowerShell from the folder containing app.py. Tested with Python 3.12, pandas 2.2.3 and Streamlit 1.69. Python 3.14 users can use the current compatible dependency versions.

## Run a public demonstration
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe demo.py
.\.venv\Scripts\python.exe test_app.py
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8505
```
Open http://127.0.0.1:8505 and press Ctrl+C to stop. Run demo.py only once. Expect 24 artificial suppliers, 22 ranked and 5 high. The public benchmark is historical. All DEMO supplier observations are simulated. Relaunch with the last command.

## Reproduce the private case
Use a separate clean copy, install the requirements as above and skip demo.py. Put the five authorised, masked Excel exports in data/ with one division and FY October 2025 through September 2026 already selected. The first sheet needs headers in row 1. Every file needs supplier_id and supplier_name. Use consistent text IDs, numeric measures and English month abbreviations like Apr-26 or ISO dates.

| File | Other used columns |
|---|---|
| Supplier_Master.xlsx | Category rows can repeat by supplier |
| Supplier_OTD.xlsx | fiscal_month (1=Oct), total_deliveries, late_deliveries |
| Supplier_Quality.xlsx | report_month, defective_qty, received_qty |
| Historical_PPV.xlsx | report_month, ppv_amount (MYR), commodity_flag |
| Item_Supplier_Master.xlsx | item_id, lead_time_days, moq, annual_demand (prior-year units) |

```powershell
.\.venv\Scripts\python.exe data_cleaning.py
.\.venv\Scripts\python.exe risk_model.py
.\.venv\Scripts\python.exe test_app.py
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8505
```
Back up and move any previous supplier.db and Supplier_Risk_Results.xlsx before a fresh run. The model replaces risk_results and the output workbook. Expect 185 IDs, 104 ranked, 21 high, 97.24% OTD and RM23.43M net unfavourable PPV. Check Data & methods. The dashboard can fall back to a local results workbook if risk_results is missing. Keep only matched outputs in the folder.

## Market data
On PPV & markets select Wire, Copper or Metal (Tin). Refresh uses FRED CSV by default. For official JSON API access set the FRED_API_KEY environment variable locally before starting Streamlit. Never share a key in code, screenshots or commits. Without a connection the embedded monthly series still works. Only public series parameters and the optional credential are sent to FRED.
- https://fred.stlouisfed.org/docs/api/fred/series_observations.html
- IMF Primary Commodity Prices via FRED, https://fred.stlouisfed.org/series/PCOPPUSDM and https://fred.stlouisfed.org/series/PTINUSDM. Review the source terms before redistribution.

## Interpretation
The four criteria are late percentage, defect percentage, mean lead days and mean months of prior consumption represented by MOQ. The weighted sum uses 35/30/20/15 points. A higher score means earlier review. Check incomplete suppliers separately. PPV and market data never affect operational scores. The workbook includes inputs scaled to 0–1 and weighted point contributions.

## Repository handoff
Publish only the source files, requirements, README and .gitignore after review. Use a private repository for restricted material. Never commit workbooks, database files, supplier mappings or secrets. Ask a teammate to clone and run demo.py in a fresh folder. Give the lecturer access and submit the repository link separately.

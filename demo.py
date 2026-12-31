"""Create five artificial workbooks and run the project in a clean folder."""
from pathlib import Path
import pandas as pd
import random
from data_cleaning import build,FILES
from risk_model import run

root = Path(__file__).resolve().parent
folder = root/'data'
db = root/'supplier.db'
if db.exists() or folder.exists():
    raise SystemExit('Use a clean copy of this project for Demo mode.')
folder.mkdir()
rng = random.Random(42)
master,otd,quality,ppv,items = [[] for i in FILES]
for i in range(1,25):
    ref = dict(supplier_id=f'DEMO{i:03}',supplier_name=f'Example {i}')
    master.append(dict(**ref,category_l1='Example'))
    for m,date in enumerate(pd.date_range('2025-10-01',periods=12,freq='MS'),1):
        otd.append(dict(**ref,fiscal_month=m,total_deliveries=100,late_deliveries=rng.randrange(i+1)))
        quality.append(dict(**ref,report_month=date,received_qty=500,defective_qty=rng.randrange(26-i)))
        ppv.append(dict(**ref,report_month=date,commodity_flag=['Wire, Copper','Metal (Tin)','Non-commodity'][i%3],
                        ppv_amount=rng.randrange(-100,300)))
    if i<23:
        items.append(dict(**ref,item_id=f'Part{i}',lead_time_days=rng.randrange(10,180),
                          moq=rng.randrange(20,300),annual_demand=rng.randrange(400,2000)))
quality.append(dict(**ref,report_month=date,received_qty=1,defective_qty=2))
for name,rows in zip(FILES,[master,otd,quality,ppv,items]):
    pd.DataFrame(rows).to_excel(folder/(name+'.xlsx'),index=False)
build(folder,db)
run(db)

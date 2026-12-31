"""Build a new local database from a single division's FY25/26 extracts."""
from pathlib import Path
import sqlite3
import pandas as pd

ROOT = Path(__file__).resolve().parent
FILES = ['Supplier_Master','Supplier_OTD','Supplier_Quality','Historical_PPV','Item_Supplier_Master']
NUMERIC = [[],['total_deliveries','late_deliveries','fiscal_month'],
           ['received_qty','defective_qty'],['ppv_amount'],['annual_demand','moq','lead_time_days']]


def build(folder, target):
    tables = {}
    for name, fields in zip(FILES, NUMERIC):
        df = pd.read_excel(folder / (name+'.xlsx'), dtype=str)
        df.columns = df.columns.str.strip().str.lower().str.replace(' ','_')
        df = df.replace(r'^\s*$',pd.NA,regex=True).dropna(how='all').copy()
        df['supplier_id'] = df.supplier_id.str.strip().str.upper()
        if df.supplier_id.isna().any():
            raise ValueError('Missing supplier ID in '+name)
        for field in fields:
            df[field] = pd.to_numeric(df[field],errors='coerce')
        print(name,len(df),'rows, possible repeats retained:',df.duplicated().sum())
        tables[name.lower()] = df
    for table,total,part,audit in [('supplier_otd','total_deliveries','late_deliveries','invalid_otd'),
                                   ('supplier_quality','received_qty','defective_qty','invalid_quality')]:
        df = tables[table]
        valid = (df[total]>0) & df[part].between(0,df[total])
        tables[audit] = df[~valid].copy()
        clean = df[valid].copy()
        if table=='supplier_otd':
            clean['on_time_deliveries'] = clean[total]-clean[part]
            clean['otd_pct'] = 100*clean.on_time_deliveries/clean[total]
        else:
            clean['defect_pct'] = 100*clean[part]/clean[total]
        tables[table] = clean
    if tables['historical_ppv'].ppv_amount.isna().any():
        raise ValueError('Investigate missing PPV before building.')
    if target.exists():
        raise FileExistsError('Back up and rename the existing database before rebuilding.')
    with sqlite3.connect(target) as con:
        for key, frame in tables.items():
            frame.to_sql(key,con,index=False)
    con.close()


if __name__=='__main__':
    build(ROOT/'data',ROOT/'supplier.db')

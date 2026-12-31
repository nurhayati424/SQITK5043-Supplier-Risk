"""Calculate one row per supplier. A higher score means earlier review."""
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
CRITERIA = ['delivery_risk','quality_risk','lead_time_risk','moq_risk']
WEIGHTS = np.array([35,30,20,15])


def scale(x):
    # A criterion with no variation cannot distinguish suppliers.
    return (x-x.min())/(x.max()-x.min()).replace(0,1)


def rank(s):
    return s.rank(ascending=False,method='min')


def calculate(con):
    def read(table):
        return pd.read_sql('SELECT * FROM '+table,con)
    master,otd,quality,items,ppv = map(read,['supplier_master','supplier_otd',
                                             'supplier_quality','item_supplier_master','historical_ppv'])
    # Union preserves suppliers missing from the master. Aggregate before joining.
    ids = sorted(set().union(*(set(d.supplier_id) for d in [master,otd,quality,items,ppv])))
    r = pd.DataFrame(index=pd.Index(ids,name='supplier_id'))
    r['supplier_name'] = pd.concat([master,otd,quality,items,ppv]).groupby('supplier_id').supplier_name.first()
    r['in_supplier_master'] = r.index.isin(master.supplier_id)
    r = r.join(otd.groupby('supplier_id')[['total_deliveries','late_deliveries','on_time_deliveries']].sum())
    r['delivery_risk'] = 100*r.late_deliveries/r.total_deliveries
    r['otd_pct'] = 100-r.delivery_risk
    r = r.join(quality.groupby('supplier_id')[['received_qty','defective_qty']].sum())
    r['quality_risk'] = 100*r.defective_qty/r.received_qty
    items['ratio'] = 12*items.moq.where(items.moq>=0)/items.annual_demand.where(items.annual_demand>0)
    items['lead_time_days'] = items.lead_time_days.where(items.lead_time_days>=0)
    r = r.join(items.groupby('supplier_id').agg(item_count=('item_id','nunique'),
        lead_time_risk=('lead_time_days','mean'),moq_risk=('ratio','mean'),valid_moq_records=('ratio','count')))
    ppv['neg'] = ppv.ppv_amount.clip(upper=0)
    ppv['pos'] = ppv.ppv_amount.clip(lower=0)
    r = r.join(ppv.groupby('supplier_id').agg(net_ppv=('ppv_amount','sum'),
        favourable_ppv=('neg','sum'),unfavourable_ppv=('pos','sum'),ppv_records=('ppv_amount','size')))
    r['available_criteria'] = r[CRITERIA].count(axis=1)
    r['eligible'] = r.available_criteria.eq(4)
    x = r.loc[r.eligible,CRITERIA]
    if len(x)<2:
        raise ValueError('At least two suppliers with complete criteria are needed.')
    z = scale(x)
    contributions = z*WEIGHTS
    r['wsm_score'] = contributions.sum(axis=1)
    r['wsm_rank'] = rank(r.wsm_score)
    # TOPSIS uses column vector lengths and distance to the lowest-risk profile.
    v = x / np.sqrt((x*x).sum()).replace(0,1) * WEIGHTS
    low = np.sqrt(((v-v.min())**2).sum(axis=1))
    high = np.sqrt(((v-v.max())**2).sum(axis=1))
    r['topsis_score'] = 100*low/(low+high).replace(0,np.nan)
    r['topsis_rank'] = rank(r.topsis_score)
    r['rank_difference'] = r.wsm_rank-r.topsis_rank
    r['absolute_rank_difference'] = r.rank_difference.abs()
    scenarios = {'baseline':WEIGHTS,'delivery_focus':[50,20,15,15],
                 'quality_focus':[20,50,15,15],'equal_weights':[25]*4}
    for name,w in scenarios.items():
        r[name+'_score'] = (z*w).sum(axis=1)
        r[name+'_rank'] = rank(r[name+'_score'])
    ranks = r[[k+'_rank' for k in scenarios]]
    r['best_rank'],r['worst_rank'] = ranks.min(axis=1),ranks.max(axis=1)
    r['rank_range'] = r.worst_rank-r.best_rank
    r['capped_wsm_score'] = scale(x.clip(upper=x.quantile(.95),axis=1)) @ WEIGHTS
    r['capped_wsm_rank'] = rank(r.capped_wsm_score)
    r['risk_level'] = 'Incomplete Data'
    r.loc[r.eligible,'risk_level'] = 'Low'
    for percentile,label in [(.5,'Medium'),(.8,'High')]:
        r.loc[r.wsm_score>=r.wsm_score.quantile(percentile),'risk_level'] = label
    r = r.join(contributions.add_suffix('_contribution'))
    r['primary_risk_driver'] = contributions.idxmax(axis=1).map(dict(zip(CRITERIA,['Delivery','Quality','Lead Time','MOQ'])))
    return r.reset_index(),z,contributions


def run(path):
    if not path.is_file():
        raise FileNotFoundError('Run data_cleaning.py first.')
    with sqlite3.connect(path) as con:
        r,z,c = calculate(con)
        r.to_sql('risk_results',con,index=False,if_exists='replace')
    con.close()
    with pd.ExcelWriter(path.with_name('Supplier_Risk_Results.xlsx')) as writer:
        r.to_excel(writer,sheet_name='All Suppliers',index=False)
        r[r.eligible].sort_values('wsm_rank').to_excel(writer,sheet_name='Eligible Suppliers',index=False)
        z.to_excel(writer,sheet_name='Normalised Indicators')
        c.to_excel(writer,sheet_name='Weighted Contributions')
    print(r.risk_level.value_counts())


if __name__=='__main__':
    run(ROOT/'supplier.db')

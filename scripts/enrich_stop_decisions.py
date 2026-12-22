import pandas as pd
import numpy as np
from pathlib import Path
from scipy.spatial.distance import cdist
p=Path(__file__).resolve().parent
d=pd.read_csv(p/'bus_stop_decisions.csv',dtype={'stop_id':str})
m=pd.read_csv(p/'stop_master_demographics.csv',dtype={'stop_id':str,'GEOID':str})
cols=['stop_id','weekday_trips','weekday_boardings_recent','weekend_boardings_recent','seg_daily_delay','seg_peak_tti','seg_peak_pti','nearest_seg_m','acs_population','acs_median_household_income','acs_zero_vehicle_household_pct']
d=d.merge(m[cols],on='stop_id',how='left',validate='one_to_one')
# Great-circle distances, not pedestrian-network walking distances.
a=np.radians(d[['latitude','longitude']].to_numpy()); b=a[d.action!='ADD'];
def xyz(a): return np.column_stack((np.cos(a[:,0])*np.cos(a[:,1]),np.cos(a[:,0])*np.sin(a[:,1]),np.sin(a[:,0])))
z=cdist(xyz(a),xyz(b)); z[z<1e-10]=np.inf
d['nearest_other_existing_stop_straight_line_m']=2*6371000*np.arcsin(np.minimum(z.min(axis=1)/2,1))
# Existing stops: illustrative 18-hour service window, evenly spaced departures.
d['estimated_wait_min_18h_uniform']=540/d.weekday_trips.where(d.weekday_trips>0)
new={'X01-0':(30,213,245),'X01-1':(28,213,245),'X02-0':(30,166,166),'X02-1':(28,166,166),'X03-0':(30,105,368),'X03-1':(28,105,368),'X08-0':(47,0,1629),'X12-1':(28,0,148),'X17-0':(36,0,867)}
for i,r in d.iterrows():
 if r.stop_id in new:
  t,n,c=new[r.stop_id]; d.loc[i,['proposed_shape_trips','group_new_access_residents','group_closer_walk_residents','assumed_added_dwell_seconds_per_pass']]=[t,n,c,10]
  d.loc[i,'estimated_wait_min_18h_uniform']=540/t
# Actual network walk and passenger delay not available at stop level.
d['walking_distance_m']=np.nan; d['passenger_delay_min']=np.nan
d['wait_estimate_basis']=np.where(d.action=='ADD','Proposed shape trips; assumed 18-hour uniform service','Existing weekday trips; assumed 18-hour uniform service')
d['metric_note']='Walking distance and passenger delay unavailable; road segment daily delay units undocumented; straight-line spacing is not walking distance.'
d.loc[d.action=='ADD','metric_note']+=' Group population values repeat across paired stops; do not sum.'
assert len(d)==916 and d.stop_id.is_unique
out=p/'bus_stop_decisions_enriched.csv'; d.to_csv(out,index=False,float_format='%.7f'); print(out,d.action.value_counts().to_dict())

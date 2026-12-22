import pandas as pd
import numpy as np
from pathlib import Path
from scipy.spatial.distance import cdist
p=Path(__file__).resolve().parents[1] / "outputs"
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
# A random arrival averages half a headway. Assume 10 seconds per added stop visit.
wider = p / "optimization" / "wider_impact"
sites = pd.read_csv(wider / "stops.csv").set_index("site")
added = d.action.eq("ADD")
assert set(d.loc[added, "stop_id"]) == set(sites.index)
d["proposed_shape_trips"] = d.stop_id.map(sites.shape_trips)
d["group_new_access_residents"] = d.stop_id.map(sites.new_residents_group)
d["group_closer_walk_residents"] = d.stop_id.map(sites.closer_group)
d.loc[added, "assumed_added_dwell_seconds_per_pass"] = 10
d.loc[added, "estimated_wait_min_18h_uniform"] = 540 / d.loc[added, "proposed_shape_trips"]
# Retention preserves boarding access. There is no modeled incremental gain for KEEP.
d["benefit"] = "Preserves existing boarding access on routes " + d.routes.fillna("with unknown service").astype(str)
d.loc[d.action.eq("REVIEW"), "benefit"] = "Retain access pending review. Possible dwell savings unquantified."
predictions = pd.read_csv(p / "optimization/final_plan/combined_service_stop_predictions.csv").set_index("site")
d.loc[added, "benefit"] = d.loc[added, "stop_id"].map(predictions.explanation)
for field in ["reserve_first_access_group", "reserve_walk_gain_group"]:
    d[field] = d.stop_id.map(predictions[field]).astype("Int64")
# Actual network walk and passenger delay not available at stop level.
d['walking_distance_m']=np.nan; d['passenger_delay_min']=np.nan
d['wait_estimate_basis']=np.where(d.action=='ADD','Proposed shape trips; assumed 18-hour uniform service','Existing weekday trips; assumed 18-hour uniform service')
d['metric_note']='Walking distance and passenger delay unavailable; road segment daily delay units undocumented; straight-line spacing is not walking distance.'
d.loc[d.action=='ADD','metric_note']+=' Group population values repeat across paired stops; do not sum.'
assert len(d)==916 and d.stop_id.is_unique
out=p/'bus_stop_decisions_enriched.csv'; d.to_csv(out,index=False,float_format='%.7f'); print(out,d.action.value_counts().to_dict())

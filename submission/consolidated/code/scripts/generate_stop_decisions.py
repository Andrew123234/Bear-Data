import argparse
import csv
from pathlib import Path


def generate(master, additions, reviews, output):
    def read(path):
        with open(path, newline='', encoding='utf-8-sig') as f:
            return list(csv.DictReader(f))
    existing, proposed, review = map(read, (master, additions, reviews))
    review_by_id = {r['stop_id']: r for r in review}
    rows = []
    for r in existing:
        sid = r['stop_id']
        check = review_by_id.get(sid)
        rows.append(dict(stop_id=sid, action='REVIEW' if check else 'KEEP', stop_name=r['stop_name'], latitude=r['stop_lat'], longitude=r['stop_lon'], routes=r['routes'], status='retain_pending_field_review' if check else 'retain', reason=check['explanation'] if check else 'Existing stop retained in reserve plan'))
    assert set(review_by_id) <= {r['stop_id'] for r in existing}, 'Unknown review stop'
    for r in proposed:
        assert r['predicted_action'] == 'proposed_add'
        rows.append(dict(stop_id=r['site'], action='ADD', stop_name=r['nearby_streets'], latitude=r['lat'], longitude=r['lon'], routes=r['route'], status='proposed_field_verification_required', reason=r['explanation']))
    assert len({r['stop_id'] for r in rows}) == len(rows), 'Duplicate stop ID'
    with open(output, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    from collections import Counter
    print(len(rows), dict(Counter(r['action'] for r in rows)))

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--master', default='outputs/stop_master_demographics.csv')
    p.add_argument('--additions', default='outputs/optimization/final_plan/combined_service_stop_predictions.csv')
    p.add_argument('--reviews', default='outputs/optimization/final_plan/stop_removal_prediction.csv')
    p.add_argument('--output', default='bus_stop_decisions.csv')
    a = p.parse_args()
    generate(a.master, a.additions, a.reviews, a.output)

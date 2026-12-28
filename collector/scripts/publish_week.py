"""Validate and stage weekly data; invoked only after successful collection."""
import argparse,json,os
from datetime import datetime,timedelta,date
from pathlib import Path
from zoneinfo import ZoneInfo
import jsonschema
CAFETERIAS={"학생회관","이룸라운지","양식당","자연과학관"}

def publish(source,target,schema,now=None,previous_dir=None):
    now=now or datetime.now(ZoneInfo("Asia/Seoul"))
    week=now.date()-timedelta(days=now.weekday())
    rows=json.loads(Path(source).read_text(encoding="utf-8"))
    schema_obj=json.loads(Path(schema).read_text(encoding="utf-8"))
    jsonschema.validate(rows,schema_obj,format_checker=jsonschema.FormatChecker())
    report_path=Path(source).with_suffix('.report.json')
    coverage={}
    if report_path.exists():
        report=json.loads(report_path.read_text(encoding="utf-8"))
        if report["week_start"]!=week.isoformat(): raise ValueError("Stale validation report")
        verified=set(report["verified_cafeterias"]); failed=set(report["errors"])
        if not verified or verified & failed or verified | failed != CAFETERIAS:
            raise ValueError("Invalid cafeteria coverage")
        if not {r["cafeteria"] for r in rows}<=verified: raise ValueError("Unverified menu in new data")
        # Keep previously verified rows for failed cafeterias, only from this exact week.
        retained=[]
        previous=Path(previous_dir or ".")/(week.isoformat()+".json")
        if failed and previous.exists():
            old=json.loads(previous.read_text(encoding="utf-8"))
            jsonschema.validate(old,schema_obj,format_checker=jsonschema.FormatChecker())
            retained=[r for r in old if r["cafeteria"] in failed]
            rows.extend(retained)
        coverage=dict(verified_cafeterias=sorted(verified),unverified_cafeterias=sorted(failed),
                      retained_cafeterias=sorted({r["cafeteria"] for r in retained}))
        if not rows and failed: raise ValueError("No publishable menus; incomplete verification")
    elif not rows: raise ValueError("Empty weekly menu; refusing publication")
    if not {r["cafeteria"] for r in rows}<=CAFETERIAS: raise ValueError("Unknown cafeteria")
    rows.sort(key=lambda r:(r["date"],r["cafeteria"],["아침","점심","저녁"].index(r["meal_type"]),r["menu_name"]))
    keys=set()
    for r in rows:
        d=date.fromisoformat(r["date"])
        if not week<=d<=week+timedelta(days=6): raise ValueError("Stale or future menu")
        key=(r["date"],r["cafeteria"],r["meal_type"],r["menu_name"],tuple(sorted(r["menu_items"])))
        if key in keys: raise ValueError("Duplicate menu")
        keys.add(key)
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    status=dict(week_start=week.isoformat(),week_end=(week+timedelta(days=6)).isoformat(),updated_at=now.isoformat(),status="ready",count=len(rows),**coverage)
    for name,obj in [(week.isoformat()+".json",rows),("latest.json",rows),("status.json",status)]:
        dest=target/name;tmp=dest.with_suffix(".json.tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");os.replace(tmp,dest)
def main():
    p=argparse.ArgumentParser();p.add_argument("source");p.add_argument("target");p.add_argument("--schema",required=True);a=p.parse_args();publish(a.source,a.target,a.schema)
if __name__=="__main__":main()

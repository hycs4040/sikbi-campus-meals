"""Validate and stage weekly data; invoked only after successful collection."""
import argparse,json,os
from datetime import datetime,timedelta,date
from pathlib import Path
from zoneinfo import ZoneInfo
import jsonschema
def publish(source,target,schema,now=None):
    now=now or datetime.now(ZoneInfo("Asia/Seoul"))
    week=now.date()-timedelta(days=now.weekday())
    rows=json.loads(Path(source).read_text(encoding="utf-8"))
    jsonschema.validate(rows,json.loads(Path(schema).read_text(encoding="utf-8")),format_checker=jsonschema.FormatChecker())
    if not rows: raise ValueError("Empty weekly menu; refusing publication")
    if not {r["cafeteria"] for r in rows}<={"학생회관","이룸라운지","양식당","자연과학관"}: raise ValueError("Unknown cafeteria")
    keys=set()
    for r in rows:
        d=date.fromisoformat(r["date"])
        if not week<=d<=week+timedelta(days=6): raise ValueError("Stale or future menu")
        key=(r["date"],r["cafeteria"],r["meal_type"],r["menu_name"],tuple(sorted(r["menu_items"])))
        if key in keys: raise ValueError("Duplicate menu")
        keys.add(key)
    target=Path(target);target.mkdir(parents=True,exist_ok=True)
    status=dict(week_start=week.isoformat(),week_end=(week+timedelta(days=6)).isoformat(),updated_at=now.isoformat(),status="ready",count=len(rows))
    for name,obj in [(week.isoformat()+".json",rows),("latest.json",rows),("status.json",status)]:
        dest=target/name;tmp=dest.with_suffix(".json.tmp");tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8");os.replace(tmp,dest)
def main():
    p=argparse.ArgumentParser();p.add_argument("source");p.add_argument("target");p.add_argument("--schema",required=True);a=p.parse_args();publish(a.source,a.target,a.schema)
if __name__=="__main__":main()

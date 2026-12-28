"""Stage 1: fetch and verify official UOS weekly HTML snapshots.
Does not extract meal records or publish latest.json.
"""
import argparse, json, re, time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlparse
from pathlib import Path
from html.parser import HTMLParser
from hashlib import sha256

SCHOOLS={"020":"학생회관","010":"이룸라운지","030":"양식당","040":"자연과학관"}
BASE="https://www.uos.ac.kr/food/placeList.do"

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[]; self.depth=0; self.parts=[]; self.all=[]
    def handle_starttag(self, tag, attrs):
        if tag=="table":
            if not self.depth: self.parts=[]
            self.depth+=1
        if tag in ("br","tr","td","th","caption","p","div"):
            self.all.append("\n")
            if self.depth: self.parts.append("\n")
    def handle_endtag(self, tag):
        if tag=="table" and self.depth:
            self.depth-=1
            if not self.depth: self.tables.append("".join(self.parts))
        if tag in ("td","th","tr","p","div","caption"):
            self.all.append("\n")
            if self.depth: self.parts.append("\n")
    def handle_data(self, data):
        self.all.append(data)
        if self.depth: self.parts.append(data)

def monday(today): return today-timedelta(days=today.weekday())

def verify_week(html, week, code=None):
    parser=Tables(); parser.feed(html)
    # Full calendar date anchors the year; do not infer year from month/day alone.
    anchors=[]
    for y,m,d in re.findall(r'(20\d{2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{1,2})', ''.join(parser.all)):
        try: anchors.append(date(int(y),int(m),int(d)))
        except ValueError: pass
    if not any(monday(d)==week for d in anchors):
        raise ValueError("Requested week not confirmed by full date")
    # Official empty weekly table is distinct from a missing table.
    if code is not None:
        from bs4 import BeautifulSoup
        rows=BeautifulSoup(html,"html.parser").select("#week table tbody tr")
        if len(rows)==1 and rows[0].get_text(strip=True)=="글이 없습니다.": return []
    candidates=[]
    for t in parser.tables:
        pairs=re.findall(r'(?<!\d)(\d{1,2})\s*/\s*(\d{1,2})\s*\(\s*[월화수목금토일]\s*\)',t)
        if len(set(pairs))>=(1 if code is not None else 5) and all(x in t for x in ("조식","중식","석식")):
            candidates.append((t,{(int(m),int(d)) for m,d in pairs}))
    if len(candidates)!=1: raise ValueError("Weekly table missing or ambiguous")
    t,actual=candidates[0]
    expected={(d.month,d.day) for d in (week+timedelta(days=i) for i in range(7))}
    weekdays={(d.month,d.day) for d in (week+timedelta(days=i) for i in range(5))}
    if not actual<=expected or (code is None and not weekdays<=actual): raise ValueError("Weekly date coverage mismatch")
    return sorted(actual)

def fetch(code):
    last=None
    for params in ({"identified":"anonymous","menuid":"2000005006002000000","rstcde":code},{"identified":"anonymous","rstcde":code}):
        url=BASE+"?"+urlencode(params)
        try:
            with urlopen(Request(url,headers={"User-Agent":"SikbiMateMealCollector/1.0","Cache-Control":"no-cache"}),timeout=20) as r:
                if urlparse(r.geturl()).hostname!="www.uos.ac.kr": raise ValueError("Unexpected redirect")
                raw=r.read(4_000_001)
                if len(raw)>4_000_000: raise ValueError("Response too large")
                return raw.decode(r.headers.get_content_charset() or "utf-8"),url
        except (OSError,ValueError) as e: last=e
    raise RuntimeError(f"{code}: {last}")

def main():
    p=argparse.ArgumentParser(); p.add_argument("--output",required=True); p.add_argument("--diagnostics"); a=p.parse_args()
    week=monday(datetime.now(ZoneInfo("Asia/Seoul")).date())
    snapshots={}; errors={}
    diagnostic=Path(a.diagnostics) if a.diagnostics else Path(a.output).parent / "collection"
    diagnostic.mkdir(parents=True,exist_ok=True)
    for code,name in SCHOOLS.items():
        try:
            html,url=fetch(code)
            (diagnostic / f"{code}.html").write_text(html,encoding="utf-8")
            days=verify_week(html,week,code)
            snapshots[code]={"cafeteria":name,"url":url,"days":days,"html":html,"sha256":sha256(html.encode()).hexdigest()}
        except (OSError,ValueError,RuntimeError) as exc:
            errors[code]={"cafeteria":name,"error":str(exc)}
            print(f"{code} {name}: {exc}",flush=True)
        time.sleep(1)
    (diagnostic / "report.json").write_text(json.dumps({"week_start":week.isoformat(),"validated":list(snapshots),"errors":errors},ensure_ascii=False,indent=2),encoding="utf-8")
    if not snapshots: raise ValueError("No cafeteria verified; see per-cafeteria diagnostics")
    output=Path(a.output); output.parent.mkdir(parents=True,exist_ok=True)
    tmp=output.with_suffix(output.suffix+".tmp")
    tmp.write_text(json.dumps({"week_start":week.isoformat(),"collected_at":datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),"snapshots":snapshots,"errors":errors},ensure_ascii=False),encoding="utf-8")
    tmp.replace(output)
if __name__=="__main__": main()

"""Extract the observed UOS weekly table format; fail on unresolved cells."""
import argparse, json, re
from datetime import date,timedelta
from pathlib import Path
from hashlib import sha256
from bs4 import BeautifulSoup
from normalize import normalize
NAMES={'020':'학생회관','010':'이룸라운지','030':'양식당','040':'자연과학관'}
HEADS={'020':'학생회관 1층식당','010':'100주년기념관 이룸라운지','030':'양식당','040':'자연과학관'}
MEALS=['조식','중식','석식']
PRICE=r'([\d,]+)\s*원'
TIME=r'(\d{1,2})(?::(\d{2})|시)\s*~\s*(\d{1,2})(?::(\d{2})|시)'
CORNER=r'([ABC])\s*코너'
def hours(text):
    m=re.search(TIME,text)
    if not m:return None
    a,b,c,d=m.groups();return [{'start':f'{int(a):02}:{b or "00"}','end':f'{int(c):02}:{d or "00"}'}]
def price(text):
    m=re.search(PRICE,text);return int(m[1].replace(',','')) if m else None
def korean(s):return bool(re.search('[가-힣]',s))
def food(s):
    return korean(s) and not re.search(r'kcal|원산지|(?:국내|미국|호주|중국|브라질|페루|국|스페인|베트남|남아공|원양)산|식재료|식자재|한정 판매|입장바랍니다|식사 가능|식사 제공|식권 판매|토핑:|운영시간|고급식|예약|코너|조정합니다|재료준비|면류,밥류',s) and not re.search(TIME,s) and not re.search(PRICE,s)
def name(s):
    s=re.sub(r'\([A-Za-z][^)]*\)','',s);return re.sub(r'[A-Za-z][A-Za-z ]+$','',s).strip()
def split(lines):
    blocks=[]; cur=[]; label=''
    for s in lines:
        if re.fullmatch(CORNER,s):
            if cur:blocks.append((label,cur))
            label=s;cur=[]
        else:cur.append(s)
    if cur:blocks.append((label,cur))
    return blocks

def is_closure(meal, lines):
    # Match only whole-cell notices, never a notice embedded in a real menu.
    if not lines: return False
    text=' '.join(lines).strip().strip('*※!！. ')
    if re.fullmatch(r'(?:[-–—]|미운영|운영\s*안함|운영하지\s*않습니다|휴무)', text): return True
    if re.fullmatch(r'(?:신정|설날|설\s*연휴|추석|추석\s*연휴|성탄절|크리스마스|공휴일|대체공휴일|개천절|한글날|현충일|광복절|삼일절|어린이날|부처님\s*오신\s*날|선거일|방학\s*중|동계방학|겨울방학|하계방학|여름방학)\s*(?:휴무|미운영|운영\s*안함|운영하지\s*않습니다)', text): return True
    if re.fullmatch(r'(?:겨울방학|여름방학)', text): return True
    return bool(re.fullmatch(rf'(?:[^\n]*?(?:으로|로|인해|때문에)\s+)?{re.escape(meal)}\s*(?:없음|미운영|휴무|운영\s*안함)', text))

def parse_cell(code,meal,lines):
    if is_closure(meal,lines): return []
    if not lines or all(re.fullmatch(r'[-–]|미운영|운영하지 않습니다\.?|휴무',s) for s in lines):return []
    if len(lines)==1 and re.fullmatch(r'(?:방학\s*중\s*미운영|성탄절\s*휴무|겨울방학[!！]*)',lines[0]):return []
    # Only a whole-cell closure for this meal may suppress a menu.
    if len(lines) == 1 and re.fullmatch(
        rf'\s*[*※]?\s*(?:[^\n]*?(?:으로|로|인해|때문에)\s+)?{re.escape(meal)}\s*(?:없음|미운영)[.!]?\s*', lines[0]
    ):
        return []
    out=[]; common=hours(' '.join(lines));
    def add(items,p=None,h=None,q=None,corner='',side=False):
        if not items:raise ValueError('Empty menu block')
        out.append(dict(menu_name=items[0],menu_items=items,price=p,quantity_limit=q,operating_hours=h,corner=corner,is_side=side))
    if code=='020':
        for c,b in split(lines):
            if not c:raise ValueError('Missing student hall corner')
            h=hours(' '.join(b))
            if c=='A코너':
                for s in b:
                    p=price(s)
                    if p is not None:
                        n=name(re.sub(PRICE,'',s));add([n],p,h,corner=c,side='삶은계란' in n)
            else:add([s for s in b if food(s)],next((price(s) for s in b if price(s) is not None),None),h,corner=c)
    elif code=='010':
        p=None; kept=[]
        for s in lines:
            if re.search(r'샐러드코너|음료코너|김치코너|고급식',s):break
            if price(s) is not None:p=price(s)
            else:kept.append(s)
        q=next((int(m[1]) for s in kept if (m:=re.search(r'(\d+)개\s*한정',s))),None)
        for c,b in split(kept):
            items=[s for s in b if food(s)]
            if items:add(items,p,common,q if '김밥' in items[0] else None,c)
    elif code=='030':
        pending=None;side=False
        for s in lines:
            if s.startswith('면류,밥류'):break
            if s in ('(양식류)','(샐러드)','(사이드)'):
                side=s=='(사이드)';continue
            p=price(s)
            if p is not None:
                inline=name(re.sub(PRICE,'',s))
                n=inline if korean(inline) else pending
                if not n:raise ValueError('Price without menu')
                add([n],p,common,side=side);pending=None
            elif food(s):
                if pending:raise ValueError('Unpriced menu: '+pending)
                pending=name(s)
        if pending:raise ValueError('Unpriced menu: '+pending)
    else:add([s for s in lines if food(s)],next((price(s) for s in lines if price(s) is not None),None),common)
    if not out:raise ValueError('Nonempty cell yielded no menus')
    return out

def extract_cafeteria(code,v,week):
    dates={(d.month,d.day):d for d in (week+timedelta(days=i) for i in range(7))}
    raw=[]
    html=v['html']
    if sha256(html.encode()).hexdigest()!=v['sha256']:raise ValueError('Snapshot hash mismatch')
    soup=BeautifulSoup(html,'html.parser'); h=soup.select_one('h3')
    if not h or h.get_text(' ',strip=True)!=HEADS[code]:raise ValueError('Cafeteria mismatch')
    rows=soup.select('#week table tbody tr');seen=set()
    if len(rows)==1 and rows[0].get_text(strip=True)=='글이 없습니다.' and v['days']==[]:return []
    for row in rows:
        cells=row.find_all(['th','td'],recursive=False)
        if len(cells)!=7:raise ValueError('Unexpected row layout')
        m=re.fullmatch(r'(\d{1,2})/(\d{1,2})\s*\(([월화수목금토일])\)',cells[0].get_text(strip=True))
        if not m:raise ValueError('Missing date')
        d=dates[(int(m[1]),int(m[2]))]
        if d in seen or '월화수목금토일'[d.weekday()]!=m[3]:raise ValueError('Date mismatch')
        seen.add(d)
        for i,meal in enumerate(MEALS):
            if cells[1+i*2].get_text(strip=True)!=meal:raise ValueError('Meal header mismatch')
            lines=list(cells[2+i*2].stripped_strings)
            if not lines and not ((code=='030' and meal!='중식') or (code in ('020','040') and meal=='조식')):raise ValueError(f'Unresolved empty cell: {code} {d} {meal}')
            for r in parse_cell(code,meal,lines):
                raw.append(dict(r,date=d.isoformat(),cafeteria=NAMES[code],meal_type=meal,special_operation=bool(lines and code=='030' and meal!='중식')))
    if seen!={dates[tuple(pair)] for pair in v['days']}:raise ValueError('Date coverage differs from verified source')
    result,warnings=normalize(raw,'uos',week.isoformat())
    if warnings:raise ValueError('; '.join(warnings))
    return result

def extract_with_report(snapshot):
    week=date.fromisoformat(snapshot['week_start'])
    if week.weekday()!=0:raise ValueError('Week must start Monday')
    rows=[]; verified=[]; errors={}
    for code,name in NAMES.items():
        if code not in snapshot['snapshots']:
            errors[name]=snapshot.get('errors',{}).get(code,{}).get('error','Missing cafeteria snapshot')
            continue
        try:
            rows.extend(extract_cafeteria(code,snapshot['snapshots'][code],week))
            verified.append(name)
        except (ValueError,KeyError,TypeError,AssertionError) as exc:
            errors[name]=str(exc)
            print(f'{name}: {exc}',flush=True)
    if not verified: raise ValueError('No cafeteria extracted successfully')
    rows.sort(key=lambda r:(r['date'],r['cafeteria'],['아침','점심','저녁'].index(r['meal_type']),r['menu_name']))
    return rows,dict(week_start=week.isoformat(),verified_cafeterias=verified,errors=errors)

def extract(snapshot):
    rows,report=extract_with_report(snapshot)
    if report['errors']:raise ValueError(str(report['errors']))
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument('snapshot');p.add_argument('output');p.add_argument('--report');a=p.parse_args()
    snapshot=json.loads(Path(a.snapshot).read_text(encoding='utf-8'))
    result,report=extract_with_report(snapshot)
    report_path=Path(a.report) if a.report else Path(a.output).with_suffix('.report.json')
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    target=Path(a.output);tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');tmp.replace(target)
if __name__=='__main__':main()

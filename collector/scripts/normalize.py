"""Normalize agent-extracted official menu records. Standard library only."""
import argparse, json, re, sys
from datetime import date, timedelta
from pathlib import Path

FIELDS = ('date','cafeteria','meal_type','menu_name','menu_items','price','quantity_limit','operating_hours')
MEALS = {'아침':0,'점심':1,'저녁':2}
def clean(s):
    if not isinstance(s,str) or not s.strip(): raise ValueError(f'Invalid text: {s!r}')
    return ' '.join(s.split())
def compact(s): return re.sub(r'\s+', '', s).lower()
def validate(r, start):
    d=date.fromisoformat(r['date'])
    if d.isoformat()!=r['date'] or not start<=d<=start+timedelta(days=6): raise ValueError('Date outside requested week: '+r['date'])
    if r['meal_type'] not in MEALS: raise ValueError('Invalid meal type')
    for k,minimum in [('price',0),('quantity_limit',1)]:
        v=r[k]
        if v is not None and (type(v) is not int or v<minimum): raise ValueError(f'Invalid {k}: {v!r}')
    h=r['operating_hours']
    if h is not None:
        if not isinstance(h,list) or not h: raise ValueError('Invalid operating hours')
        for x in h:
            if not isinstance(x,dict) or set(x)!= {'start','end'} or any(not isinstance(v,str) or not re.fullmatch(r'([01][0-9]|2[0-3]):[0-5][0-9]',v) for v in x.values()) or x['start']>=x['end']: raise ValueError(f'Invalid time interval: {x!r}')
    return r

def normalize(records, school, week_start):
    start=date.fromisoformat(week_start)
    if start.weekday()!=0: raise ValueError('week-start must be Monday')
    if not isinstance(records,list): raise ValueError('Expected a JSON array')
    out={}; warnings=[]; explicit_prices={}
    for raw in records:
        if raw.get('is_closed') is True: continue
        r={k:raw.get(k) for k in FIELDS}
        for k in ('date','cafeteria','meal_type','menu_name'): r[k]=clean(r[k])
        r['meal_type']={'조식':'아침','중식':'점심','석식':'저녁'}.get(r['meal_type'],r['meal_type'])
        if not isinstance(r['menu_items'],list) or not r['menu_items']: raise ValueError('menu_items must be a nonempty array')
        r['menu_items']=list(dict.fromkeys(clean(x) for x in r['menu_items']))
        if r['menu_name'] not in r['menu_items']: r['menu_items'].insert(0,r['menu_name'])
        if school=='uos':
            if compact(r['cafeteria']) in ('학생회관1층','학생회관1층식당'): r['cafeteria']='학생회관'
            if r['cafeteria'] in ('100주년기념관 이룸라운지',): r['cafeteria']='이룸라운지'
            if r['cafeteria'] in ('아느칸','양식당(아느칸)','아느칸(양식당)'): r['cafeteria']='양식당'
            c,m,n=r['cafeteria'],r['meal_type'],compact(r['menu_name']); corner=compact(str(raw.get('corner') or ''))
            if c=='학생회관':
                if '삶은계란' in n and (raw.get('is_side') is True or '라면' in corner or n=='삶은계란'): continue
                if '라면' in n: r['menu_items']=[x for x in r['menu_items'] if compact(x)!='삶은계란']
                if r['price'] is None:
                    r['price']=1000 if m=='아침' else (5000 if corner in ('b','b코너','코너b') else 3800 if corner in ('c','c코너','코너c') else None)
            elif c=='이룸라운지':
                if any(x in corner for x in ('샐러드','음료','김치','고급식')) or '고급식' in n: continue
                if m=='아침' and '김밥' in n and r['quantity_limit'] is None: warnings.append(f"{r['date']} 이룸라운지 김밥 수량 미확인")
            elif c=='양식당':
                included='고추마요치킨' in n or '페퍼로니피자' in n
                if not included and (raw.get('is_side') is True or '치즈볼' in n or n in ('탄산음료','콜라','사이다','제로콜라')): continue
                if m!='점심' and raw.get('special_operation') is not True: raise ValueError('양식당 점심 외 운영은 공식 특별 운영 근거 필요')
            elif c=='자연과학관':
                if r['price'] is None: r['price']=6000
                if r['operating_hours'] is None and m in ('점심','저녁'):
                    a,b=('11:30','14:00') if m=='점심' else ('17:30','19:00'); r['operating_hours']=[{'start':a,'end':b}]
        validate(r,start)
        key=(r['date'],r['cafeteria'],r['meal_type'],compact(r['menu_name']),tuple(sorted(map(compact,r['menu_items']))))
        if key in out:
            old=out[key]
            if raw.get('price') is not None and not explicit_prices[key]:
                old['price']=r['price']; explicit_prices[key]=True
            for k in ('price','quantity_limit'):
                if k=='price' and raw.get('price') is None and explicit_prices[key]: continue
                if old[k] is None: old[k]=r[k]
                elif r[k] is not None and old[k]!=r[k]: raise ValueError(f'Conflicting duplicate {k}: {key}')
            if old['operating_hours'] is not None or r['operating_hours'] is not None:
                old['operating_hours']=[{'start':a,'end':b} for a,b in sorted({(x['start'],x['end']) for x in (old['operating_hours'] or [])+(r['operating_hours'] or [])})]
        else: out[key]=r; explicit_prices[key]=raw.get('price') is not None
    result=sorted(out.values(),key=lambda x:(x['date'],x['cafeteria'],MEALS[x['meal_type']],x['menu_name']))
    for r in result:
        if r['price'] is None: warnings.append(f"{r['date']} {r['cafeteria']} {r['menu_name']}: 가격 미확인")
    return result,warnings

def main():
    p=argparse.ArgumentParser(); p.add_argument('input'); p.add_argument('output'); p.add_argument('--school',choices=['uos','generic'],default='generic'); p.add_argument('--week-start',required=True); a=p.parse_args()
    try:
        result,warnings=normalize(json.loads(Path(a.input).read_text(encoding='utf-8')),a.school,a.week_start)
        if not result: raise ValueError('No confirmed records; verify closures and source access before exporting')
        Path(a.output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        for w in warnings: print(w,file=sys.stderr)
    except (ValueError,TypeError,KeyError,OSError) as e: p.exit(1,f'ERROR: {e}\n')
if __name__=='__main__': main()

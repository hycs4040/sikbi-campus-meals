import unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from normalize import normalize

def row(c='학생회관',m='점심',n='식사',**kw):
    return dict(date='2026-11-24',cafeteria=c,meal_type=m,menu_name=n,menu_items=[n],price=None,quantity_limit=None,operating_hours=None,**{}) | kw

def run(*rows): return normalize(list(rows),'uos','2026-11-23')[0]
class Rules(unittest.TestCase):
    def test_prices(self):
        for corner,price in [('B코너',5000),('C코너',3800)]:
            self.assertEqual(run(row(corner=corner))[0]['price'],price)
            self.assertEqual(run(row(corner=corner,price=7000))[0]['price'],7000)
        self.assertEqual(run(row(m='아침'))[0]['price'],1000)
    def test_duplicates(self):
        a=row(corner='A코너',operating_hours=[dict(start='11:00',end='13:00')]); b=a|{'operating_hours':[dict(start='14:00',end='15:00')]}
        self.assertEqual(len(run(a,b)),1); self.assertEqual(len(run(a,b)[0]['operating_hours']),2)
        self.assertEqual(len(run(a,a|{'meal_type':'아침'})),2)
    def test_exclusions(self):
        self.assertEqual(run(row(n='삶은 계란',corner='라면')),[])
        for c in ['샐러드코너','음료코너','김치코너','고급식']:
            self.assertEqual(run(row(c='이룸라운지',corner=c)),[])
        self.assertEqual(run(row(c='양식당',n='치즈볼')),[])
        for n in ['고추마요치킨','페퍼로니 피자(2인)']:
            self.assertEqual(len(run(row(c='아느칸',n=n,is_side=True))),1)
    def test_quantity(self):
        r=run(row(c='이룸라운지',m='아침',n='김밥',quantity_limit=20))[0]; self.assertEqual(r['quantity_limit'],20); self.assertEqual(r['menu_name'],'김밥')
    def test_natural(self):
        for m,a,b in [('점심','11:30','14:00'),('저녁','17:30','19:00')]:
            r=run(row(c='자연과학관',m=m))[0]; self.assertEqual(r['price'],6000); self.assertEqual(r['operating_hours'],[dict(start=a,end=b)])
        self.assertEqual(run(row(c='자연과학관',price=6500,operating_hours=[dict(start='12:00',end='13:00')]))[0]['price'],6500)
    def test_special(self):
        self.assertEqual(run(row(m='아침',is_closed=True)),[])
        r=run(row(m='아침',price=1500,operating_hours=[dict(start='08:00',end='11:00')]))[0]; self.assertEqual(r['price'],1500); self.assertEqual(r['operating_hours'][0]['end'],'11:00')
        self.assertEqual(len(run(row(c='양식당',m='저녁',special_operation=True))),1)
    def test_explicit_duplicate_price(self):
        a=row(corner="B코너"); b=row(corner="B코너",price=6500)
        self.assertEqual(run(a,b)[0]["price"],6500)
        self.assertEqual(run(b,a)[0]["price"],6500)
    def test_aliases(self):
        self.assertEqual(run(row(c="학생회관 1층식당",m="아침"))[0]["price"],1000)
        self.assertEqual(run(row(c="100주년기념관 이룸라운지"))[0]["cafeteria"],"이룸라운지")
    def test_invalid(self):
        with self.assertRaises(ValueError): run(row(date='2026-11-30'))
        with self.assertRaises(ValueError): run(row(price=5000),row(price=6000))
        with self.assertRaises(ValueError): run(row(price=-1))
if __name__=='__main__': unittest.main()

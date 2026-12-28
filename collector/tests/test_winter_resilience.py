import json, sys, tempfile, unittest
from hashlib import sha256
from pathlib import Path
from datetime import date, datetime
from zoneinfo import ZoneInfo
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from collect_uos import verify_week
from extract_uos import is_closure, parse_cell, extract_with_report, HEADS, NAMES
from publish_week import publish

WEEK=date(2026,12,28)
NOW=datetime(2026,12,28,21,tzinfo=ZoneInfo("Asia/Seoul"))
SCHEMA=Path(__file__).resolve().parents[1]/"schemas"/"meal.schema.json"

def snapshot(code,html,days):
    return dict(html=html,sha256=sha256(html.encode()).hexdigest(),days=days)

def html(code, rows):
    return f'<div>2026.12.28 (월)</div><h3>{HEADS[code]}</h3><div id="week"><table><tbody>{rows}</tbody></table></div>'

def row(day, breakfast, lunch, dinner):
    return f'<tr><th>{day}</th><th>조식</th><td>{breakfast}</td><th>중식</th><td>{lunch}</td><th>석식</th><td>{dinner}</td></tr>'

def meal(caf, name):
    return dict(date=WEEK.isoformat(),cafeteria=caf,meal_type="점심",menu_name=name,
                menu_items=[name],price=5000,quantity_limit=None,operating_hours=None)

class WinterTests(unittest.TestCase):
    def test_holiday_not_food(self):
        for notice in ("신정 휴무","신정\n휴무","설 연휴 미운영","대체공휴일 휴무","* 석식 없음","방학 중 미운영"):
            self.assertTrue(is_closure("석식",notice.splitlines()),notice)
            for code in NAMES:
                self.assertEqual(parse_cell(code,"석식",notice.splitlines()),[])
        self.assertFalse(is_closure("중식",["신정 휴무","김치찌개"]))
        self.assertFalse(is_closure("중식",["휴무 전날 특식"]))
    def test_cross_year_and_independent_extraction(self):
        lunch="운영시간 : 11:30~14:00<br>- 일반식 : 7,000원 -<br>A코너<br>장조림버터볶음밥"
        content=html("010",row("12/28 (월)","방학 중 미운영",lunch,"석식 미운영")+
                     row("1/1 (금)","신정 휴무","신정 휴무","신정 휴무"))
        days=verify_week(content,WEEK,"010")
        self.assertEqual(set(days),{(12,28),(1,1)})
        empty=html("030","<tr><td>글이 없습니다.</td></tr>")
        samples={"010":snapshot("010",content,days),"030":snapshot("030",empty,[]),
                 "020":snapshot("020",html("020",row("12/28 (월)","","가격 없는 알 수 없는 식단","석식 없음")),[(12,28)])}
        rows,report=extract_with_report(dict(week_start=WEEK.isoformat(),snapshots=samples))
        self.assertEqual([r["menu_name"] for r in rows],["장조림버터볶음밥"])
        self.assertEqual(set(report["verified_cafeterias"]),{"이룸라운지","양식당"})
        self.assertEqual(set(report["errors"]),{"학생회관","자연과학관"})
    def test_partial_preserves_same_week_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"meals.json"; out=root/"out"
            source.write_text(json.dumps([meal("이룸라운지","새 메뉴")]))
            (root/"meals.report.json").write_text(json.dumps(dict(week_start=WEEK.isoformat(),
                verified_cafeterias=["이룸라운지","양식당"],errors={"학생회관":"parse error","자연과학관":"fetch error"})))
            (root/"2026-12-21.json").write_text(json.dumps([meal("자연과학관","지난 주")]))
            (root/"2026-12-28.json").write_text(json.dumps([meal("학생회관","보존 메뉴"),meal("양식당","삭제할 식단")]))
            publish(source,out,SCHEMA,NOW,root)
            rows=json.loads((out/"2026-12-28.json").read_text())
            self.assertEqual({r["menu_name"] for r in rows},{"새 메뉴","보존 메뉴"})
            status=json.loads((out/"status.json").read_text())
            self.assertEqual(status["week_end"],"2027-01-03")
            self.assertEqual(status["retained_cafeterias"],["학생회관"])
            self.assertEqual(set(status["unverified_cafeterias"]),{"학생회관","자연과학관"})
    def test_verified_empty_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"meals.json";source.write_text("[]")
            report=dict(week_start=WEEK.isoformat(),verified_cafeterias=list(NAMES.values()),errors={})
            (root/"meals.report.json").write_text(json.dumps(report))
            publish(source,root/"out",SCHEMA,NOW,root)
            self.assertEqual(json.loads((root/"out"/"status.json").read_text())["count"],0)
    def test_no_valid_sources_rejected(self):
        with self.assertRaises(ValueError):extract_with_report(dict(week_start=WEEK.isoformat(),snapshots={}))
if __name__=="__main__":unittest.main()

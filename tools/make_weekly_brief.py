"""주간 판례 브리핑 자동 발행 — data/law-feed.json → data/briefs.json

law-feed.json 은 fetch_law_feed.py 가 법제처 원문을 열어 대조한 항목만 담는다.
여기서는 문장을 새로 쓰지 않는다(법령·판례는 원문 대조 원칙). 지난 호에 실리지
않은 판례만 골라 한 호로 묶고, 사건명·법원·사건번호·선고일·원문 링크만 싣는다.

새 판례가 없는 주에는 발행하지 않는다. 같은 주(월~일)에 두 번 돌려도 호가 늘지 않는다
(월요일 예약이 밀릴 때를 대비해 화·수에도 돌린다).
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FEED = os.path.join(BASE, "data", "law-feed.json")
OUT = os.path.join(BASE, "data", "briefs.json")
KST = timezone(timedelta(hours=9))
FIRST_MAX = 8      # 첫 호는 최신 판결 8건으로 시작
KEEP = 52          # 1년치 보관
ORDER = ["하자소송", "재건축·재개발", "단체등기", "민사·형사", "기업법무"]


def rank(cat):
    return ORDER.index(cat) if cat in ORDER else 99


def week(d):
    return datetime.strptime(d, "%Y.%m.%d").isocalendar()[:2]


def build(feed, prev, today):
    issues = prev.get("issues", [])
    if issues and week(issues[0]["date"]) == week(today):
        return prev, False                       # 이번 주 이미 발행
    # seen: 발행 때 피드에 있던 판결 전부(첫 호에 다 못 실은 옛 판결이 다음 호로 넘어가지 않게)
    done = set(prev.get("seen", [])) | {p["caseNo"] for i in issues for p in i["items"]}
    precs = [p for p in feed.get("items", []) if p.get("type") == "prec"]
    new = [p for p in precs if p["meta"]["caseNo"] not in done]
    new.sort(key=lambda p: p.get("date", ""), reverse=True)
    if not issues:
        new = new[:FIRST_MAX]
    if not new:
        return prev, False
    items = [{
        "category": p.get("category", ""),
        "title": p["title"],
        "court": p["meta"]["court"],
        "caseNo": p["meta"]["caseNo"],
        "date": p.get("date", ""),
        "link": p["link"],
    } for p in new]
    items.sort(key=lambda x: x["date"], reverse=True)
    items.sort(key=lambda x: rank(x["category"]))  # 안정 정렬: 분야순, 분야 안에서 최신순
    count = {}
    for x in items:
        count[x["category"]] = count.get(x["category"], 0) + 1
    issue = {
        "no": (issues[0]["no"] + 1) if issues else 1,
        "date": today,
        "summary": " · ".join("%s %d건" % (c, count[c]) for c in sorted(count, key=rank)),
        "items": items,
    }
    seen = sorted(done | {p["meta"]["caseNo"] for p in precs})
    return {"updatedAt": today, "seen": seen, "issues": ([issue] + issues)[:KEEP]}, True


def main():
    with open(FEED, encoding="utf-8") as f:
        feed = json.load(f)
    try:
        with open(OUT, encoding="utf-8") as f:
            prev = json.load(f)
    except FileNotFoundError:
        prev = {"issues": []}
    today = datetime.now(KST).strftime("%Y.%m.%d")
    out, made = build(feed, prev, today)
    if not made:
        print("새 판례 없음 — 발행 생략")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    i = out["issues"][0]
    print("주간 판례 브리핑 제%d호 발행 — %s (%s)" % (i["no"], i["date"], i["summary"]))
    return 0


def _selftest():
    def p(case, date, cat="하자소송"):
        return {"type": "prec", "title": "t" + case, "category": cat, "date": date,
                "link": "L", "meta": {"caseNo": case, "court": "대법원"}}
    feed = {"items": [p("2026다1", "2026.07.01"), p("2026다2", "2026.08.01", "단체등기"),
                      p("2026다4", "2026.08.02")]}
    a, made = build(feed, {"issues": []}, "2026.12.07")
    assert made and a["issues"][0]["no"] == 1
    assert [x["caseNo"] for x in a["issues"][0]["items"]] == ["2026다4", "2026다1", "2026다2"]
    _, made = build(feed, a, "2026.12.07")
    assert not made                                    # 같은 날 재실행
    feed2 = {"items": feed["items"] + [p("2026다8", "2026.08.03")]}
    _, made = build(feed2, a, "2026.12.09")
    assert not made                                    # 같은 주 수요일 보충 실행
    _, made = build(feed2, a, "2026.12.14")
    assert made                                        # 다음 주 월요일엔 발행
    _, made = build(feed, a, "2026.12.14")
    assert not made                                    # 새 판례 없음
    feed["items"].append(p("2026다3", "2026.09.01"))
    d, made = build(feed, a, "2026.12.14")
    assert made and d["issues"][0]["no"] == 2
    assert [x["caseNo"] for x in d["issues"][0]["items"]] == ["2026다3"]
    # 첫 호에 못 실은 옛 판결은 다음 호로 넘어가지 않는다
    many = {"items": [p("2025다%d" % k, "2025.01.%02d" % (k + 1)) for k in range(12)]}
    e, _ = build(many, {"issues": []}, "2026.12.07")
    assert len(e["issues"][0]["items"]) == FIRST_MAX
    many["items"].append(p("2026다9", "2026.10.01"))
    f, made = build(many, e, "2026.12.14")
    assert made and [x["caseNo"] for x in f["issues"][0]["items"]] == ["2026다9"]
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
        sys.exit(0)
    sys.exit(main())

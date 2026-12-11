# -*- coding: utf-8 -*-
"""THE ASSET 월간 자동호 — 3호부터 매달 한 호씩.

새로 쓰는 문장은 없다. 지난 호 이후에 사이트에 실린 것만 묶는다.
  · 주간 판례 브리핑에 실린 판결 (법원 공개 원문, data/briefs.json)
  · 검토 변호사가 승인한 판례 해설 (data/commentary/*.json)
  · 새로 실린 법령 개정 (data/law-feed.json 의 added)

흐름
  1) 초안  python tools/make_monthly_issue.py [--now]
     매달 첫 월요일 이후 첫 실행에서, 이번 달 호가 없고 새 자료가 있으면
     magazine/issue-NN.html(검색 제외) + data/issue-draft.json 을 만든다.
  2) 승인  검토 변호사 메일 [게시] 또는 3일 무응답 → Apps Script 가 data/issue-ok/NN.json 을 올린다.
  3) 게시  python tools/make_monthly_issue.py --publish  (issue.yml 이 push 를 받아 실행)
     검색 제외를 풀고 data/magazine.json 맨 앞에 넣는다(매거진 화면의 최신호).
"""
import glob
import html as H
import io
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda *p: os.path.join(BASE, *p)
KST = timezone(timedelta(hours=9))
ORDER = ["하자소송", "재건축·재개발", "단체등기", "민사·형사", "기업법무"]
NOINDEX = '<meta name="robots" content="noindex">'


def esc(s):
    return H.escape(str(s), quote=True)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def ymd(s):
    """'2026.12.09' / '2026-12-09' / '2026.12.09 10:00' → '2026.12.09'"""
    m = re.match(r"(\d{4})[.-](\d{2})[.-](\d{2})", s or "")
    return "%s.%s.%s" % m.groups() if m else ""


def first_monday_passed(today):
    d = datetime.strptime(today, "%Y.%m.%d")
    return d.day >= 1 + (7 - d.replace(day=1).weekday()) % 7


def gather(since, until, briefs, feed, comments):
    """since < 실린 날 <= until 인 자료"""
    inr = lambda d: since < d <= until
    precs = [dict(x, issue=b["no"]) for b in briefs.get("issues", []) if inr(b["date"]) for x in b["items"]]
    precs.sort(key=lambda x: x["date"], reverse=True)
    precs.sort(key=lambda x: ORDER.index(x["category"]) if x["category"] in ORDER else 99)
    notes = [c for c in comments if inr(ymd(c.get("approvedAt", "")))]
    laws = [i for i in feed.get("items", []) if i.get("type") == "law" and inr(i.get("added", ""))]
    return precs, notes, laws


def contents(precs, notes, laws):
    out = []
    for c in notes:
        out.append({"cate": "제이엘 해설", "kind": "prec", "title": ("%s %s" % (c.get("court", ""), c.get("caseNo", ""))).strip(),
                    "desc": c["paragraphs"][0][:90] + ("…" if len(c["paragraphs"][0]) > 90 else ""), "page": "해설"})
    for cat in ORDER + sorted({p["category"] for p in precs} - set(ORDER)):
        ps = [p for p in precs if p["category"] == cat]
        if ps:
            out.append({"cate": "판례 · " + cat, "kind": "prec", "title": ps[0]["title"][:60],
                        "desc": " · ".join("%s %s" % (p["court"], p["caseNo"]) for p in ps[:3]) + (" 외" if len(ps) > 3 else ""),
                        "page": "%d건" % len(ps)})
    if laws:
        out.append({"cate": "법령 개정", "kind": "note", "title": " · ".join(l["title"] for l in laws[:3]) + (" 외" if len(laws) > 3 else ""),
                    "desc": laws[0].get("summary", ""), "page": "%d건" % len(laws)})
    return out


def body(issue, precs, notes, laws):
    case_link = lambda p: ("../" + p["article"]) if p.get("article") else p["link"]
    ext = lambda p: "" if p.get("article") else ' target="_blank" rel="noopener"'
    parts = []
    if notes:
        rows = "".join(
            '<article class="mi-note"><p class="mi-k">%s · %s</p>%s<p class="caseart__by">%s</p></article>' % (
                esc(c.get("court") or "판례"), esc(c.get("caseNo", "")),
                "".join("<p>%s</p>" % esc(p) for p in c["paragraphs"]),
                esc(c.get("approvedAt", "") if c.get("auto") else "검토 %s 변호사 · %s" % (c.get("reviewer", ""), c.get("approvedAt", ""))))
            for c in notes)
        parts.append('<section class="caseart__part"><h3>제이엘 해설</h3>%s</section>' % rows)
    if precs:
        rows = "".join(
            '<li><a href="%s"%s><span class="board-cate">%s</span><b>%s</b><span>%s · %s · %s 선고</span></a></li>' % (
                esc(case_link(p)), ext(p), esc(p["category"]), esc(p["title"]), esc(p["court"]), esc(p["caseNo"]), esc(p["date"]))
            for p in precs)
        parts.append('<section class="caseart__part"><h3>이달의 판례 %d건</h3><ul class="mi-list">%s</ul></section>' % (len(precs), rows))
    if laws:
        rows = "".join(
            '<li><a href="%s" target="_blank" rel="noopener"><span class="board-cate">%s</span><b>%s</b><span>%s</span></a></li>' % (
                esc(l["link"]), esc(l.get("category", "")), esc(l["title"]), esc(l.get("summary", "")))
            for l in laws)
        parts.append('<section class="caseart__part"><h3>법령 개정 %d건</h3><ul class="mi-list">%s</ul></section>' % (len(laws), rows))
    return (
        '  <section class="subhero">\n'
        '    <div class="container subhero__inner">\n'
        '      <h1>THE ASSET 제%d호<span class="en">ISSUE NO. %02d</span></h1>\n'
        '      <p class="breadcrumb"><span>HOME</span><span><a href="magazine.html">제이엘 매거진</a></span><span>제%d호</span></p>\n'
        '    </div>\n'
        '  </section>\n'
        '  <section class="section">\n'
        '    <div class="container caseart">\n'
        '      <p class="caseart__meta"><span class="board-cate">%s</span><span>%s 발행</span></p>\n'
        '      <h2 class="caseart__title">%s</h2>\n'
        '      %s\n'
        '      <div class="caseart__src">\n'
        '        <p>판례는 법제처 국가법령정보센터 원문, 해설은 검토 변호사가 승인한 글입니다.</p>\n'
        '        <p>구체적인 사안에 어떻게 적용되는지는 사실관계에 따라 달라집니다.</p>\n'
        '        <p class="acts"><a class="btn btn--line" href="magazine.html">제이엘 매거진</a></p>\n'
        '      </div>\n'
        '    </div>\n'
        '  </section>\n'
    ) % (issue["no"], issue["no"], issue["no"], esc(issue["month"]), esc(issue["date"]),
         issue["title"], "\n      ".join(parts))


def render(template, issue, precs, notes, laws, draft):
    doc = re.sub(r"<!-- SEO:AUTO -->.*?<!-- /SEO:AUTO -->\s*", "", template, flags=re.S)
    plain = issue["title"].replace("<br>", " ")
    doc = re.sub(r"<title>.*?</title>", lambda _: "<title>THE ASSET 제%d호 · %s | 법무법인 제이엘</title>" % (issue["no"], esc(plain)),
                 doc, count=1, flags=re.S)
    doc = re.sub(r'<meta name="description" content="[^"]*">',
                 lambda _: '<meta name="description" content="%s">' % esc(issue["desc"]), doc, count=1)
    if draft:
        doc = doc.replace("</head>", "  " + NOINDEX + "\n</head>", 1)
    cta = re.search(r'\s*<section class="section cta">.*?</section>', doc, re.S)
    main = "<main>\n" + body(issue, precs, notes, laws) + (cta.group(0) if cta else "") + "\n</main>"
    doc = re.sub(r"<main>.*?</main>", lambda _: main, doc, count=1, flags=re.S)
    doc = re.sub(r'[ \t]*<script src="assets/js/(?:magazine|brief)\.js[^"]*" defer></script>\r?\n?', "", doc)
    doc = re.sub(r'((?:href|src)=")(?!https?:|mailto:|tel:|data:|//|#|/|\.\./)', r"\1../", doc)
    return doc


def cover_svg(no, month, lines):
    t = "".join('<text x="60" y="%d" font-size="30" fill="#c7d5f3">%s</text>' % (700 + 46 * i, esc(s)) for i, s in enumerate(lines[:4]))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 765 1024">'
            '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#12234a"/>'
            '<stop offset="1" stop-color="#0a1733"/></linearGradient></defs>'
            '<rect width="765" height="1024" fill="url(#g)"/>'
            '<g font-family="Pretendard, \'Malgun Gothic\', sans-serif" font-weight="700">'
            '<text x="60" y="120" font-size="26" letter-spacing="8" fill="#a9bce8">LAW FIRM JL</text>'
            '<text x="60" y="260" font-size="120" fill="#ffffff">THE ASSET</text>'
            '<text x="60" y="350" font-size="44" fill="#ffffff">제%d호 · %s</text>'
            '<rect x="60" y="400" width="120" height="4" fill="#a9bce8"/>%s</g></svg>') % (no, esc(month), t)


def make_draft(today, force=False):
    mag = load(D("data", "magazine.json"), {})
    issues = mag.get("issues", [])
    draft = load(D("data", "issue-draft.json"), None)
    month = today[:4] + "년 " + str(int(today[5:7])) + "월호"
    if draft:
        # 승인 전 초안은 그 사이 실린 자료(새 해설 등)를 넣어 다시 만든다. 호수·기간 시작은 그대로
        month, since, force = draft["month"], draft["since"], True
    elif any(i.get("month") == month for i in issues) or month in mag.get("skipped", []):
        print("%s 이미 발행" % month)
        return None
    if not force and not first_monday_passed(today):
        print("첫 월요일 전 — 다음 실행에서")
        return None
    if not draft:
        since = max([i.get("until", "") for i in issues if i.get("until")] or ["2026.12.01"])
    briefs = load(D("data", "briefs.json"), {})
    feed = load(D("data", "law-feed.json"), {})
    comments = [load(p, None) for p in sorted(glob.glob(D("data", "commentary", "*.json")))]
    comments = [c for c in comments if c and c.get("paragraphs")]
    precs, notes, laws = gather(since, today, briefs, feed, comments)
    if not (precs or notes):
        print("지난 호 이후 새 판례·해설 없음 — 발행 안 함")
        return None
    cats = [c for c in ORDER if any(p["category"] == c for p in precs)]
    stats = [s % n for s, n in (("판례 %d건", len(precs)), ("제이엘 해설 %d건", len(notes)), ("법령 개정 %d건", len(laws))) if n]
    no = draft["no"] if draft else max([i["no"] for i in issues] or [2]) + 1
    issue = {
        "no": no, "auto": True, "month": month, "date": today, "since": since, "until": today,
        "label": "ISSUE NO. %02d · 최신호" % no,
        "title": month + "<br>" + " · ".join(stats),
        "desc": "지난 호 이후 새로 공개된 판결을 분야별로 묶고, 검토 변호사 해설과 법령 개정을 함께 실었습니다.",
        "cover": "assets/img/magazine/issue-%02d-cover.svg" % no,
        "link": "magazine/issue-%02d.html" % no,
        "tags": (cats or ["판례 브리핑"])[:4],
    }
    issue["contents"] = contents(precs, notes, laws)
    with io.open(D("magazine.html"), encoding="utf-8") as f:
        tpl = f.read()
    with io.open(D(issue["link"]), "w", encoding="utf-8", newline="\n") as f:
        f.write(render(tpl, issue, precs, notes, laws, draft=True))
    with io.open(D(issue["cover"]), "w", encoding="utf-8", newline="\n") as f:
        f.write(cover_svg(no, month, stats))
    save(D("data", "issue-draft.json"), issue)
    print("초안 %d호 — 판례 %d · 해설 %d · 법령 %d" % (no, len(precs), len(notes), len(laws)))
    return issue


def publish():
    draft = load(D("data", "issue-draft.json"), None)
    if not draft:
        print("승인 대기 초안 없음")
        return False
    ok = load(D("data", "issue-ok", "%d.json" % draft["no"]), None)
    if not ok:
        print("%d호 승인 기록 없음" % draft["no"])
        return False
    mag = load(D("data", "magazine.json"), {})
    if ok.get("skip"):
        # 보류 — 이번 달은 내지 않는다. 그 사이 자료는 다음 달 호에 함께 실린다(since 가 그대로라서)
        for rel in (draft["link"], draft["cover"], os.path.join("data", "issue-draft.json")):
            if os.path.exists(D(rel)):
                os.remove(D(rel))
        mag["skipped"] = mag.get("skipped", []) + [draft["month"]]
        save(D("data", "magazine.json"), mag)
        print("%d호 보류" % draft["no"])
        return True
    path = D(draft["link"])
    with io.open(path, encoding="utf-8") as f:
        doc = f.read().replace("  " + NOINDEX + "\n", "")
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(doc)
    for i in mag.get("issues", []):
        i["label"] = i["label"].replace(" · 최신호", "")
    draft["approvedAt"] = ok.get("approvedAt", "")
    mag["issues"] = [draft] + mag.get("issues", [])
    mag["updatedAt"] = datetime.now(KST).strftime("%Y-%m-%d")
    save(D("data", "magazine.json"), mag)
    os.remove(D("data", "issue-draft.json"))
    print("%d호 게시" % draft["no"])
    return True


def _selftest():
    assert first_monday_passed("2027.01.04") and not first_monday_passed("2027.01.03")
    assert first_monday_passed("2026.12.07") and not first_monday_passed("2026.12.06")
    briefs = {"issues": [{"no": 2, "date": "2026.12.09", "items": [
        {"category": "기업법무", "title": "업무상배임", "court": "대법원", "caseNo": "2026도1", "date": "2026.10.08", "link": "x"}]},
        {"no": 1, "date": "2026.11.30", "items": [{"category": "하자소송", "title": "t", "court": "c", "caseNo": "n", "date": "d", "link": "y"}]}]}
    feed = {"items": [{"type": "law", "title": "주택법", "added": "2026.12.09", "link": "l", "summary": "s"},
                      {"type": "law", "title": "상법", "added": "2026.11.01", "link": "l2"}]}
    notes = [{"caseNo": "2026다2", "approvedAt": "2026.12.12", "paragraphs": ["가" * 100]},
             {"caseNo": "old", "approvedAt": "2026.11.02", "paragraphs": ["나"]}]
    p, n, l = gather("2026.12.01", "2026.12.31", briefs, feed, notes)
    assert [x["caseNo"] for x in p] == ["2026도1"] and len(n) == 1 and [x["title"] for x in l] == ["주택법"]
    c = contents(p, n, l)
    assert c[0]["cate"] == "제이엘 해설" and c[0]["desc"].endswith("…") and c[-1]["cate"] == "법령 개정"
    assert ymd("2026-12-12 09:00") == "2026.12.12"
    print("selftest ok")


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if "--selftest" in sys.argv:
        _selftest()
    elif "--publish" in sys.argv:
        publish()
    else:
        make_draft(datetime.now(KST).strftime("%Y.%m.%d"), force="--now" in sys.argv)

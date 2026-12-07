"""주간 판례 브리핑 → 판례 요지 기사 자동 게시 (cases/case-<판례일련번호>.html)

법원이 공개한 판시사항·판결요지·참조조문을 법제처 원문에서 그대로 옮긴다.
새로 쓰는 문장은 없다(법령·판례 원문 대조 원칙). 원문에서 판시사항을 못 뽑으면 싣지 않는다.

호마다 우리 분야(하자·재건축·단체등기)를 먼저, 최대 PER_ISSUE 건. 이미 기사가 있는 판결은 건너뛴다.
쪽 틀은 magazine.html 의 머리·꼬리를 그대로 쓰고, 검색용 머리말은 뒤이어 도는 seo.py 가 채운다.
"""
import html as H
import io
import json
import os
import re
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIEFS = os.path.join(BASE, "data", "briefs.json")
TEMPLATE = os.path.join(BASE, "magazine.html")
OUTDIR = os.path.join(BASE, "cases")
PER_ISSUE = 2
PRIOR = ["하자소송", "재건축·재개발", "단체등기"]
PARTS = ["판시사항", "판결요지", "참조조문", "참조판례"]
COMMENTARY = os.path.join(BASE, "data", "commentary")   # 변호사가 메일로 승인한 해설 (<판례일련번호>.json)


def load_commentary(seq):
    """{reviewer, approvedAt, paragraphs[]} — 승인된 것만 이 폴더에 들어온다(Apps Script)."""
    try:
        with open(os.path.join(COMMENTARY, "%s.json" % seq), encoding="utf-8") as f:
            c = json.load(f)
        return c if c.get("paragraphs") else None
    except FileNotFoundError:
        return None


def fetch(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(3 * (n + 1))


def clean(fragment):
    """원문 조각 → 문단 목록. 글자는 바꾸지 않고 태그만 걷는다."""
    s = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    s = re.sub(r"</p>", "\n", s, flags=re.I)
    s = H.unescape(re.sub(r"<[^>]+>", "", s))
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in s.split("\n")]
    return [ln for ln in lines if ln]


def sections(page):
    """<h4>【판시사항】</h4> 다음부터 다음 <h4> 앞까지를 항목별로 뽑는다."""
    out = {}
    for name in PARTS:
        m = re.search(r"<h4[^>]*>\s*【" + name + r"】\s*</h4>(.*?)(?=<h4|<div class=\"pgroup|$)", page, re.S)
        if m:
            paras = clean(m.group(1))
            if paras:
                out[name] = paras
    return out


def headline(paras):
    """판시사항 첫 항목에서 제목을 딴다 — 원문 그대로, 길면 자른다."""
    t = re.sub(r"^\[\d+\]\s*", "", paras[0]).split(" / ")[0].strip()
    return t if len(t) <= 70 else t[:68].rstrip() + "…"


def esc(s):
    return H.escape(s, quote=True)


def commentary_html(c):
    # 자동 게시(검토 변호사가 기한 안에 누르지 않음)는 검토자 이름을 달지 않는다
    by = c.get("approvedAt", "") if c.get("auto") else "검토 %s 변호사 · %s" % (c.get("reviewer", ""), c.get("approvedAt", ""))
    ps = "".join("<p>%s</p>" % esc(p) for p in c["paragraphs"])
    return ('<section class="caseart__part caseart__note" data-commentary>'
            '<h3>제이엘 해설</h3><div class="caseart__text">%s</div>'
            '<p class="caseart__by">%s</p></section>') % (ps, esc(by))


def body_html(item, sec, title, c=None):
    blocks = [commentary_html(c)] if c else []
    for name in PARTS:
        if name in sec:
            ps = "".join("<p>%s</p>" % esc(p) for p in sec[name])
            blocks.append('<section class="caseart__part"><h3>%s</h3><div class="caseart__text">%s</div></section>' % (name, ps))
    return (
        '  <section class="subhero">\n'
        '    <div class="container subhero__inner">\n'
        '      <h1>판례 요지<span class="en">CASE BRIEF</span></h1>\n'
        '      <p class="breadcrumb"><span>HOME</span><span><a href="magazine.html">제이엘 매거진</a></span><span>판례 요지</span></p>\n'
        '    </div>\n'
        '  </section>\n'
        '  <section class="section">\n'
        '    <div class="container caseart">\n'
        '      <p class="caseart__meta"><span class="board-cate">%s</span><span>%s · %s · %s 선고</span></p>\n'
        '      <h2 class="caseart__title">%s</h2>\n'
        '      <p class="caseart__case">사건명 %s</p>\n'
        '      %s\n'
        '      <div class="caseart__src">\n'
        '        <p>출처 — 법제처 국가법령정보센터.</p>\n'
        '        <p>법원이 공개한 판시사항·판결요지를 그대로 옮겼습니다.</p>\n'
        '        <p>구체적인 사안에 어떻게 적용되는지는 사실관계에 따라 달라집니다.</p>\n'
        '        <p class="acts"><a class="btn" href="%s" target="_blank" rel="noopener">판결 원문 보기 &#8594;</a>'
        '<a class="btn btn--line" href="magazine.html#brief">주간 판례 브리핑</a></p>\n'
        '      </div>\n'
        '    </div>\n'
        '  </section>\n'
    ) % (esc(item["category"]), esc(item["court"]), esc(item["caseNo"]), esc(item["date"]),
         esc(title), esc(item["title"]), "\n      ".join(blocks), esc(item["link"]))


def render(template, item, sec, c=None):
    title = headline(sec["판시사항"])
    desc = (sec.get("판결요지") or sec["판시사항"])[0]
    desc = re.sub(r"^\[\d+\]\s*", "", desc)
    desc = desc if len(desc) <= 150 else desc[:148] + "…"
    doc = template
    doc = re.sub(r"<!-- SEO:AUTO -->.*?<!-- /SEO:AUTO -->\s*", "", doc, flags=re.S)
    doc = re.sub(r"<title>.*?</title>", lambda _: "<title>%s | 판례 요지 | 법무법인 제이엘</title>" % esc(title),
                 doc, count=1, flags=re.S)
    doc = re.sub(r'<meta name="description" content="[^"]*">',
                 lambda _: '<meta name="description" content="%s">' % esc(
                     "%s %s — %s" % (item["court"], item["caseNo"], desc)),
                 doc, count=1)
    cta = re.search(r'\s*<section class="section cta">.*?</section>', doc, re.S)
    main = "<main>\n" + body_html(item, sec, title, c) + (cta.group(0) if cta else "") + "\n</main>"
    doc = re.sub(r"<main>.*?</main>", lambda _: main, doc, count=1, flags=re.S)
    doc = re.sub(r'[ \t]*<script src="assets/js/(?:magazine|brief)\.js[^"]*" defer></script>\r?\n?', "", doc)
    # 한 단계 아래 폴더 — 사이트 안 상대경로 앞에 ../
    doc = re.sub(r'((?:href|src)=")(?!https?:|mailto:|tel:|data:|//|#|/|\.\./)', r"\1../", doc)
    return doc


def pick(issue):
    cand = [x for x in issue["items"] if not x.get("article")]
    cand.sort(key=lambda x: PRIOR.index(x["category"]) if x["category"] in PRIOR else 99)
    return cand


def main():
    with open(BRIEFS, encoding="utf-8") as f:
        briefs = json.load(f)
    with io.open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    os.makedirs(OUTDIR, exist_ok=True)
    made = 0
    for issue in briefs.get("issues", []):
        if issue.get("articlesDone"):
            continue
        took = sum(1 for x in issue["items"] if x.get("article"))
        for item in pick(issue):
            if took >= PER_ISSUE:
                break
            seq = re.search(r"precSeq=(\d+)", item["link"])
            if not seq:
                continue
            try:
                page = fetch(item["link"])
            except Exception as e:
                print("  [err ] %s: %s" % (item["caseNo"], e), file=sys.stderr)
                continue
            sec = sections(page)
            if "판시사항" not in sec or item["caseNo"] not in page:
                print("  [skip] %s: 판시사항 없음" % item["caseNo"], file=sys.stderr)
                continue
            rel = "cases/case-%s.html" % seq.group(1)
            with io.open(os.path.join(BASE, rel), "w", encoding="utf-8", newline="\n") as f:
                f.write(render(template, item, sec, load_commentary(seq.group(1))))
            item["article"] = rel
            took += 1
            made += 1
            print("  [made] %s → %s" % (item["caseNo"], rel))
        issue["articlesDone"] = True
    with open(BRIEFS, "w", encoding="utf-8") as f:
        json.dump(briefs, f, ensure_ascii=False, indent=2)
    print("판례 요지 기사 %d건 게시" % made)
    return 0


def refresh():
    """해설 파일 유무와 기사가 어긋나는 기사만 다시 만든다(들어오면 붙이고, 내려가면 뗀다)."""
    with open(BRIEFS, encoding="utf-8") as f:
        briefs = json.load(f)
    with io.open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    n = 0
    for issue in briefs.get("issues", []):
        for item in issue["items"]:
            rel = item.get("article")
            if not rel:
                continue
            seq = re.search(r"precSeq=(\d+)", item["link"]).group(1)
            c = load_commentary(seq)
            path = os.path.join(BASE, rel)
            if not os.path.exists(path):
                continue
            cur = io.open(path, encoding="utf-8").read()
            if (commentary_html(c) in cur) if c else ("data-commentary" not in cur):
                continue
            sec = sections(fetch(item["link"]))
            if "판시사항" not in sec:
                continue
            with io.open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(render(template, item, sec, c))
            n += 1
            print("  [note] %s 해설 %s → %s" % (item["caseNo"], "반영" if c else "제거", rel))
    print("해설 반영 %d건" % n)
    return 0


def _selftest():
    page = ('<h4 id="a">【판시사항】</h4> <p class="pty4"><br /> [1] 갑의 요건 및 범위 / 을<br /><br /> [2] 병</p>'
            '<h4>【판결요지】</h4><p>[1] 요지 <a href="#">국가배상법</a> 제2조</p><h4>【전문】</h4><p>x</p>')
    s = sections(page)
    assert s["판시사항"] == ["[1] 갑의 요건 및 범위 / 을", "[2] 병"], s
    assert s["판결요지"] == ["[1] 요지 국가배상법 제2조"], s
    assert "참조조문" not in s
    assert headline(s["판시사항"]) == "갑의 요건 및 범위"
    tpl = ('<html><head><title>x</title><meta name="description" content="y">'
           '<!-- SEO:AUTO -->z<!-- /SEO:AUTO -->\n<link href="assets/a.css"></head><body>'
           '<a href="index.html">h</a><main>old<section class="section cta">c</section></main>'
           '<script src="assets/js/brief.js?v=1" defer></script></body></html>')
    it = {"category": "단체등기", "court": "대법원", "caseNo": "2025다1", "date": "2026.09.03",
          "title": "손해배상(기)", "link": "https://www.law.go.kr/LSW/precInfoP.do?precSeq=1"}
    d = render(tpl, it, s)
    assert "data-commentary" not in d
    d2 = render(tpl, it, s, {"reviewer": "하혜용", "approvedAt": "2026.12.08", "paragraphs": ["해설 <b>"]})
    assert "제이엘 해설" in d2 and "해설 &lt;b&gt;" in d2 and "검토 하혜용 변호사" in d2
    d3 = render(tpl, it, s, {"reviewer": "", "auto": True, "approvedAt": "2026.12.11", "paragraphs": ["x"]})
    assert "제이엘 해설" in d3 and "검토 " not in d3 and "2026.12.11" in d3
    assert 'href="../assets/a.css"' in d and 'href="../index.html"' in d and "SEO:AUTO" not in d
    assert "old" not in d and 'class="section cta"' in d and "brief.js" not in d
    assert 'href="https://www.law.go.kr' in d and "<title>갑의 요건 및 범위 | 판례 요지" in d
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
        sys.exit(0)
    sys.exit(refresh() if "--refresh" in sys.argv else main())

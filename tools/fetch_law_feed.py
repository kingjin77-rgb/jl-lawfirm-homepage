# -*- coding: utf-8 -*-
"""법제처 국가법령정보 Open API로 법률정보 피드를 생성한다.

출력: data/law-feed.json
실행: python tools/fetch_law_feed.py
환경변수: LAW_GO_KR_OC (없으면 --oc 인자)

제이엘 업무분야(민사·형사 / 기업법무 / 단체등기 / 하자소송 / 재건축·재개발)에
직접 걸리는 법령의 시행·개정 상태와 관련 대법원 판례를 모은다.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from html import unescape

BASE = "https://www.law.go.kr/DRF"
KST = timezone(timedelta(hours=9))

# Windows 콘솔(cp949)에서도 한글 로그가 깨지지 않도록
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

# 추적 대상 법령 — 정확한 법령명으로 조회한다(부분일치 시 엉뚱한 시행규칙이 잡힘).
LAWS = [
    ("집합건물의 소유 및 관리에 관한 법률", "하자소송"),
    ("공동주택관리법", "하자소송"),
    ("주택법", "단체등기"),
    ("부동산등기법", "단체등기"),
    ("민간임대주택에 관한 특별법", "단체등기"),
    ("도시 및 주거환경정비법", "재건축·재개발"),
    ("빈집 및 소규모주택 정비에 관한 특례법", "재건축·재개발"),
    ("공익사업을 위한 토지 등의 취득 및 보상에 관한 법률", "재건축·재개발"),
    ("주택임대차보호법", "민사·형사"),
    ("상가건물 임대차보호법", "민사·형사"),
    ("민사집행법", "민사·형사"),
    ("상법", "기업법무"),
]

# 판례 검색어 — 분야별 핵심 쟁점
# (검색어, 분야, 사건명에 하나는 있어야 할 말, 사건명에 있으면 버릴 말)
# 이 API는 검색어를 부분일치로 잡아서 "대지권" → 종합부동산세 사건,
# "총회결의 무효" → 주주총회 사건이 섞여 온다. 사건명으로 한 번 더 거른다.
RDV_MUST = ("조합", "정비", "재개발", "재건축", "관리처분", "현금청산", "매도청구", "수용")
RDV_BAN = ("주주총회", "주식회사")
PREC_QUERIES = [
    # 하자소송
    ("하자보수보증금", "하자소송", ("하자",), ()),
    ("하자보수", "하자소송", ("하자",), ()),
    ("하자담보추급", "하자소송", ("하자", "손해배상"), ()),
    ("공동주택 하자담보책임", "하자소송", ("하자", "손해배상"), ()),
    ("내력구조부 하자", "하자소송", ("하자",), ()),
    ("하자진단 감정", "하자소송", ("하자",), ()),
    ("입주자대표회의 손해배상", "하자소송", ("입주자대표회의", "하자", "손해배상"), ()),
    # 재건축 · 재개발
    ("관리처분계획 무효", "재건축·재개발", RDV_MUST, RDV_BAN),
    ("현금청산금", "재건축·재개발", RDV_MUST, RDV_BAN),
    ("조합설립인가 취소", "재건축·재개발", RDV_MUST, RDV_BAN),
    ("매도청구", "재건축·재개발", RDV_MUST, RDV_BAN + ("농지",)),
    ("총회결의 무효", "재건축·재개발", RDV_MUST, RDV_BAN),
    ("주택재개발정비사업조합", "재건축·재개발", RDV_MUST, RDV_BAN),
    ("재건축부담금", "재건축·재개발", ("재건축부담금", "초과이익"), ()),
    ("재건축초과이익", "재건축·재개발", ("재건축부담금", "초과이익"), ()),
    ("시공자 선정", "재건축·재개발", RDV_MUST, RDV_BAN),
    # 단체등기
    ("소유권이전등기 말소", "단체등기", ("소유권이전등기", "말소"), ()),
    ("대지권", "단체등기", ("대지권", "대지지분", "대지사용권"), ("종합부동산세",)),
    ("분양전환", "단체등기", ("분양전환", "임대주택"), ()),
    ("근저당권설정등기 말소", "단체등기", ("근저당",), ()),
    # 민사 · 형사
    ("사해행위취소", "민사·형사", ("사해행위",), ()),
    ("임대차보증금 반환", "민사·형사", ("임대차", "보증금", "건물인도"), ()),
    ("건물명도", "민사·형사", ("명도", "인도"), ()),
    ("유치권", "민사·형사", ("유치권",), ()),
    ("업무상횡령", "민사·형사", ("횡령",), ()),
    # 기업법무
    ("주주총회결의 취소", "기업법무", ("주주총회", "결의"), ()),
    ("이사 해임", "기업법무", ("해임",), ("사립학교", "임시이사")),
    ("공사대금", "기업법무", ("공사대금",), ()),
    ("업무상배임", "기업법무", ("배임",), ()),
]

# 법원 판결의 표준 사건번호(2025다218322, 2023나2013051 …).
# "인천지방법원-2026-가단-205096" 처럼 생긴 것은 조세 쪽 자료라
# 법제처 판례 페이지에서 원문이 열리지 않는다(오류페이지). 싣지 않는다.
# 본문검색으로 들어온 판례(사건명에 분야 키워드 없음)는 기준을 더 좁힌다.
# 행정사건의 "처분의 하자"가 하자소송으로, 조세사건이 등기·재건축으로 섞이는 것을 막는다.
BODY_NEED = {"하자소송": ("하자보수", "하자담보", "하자보증", "하자로 인한 손해배상")}
BODY_BAN = ("부과처분", "경정거부", "경정청구", "소청심사", "요양급여", "허가처분", "불허가")

CASE_NO = re.compile(r"^\d{4}[가-힣]{1,3}\d+$")
PREC_URL = "https://www.law.go.kr/LSW/precInfoP.do?precSeq=%s"


def fetch(path, params, tries=3):
    """일시적인 DNS·네트워크 오류가 잦다. 몇 번 다시 시도한다."""
    url = "%s/%s?%s" % (BASE, path, urllib.parse.urlencode(params))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(3 * (n + 1))


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def fmt_date(s):
    """20260701 -> 2026.07.01"""
    s = str(s or "")
    return "%s.%s.%s" % (s[0:4], s[4:6], s[6:8]) if len(s) == 8 else s


def find_exact_law(oc, name, max_pages=5):
    """법령명이 정확히 일치하는 항목을 찾는다.

    이 API는 검색어를 토큰 단위로 매칭하고 결과를 가나다순으로 돌려주기 때문에
    (예: "상법" 검색 → "…보상 등에 관한 법률"이 먼저 나옴) 한 페이지만 봐서는
    정작 찾는 법령을 놓친다. 정확 일치가 나올 때까지 페이지를 넘긴다.
    """
    for page in range(1, max_pages + 1):
        d = fetch("lawSearch.do", {"OC": oc, "target": "law", "type": "JSON",
                                   "query": name, "display": 100, "page": page})
        block = d.get("LawSearch", {})
        items = as_list(block.get("law"))
        if not items:
            return None
        for i in items:
            if (i.get("법령명한글") or "").strip() == name:
                return i
        try:
            if page * 100 >= int(block.get("totalCnt") or 0):
                return None
        except (TypeError, ValueError):
            return None
    return None


def collect_laws(oc):
    out = []
    for name, cat in LAWS:
        try:
            it = find_exact_law(oc, name)
            if not it:
                print("  [skip] 정확 일치 없음: %s" % name, file=sys.stderr)
                continue
            law_id = it.get("법령ID")
            out.append({
                "type": "law",
                "category": cat,
                "title": it.get("법령명한글"),
                "summary": "소관 %s · 시행 %s · 최종 공포 %s" % (
                    it.get("소관부처명") or "-",
                    fmt_date(it.get("시행일자")),
                    fmt_date(it.get("공포일자"))),
                "date": fmt_date(it.get("시행일자")),
                "sortKey": str(it.get("시행일자") or ""),
                "meta": {"lawId": law_id, "ministry": it.get("소관부처명")},
                "link": "https://www.law.go.kr/법령/%s" % urllib.parse.quote(name),
            })
        except Exception as e:
            print("  [err ] %s: %s" % (name, e), file=sys.stderr)
    return out


def collect_precedents(oc, per_query=5, pool=20):
    out = []
    seen = set()
    dropped = {"형식": 0, "분야": 0}
    for query, cat, must, ban in PREC_QUERIES:
        try:
            # sort 를 안 주면 검색 API가 관련도순으로 돌려준다.
            # 페이지 제목이 "판례 동향"인데 관련도 1~3위가 20년 전 판결일 수도 있다.
            # ddes = 선고일자 내림차순 — 각 키워드에서 가장 최근 판결부터 잡는다.
            # 아래에서 걸러내므로 넉넉히 받아 per_query 건만 싣는다.
            # 최근 판결 상위권을 조세 쪽 자료가 채우는 일이 많아 몇 쪽 더 넘겨 본다.
            rows = []
            for page in range(1, 6):
                d = fetch("lawSearch.do", {"OC": oc, "target": "prec", "type": "JSON",
                                           "query": query, "display": pool, "sort": "ddes",
                                           "page": page})
                got = as_list(d.get("PrecSearch", {}).get("prec"))
                rows += got
                ok = [r for r in rows if CASE_NO.match((r.get("사건번호") or "").strip())
                      and any(w in (r.get("사건명") or "") for w in must)]
                if len(got) < pool or len(ok) >= per_query * 2:
                    break
            # 사건명 검색만으로는 최근 판결을 놓친다 — 최신 판결은 "손해배상(기)"처럼
            # 사건명이 일반적인 경우가 많다. 본문검색(search=2) 첫 쪽을 더해 선고일순으로 섞고,
            # 사건명에 키워드가 없는 건은 원문 대조 때 판시사항·판결요지로 분야를 확인한다.
            try:
                d = fetch("lawSearch.do", {"OC": oc, "target": "prec", "type": "JSON",
                                           "query": query, "display": pool, "sort": "ddes",
                                           "search": 2})
                for r in as_list(d.get("PrecSearch", {}).get("prec")):
                    r["_body"] = True
                    rows.append(r)
            except Exception as e:
                print("  [warn] 본문검색 %s: %s" % (query, e), file=sys.stderr)
            rows.sort(key=lambda r: str(r.get("선고일자") or "").replace(".", ""), reverse=True)
            took = 0
            for it in rows:
                if took >= per_query:
                    break
                case_no = (it.get("사건번호") or "").strip()
                court = (it.get("법원명") or "").strip()
                seq = str(it.get("판례일련번호") or "").strip()
                name = (it.get("사건명") or "").strip()
                if not case_no or case_no in seen:
                    continue
                if not CASE_NO.match(case_no) or not court or not seq.isdigit():
                    dropped["형식"] += 1
                    continue
                if any(w in name for w in ban) or (
                        not any(w in name for w in must) and not it.get("_body")):
                    dropped["분야"] += 1
                    continue
                need = () if any(w in name for w in must) else BODY_NEED.get(cat, tuple(must))
                if need and any(w in name for w in BODY_BAN):
                    dropped["분야"] += 1
                    continue
                seen.add(case_no)
                took += 1
                out.append({
                    "type": "prec",
                    "category": cat,
                    "title": (it.get("사건명") or "").strip() or case_no,
                    "summary": " · ".join(x for x in [court, case_no, it.get("판결유형")] if x),
                    "date": fmt_date(str(it.get("선고일자") or "").replace(".", "")),
                    "sortKey": str(it.get("선고일자") or "").replace(".", ""),
                    "meta": {"caseNo": case_no, "court": court, "keyword": query},
                    "link": PREC_URL % seq,
                    "_need": need,
                })
            if took < per_query:
                print("  [few ] %s: %d건" % (query, took), file=sys.stderr)
        except Exception as e:
            print("  [err ] 판례 %s: %s" % (query, e), file=sys.stderr)
    print("  걸러낸 판례 — 원문 없는 형식 %d건, 분야 안 맞음 %d건" % (dropped["형식"], dropped["분야"]))
    return out


def verify(it, tries=3):
    """링크를 실제로 열어, 그 페이지가 이 항목의 원문인지 확인한다.

    법령: 페이지 제목이 법령명과 같아야 한다.
    판례: 오류페이지가 아니고, 본문에 사건번호와 사건명 앞부분이 있어야 한다.
    """
    url = it["link"]
    scheme, rest = url.split("://", 1)
    url = scheme + "://" + urllib.parse.quote(rest, safe="/:?=&%()")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    html = None
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                html = r.read().decode("utf-8", "replace")
            break
        except Exception:
            time.sleep(3 * (n + 1))
    why = None
    if html is None:
        why = "열리지 않음"
    else:
        m = re.search(r"<title>([^<]*)", html)
        title = (m.group(1) if m else "").strip()
        if "오류" in title:
            why = "오류페이지"
        elif it["type"] == "law":
            # 법제처가 2026-11 제목을 "법령명 > 법령 > 본문 | 국가법령정보센터" 로 바꿨다
            if unescape(title).split("|")[0].split(">")[0].strip() != it["title"]:
                why = "제목 불일치(%s)" % title[:30]
        else:
            if it["meta"]["caseNo"] not in html:
                why = "사건번호 없음"
            else:
                head = re.sub(r"\[.*$", "", it["title"])[:8]
                if head and head not in html.replace("&middot;", "·"):
                    why = "사건명 불일치"
                elif it.get("_need"):
                    # 본문검색으로 온 건: 판시사항·판결요지(전문 앞부분)에 분야 키워드가 있어야 싣는다
                    # 페이지 스크립트에도 "판시사항" 글자가 있다 — 본문 표지 【판시사항】부터 【참조조문】 앞까지만 본다
                    text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
                    text = unescape(re.sub(r"<[^>]+>", " ", text))
                    i = text.find("【판시사항】")
                    if i < 0:
                        i = text.find("【판결요지】")
                    j = text.find("【참조조문】", i)
                    if j < 0:
                        j = text.find("【전문】", i)
                    gist = text[i:j] if 0 <= i < j else ""
                    if not any(w in gist for w in it["_need"]):
                        why = "분야 안 맞음(요지)"
    if why:
        print("  [drop] %s %s: %s" % (it["type"], it["title"][:30], why), file=sys.stderr)
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oc", default=os.getenv("LAW_GO_KR_OC"))
    ap.add_argument("--out", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "law-feed.json"))
    args = ap.parse_args()

    if not args.oc:
        print("LAW_GO_KR_OC 미설정 — open.law.go.kr 에서 발급받은 OC 코드가 필요합니다.", file=sys.stderr)
        return 1

    print("법령 조회…")
    laws = collect_laws(args.oc)
    # 조회에 실패한 법령은 지난 파일의 항목을 그대로 둔다(목록에서 빠지지 않게).
    try:
        with open(args.out, encoding="utf-8") as f:
            prev = [i for i in json.load(f).get("items", []) if i.get("type") == "law"]
    except Exception:
        prev = []
    have = {i["title"] for i in laws}
    for i in prev:
        if i["title"] not in have and any(i["title"] == n for n, _ in LAWS):
            i = dict(i)
            i["sortKey"] = i.get("date", "").replace(".", "")
            i.pop("no", None)
            laws.append(i)
            print("  [keep] 지난 값 유지: %s" % i["title"], file=sys.stderr)
    print("판례 조회…")
    precs = collect_precedents(args.oc)

    items = laws + precs
    if not items:
        print("법령/판례 0건 — API 응답 없음(네트워크 차단 또는 키 오류로 추정). 기존 파일 보존, 갱신 생략.", file=sys.stderr)
        return 1

    # 원문 대조 — 법무법인 사이트다. 원문을 직접 열어 확인한 항목만 싣는다.
    print("원문 대조…")
    laws = [i for i in laws if verify(i)]
    precs = [i for i in precs if verify(i)]
    items = laws + precs
    if not laws or not precs:
        print("원문 대조 후 법령 또는 판례 0건 — 기존 파일 보존, 갱신 생략.", file=sys.stderr)
        return 1

    # 자체 점검 — 원문이 안 열리는 판례가 하나라도 있으면 저장하지 않는다.
    bad = [p for p in precs
           if not p["link"].startswith(PREC_URL % "") or not p["meta"]["court"]]
    if bad:
        print("원문 링크 형식 불량 %d건 — 기존 파일 보존, 갱신 생략." % len(bad), file=sys.stderr)
        return 1

    # 등록일 — 이 사이트에 처음 실린 날. 지난 파일에 있던 항목은 그 날짜를 그대로 둔다.
    try:
        with open(args.out, encoding="utf-8") as f:
            seen = {(i.get("type"), i.get("link")): i.get("added")
                    for i in json.load(f).get("items", []) if i.get("added")}
    except Exception:
        seen = {}
    today = datetime.now(KST).strftime("%Y.%m.%d")
    for it in items:
        it["added"] = seen.get((it["type"], it["link"])) or today
    # 새로 실린 것이 위로, 같은 날 실린 것끼리는 선고·시행일 순
    items.sort(key=lambda x: (x["added"], x.get("sortKey") or ""), reverse=True)
    for i, it in enumerate(items):
        it["no"] = len(items) - i
        it.pop("sortKey", None)
        it.pop("_need", None)

    payload = {
        "generatedAt": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "source": "법제처 국가법령정보 공동활용 (law.go.kr)",
        "counts": {"law": len(laws), "prec": len(precs), "total": len(items)},
        "items": items,
    }

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("완료 — 법령 %d건, 판례 %d건 → %s" % (len(laws), len(precs), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

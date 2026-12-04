"""서울 주요 대학 2028학년도 대학입학전형 시행계획 요약 → 상담 근거 지식 시드.

입력: data/collect/univ_2028/group_*.json (2026-11-23 수집 a~d 16개 대학, 2026-12-02 수집 e 11개 대학. 대학별 주제 6개: 전형·모집인원, 수능최저, 5등급 내신 반영,
정시 반영비율, 권장과목, 2027 대비 변경).
대학 원문(official)은 "시행계획 기준"으로, 언론 보도만 있는 주제는 본문 첫머리에 "언론 보도 기준(대학 원문 미확인)"을 적어 싣는다.
검색 결과가 아닌 주소 규칙으로 찾은 원문(한국외대·이화여대, 내용은 내려받아 확인)은 대표 결정(2026-11-23 "24건 넣기")으로 싣는다.
출력: data/seed/reform_2028/ipsi_seed_univ_2028_plans.json (load/seed → activate-all(2028)).
"""
from __future__ import annotations

import glob
import json
import os
import re
import urllib.parse
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "data", "collect", "univ_2028"))
OUT = os.path.normpath(os.path.join(HERE, "..", "data", "seed", "reform_2028", "ipsi_seed_univ_2028_plans.json"))
YEAR = 2028

TOPICS = {
    "susi_types": ("전형과 모집인원", "수시, 정시, 전형, 모집인원, 학생부교과, 학생부종합, 논술, 실기"),
    "susi_minimum": ("수시 수능최저학력기준", "수능최저, 수능 최저, 최저학력기준, 수시, 등급 합"),
    "grade_conversion": ("5등급 내신 반영 방법", "5등급제, 내신 반영, 등급 점수, 성취도, 교과 반영, 정성평가"),
    "jeongsi_ratio": ("정시 영역별 반영비율·학생부 반영", "정시, 반영비율, 수능 반영, 영어 반영, 한국사, 탐구 반영, 정시 학생부, 교과평가"),
    "recommended_courses": ("권장과목(전공 연계 과목)", "권장과목, 권장 과목, 전공 연계 과목, 핵심과목, 과목 선택, 이수 과목"),
    "changes": ("2027 대비 바뀐 점", "변경사항, 바뀐 점, 달라진 점, 신설, 폐지, 2027 대비"),
}
SHORT = {"서울대학교": "서울대", "연세대학교": "연세대", "고려대학교": "고려대", "서강대학교": "서강대", "성균관대학교": "성균관대",
         "한양대학교": "한양대", "중앙대학교": "중앙대", "경희대학교": "경희대", "한국외국어대학교": "한국외대", "서울시립대학교": "서울시립대",
         "이화여자대학교": "이화여대", "건국대학교": "건국대", "동국대학교": "동국대", "홍익대학교": "홍익대", "숙명여자대학교": "숙명여대",
         "국민대학교": "국민대",
         # 2026-12-02 group_e
         "서울여자대학교": "서울여대", "인하대학교": "인하대", "가천대학교": "가천대", "성신여자대학교": "성신여대",
         "덕성여자대학교": "덕성여대", "상명대학교": "상명대", "경기대학교": "경기대", "인천대학교": "인천대",
         "충남대학교": "충남대", "울산대학교": "울산대", "포항공과대학교": "포스텍·POSTECH",
         # 2026-12-03 group_f
         "명지대학교": "명지대",
         # 2026-12-03 group_g (뮤즈 수집·클로드 대조)
         "숭실대학교": "숭실대", "세종대학교": "세종대", "가톨릭대학교": "가톨릭대", "서울과학기술대학교": "서울과기대",
         "광운대학교": "광운대", "아주대학교": "아주대", "단국대학교": "단국대",
         # 2026-12-03 group_h·group_i (뮤즈 수집·클로드 원문 대조)
         "한국항공대학교": "한국항공대, 항공대", "한성대학교": "한성대", "서경대학교": "서경대", "삼육대학교": "삼육대",
         "동덕여자대학교": "동덕여대", "한양대학교(ERICA)": "한양대 ERICA, 한양대 에리카, 에리카", "한국공학대학교": "한국공학대, 한국공대",
         "경북대학교": "경북대", "전남대학교": "전남대", "경상국립대학교": "경상국립대", "전북대학교": "전북대",
         "충북대학교": "충북대", "강원대학교": "강원대", "부산대학교": "부산대",
         # 2026-12-04 group_j~n (뮤즈 수집·클로드 원문 대조)
         "계명대학교": "계명대", "영남대학교": "영남대", "한림대학교": "한림대", "동아대학교": "동아대",
         "인제대학교": "인제대", "조선대학교": "조선대", "순천향대학교": "순천향대",
         "제주대학교": "제주대", "국립부경대학교": "부경대, 국립부경대", "국립공주대학교": "공주대, 국립공주대",
         "국립한밭대학교": "한밭대, 국립한밭대", "한국교원대학교": "한국교원대, 교원대", "서울교육대학교": "서울교대, 서울교육대",
         "경인교육대학교": "경인교대, 경인교육대",
         "수원대학교": "수원대", "강남대학교": "강남대", "한신대학교": "한신대", "을지대학교": "을지대",
         "용인대학교": "용인대", "국립한경대학교": "한경대, 한경국립대, 국립한경대",
         "고려대학교(세종)": "고려대 세종, 고려대 세종캠퍼스, 고대 세종", "연세대학교(미래)": "연세대 미래, 연세대 미래캠퍼스, 연세대 원주",
         "홍익대학교(세종)": "홍익대 세종, 홍익대 세종캠퍼스", "건국대학교(글로컬)": "건국대 글로컬, 건국대 글로컬캠퍼스, 건국대 충주",
         "동국대학교(WISE)": "동국대 WISE, 동국대 와이즈, 동국대 경주",
         "원광대학교": "원광대", "대구가톨릭대학교": "대구가톨릭대, 대가대", "고신대학교": "고신대",
         "건양대학교": "건양대", "가톨릭관동대학교": "가톨릭관동대",
         # 2026-12-04 group_o~s (뮤즈 수집·클로드 원문 대조)
         "춘천교육대학교": "춘천교대", "청주교육대학교": "청주교대", "공주교육대학교": "공주교대", "전주교육대학교": "전주교대",
         "광주교육대학교": "광주교대", "대구교육대학교": "대구교대", "부산교육대학교": "부산교대, 부산대 연제캠퍼스",
         "진주교육대학교": "진주교대",
         "국립목포대학교": "목포대", "국립순천대학교": "순천대", "국립창원대학교": "창원대", "국립금오공과대학교": "금오공대",
         "국립군산대학교": "군산대", "국립강릉원주대학교": "강릉원주대", "국립한국해양대학교": "한국해양대, 해양대",
         "국립한국교통대학교": "한국교통대, 교통대",
         "한국과학기술원": "카이스트, KAIST", "울산과학기술원": "유니스트, UNIST", "광주과학기술원": "지스트, GIST",
         "대구경북과학기술원": "디지스트, DGIST", "한국에너지공과대학교": "한국에너지공대, 켄텍, KENTECH", "한국체육대학교": "한국체대, 한체대",
         "한남대학교": "한남대", "대전대학교": "대전대", "우송대학교": "우송대", "호서대학교": "호서대", "선문대학교": "선문대",
         "백석대학교": "백석대", "청주대학교": "청주대", "서원대학교": "서원대",
         "경남대학교": "경남대", "동의대학교": "동의대", "경성대학교": "경성대", "동서대학교": "동서대", "대구대학교": "대구대",
         "호남대학교": "호남대", "전주대학교": "전주대", "우석대학교": "우석대"}
CODE = {"서울대학교": "SNU", "연세대학교": "YONSEI", "고려대학교": "KOREA", "서강대학교": "SOGANG", "성균관대학교": "SKKU",
        "한양대학교": "HANYANG", "중앙대학교": "CAU", "경희대학교": "KHU", "한국외국어대학교": "HUFS", "서울시립대학교": "UOS",
        "이화여자대학교": "EWHA", "건국대학교": "KONKUK", "동국대학교": "DONGGUK", "홍익대학교": "HONGIK", "숙명여자대학교": "SOOKMYUNG",
        "국민대학교": "KOOKMIN",
        "서울여자대학교": "SWU", "인하대학교": "INHA", "가천대학교": "GACHON", "성신여자대학교": "SUNGSHIN",
        "덕성여자대학교": "DUKSUNG", "상명대학교": "SANGMYUNG", "경기대학교": "KYONGGI", "인천대학교": "INU",
        "충남대학교": "CNU", "울산대학교": "ULSAN", "포항공과대학교": "POSTECH",
        "명지대학교": "MYONGJI",
        "숭실대학교": "SOONGSIL", "세종대학교": "SEJONG", "가톨릭대학교": "CATHOLIC", "서울과학기술대학교": "SEOULTECH",
        "광운대학교": "KWANGWOON", "아주대학교": "AJOU", "단국대학교": "DANKOOK",
        "한국항공대학교": "KAU", "한성대학교": "HANSUNG", "서경대학교": "SEOKYEONG", "삼육대학교": "SAHMYOOK",
        "동덕여자대학교": "DONGDUK", "한양대학교(ERICA)": "HYERICA", "한국공학대학교": "TUKOREA",
        "경북대학교": "KNU", "전남대학교": "JNU", "경상국립대학교": "GNU", "전북대학교": "JBNU",
        "충북대학교": "CBNU", "강원대학교": "KANGWON", "부산대학교": "PNU",
        "계명대학교": "KMU", "영남대학교": "YU", "한림대학교": "HALLYM", "동아대학교": "DONGA",
        "인제대학교": "INJE", "조선대학교": "CHOSUN", "순천향대학교": "SCH",
        "제주대학교": "JEJU", "국립부경대학교": "PKNU", "국립공주대학교": "KONGJU", "국립한밭대학교": "HANBAT",
        "한국교원대학교": "KNUE", "서울교육대학교": "SNUE", "경인교육대학교": "GINUE",
        "수원대학교": "SUWON", "강남대학교": "KANGNAM", "한신대학교": "HANSHIN", "을지대학교": "EULJI",
        "용인대학교": "YONGIN", "국립한경대학교": "HKNU",
        "고려대학교(세종)": "KOREA-SEJONG", "연세대학교(미래)": "YONSEI-MIRAE", "홍익대학교(세종)": "HONGIK-SEJONG",
        "건국대학교(글로컬)": "KONKUK-GLOCAL", "동국대학교(WISE)": "DONGGUK-WISE",
        "원광대학교": "WONKWANG", "대구가톨릭대학교": "DCU", "고신대학교": "KOSIN", "건양대학교": "KONYANG",
        "가톨릭관동대학교": "CKU",
        "춘천교육대학교": "CNUE", "청주교육대학교": "CJE", "공주교육대학교": "GJUE", "전주교육대학교": "JNUE",
        "광주교육대학교": "GNUE", "대구교육대학교": "DNUE", "부산교육대학교": "BNUE", "진주교육대학교": "CUE",
        "국립목포대학교": "MOKPO", "국립순천대학교": "SCNU", "국립창원대학교": "CHANGWON", "국립금오공과대학교": "KUMOH",
        "국립군산대학교": "KUNSAN", "국립강릉원주대학교": "GWNU", "국립한국해양대학교": "KMOU", "국립한국교통대학교": "UT",
        "한국과학기술원": "KAIST", "울산과학기술원": "UNIST", "광주과학기술원": "GIST", "대구경북과학기술원": "DGIST",
        "한국에너지공과대학교": "KENTECH", "한국체육대학교": "KNSU",
        "한남대학교": "HANNAM", "대전대학교": "DJU", "우송대학교": "WSU", "호서대학교": "HOSEO", "선문대학교": "SUNMOON",
        "백석대학교": "BU", "청주대학교": "CJU", "서원대학교": "SEOWON",
        "경남대학교": "KYUNGNAM", "동의대학교": "DEU", "경성대학교": "KS", "동서대학교": "DONGSEO", "대구대학교": "DAEGU",
        "호남대학교": "HONAM", "전주대학교": "JJ", "우석대학교": "WOOSUK"}

# 검색 결과나 읽은 페이지에서 나오지 않고 같은 사이트의 주소 규칙으로 만든 주소(내용은 내려받아 확인). 대표 결정으로 싣는다(2026-11-23).
CONSTRUCTED_URLS = {
    "https://cdn013.negagea.net/dgsmidc/omr/seoul/web/univ_info2026/한국외국어대학교/한국외국어대학교_2028학년도_대학입학전형계획.pdf",
    "https://cdn013.negagea.net/dgsmidc/omr/seoul/web/univ_info2026/이화여자대학교/이화여자대학교_2028학년도_대학입학전형계획.pdf",
}


def load_groups() -> list[dict]:
    out = []
    for path in sorted(glob.glob(os.path.join(SRC, "group_*.json"))):
        with open(path, encoding="utf-8") as f:
            out.extend(json.load(f)["universities"])
    return out


def item_for(univ: str, it: dict) -> dict | None:
    """수집 항목 하나를 지식 항목으로. 언론 보도만 있는 항목은 본문에 그렇게 밝힌다."""
    if it.get("source_kind") not in ("official", "press") or it["topic"] not in TOPICS:
        return None
    if not re.match(r"^https://", it["source_url"]):
        return None
    label, tags = TOPICS[it["topic"]]
    short = SHORT.get(univ, univ)
    when = f"({it['published']} 공고)" if it.get("published") else ""
    return {
        "id": f"U2028-{CODE[univ]}-{it['topic'].upper().replace('_', '-')}",
        "title": f"{univ} 2028학년도 {label}",
        "tags": f"{univ}, {short}, 2028학년도, 2028, 시행계획, 현 고2, {tags}",
        "content": (f"{univ} 2028학년도 대학입학전형 시행계획{when} 기준. {it['text'].strip()}"
                    if it["source_kind"] == "official"
                    else f"{univ} 2028학년도 {label} — 언론 보도 기준(대학 원문 미확인, {it.get('source_title', '').strip()}). {it['text'].strip()}"),
        # 한글이 든 주소(대학 원문 PDF)는 퍼센트 인코딩해 둔다.
        "source_url": urllib.parse.quote(it["source_url"], safe=":/?&=%()#+~"),
    }


def build() -> dict:
    official, held = [], []
    for u in load_groups():
        for it in u["items"]:
            k = item_for(u["name"], it)
            if k:
                official.append({**k, "academic_year": YEAR, "category": "대학 시행계획"})
            else:
                held.append({"university": u["name"], "topic": it["topic"], "source_kind": it.get("source_kind"),
                             "reason": "주제·출처 종류 불명"})
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gate": "대학별 2028 시행계획 요약. load/seed 후 activate-all(2028)로 승격하기 전까지 상담 검색에 쓰이지 않는다.",
        "part": "1/1",
        "ipsi_universities": [
            {"code": "snu", "university_code": "SNU", "name": "서울대학교", "establishment_type": "국립", "region": "서울",
             "admission_office_url": "https://admission.snu.ac.kr/"}
        ],
        "official_knowledge": official,
        "youtube_knowledge": [],
        "held": held,
    }


def main() -> None:
    seed = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(seed, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"wrote {OUT}: official={len(seed['official_knowledge'])} held={len(seed['held'])}")


if __name__ == "__main__":
    main()

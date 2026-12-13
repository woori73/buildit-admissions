"""대학별 2028 시행계획 지식 시드(build_univ_2028_plans_seed) 검사 — given/when/then."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import build_univ_2028_plans_seed as plans  # noqa: E402


def test_given_press_only_item_when_converted_then_content_says_press_not_plan():
    # given: 언론 보도만 있는 주제(대표 결정으로 싣되 원문이 아님을 밝힌다)
    it = {"topic": "susi_minimum", "text": "일반II 수능최저 신설.", "source_url": "https://example.com/news",
          "source_kind": "press", "source_title": "전자신문 2026-06-11"}

    # when
    k = plans.item_for("서강대학교", it)

    # then
    assert "언론 보도 기준(대학 원문 미확인" in k["content"] and "시행계획(" not in k["content"]


def test_given_unknown_source_kind_when_converted_then_it_is_held():
    # given
    it = {"topic": "susi_types", "text": "블로그", "source_url": "https://example.com/b", "source_kind": "blog"}

    # when / then
    assert plans.item_for("한국외국어대학교", it) is None


def test_given_official_item_when_converted_then_university_names_are_in_title_tags_and_content():
    # given
    it = {"topic": "susi_minimum", "text": "수시는 수능최저가 없다.", "source_url": "https://cdn013.negagea.net/한글.pdf",
          "source_kind": "official", "published": "2026-04-30", "source_title": "원문"}

    # when
    k = plans.item_for("서울대학교", it)

    # then: 대학 이름이 들어가야 대학을 말한 질문에서 제도 항목으로 찾힌다(policyNamesUniversity)
    assert k["id"] == "U2028-SNU-SUSI-MINIMUM"
    assert "서울대학교" in k["title"] and "서울대" in k["tags"] and k["content"].startswith("서울대학교 2028학년도")
    assert re.match(r"^https://[\x21-\x7e]+$", k["source_url"])


def test_given_built_seed_when_checked_then_ids_unique_and_all_collected_items_included():
    # given / when
    seed = plans.build()
    ids = [k["id"] for k in seed["official_knowledge"]]

    # then
    assert ids and len(ids) == len(set(ids))
    assert all(k["academic_year"] == 2028 for k in seed["official_knowledge"])
    assert seed["ipsi_universities"] and seed["held"] == []


def test_given_group_h_i_collected_when_built_then_49_universities_and_no_mirror_held():
    # given: 2026-12-03 묶음 H(수도권 7곳)·I(지역 거점 국립대 7곳)까지 수집
    # when
    seed = plans.build()
    univs = {k["title"].split(" 2028학년도")[0] for k in seed["official_knowledge"]}

    # then: 35곳 + 14곳 = 49곳 이상(이후 묶음 J~N까지 79곳), 원문 게시본(mirror)도 대학 원문으로 실려 보류가 없다
    assert len(univs) >= 49
    assert {"한양대학교(ERICA)", "부산대학교", "강원대학교"} <= univs
    assert any(k["id"] == "U2028-HYERICA-SUSI-TYPES" for k in seed["official_knowledge"])
    assert seed["held"] == []


def test_given_group_j_to_n_collected_when_built_then_79_universities_with_campus_names():
    # given: 2026-12-04 묶음 J·K·L·M·N 30곳 추가(분교는 캠퍼스를 이름에 붙임)
    # when
    seed = plans.build()
    univs = {k["title"].split(" 2028학년도")[0] for k in seed["official_knowledge"]}
    ids = {k["id"] for k in seed["official_knowledge"]}

    # then: 49곳 + 30곳 = 79곳 이상(이후 묶음 O~S까지 117곳), 분교는 본교와 다른 이름·코드로 들어간다
    assert len(univs) >= 79
    assert {"고려대학교(세종)", "연세대학교(미래)", "동국대학교(WISE)", "경인교육대학교"} <= univs
    assert "U2028-KOREA-SEJONG-SUSI-TYPES" in ids and "U2028-KMU-JEONGSI-RATIO" in ids
    assert all((k["source_url"].startswith("https://") or k["source_url"] in plans.HTTP_OK) and "corecontact" not in k["source_url"]
               for k in seed["official_knowledge"])
    assert seed["held"] == []


def test_given_group_o_to_s_collected_when_built_then_117_universities_unique_ids_and_busan_note():
    # given: 2026-12-04 묶음 O~S 38곳(교대·지역 국립·과학기술원·지역 사립) 추가
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}
    ids = [k["id"] for k in items]

    # then: 117곳 이상(이후 묶음 T~X까지 154곳), 같은 주제 중복이 병합돼 id가 겹치지 않는다
    assert len(univs) >= 117
    assert len(ids) == len(set(ids))
    assert {"한국과학기술원", "춘천교육대학교", "국립금오공과대학교", "우석대학교"} <= univs
    # 변경표가 없다는 말만 있는 항목은 넣지 않는다(내용이 있는 광주교대·한체대 변경 항목은 남는다)
    assert "U2028-SEOWON-CHANGES" not in ids and "U2028-GJUE-CHANGES" not in ids
    assert "U2028-GNUE-CHANGES" in ids
    # 부산교대는 부산대 연제캠퍼스 통합 안내가 본문 앞에 붙는다
    busan_edu = [k for k in items if k["id"].startswith("U2028-BNUE-")]
    assert busan_edu and all("부산대학교 연제캠퍼스" in k["content"] for k in busan_edu)
    assert seed["held"] == []


def test_given_group_t_to_x_collected_when_built_then_154_universities_and_campus_codes_distinct():
    # given: 2026-12-05 묶음 T~X 37곳(다른 캠퍼스 5·수도권 9·충청강원 8·영남 8·호남 7) 추가
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}
    ids = [k["id"] for k in items]

    # then: 154곳 이상(이후 묶음 ZF까지 188곳), id 중복 없음, 캠퍼스는 본교와 다른 이름·코드
    assert len(univs) >= 154
    assert len(ids) == len(set(ids))
    assert {"단국대학교(천안)", "한국외국어대학교(글로벌)", "경희대학교(국제)", "한국기술교육대학교", "국립목포해양대학교"} <= univs
    assert "U2028-HUFS-GLOBAL-SUSI-MINIMUM" in ids and "U2028-HUFS-SUSI-MINIMUM" in ids
    # 한국외대(글로벌): 원문에 없는 등급 환산점수표(9.96 등)는 넣지 않는다
    hufs_g = next(k for k in items if k["id"] == "U2028-HUFS-GLOBAL-GRADE-CONVERSION")
    assert "9.96" not in hufs_g["content"] and "환산점수표" in hufs_g["content"]
    # 남서울대 16~18구간은 원문 표 값
    nsu = next(k for k in items if k["id"] == "U2028-NSU-GRADE-CONVERSION")
    assert "16구간 2.56~2.75 / 4.06~4.46→71" in nsu["content"]
    assert seed["held"] == []


def test_given_group_y_to_zb_collected_when_built_then_188_universities():
    # given: 2026-12-05 묶음 Y~ZB 26곳(경동대 3·유원대 2 캠퍼스로 나눠 29개 이름). 송원대(제3자 사이트 사본)·루터대·칼빈대(http 출처)는 보류해 넣지 않음
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}
    ids = [k["id"] for k in items]

    # then: 188곳, id 중복 없음
    # 2026-12-13 ZL 광신대·영산선학대 추가로 211곳
    assert len(univs) == 211
    assert len(ids) == len(set(ids))
    assert {"경동대학교(메디컬)", "유원대학교(아산)", "부산가톨릭대학교", "제주국제대학교"} <= univs
    assert seed["held"] == []
    # 한국성서대: 원문 입학정원 233명·AI융합학부 일반학생 45명, 계산 합계 없음
    kbu = next(k for k in items if k["id"] == "U2028-KBU-SUSI-TYPES")
    assert "입학정원 233명" in kbu["content"] and "AI융합학부 45" in kbu["content"] and "119명" not in kbu["content"]


def test_given_group_zf_collected_when_built_then_four_universities_added_without_computed_totals():
    # given: 2026-12-07 묶음 ZF 4곳(광주가톨릭·호남신학·송원·예수). 광신대는 시행계획 원문을 구하지 못해 없음. 송원대는 학교 사이트 출처로 다시 받음
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}

    # then: 4곳 포함, 보류 없음, 원문 안 충돌은 본문에 밝힘
    assert {"광주가톨릭대학교", "호남신학대학교", "송원대학교", "예수대학교"} <= univs
    # 광신대는 2026-12-13 묶음 ZL에서 어디가 원문으로 추가됨(아래 ZL 테스트)
    assert seed["held"] == []
    htus = next(k for k in items if k["id"] == "U2028-HTUS-SUSI-TYPES")
    # ZI 재확인: 목회자추천자 행은 비율(%), 일반학생 행은 점수(최저/최고)라 단위가 다를 뿐 숫자 오류가 아님
    assert "수치 불일치" not in htus["content"] and "표기 단위가 다름" in htus["content"]
    song = next(k for k in items if k["id"] == "U2028-SONGWON-JEONGSI-RATIO")
    assert "나군 일반(간호학과)" in song["content"] and "이월될 때 나군 인원은 원문에 없다" in song["content"]


def test_given_group_zg_collected_when_built_then_only_knuh_added_and_no_computed_totals():
    # given: 2026-12-07 묶음 ZG. 한국전통문화대만 넣고, 육군3사(제3자 사본·이미지 PDF)·경찰대 등 원본 미확보 학교는 넣지 않음
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}

    # then
    assert "한국전통문화대학교" in univs
    assert not {"육군3사관학교", "경찰대학", "육군사관학교"} & univs
    assert seed["held"] == []
    knuh = next(k for k in items if k["id"] == "U2028-KNUH-SUSI-TYPES")
    assert "수시 정원내 64명" not in knuh["content"] and "합계 140" in knuh["content"]


def test_given_group_zc_to_ze_collected_when_built_then_17_universities_added_with_http_exception_and_no_computed_totals():
    # given: 2026-12-07 묶음 ZC~ZE 17곳. 루터대·칼빈대는 http 출처, 대신대는 네이버 에듀 호스팅 인쇄본이지만 대표가 그대로 싣기로 함
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}

    # then
    assert {"장로회신학대학교", "서울기독대학교", "인천가톨릭대학교", "대전가톨릭대학교", "영남신학대학교", "루터대학교", "칼빈대학교", "대신대학교"} <= univs
    assert seed["held"] == []
    ltu = next(k for k in items if k["id"] == "U2028-LTU-SUSI-TYPES")
    assert ltu["source_url"].startswith("http://")
    calvin = next(k for k in items if k["id"] == "U2028-CALVIN-SUSI-TYPES")
    assert "수시 76명" not in calvin["content"] and "정시 '다'군 12명" not in calvin["content"]
    gs = next(k for k in items if k["id"] == "U2028-GANGSEO-SUSI-TYPES")
    assert "수시 합계 245명" not in gs["content"] and "정원내 합계 277명" in gs["content"]
    scu = next(k for k in items if k["id"] == "U2028-SCU-SUSI-TYPES")
    assert "두 표의 수시 합계가 다름" in scu["content"] and "=118" not in scu["content"]


def test_given_group_zh_zi_collected_when_built_then_three_added_and_eight_replaced_without_computed_totals():
    # given: 2026-12-07 묶음 ZH(원문 재수집 3곳)와 ZI(출처·내용 재확인 8곳, 기존 항목 교체)
    # when
    seed = plans.build()
    items = seed["official_knowledge"]
    univs = {k["title"].split(" 2028학년도")[0] for k in items}
    ids = [k["id"] for k in items]

    # then: 새 3곳 포함, 교체된 대학은 한 벌만, 계산 합계·풀이식 없음
    assert {"수원가톨릭대학교", "한국침례신학대학교", "한국농수산대학교"} <= univs
    assert len(ids) == len(set(ids))
    assert seed["held"] == []
    jesus = next(k for k in items if k["id"] == "U2028-JESUS-SUSI-TYPES")
    assert jesus["source_url"].startswith("https://jesus.ac.kr/")
    iccu = next(k for k in items if k["id"] == "U2028-ICCU-SUSI-TYPES")
    assert "= 29명" not in iccu["content"] and "정원외 전형 숫자가 함께 적혀" in iccu["content"]
    calvin = next(k for k in items if k["id"] == "U2028-CALVIN-SUSI-TYPES")
    assert "수시 76명" not in calvin["content"]
    dtu = next(k for k in items if k["id"] == "U2028-DTU-SUSI-TYPES")
    assert "202.12.22" not in dtu["content"] and "22028" not in dtu["content"]
    assert all("ZI 재확인" not in k["content"] for k in items)


def test_given_group_zj_zk_collected_when_built_then_mtu_added_and_daeshin_source_replaced():
    # given: 2026-12-07 묶음 ZJ(감리교신학대, 입학처 페이지 모집인원 표)와 ZK(대신대 입학처 HTML 원본으로 교체)
    # when
    seed = plans.build()
    items = seed["official_knowledge"]

    # then
    mtu = [k for k in items if k["id"].startswith("U2028-MTU-")]
    # 2026-12-07 입학처 기본계획 PDF로 다시 정리: 모집인원·최저·학생부·정시 4개 항목
    assert sorted(k["id"] for k in mtu) == ["U2028-MTU-GRADE-CONVERSION", "U2028-MTU-JEONGSI-RATIO",
                                            "U2028-MTU-SUSI-MINIMUM", "U2028-MTU-SUSI-TYPES"]
    assert all(k["source_url"] == "https://www.mtu.ac.kr/mtu/file/2028_basic_plan.pdf" for k in mtu)
    jeongsi = next(k for k in mtu if k["id"] == "U2028-MTU-JEONGSI-RATIO")
    assert "국어 40%, 영어 40%, 탐구 20%" in jeongsi["content"]
    daeshin = [k for k in items if k["id"].startswith("U2028-DAESHIN-")]
    assert len(daeshin) == 3
    assert all(k["source_url"].startswith("https://www.daeshin.ac.kr/") for k in daeshin)
    assert all("단어 자체가 없음" not in k["content"] for k in daeshin)
    assert seed["held"] == []


def test_given_group_zl_collected_when_built_then_kwangshin_and_youngsan_added_from_adiga():
    # given: 2026-12-13 묶음 ZL(광신대 모집요강(안)·영산선학대 시행계획(안), 어디가 원문 대조)
    # when
    seed = plans.build()
    items = seed["official_knowledge"]

    # then
    ks = sorted(k["id"] for k in items if k["id"].startswith("U2028-KWANGSHIN-"))
    ys = sorted(k["id"] for k in items if k["id"].startswith("U2028-YOUNGSAN-"))
    assert ks == ["U2028-KWANGSHIN-GRADE-CONVERSION", "U2028-KWANGSHIN-JEONGSI-RATIO",
                  "U2028-KWANGSHIN-SUSI-MINIMUM", "U2028-KWANGSHIN-SUSI-TYPES"]
    assert ys == ["U2028-YOUNGSAN-GRADE-CONVERSION", "U2028-YOUNGSAN-SUSI-MINIMUM", "U2028-YOUNGSAN-SUSI-TYPES"]
    grade = next(k for k in items if k["id"] == "U2028-KWANGSHIN-GRADE-CONVERSION")
    assert "1등급 600, 2등급 520, 3등급 440, 4등급 360, 5등급 280점" in grade["content"]
    assert all(k["source_url"].startswith("https://www.adiga.kr/") for k in items
               if k["id"].startswith(("U2028-KWANGSHIN-", "U2028-YOUNGSAN-")))
    assert seed["held"] == []

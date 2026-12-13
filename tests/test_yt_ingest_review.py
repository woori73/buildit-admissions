"""사람이 다시 본 유튜브 정리표 반영(yt_ingest_review) 검사 — given/when/then."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "youtube"))

import yt_ingest_review as ing  # noqa: E402

VIDEOS = {vid: {"video_id": vid, "url": "https://www.youtube.com/watch?v=" + vid, "channel": "EBS",
                "reliability_tier": "TIER_1", "presenter": "", "published_at": "2026-05-05"} for vid in ("A", "B")}


def row(no, vid, kind, item, at, text, trust="공식과 맞음", also="", verdict="", reason="근거"):
    return {"영상번호": str(no), "video_id": vid, "구분": kind, "항목": item, "시각": at, "내용": text,
            "근거·이유": reason, "대상 학년·상황": "현 고2 이하", "신뢰도": trust, "같은 말 한 영상": also,
            "판정": verdict, "_file": "t.csv"}


def test_given_verdict_with_note_when_coded_then_note_is_ignored():
    # given / when / then
    assert ing.verdict_code("일부 맞음(기하 삭제)") == "PARTLY"
    assert ing.verdict_code("확인 못함(자막 없음)") == "UNCHECKED"
    assert ing.verdict_code("맞음") == "CONFIRMED"


def test_given_mixed_trust_label_when_coded_then_both_kept():
    # given
    label = "공식과 맞음(전형 구조) / 예측(지원 성향 조언)"

    # when
    codes = ing.trust_codes(label)

    # then
    assert codes == ["CONSISTENT_WITH_OFFICIAL", "PREDICTION"]


def test_given_unknown_trust_label_when_coded_then_error():
    # given / when / then
    with pytest.raises(ValueError):
        ing.trust_codes("아마도")


def test_given_same_talk_reuploaded_when_built_then_second_is_duplicate():
    # given: 두 영상이 서로를 '같은 말 한 영상'으로 적었고 시각이 같다
    rows = [row(5, "A", "노하우", "N1", "7:29", "유리한 반영식 대학 지원", also="4"),
            row(4, "B", "노하우", "다른 문장", "7:29", "본인에게 유리한 환산식 대학을 노린다", also="5")]

    # when
    data = ing.build(rows, VIDEOS)

    # then
    assert data["tips"][1]["duplicate_of"] == data["tips"][0]["id"]
    assert data["counts"]["approval_candidates"] == 1


def test_given_same_time_without_cross_reference_when_built_then_not_duplicate():
    # given
    rows = [row(5, "A", "노하우", "N1", "7:29", "가"), row(4, "B", "노하우", "N1", "7:29", "나")]

    # when
    data = ing.build(rows, VIDEOS)

    # then
    assert all(t["duplicate_of"] is None for t in data["tips"])


def test_given_disparaging_personal_opinion_when_built_then_held():
    # given
    rows = [row(11, "A", "노하우", "성적", "32:31", "결국 성적이다", trust="개인 의견", reason="고교학점제는 거짓말이라고 함")]

    # when
    tip = ing.build(rows, VIDEOS)["tips"][0]

    # then
    assert tip["hold_reason"] and tip["review_status"] == "PENDING_OWNER_REVIEW"


def test_given_existing_item_unchecked_when_built_then_no_said_text():
    # given
    rows = [row(1, "A", "기존", "YT-A127", "확인 못함", "확인 못함(자막 없음)", verdict="확인 못함(자막 없음)")]

    # when
    check = ing.build(rows, VIDEOS)["checks"][0]

    # then
    assert check["verdict"] == "UNCHECKED" and check["said"] is None and check["at"] is None


def test_given_unknown_video_when_built_then_error():
    # given / when / then
    with pytest.raises(ValueError):
        ing.build([row(1, "Z", "노하우", "N1", "1:00", "가")], VIDEOS)


def test_given_guarantee_wording_in_reason_when_built_then_caution_but_still_candidate():
    # given
    rows = [row(12, "A", "노하우", "최저", "1:01", "목표별 수능 최저 그룹을 기준으로 삼기", reason="4합8이면 중앙대 이상은 보장된다고 설명")]

    # when
    tip = ing.build(rows, VIDEOS)["tips"][0]

    # then
    assert tip["caution"] and tip["hold_reason"] is None


def test_given_owner_exclusion_when_approved_then_excluded_tip_held_and_rest_approved():
    # given
    rows = [row(77, "A", "노하우", "환산", "2:49", "환산표는 여유 있게 본다"),
            row(77, "A", "노하우", "티어", "10:03", "학교 등급별 내신 가치")]
    appr = [{"date": "2026-12-01", "by": "원장", "scope": "ALL_CANDIDATES", "source_files": ["t.csv"],
             "exclude": {"YT-T-A-02": "학교 등급 기준"}}]

    # when
    tips = ing.build(rows, VIDEOS, appr)["tips"]

    # then
    assert tips[0]["review_status"] == "APPROVED"
    assert tips[1]["review_status"] == "PENDING_OWNER_REVIEW" and tips[1]["hold_reason"].startswith("원장 제외")


def test_given_unknown_exclusion_id_when_approved_then_error():
    # given
    appr = [{"date": "d", "by": "원장", "scope": "ALL_CANDIDATES", "source_files": ["t.csv"], "exclude": {"없음": "x"}}]

    # when / then
    with pytest.raises(ValueError):
        ing.build([row(1, "A", "노하우", "N1", "1:00", "가")], VIDEOS, appr)


def test_given_md_report_when_parsed_then_memo_sections_skipped_and_chunks_labeled(tmp_path):
    # given: 요약·확인 필요 절과 본문 절이 섞인 정리본, 그리고 원장 제외 절
    md = tmp_path / "99-x.md"
    md.write_text("# 제목\n\n- **원본 영상**: https://www.youtube.com/watch?v=AAAAAAAAAAA\n- **채널**: 채널가\n- **게시일**: 2026-11-01\n\n"
                  "## 한 줄 요약\n\n요약 문장\n\n## 1. 교과전형 변화 (0:41~2:13)\n\n- 교과전형에도 서류가 들어간다.\n- 지원 가능 라인은 1.3등급으로 추정한다.\n\n"
                  "## 2. 특정 학교 사례\n\n- 어느 학교는 별로다.\n\n## 확인이 필요한 부분 (영상 주장)\n\n- 수치는 영상 주장이다.\n", encoding="utf-8")
    meta = {"hold_sections": {"99-x.md": {"2.": "특정 고교 평가"}}}

    # when
    tips = ing.md_tips(str(md), meta)

    # then: 메모 절은 빠지고, 시각 표기는 제목에서 지우며, 추정 표현은 예측으로, 제외 절은 보류된다
    assert [t["title"] for t in tips] == ["1. 교과전형 변화", "2. 특정 학교 사례"]
    assert tips[0]["trust"] == ["PREDICTION"] and tips[0]["video_id"] == "AAAAAAAAAAA"
    assert tips[1]["hold_reason"].startswith("원장 제외")


def test_given_md_without_url_when_override_given_then_override_used(tmp_path):
    # given: 주소가 없는 정리본과 _meta.json의 주소 보탬
    md = tmp_path / "18-y.md"
    md.write_text("# 제목\n\n- **채널**: 이병훈소장TV\n\n## 1. 마감선\n\n- 메디컬 마감선은 약 1.05등급선으로 본다.\n", encoding="utf-8")
    meta = {"overrides": {"18-y.md": {"url": "https://www.youtube.com/live/3tKQrhh-n3g", "published": "2026-10-23"}}}

    # when
    tip = ing.md_tips(str(md), meta)[0]

    # then
    assert tip["video_id"] == "3tKQrhh-n3g" and tip["published_at"] == "2026-10-23"


def test_given_md_without_any_url_when_parsed_then_error(tmp_path):
    # given
    md = tmp_path / "z.md"
    md.write_text("# 제목\n\n## 1. 가\n\n- 나\n", encoding="utf-8")

    # when / then
    with pytest.raises(ValueError):
        ing.md_tips(str(md), {})


def test_given_drop_lines_and_memo_sections_when_parsed_then_lines_dropped_and_timestamp_title_cleaned(tmp_path):
    # given: 시각으로 시작하는 절 제목, 빼야 할 줄, '참고·한계'·'하이라이트' 메모 절, '참고서'로 시작하는 본문 절
    md = tmp_path / "98-x.md"
    md.write_text("# 제목\n\n- **원본 영상**: https://youtu.be/BBBBBBBBBBB\n- **채널**: 채널나\n\n"
                  "## 0:00 하이라이트(도입 예고)\n\n- 예고 문장\n\n"
                  "## 8:59 고교 선택 기준은?\n\n- 내신 기출을 직접 풀어 본다.\n- **외모 관련 발언**: 빼야 할 줄\n\n"
                  "## 11. 참고서는 하나만\n\n- 학교 기출을 푼다.\n\n## 참고·한계\n\n- 메모\n", encoding="utf-8")
    meta = {"drop_lines": {"98-x.md": {"외모 관련 발언": "상담 근거 아님"}}}

    # when
    tips = ing.md_tips(str(md), meta)

    # then
    assert [t["title"] for t in tips] == ["고교 선택 기준은?", "11. 참고서는 하나만"]
    assert "외모" not in tips[0]["tip"]


def test_given_header_without_bold_when_parsed_then_channel_and_date_read(tmp_path):
    # given: 굵게 표시 없이 '- 채널: …'로 쓴 머리말
    md = tmp_path / "97-x.md"
    md.write_text("# 제목\n\n- 원본 영상: https://youtu.be/CCCCCCCCCCC?si=abc\n- 채널: 채널다 (구독자 3만명)\n- 게시일: 2026-06-08\n\n"
                  "## 1. 학생 수 확인\n\n- 학생 수를 먼저 본다.\n", encoding="utf-8")

    # when
    tip = ing.md_tips(str(md), {})[0]

    # then
    assert tip["video_id"] == "CCCCCCCCCCC" and tip["published_at"] == "2026-06-08" and tip["channel"].startswith("채널다")


def test_given_title_override_when_parsed_then_section_title_replaced(tmp_path):
    # given: 절 제목에 학교 이름이 든 정리본과 제목 바꾸기 설정
    md = tmp_path / "96-x.md"
    md.write_text("# 제목\n\n- 원본 영상: https://youtu.be/DDDDDDDDDDD\n- 채널: 채널라\n\n"
                  "## 2. 학생 수 확인: 가나고 사례 (1:09~2:36)\n\n- 학생 수를 먼저 본다.\n", encoding="utf-8")
    meta = {"title_overrides": {"96-x.md": {"2.": "2. 학생 수 확인과 진로별 전략"}}}

    # when
    tip = ing.md_tips(str(md), meta)[0]

    # then
    assert tip["title"] == "2. 학생 수 확인과 진로별 전략"


def test_given_trust_override_when_parsed_then_label_replaced_only_for_that_section(tmp_path):
    # given: 통계 절과 인터뷰 절이 있는 정리본, 통계 절만 '공식과 맞음'으로 바꾸는 설정
    md = tmp_path / "95-x.md"
    md.write_text("# 제목\n\n- 원본 영상: https://youtu.be/EEEEEEEEEEE\n- 채널: 채널마\n\n"
                  "## 1. 통계\n\n- 학업중단자 수가 늘었다.\n\n## 2. 현장 목소리\n\n- 불안이 크다고 말한다.\n",
                  encoding="utf-8")
    meta = {"trust_overrides": {"95-x.md": {"1.": "공식과 맞음"}}}

    # when
    tips = ing.md_tips(str(md), meta)

    # then
    assert tips[0]["trust"] == ["CONSISTENT_WITH_OFFICIAL"]
    assert tips[1]["trust"] == ["PERSONAL_OPINION"]

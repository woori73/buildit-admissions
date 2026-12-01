"""승인된 유튜브 전문가 노하우 시드(build_youtube_expert_seed) 검사 — given/when/then."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

import build_youtube_expert_seed as seed  # noqa: E402


def tip(**kw):
    base = {"id": "YT-T-A-01", "video_id": "A", "url": "https://www.youtube.com/watch?v=A", "channel": "EBSi",
            "presenter": "김진석", "published_at": "2026-10-01", "at": "6:52", "title": "유리한 반영식 활용",
            "tip": "강점 영역 반영비율이 높은 대학을 찾는다.", "reason": "두 유형 중 높은 환산점을 쓰는 대학이 늘었다.",
            "audience": "현 고2 이하", "trust": ["CONSISTENT_WITH_OFFICIAL"], "review_status": "APPROVED", "caution": None}
    base.update(kw)
    return base


def test_given_only_approved_tips_when_built_then_pending_excluded():
    # given
    tips = [tip(), tip(id="YT-T-A-02", review_status="PENDING_OWNER_REVIEW")]

    # when
    items = seed.build(tips)["youtube_knowledge"]

    # then
    assert [it["id"] for it in items] == ["EXPERT-YT-T-A-01"]


def test_given_prediction_when_built_then_label_at_start_of_content():
    # given
    t = tip(trust=["CONSISTENT_WITH_OFFICIAL", "PREDICTION"])

    # when
    content = seed.content_for(t)

    # then: 서버는 앞 400자만 보내므로 표시가 맨 앞에 있어야 한다
    assert content.startswith("[예측] EBSi 김진석 영상(2026-10-01, 6:52)")


def test_given_caution_tip_when_built_then_reason_dropped():
    # given
    t = tip(caution="합격 보장 표현", reason="4합8이면 보장된다고 설명")

    # when
    content = seed.content_for(t)

    # then
    assert "보장" not in content and "근거:" not in content


def test_given_placeholder_title_when_built_then_title_from_tip():
    # given / when / then
    assert seed.title_for(tip(title="N3")) == "강점 영역 반영비율이 높은 대학을 찾는다"


def test_given_seed_when_built_then_loader_keys_and_year_2028():
    # given / when
    s = seed.build([tip()])

    # then
    it = s["youtube_knowledge"][0]
    assert s["ipsi_universities"] and it["academic_year"] == 2028 and it["source_url"].startswith("https://www.youtube.com/")

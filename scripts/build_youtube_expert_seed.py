#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_youtube_expert_seed — 원장이 승인한 유튜브 전문가 노하우(data/youtube/expert_tips.json)를 상담 시드로 만든다.

- 노하우 1건 = youtube_knowledge 1건(서버 sourceClass=YOUTUBE). 상담 답변에서는 공식 근거와 분리된 참고 단락으로만 쓰인다.
- review_status=APPROVED만 넣는다. 중복·보류·승인 전 노하우는 넣지 않는다.
- 본문 첫머리에 '예측'·'개인 의견'을 밝힌다(서버가 본문 앞 400자만 근거로 보내므로 앞에 둔다).
- 합격 보장 표현 주의(caution)가 붙은 노하우는 근거 설명을 빼고 넣는다.
- 모두 2028학년도(academic_year=2028)로 넣는다. 서버는 학년도로 거르지 않고 주제어로 찾는다.

사용:
  python3 scripts/youtube/yt_ingest_review.py   # 정리표 → expert_tips.json
  python3 scripts/build_youtube_expert_seed.py  # → data/seed/youtube_expert_2028/ipsi_seed_youtube_expert_2028.json
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
TIPS = os.path.normpath(os.path.join(HERE, "..", "data", "youtube", "expert_tips.json"))
OUT = os.path.normpath(os.path.join(HERE, "..", "data", "seed", "youtube_expert_2028", "ipsi_seed_youtube_expert_2028.json"))

YEAR = 2028
LABELS = {"PREDICTION": "예측", "PERSONAL_OPINION": "개인 의견", "CONFLICTS_OFFICIAL": "공식 발표와 다른 주장",
          "UNVERIFIED_CLAIM": "영상 주장·확인 필요"}
PLACEHOLDER_TITLE = re.compile(r"^(N|새)\d+$")


def title_for(tip: dict) -> str:
    """정리자가 'N1'·'새1'처럼 번호만 적은 제목은 노하우 앞부분으로 바꾼다."""
    title = tip["title"].strip()
    if not title or PLACEHOLDER_TITLE.match(title):
        title = tip["tip"].split(".")[0][:40].rstrip(" ,")
    return title


def content_for(tip: dict) -> str:
    labels = [LABELS[t] for t in tip["trust"] if t in LABELS]
    head = "[%s] " % "·".join(labels) if labels else ""
    who = tip["channel"] + (" " + tip["presenter"] if tip.get("presenter") and tip["presenter"] != tip["channel"] else "")
    when = ", ".join(x for x in (tip.get("published_at") or "날짜 미상", tip.get("at")) if x)
    body = "%s%s 영상(%s): %s" % (head, who, when, tip["tip"])
    if not tip.get("caution") and tip.get("reason"):
        body += " 근거: " + tip["reason"]
    if tip.get("audience"):
        body += " 대상: " + tip["audience"] + "."
    return body


def item_for(tip: dict) -> dict:
    title = title_for(tip)
    return {"id": "EXPERT-" + tip["id"], "academic_year": YEAR, "title": title, "content": content_for(tip),
            "tags": ", ".join(x for x in (title, tip.get("audience") or "") if x), "source_url": tip["url"]}


def build(tips: list[dict]) -> dict:
    items = [item_for(t) for t in tips if t["review_status"] == "APPROVED"]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gate": "원장 승인 유튜브 전문가 노하우. load/seed 후 activate-all(2028)로 승격하기 전까지 상담 검색에 쓰이지 않는다.",
        "part": "1/1",
        # 적재 API는 비어 있는 ipsi_universities를 받지 않는다. 이미 적재된 대학 1건만 둔다(같은 이름이면 새로 만들지 않음).
        "ipsi_universities": [
            {"code": "snu", "university_code": "SNU", "name": "서울대학교", "establishment_type": "국립", "region": "서울",
             "admission_office_url": "https://admission.snu.ac.kr/"}
        ],
        "youtube_knowledge": items,
    }


def main() -> None:
    with open(TIPS, encoding="utf-8") as f:
        seed = build(json.load(f)["tips"])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(seed, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"wrote {OUT}: youtube={len(seed['youtube_knowledge'])}")


if __name__ == "__main__":
    main()

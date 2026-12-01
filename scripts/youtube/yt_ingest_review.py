#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""yt_ingest_review — 사람이 영상(자막)을 직접 보고 정리한 표(CSV)를 저장소 자료로 옮긴다.

- 입력: data/youtube/review/*.csv (요청서 youtube_recheck_request 형식, 2026-12-01 뮤즈 1·2차)
- 출력: data/youtube/expert_tips.json
  - checks: 기존 분석 항목(YT-A###)을 실제 발언과 대조한 판정
  - tips: 모집요강에 없는 전문가 노하우. 모두 review_status=PENDING_OWNER_REVIEW로 둔다.
    원장 승인 전에는 상담 자료(seed)에 넣지 않는다.
- analyses.json은 고치지 않는다(설명란 기반 분석 기록은 그대로 두고, 대조 결과를 옆에 둔다).
- 같은 내용이 다른 채널에 다시 올라온 영상(EBS뉴스·EBSi 등)은 duplicate_of로 묶는다: 정리자가 '같은 말 한 영상'에
  서로를 적었고 말한 시각까지 같으면 같은 발언으로 본다(문장은 정리자마다 달라 글자 비교로는 못 찾는다).
- 다른 제도·집단을 깎아내리는 표현이 든 개인 의견은 hold_reason을 붙여 승인 후보에서 뺀다.

사용: python3 scripts/youtube/yt_ingest_review.py
"""
from __future__ import annotations

import csv
import glob
import json
import os
import re
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
REVIEW_GLOB = os.path.join(ROOT, "data", "youtube", "review", "*.csv")
VIDEOS = os.path.join(ROOT, "data", "youtube", "videos.json")
OUT = os.path.join(ROOT, "data", "youtube", "expert_tips.json")
APPROVALS = os.path.join(ROOT, "data", "youtube", "review", "approvals.json")

VERDICTS = {"맞음": "CONFIRMED", "일부 맞음": "PARTLY", "말하지 않음": "NOT_SAID", "확인 못함": "UNCHECKED"}
TRUST = {"공식과 맞음": "CONSISTENT_WITH_OFFICIAL", "공식과 다름": "CONFLICTS_OFFICIAL",
         "예측": "PREDICTION", "개인 의견": "PERSONAL_OPINION"}
HOLD_WORDS = ("거짓말", "노름", "미사여구")
GUARANTEE = re.compile(r"보장된다|보장한다|무조건 합격|반드시 합격")


def verdict_code(text: str) -> str:
    """'일부 맞음(기하 삭제)'처럼 덧붙은 설명을 떼고 판정 코드로 바꾼다."""
    for word in ("일부 맞음", "말하지 않음", "확인 못함", "맞음"):
        if text.strip().startswith(word):
            return VERDICTS[word]
    raise ValueError("unknown verdict: %r" % text)


def trust_codes(text: str) -> list[str]:
    """'공식과 맞음(전형 구조) / 예측(…)'처럼 섞인 표시는 모두 남긴다."""
    codes = []
    for part in text.split("/"):
        label = re.sub(r"\(.*?\)", "", part).strip()
        if label in TRUST and TRUST[label] not in codes:
            codes.append(TRUST[label])
    if not codes:
        raise ValueError("unknown trust label: %r" % text)
    return codes


def also_in(tip: dict) -> set[int]:
    return {int(n) for n in re.findall(r"\d+", tip.get("also_in_request_no") or "")}


def hold_reason(tip: dict) -> str | None:
    body = tip["tip"] + " " + tip["reason"]
    if "PERSONAL_OPINION" in tip["trust"] and any(w in body for w in HOLD_WORDS):
        return "제도·전형을 단정적으로 깎아내리는 개인 의견 — 상담 근거로 쓰지 않음"
    return None


def caution(tip: dict) -> str | None:
    if GUARANTEE.search(tip["tip"] + " " + tip["reason"]):
        return "합격 보장 표현이 있음 — 답에서는 그 표현을 옮기지 않는다"
    return None


def read_rows(paths: list[str]) -> list[dict]:
    rows = []
    for path in sorted(paths):
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if (row.get("영상번호") or "").strip():
                    rows.append({k: (v or "").strip() for k, v in row.items()} | {"_file": os.path.basename(path)})
    return rows


def apply_approvals(tips: list[dict], approvals: list[dict]) -> None:
    """승인 기록(scope=ALL_CANDIDATES)에 든 파일의 후보 노하우를 APPROVED로 바꾼다. 중복·보류는 그대로 둔다.
    승인 기록의 exclude({노하우 id: 사유})에 적힌 노하우는 원장이 뺀 것으로 보고 hold_reason을 붙인다."""
    known = {t["id"] for t in tips}
    for appr in approvals:
        if appr.get("scope") != "ALL_CANDIDATES":
            raise ValueError("unknown approval scope: %r" % appr.get("scope"))
        for tip_id, reason in (appr.get("exclude") or {}).items():
            if tip_id not in known:
                raise ValueError("exclude id not found: %s" % tip_id)
            next(t for t in tips if t["id"] == tip_id)["hold_reason"] = "원장 제외: " + reason
        for tip in tips:
            if tip["source_file"] in appr["source_files"] and not tip["duplicate_of"] and not tip["hold_reason"]:
                tip["review_status"] = "APPROVED"
                tip["approved"] = {"date": appr["date"], "by": appr["by"]}


def build(rows: list[dict], videos: dict, approvals: list[dict] | None = None) -> dict:
    checks, tips, by_slot = [], [], {}
    seq: dict[str, int] = {}
    for row in rows:
        vid = row["video_id"]
        if vid not in videos:
            raise ValueError("video_id not in videos.json: %s" % vid)
        if row["구분"] == "기존":
            code = verdict_code(row["판정"])
            checks.append({"analysis_id": row["항목"], "video_id": vid, "verdict": code,
                           "at": None if code == "UNCHECKED" else row["시각"],
                           "said": None if code == "UNCHECKED" else row["내용"],
                           "note": row["근거·이유"], "reviewer": "muse", "source_file": row["_file"]})
            continue
        seq[vid] = seq.get(vid, 0) + 1
        v = videos[vid]
        tip = {"id": "YT-T-%s-%02d" % (vid, seq[vid]), "video_id": vid, "url": v["url"], "channel": v["channel"],
               "reliability_tier": v["reliability_tier"], "presenter": v.get("presenter") or None,
               "published_at": v.get("published_at"), "at": row["시각"], "title": row["항목"],
               "tip": row["내용"], "reason": row["근거·이유"], "audience": row["대상 학년·상황"],
               "trust": trust_codes(row["신뢰도"]), "also_in_request_no": row["같은 말 한 영상"] or None,
               "request_no": int(row["영상번호"]), "academic_year": "2028+", "reviewer": "muse", "source_file": row["_file"],
               "review_status": "PENDING_OWNER_REVIEW", "duplicate_of": None, "hold_reason": None}
        start = tip["at"].split("~")[0].strip()
        for other_no in also_in(tip):
            first = by_slot.get((other_no, start))
            if first and tip["request_no"] in also_in(first):
                tip["duplicate_of"] = first["id"]
                break
        by_slot[(tip["request_no"], start)] = tip
        tip["hold_reason"] = hold_reason(tip)
        tip["caution"] = caution(tip)
        tips.append(tip)
    apply_approvals(tips, approvals or [])
    candidates = [t for t in tips if not t["duplicate_of"] and not t["hold_reason"]]
    return {"schema_version": 1, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "사람이 영상 자막을 직접 보고 정리(뮤즈, 2026-12-01). 자막 원문은 저장하지 않음.",
            "usage_rule": "review_status가 APPROVED인 노하우만 상담 자료에 넣는다. 답할 때는 채널·영상 출처와 함께 '전문가 의견'으로 쓰고, 예측은 예측이라고 밝힌다.",
            "counts": {"videos": len({r["video_id"] for r in rows}), "checks": len(checks), "tips": len(tips),
                       "duplicates": sum(1 for t in tips if t["duplicate_of"]),
                       "held": sum(1 for t in tips if t["hold_reason"]), "approval_candidates": len(candidates),
                       "approved": sum(1 for t in tips if t["review_status"] == "APPROVED")},
            "checks": checks, "tips": tips}


def main():
    with open(VIDEOS, encoding="utf-8") as handle:
        videos = {v["video_id"]: v for v in json.load(handle)["videos"]}
    approvals = []
    if os.path.exists(APPROVALS):
        with open(APPROVALS, encoding="utf-8") as handle:
            approvals = json.load(handle)["approvals"]
    data = build(read_rows(glob.glob(REVIEW_GLOB)), videos, approvals)
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print("wrote", os.path.relpath(OUT, ROOT), data["counts"])


if __name__ == "__main__":
    main()

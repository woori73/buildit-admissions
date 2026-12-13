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
MD_DIRS = os.path.join(ROOT, "data", "youtube", "review", "md_*")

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


# ── 정리본(마크다운) 반영: 2026-12-02부터 영상 하나당 한 파일로 받은 자막 전편 정리본 ──
MD_SKIP = re.compile(r"^참고[·\s]|하이라이트|다음 ?이야기|한 줄 요약|챕터|전사|확인이 필요|확인 필요|영상 주장|공식 대조|설명란|영상 후반|복습퀴즈|구체(적인)? 수치")
MD_PREDICT = re.compile(r"예상|전망|추정|가능성|것으로 보|마감선|합격선|라인|컷|갈 수 있")
MD_CLAIM = re.compile(r"영상 주장")
MD_CHUNK = 380


def md_plain(line: str) -> str:
    return re.sub(r"\*\*|`", "", line).strip()


def md_header(text: str, label: str) -> str | None:
    # '- **채널**: …'과 굵게 없이 쓴 '- 채널: …' 둘 다 받는다(2026-12-03 37번 정리본).
    m = re.search(r"(?:\*\*%s\*\*|^[-*]\s*%s)\s*:\s*(.+)" % (label, label), text, re.M)
    return m.group(1).strip() if m else None


def md_sections(text: str) -> list[tuple[str, list[str]]]:
    """'## 제목' 단위로 나누고, 글머리·문단 줄을 모은다. '### 소제목'은 다음 줄들 앞에 붙인다."""
    out, title, lines, sub = [], None, [], ""
    for raw in text.splitlines():
        if raw.startswith("## "):
            if title is not None:
                out.append((title, lines))
            title, lines, sub = raw[3:].strip(), [], ""
        elif title is None or not raw.strip() or raw.startswith("---") or raw.startswith(">"):
            continue
        elif raw.startswith("### "):
            sub = md_plain(raw[4:]) + ": "
        else:
            body = md_plain(raw.lstrip("-* ").strip())
            if body.startswith("정리:"):
                continue
            lines.append(sub + body)
    if title is not None:
        out.append((title, lines))
    return out


def md_chunks(lines: list[str], limit: int = MD_CHUNK) -> list[str]:
    """글머리를 순서대로 이어 붙이되 한 덩어리가 limit자를 넘지 않게 나눈다(서버가 근거 앞 400자를 쓴다)."""
    chunks, cur = [], ""
    for line in lines:
        if cur and len(cur) + 1 + len(line) > limit:
            chunks.append(cur)
            cur = ""
        cur = (cur + " " + line).strip()
    if cur:
        chunks.append(cur)
    return chunks


def md_tips(path: str, meta: dict) -> list[dict]:
    """정리본 한 파일 → 노하우 여러 건. 요약·전사 오류·확인 필요 같은 메모 절은 넣지 않는다."""
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    over = meta.get("overrides", {}).get(name, {})
    url = over.get("url") or md_header(text, "원본 영상")
    m = re.search(r"(?:watch\?v=|/live/|youtu\.be/)([A-Za-z0-9_-]{11})", url or "")
    if not m:
        raise ValueError("no video url: %s" % name)
    vid = over.get("video_id") or m.group(1)
    holds = meta.get("hold_sections", {}).get(name, {})
    drops = meta.get("drop_lines", {}).get(name, {})
    titles = meta.get("title_overrides", {}).get(name, {})
    # 통계·공식 입장을 옮긴 절은 '개인 의견'이 아니므로 _meta.json trust_overrides로 표시를 바꾼다(2026-12-13 39번 BBC).
    trusts = meta.get("trust_overrides", {}).get(name, {})
    tips, n = [], 0
    for title, lines in md_sections(text):
        lines = [ln for ln in lines if not any(key in ln for key in drops)]
        if MD_SKIP.search(title) or not lines:
            continue
        hold = next((why for prefix, why in holds.items() if title.startswith(prefix)), None)
        clean = re.sub(r"\s*\([0-9:~, 약\-]+\)\s*$", "", md_plain(title))
        clean = re.sub(r"^\d+:\d{2}(?::\d{2})?\s+", "", clean)
        # 절 제목에 특정 학교 이름 등이 남으면 _meta.json title_overrides로 바꾼다(2026-12-03 37번 "숙명여고 사례").
        clean = next((new for prefix, new in titles.items() if title.startswith(prefix)), clean)
        for i, chunk in enumerate(md_chunks(lines)):
            n += 1
            forced = next((label for prefix, label in trusts.items() if title.startswith(prefix)), None)
            if forced:
                trust = trust_codes(forced)
            else:
                trust = ["PREDICTION"] if MD_PREDICT.search(clean + " " + chunk) else ["PERSONAL_OPINION"]
            if MD_CLAIM.search(chunk):
                trust.append("UNVERIFIED_CLAIM")
            tips.append({"id": "YT-T-%s-%02d" % (vid, n), "video_id": vid, "url": url,
                         "channel": md_header(text, "채널") or "", "reliability_tier": "UNRATED",
                         "presenter": md_header(text, "발표자"), "published_at": over.get("published") or md_header(text, "게시일"),
                         "at": "", "title": clean if i == 0 else "%s (%d)" % (clean, i + 1), "tip": chunk, "reason": "",
                         "audience": "", "trust": trust, "also_in_request_no": None, "request_no": None,
                         "academic_year": "2028+", "reviewer": "정리본", "source_file": name,
                         "review_status": "PENDING_OWNER_REVIEW", "duplicate_of": None,
                         "hold_reason": ("원장 제외: " + hold) if hold else None, "caution": None})
            tips[-1]["caution"] = caution(tips[-1])
    return tips


def main():
    with open(VIDEOS, encoding="utf-8") as handle:
        videos = {v["video_id"]: v for v in json.load(handle)["videos"]}
    approvals = []
    if os.path.exists(APPROVALS):
        with open(APPROVALS, encoding="utf-8") as handle:
            approvals = json.load(handle)["approvals"]
    data = build(read_rows(glob.glob(REVIEW_GLOB)), videos, [])
    for d in sorted(glob.glob(MD_DIRS)):
        meta_path = os.path.join(d, "_meta.json")
        meta = json.load(open(meta_path, encoding="utf-8")) if os.path.exists(meta_path) else {}
        for path in sorted(glob.glob(os.path.join(d, "*.md"))):
            data["tips"].extend(md_tips(path, meta))
    apply_approvals(data["tips"], approvals)
    data["counts"]["tips"] = len(data["tips"])
    data["counts"]["held"] = sum(1 for t in data["tips"] if t["hold_reason"])
    data["counts"]["approval_candidates"] = sum(1 for t in data["tips"] if not t["duplicate_of"] and not t["hold_reason"])
    data["counts"]["approved"] = sum(1 for t in data["tips"] if t["review_status"] == "APPROVED")
    with open(OUT, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")
    print("wrote", os.path.relpath(OUT, ROOT), data["counts"])


if __name__ == "__main__":
    main()

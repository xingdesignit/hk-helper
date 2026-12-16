#!/usr/bin/env python3
"""
香港外佣（菲佣/印佣）简历解析、评分与项目数据管理工具
用法示例：
  python3 scripts/manage_resumes.py list
  python3 scripts/manage_resumes.py parse --file resumes_inbox/sample_cv.txt --add
  python3 scripts/manage_resumes.py outreach-preview
"""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CANDIDATES_PATH = BASE_DIR / "data" / "candidates.json"
AGENCIES_PATH = BASE_DIR / "data" / "agencies.json"
OUTREACH_PATH = BASE_DIR / "outreach" / "email_batch_drafts.json"


def load_candidates():
    if not CANDIDATES_PATH.exists():
        return []
    return json.loads(CANDIDATES_PATH.read_text(encoding="utf-8"))


def save_candidates(candidates):
    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    CANDIDATES_PATH.write_text(
        json.dumps(candidates, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_resume_text(raw_text: str, source_label: str = "用户提供简历") -> dict:
    """从英文/中文简历文本（Biodata / WhatsApp 简介 / PDF 提取文本）提取结构化字段并自动评分。"""
    text = raw_text.strip()
    lower = text.lower()

    # Name extraction
    name_match = re.search(r"(?:name|姓名|helper)\s*[:：\-]\s*([A-Za-z][A-Za-z\s\.]{1,35})", text, re.I)
    name = name_match.group(1).strip() if name_match else "New Candidate"

    # Nationality
    if any(k in lower for k in ["indonesian", "indonesia", "印佣", "印尼"]):
        nationality = "Indonesian"
    else:
        nationality = "Filipino"

    # Age
    age_match = re.search(r"(?:age|年龄)\s*[:：\-]?\s*(\d{2})|(\d{2})\s*(?:yr|years?\s*old|岁)", text, re.I)
    age = int(age_match.group(1) or age_match.group(2)) if age_match else 35

    # Years in HK & Total Exp
    hk_match = re.search(r"(\d{1,2})\s*(?:yr|years?|年)[^\.\n]{0,20}(?:hong\s*kong|hk|香港)", text, re.I)
    exp_match = re.search(r"(\d{1,2})\s*(?:yr|years?|年)[^\.\n]{0,20}(?:experience|经验)", text, re.I)
    years_hk = int(hk_match.group(1)) if hk_match else (2 if "hong kong" in lower or "香港" in lower else 0)
    total_exp = int(exp_match.group(1)) if exp_match else max(years_hk, 2)

    # Contract status
    if any(k in lower for k in ["finished contract", "finish contract", "完约", "完約"]):
        status = "Finished Contract"
        status_zh = "在港完约"
        timeline_pts = 25
    elif any(k in lower for k in ["relocation", "financial", "emigrat", "移民", "经济"]):
        status = "Terminated (Relocation / Financial)"
        status_zh = "特定原因断约（移民/经济）"
        timeline_pts = 21
    elif any(k in lower for k in ["overseas", "海外", "first time"]):
        status = "Overseas"
        status_zh = "海外聘请"
        timeline_pts = 13
    else:
        status = "Agency Pool"
        status_zh = "中介推荐档案"
        timeline_pts = 20

    # Skills & Languages
    infant_exp = any(k in lower for k in ["newborn", "infant", "baby", "初生", "婴儿", "嬰兒", "toddler", "幼童"])
    chinese_cooking = any(k in lower for k in ["chinese food", "chinese cooking", "cantonese", "soup", "中餐", "粤菜", "煲汤", "煮饭"])
    speaks_en = any(k in lower for k in ["english", "英语", "英文"]) or nationality == "Filipino"
    speaks_yue = any(k in lower for k in ["cantonese", "粤语", "广东话", "廣東話"])
    speaks_zh = any(k in lower for k in ["mandarin", "putonghua", "普通话", "国语", "taiwan"])

    languages = []
    if speaks_en:
        languages.append("English (流利)" if nationality == "Filipino" else "English (基础/日常)")
    if speaks_yue:
        languages.append("粤语")
    if speaks_zh:
        languages.append("普通话")
    if not languages:
        languages.append("English")

    skills = []
    if infant_exp:
        skills.append("0-3岁婴幼儿护理")
    if chinese_cooking:
        skills.append("中餐/粤式家常菜")
    skills.append("日常家务清洁")

    infant_pts = 33 if ("newborn" in lower or "初生" in lower) else (29 if infant_exp else 18)
    lang_pts = 15 if (nationality == "Filipino" and speaks_en) else (13 if speaks_en else 10)
    cook_pts = 14 if chinese_cooking else 10
    stab_pts = min(10, 6 + years_hk // 2)
    total_score = infant_pts + timeline_pts + lang_pts + cook_pts + stab_pts

    return {
        "id": f"cand-user-{int(datetime.now().timestamp())}",
        "name": name,
        "nationality": nationality,
        "age": age,
        "maritalStatus": "见简历详情",
        "contractStatus": status,
        "contractStatusZh": status_zh,
        "availableFrom": "2027-01-31",
        "yearsInHK": years_hk,
        "totalExpYears": total_exp,
        "languages": languages,
        "skills": skills,
        "infantExp": infant_exp,
        "chineseCooking": chinese_cooking,
        "expectedSalaryHKD": 5220,
        "source": source_label,
        "sourceUrl": "",
        "refCode": "USER-CV",
        "stage": "重点候选" if total_score >= 88 else "待面试",
        "starred": total_score >= 88,
        "scoreBreakdown": {
            "infantCare": infant_pts,
            "timelineContract": timeline_pts,
            "language": lang_pts,
            "cookingHousework": cook_pts,
            "stability": stab_pts,
        },
        "matchScore": total_score,
        "summary": text[:260] + ("..." if len(text) > 260 else ""),
        "notes": "由简历解析脚本自动建档，可在 HTML 工作台中补充面试评分。",
    }


def build_outreach_drafts():
    agencies = json.loads(AGENCIES_PATH.read_text(encoding="utf-8"))
    drafts = []
    for ag in agencies:
        if not ag.get("email"):
            continue
        is_tko = ag.get("areaGroup") == "TKO"
        is_english_first = ag["id"] in ("ag-fair", "ag-arrow", "ag-helperchoice")
        if is_english_first:
            tko_note = (
                " As we live in Tseung Kwan O, we are happy to either screen profiles online first or visit your Tseung Kwan O branch for interviews and paperwork."
                if is_tko
                else ""
            )
            subject = "Employer Inquiry (Tseung Kwan O): Seeking Finished-Contract Filipino Helper in HK (Infant Care + Chinese Cooking, Start Jan/Feb 2027)"
            body = (
                f"Dear {ag['name']} Team,\n\n"
                "We are a family living in Tseung Kwan O, Hong Kong looking to hire a full-time live-in domestic helper, "
                "and would love to request shortlisted biodata / profiles from your current local pool."
                f"{tko_note}\n\n"
                "Our Key Requirements:\n"
                "1. Location: Tseung Kwan O (MTR accessible).\n"
                "2. Nationality & Language: Prefer Filipino helper with fluent English communication.\n"
                "3. Contract Status & Start Date: Currently in Hong Kong with a Finished Contract (or relocation/financial termination eligible for local processing), available to start within 1–2 months (Jan – Mid-Feb 2027).\n"
                "4. Core Duties: Hands-on experience caring for a newborn / 0–3 yr old toddler, plus daily household cleaning and Chinese / Cantonese home cooking.\n"
                "5. Reference: Previous Hong Kong employer reference preferred.\n\n"
                "Could you please share available candidate profiles (and video introductions if available), your 2026/2027 local placement fee schedule, and timeslots for video or in-person interviews this week?\n\n"
                "Thank you very much,\n"
                "Hong Kong Employer (Tseung Kwan O)"
            )
        else:
            tko_zh_note = (
                "我們亦居住在將軍澳區，方便先於網上觀看履歷及自介短片篩選，再預約親臨貴司將軍澳分店面試或簽約。"
                if is_tko
                else ""
            )
            subject = "【將軍澳僱主查詢】誠聘在港完約菲傭（照顧0-3歲嬰幼兒 + 中餐家務，1-2個月內入職）"
            body = (
                f"{ag['zhName']} 顧問團隊您好：\n\n"
                "我們是居住在將軍澳（Tseung Kwan O）的香港本地家庭，希望在近期（2027年1月至2月中旬，約1–2個月內）聘請一位現成在港完約（Finished Contract，或符合入境處本地轉簽條件的移民/經濟原因斷約）外傭姐姐，請協助推薦合適履歷（Biodata 及自介短片）。"
                f"{tko_zh_note}\n\n"
                "【核心要求】\n"
                "1. 國籍與語言：優先考慮菲傭（英語溝通流利）；如有非常優秀、懂英語/粵語且帶過初生嬰兒的完約印傭亦可附帶推薦作對比。\n"
                "2. 主要職責：照顧初生嬰兒 / 0–3歲幼童（需有實際香港育兒經驗、有耐性愛心），以及日常家居清潔與買菜煮中餐/粵式家常菜。\n"
                "3. 參考證明：優先考慮有現任香港僱主推薦信或可安排 Reference Call 的人選。\n\n"
                "煩請回覆目前符合檔期的候選人履歷、貴司最新在港完約代辦收費明細，以及本週可安排視像/門市面試的時間。謝謝！\n\n"
                "祝 商祺\n"
                "將軍澳準僱主 謹啟"
            )
        drafts.append(
            {
                "agencyId": ag["id"],
                "agencyName": ag["zhName"],
                "areaGroup": ag.get("areaGroup", "HK_WIDE"),
                "to": ag["email"],
                "whatsapp": ag.get("whatsapp", ""),
                "subject": subject,
                "body": body,
            }
        )
    OUTREACH_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTREACH_PATH.write_text(json.dumps(drafts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return drafts


def extract_pdf_text_and_photo(pdf_path: Path, cand_id: str) -> tuple[str, str | None]:
    """从 PDF 简历提取纯文本及内嵌真实照片，将最适合做头像的真实照片保存到 assets/portraits/。"""
    from pypdf import PdfReader
    from PIL import Image
    import io

    reader = PdfReader(str(pdf_path))
    texts = []
    best_img = None
    best_score = -1

    for page in reader.pages:
        t = page.extract_text() or ""
        if t.strip():
            texts.append(t)
        for img_file in getattr(page, "images", []):
            try:
                im = Image.open(io.BytesIO(img_file.data)).convert("RGB")
                w, h = im.size
                if w < 100 or h < 100:
                    continue
                aspect = h / max(w, 1)
                # Prefer portrait/square headshots over ultra-wide banner logos
                if aspect < 0.65 or aspect > 2.8:
                    continue
                area = w * h
                portrait_bonus = 1.4 if 0.9 <= aspect <= 2.2 else 1.0
                score = area * portrait_bonus
                if score > best_score:
                    best_score = score
                    best_img = im
            except Exception:
                continue

    photo_rel = None
    if best_img is not None:
        out_dir = BASE_DIR / "assets" / "portraits"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"{cand_id}.jpg"
        best_img.thumbnail((800, 1200), Image.Resampling.LANCZOS)
        best_img.save(out_file, "JPEG", quality=88, optimize=True)
        photo_rel = f"assets/portraits/{cand_id}.jpg"

    return "\n".join(texts), photo_rel


def main():
    parser = argparse.ArgumentParser(description="HK Helper Finder CLI")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("list", help="列出当前候选人库及匹配得分")
    p_parse = sub.add_parser("parse", help="解析一份新简历（支持 .txt 或 .pdf，自动提取 PDF 内真实照片）并可选写入候选人库")
    p_parse.add_argument("--file", required=True, help="简历文本或 PDF 文件路径")
    p_parse.add_argument("--photo", default="", help="可选：手动指定真实照片路径")
    p_parse.add_argument("--add", action="store_true", help="解析后写入 data/candidates.json")
    sub.add_parser("outreach-preview", help="生成并预览全部已核实香港持牌中介询盘邮件草稿")

    args = parser.parse_args()
    if args.cmd == "list":
        cands = sorted(load_candidates(), key=lambda x: x["matchScore"], reverse=True)
        for c in cands:
            has_pic = "有真人照" if c.get("photoPath") or c.get("photoUrl") else "无照片"
            print(f"[{c['matchScore']}分] {c['name']} ({c['nationality']}, {c['age']}岁) | {c['contractStatusZh']} | {has_pic} | 来源: {c['source']}")
    elif args.cmd == "parse":
        fpath = Path(args.file)
        if fpath.suffix.lower() == ".pdf":
            temp_id = f"cand-user-{int(datetime.now().timestamp())}"
            raw, extracted_photo = extract_pdf_text_and_photo(fpath, temp_id)
            item = parse_resume_text(raw, source_label=f"PDF 简历 ({fpath.name})")
            item["id"] = temp_id
            if extracted_photo:
                item["photoPath"] = extracted_photo
                print(f"已从 PDF 提取真实照片 -> {extracted_photo}")
        else:
            raw = fpath.read_text(encoding="utf-8")
            item = parse_resume_text(raw)
        if args.photo:
            item["photoPath"] = args.photo
        print(json.dumps(item, ensure_ascii=False, indent=2))
        if args.add:
            cands = load_candidates()
            cands.insert(0, item)
            save_candidates(cands)
            print(f"已写入 {CANDIDATES_PATH}")
    elif args.cmd == "outreach-preview":
        drafts = build_outreach_drafts()
        print(f"已生成 {len(drafts)} 封持牌中介询盘草稿 -> {OUTREACH_PATH}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

"""Initialize a private course log and check its structure. No network access."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sys

ASSETS = Path(__file__).resolve().parent.parent / "assets"
UNIT = "单元编号 章节与主题 理论学时 实践学时 目标动作 先修条件 课堂问题 独立产出 评分证据 依据与位置".split()
LOG = "日期 单元编号 原版本 症状 证据 原因或假设 修改 新版本 受影响项 复测与待办".split()
ITEMS = "题号 单元编号 题型 认知层次 目标动作 题干索引 解析或量规位置 可见范围".split()
STATUS = ["状态", "依据或原因"]
EXTRA = ["资料版本与范围", "实际回答与出处"]
TABLES = {"验收": "checks.tsv", "助教": "assistant.tsv"}


def amount(value):
    try:
        n = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("学时或时长必须是数字") from None
    if not n.is_finite() or not 0 <= n <= 100000 or n.as_tuple().exponent < -6:
        raise ValueError("学时和时长须在 0 至 100000 范围内，最多六位小数")
    return n


def template(name):
    with (ASSETS / TABLES[name]).open(encoding="utf-8") as f:
        return list(csv.reader(f, delimiter="\t"))


def write(folder, name, rows):
    with (folder / (name + ".csv")).open("x", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)


def init(folder, title, theory=None, practice=None, minutes=None):
    if not title.strip():
        raise ValueError("请填写课程名")
    cfg = {"课程": title.strip()}
    for label, v in zip(("理论学时", "实践学时", "每学时分钟"), (theory, practice, minutes)):
        cfg[label] = None if v is None else str(amount(v))
    if minutes is not None and amount(minutes) <= 0:
        raise ValueError("每学时时长应为正")
    if theory is not None and practice is not None and amount(theory) + amount(practice) == 0:
        raise ValueError("总学时应为正")
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "course.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, header in [("单元", UNIT), ("变更", LOG), ("题库索引", ITEMS)]:
        write(folder, name, [header])
    for name in TABLES:
        head, *rows = template(name)
        extra = EXTRA if name == "助教" else []
        write(folder, name, [head + extra + STATUS] +
              [r + [""] * len(extra) + ["待验", ""] for r in rows])


def read(folder, name, header):
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        it = csv.reader(f, strict=True)
        if next(it, []) != header:
            raise ValueError(name + " 表头与模板不符")
        for row in it:
            if not any(x.strip() for x in row):
                continue
            if len(row) != len(header):
                raise ValueError(f"{name} 第 {it.line_num} 行列数异常")
            yield dict(zip(header, (c.strip() for c in row)))


def check(folder, pilot=False):
    cfg = json.loads((folder / "course.json").read_text(encoding="utf-8"))
    errors, pending = [], []
    if not isinstance(cfg, dict) or not str(cfg.get("课程") or "").strip():
        raise ValueError("缺少课程名")
    keys = ("理论学时", "实践学时")
    planned = {}
    for k in (*keys, "每学时分钟"):
        if cfg.get(k) in ("", None):
            pending.append("待核 " + k)
        else:
            planned[k] = amount(cfg[k])
    if planned.get("每学时分钟") == 0 or all(planned.get(k) == 0 for k in keys):
        errors.append("总学时与每学时时长都必须为正")
    total = dict.fromkeys(keys, Decimal(0))
    units, item_ids = set(), set()
    for i, row in enumerate(read(folder, "单元", UNIT), 2):
        uid = row["单元编号"]
        if not uid or uid in units:
            errors.append(f"单元第 {i} 行编号空缺或重复")
        units.add(uid)
        missing = [k for k, v in row.items() if not v or v in ("待核", "待填")]
        if missing:
            pending.append(f"{uid} 缺少 " + "、".join(missing))
        for k in keys:
            if k not in missing:
                total[k] += amount(row[k])
    if not units:
        pending.append("未填单元")
    for k, v in total.items():
        if k not in planned:
            continue
        if v > planned[k]:
            errors.append(f"{k}超额 {v} > {planned[k]}")
        elif not pilot and v < planned[k]:
            pending.append(f"{k}尚未分配完 {v} / {planned[k]}")
    for row in read(folder, "题库索引", ITEMS):
        key = row["题号"]
        if not key or key in item_ids or row["单元编号"] not in units:
            errors.append(f"题号缺失、重复或单元未知 {key}")
        item_ids.add(key)
        if not all(row.values()):
            pending.append("题库字段待补 " + key)
    for name in TABLES:
        head, *base = template(name)
        if pilot and name == "助教":
            continue
        extra = EXTRA if name == "助教" else []
        expected = {r[0]: r for r in base}
        seen = set()
        for row in read(folder, name, head + extra + STATUS):
            code = row["编号"]
            if code in seen or code not in expected:
                errors.append(name + " 编号重复或未知 " + code)
                continue
            seen.add(code)
            if name == "验收" and [row[k] for k in head] != expected[code]:
                errors.append("验收项定义被改动 " + code)
            if pilot and expected[code][1] != "样章":
                continue
            state, evidence = row["状态"], row["依据或原因"]
            if state == "待验":
                pending.append(code + " 待验")
            elif state == "未通过":
                errors.append(code + " 未通过")
            elif state not in ("通过", "不适用") or evidence in ("", "-", "待验", "无", "待核"):
                errors.append(code + " 状态不合法或缺证据、理由")
            elif state == "通过":
                if extra and not all(row.values()):
                    errors.append(code + " 未记录测试情境、范围或实际回答")
                if code == "C09" and (not re.match(r"^学生实测[，,、 ·｜|。/：:].+", evidence)
                    or "反馈" not in evidence or "提交" not in evidence or any(
                        t in evidence for t in ("未实测", "未进行", "未做", "未验", "教师预览", "教师试答", "0/0", "无学生", "未提交", "无反馈", "未收到", "未反馈"))):
                    errors.append("C09 需记录学生实测、任务和反馈，无法实测请记待验")
                if code == "C04" and not item_ids:
                    pending.append("题库验收需填写题库索引")
            elif code == "C09" and any(t in evidence for t in ("无学生", "没有学生", "无账号", "0/0", "未开课", "缺少学生", "暂无学生")):
                pending.append("C09 缺少学生身份，保留待验")
        for code in sorted(set(expected) - seen):
            errors.append(name + " 缺行 " + code)
    print("样章" if pilot else "全课", "已分配", *[f"{k} {v}" for k, v in total.items()])
    for problem in errors:
        print("错误", problem)
    if pending:
        print("待办", "，".join(pending))
    print(f"台账结构检查 · {len(errors)} 个错误，{len(pending)} 项待办。教学质量与真实操作需另核。")
    return 1 if errors else (2 if pending else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="action", required=True)
    start = sub.add_parser("init")
    start.add_argument("folder", type=Path)
    start.add_argument("--title", required=True)
    for key in ("theory", "practice", "minutes"):
        start.add_argument("--" + key)
    verify = sub.add_parser("check")
    verify.add_argument("folder", type=Path)
    verify.add_argument("--pilot", action="store_true")
    args = ap.parse_args()
    try:
        if args.action == "init":
            init(args.folder, args.title, args.theory, args.practice, args.minutes)
            print("已建立私有工作表，尚待填写", args.folder)
            return 0
        return check(args.folder, args.pilot)
    except FileExistsError:
        print("目标已存在，拒绝覆盖。请选择新目录或用 check 检查现有目录。", file=sys.stderr)
    except (ValueError, OSError, csv.Error) as e:
        print("无法处理", e, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

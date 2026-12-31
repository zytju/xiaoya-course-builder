"""Read-only OOXML preflight. Never follows links or executes presentation content."""
import argparse
import json
from pathlib import Path
import posixpath
import re
import sys
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

PRES = "ppt/presentation.xml"


def local(tag):
    return tag.split("}")[-1]


def xml(z, path):
    if z.getinfo(path).file_size > 32 * 1024 * 1024:
        raise ValueError("XML 部件过大")
    return ET.fromstring(z.read(path))


def rels(z, part):
    folder, leaf = posixpath.split(part)
    key = posixpath.join(folder, "_rels", leaf + ".rels")
    if key not in z.NameToInfo:
        return {}
    return {r.attrib["Id"]: r.attrib for r in xml(z, key)}


def member(part, ref):
    path = unquote(urlsplit(ref).path)
    return posixpath.normpath(posixpath.join(posixpath.dirname(part), path)).lstrip("/")


def note_text(z, part):
    # Ignore text in slide number, header, footer and date placeholders.
    blocks = []
    for shape in xml(z, part).findall(".//{*}sp"):
        hint = shape.find(".//{*}ph")
        if hint is not None and hint.get("type") in {"sldNum", "hdr", "ftr", "dt", "sldImg"}:
            continue
        blocks.extend(s.text or "" for s in shape.findall(".//{*}t"))
    return "".join(blocks).strip()


def link_type(ref, folder, root):
    parsed = urlsplit(ref.replace("\\", "/"))
    if parsed.scheme.lower() in ("https", "http"):
        return "网页待实测"
    path = unquote(parsed.path).replace("\\", "/")
    if parsed.scheme or parsed.netloc or not path or path.startswith("/") or ":" in path:
        return "绝对或特殊链接待核"
    target = (folder / path).resolve()
    if target != root and root not in target.parents:
        return "超出课件包"
    return "本地文件存在" if target.is_file() else "缺少目标文件"


def inspect(pptx, role, root=None, pdf=None):
    source = Path(pptx).resolve()
    scope = Path(root).resolve() if root else source.parent
    if scope not in source.parents:
        raise ValueError("课件必须位于指定范围内")
    errors, todo, links, hidden, notes, gifs, order, timed = [], [], [], [], [], [], [], []
    backups, skip, labelled = [], [], []
    with ZipFile(source) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("课件包有重名部件")
        rel = rels(z, PRES)
        for i, s in enumerate(xml(z, PRES).findall("./{*}sldIdLst/{*}sldId"), 1):
            rid = next((v for k, v in s.items() if k.endswith("}id")), None)
            part = member(PRES, rel[rid]["Target"])
            order.append(posixpath.basename(part))
            slide = xml(z, part)
            if slide.get("show", "1").lower() in ("0", "false", "off"):
                hidden.append(i)
            if slide.find("./{*}timing") is not None:
                timed.append(i)
            slide_rels = rels(z, part)
            used = {v for el in slide.iter() for k, v in el.items()
                    if k.endswith(("}id", "}embed", "}link")) and v}
            for element in slide.iter():
                if local(element.tag) in ("hlinkClick", "hlinkHover"):
                    for k, v in element.items():
                        if k.endswith("}id") and v and v not in slide_rels:
                            errors.append(f"第 {i} 页跳转关系缺失")
            for key, r in slide_rels.items():
                kind = r["Type"].split("/")[-1]
                target = r["Target"]
                if r.get("TargetMode") == "External":
                    status = link_type(target, source.parent, scope)
                    links.append({"页": i, "部件": order[-1], "状态": status,
                                  "有引用": key in used, "类型": kind})
                    if status == "缺少目标文件":
                        errors.append(f"第 {i} 页缺少外部目标")
                    if role == "screen" and status != "网页待实测":
                        errors.append(f"第 {i} 页投屏版带本地或特殊链接")
                    if key not in used or status not in ("本地文件存在", "网页待实测"):
                        todo.append(f"第 {i} 页核查外部关系 {key}")
                    continue
                path = member(part, target)
                if path not in z.NameToInfo:
                    errors.append(f"第 {i} 页缺少内部目标 {kind}")
                elif kind == "notesSlide":
                    body = note_text(z, path)
                    if body:
                        notes.append(i)
                    if role == "teacher":
                        if "备用页" in body[:96]:
                            backups.append(i)
                        if re.search(r"不放映|跳过第\s*\d+\s*页", body):
                            skip.append(i)
                        title = re.match(r"^(?:Notes)?\s*第\s*(\d+)\s*页", body)
                        if title:
                            labelled.append((i, int(title[1])))
                elif kind == "image" and path.lower().endswith(".gif") and key in used:
                    gifs.append(i)
            if role == "teacher" and i not in notes:
                errors.append(f"第 {i} 页缺讲稿")
        if not order or len(order) != len(set(order)):
            errors.append("放映页序为空或有重复部件")
        if hidden:
            todo.append("确认隐藏页是否应放映、导出或删除")
        if skip:
            todo.append("备注中有跳页建议，按实际放映顺序人工核对，并确认中间知识没有遗漏")
        for i, label in labelled:
            if i != label:
                todo.append(f"放映第 {i} 页的备注标题标为第 {label} 页，请检查插页后的对应关系")
        if role == "screen":
            if notes:
                errors.append("投屏版存在备注正文")
            if any(n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")
                   and note_text(z, n) for n in z.namelist()) and not notes:
                errors.append("投屏版存在未关联的备注正文")
            if any(n.startswith(("ppt/comments/", "ppt/threadedComments/", "ppt/persons/"))
                   or n.endswith("vbaProject.bin")
                   for n in z.namelist()):
                errors.append("投屏版存在批注、人员记录或宏，须人工排查")
            embedded = [n for n in z.namelist() if n.startswith("ppt/embeddings/") and not n.endswith("/")]
            if embedded:
                todo.append(f"{len(embedded)} 个嵌入文件，检查图表源数据、隐藏工作表及说明字段")
            if any(n.startswith("ppt/slides/slide") and n.endswith(".xml")
                   and posixpath.basename(n) not in order for n in z.namelist()):
                errors.append("投屏版存在未列入放映顺序的页面")
    pages = None
    if pdf:
        try:
            from pypdf import PdfReader
        except ImportError:
            todo.append("未安装 pypdf，PDF 页数未核")
        else:
            try:
                pages = len(PdfReader(str(pdf)).pages)
            except Exception as exc:
                raise ValueError("无法读取 PDF") from exc
            if pages != len(order) - len(hidden):
                errors.append("PDF 页数与可见放映页数不一致，请按设计核对")
    return {"角色": role, "总页数": len(order), "页序": order, "隐藏页": hidden, "含备注页": notes,
            "备注标为备用页": backups, "含跳页提示": skip, "已识别备注页码数": len(labelled),
            "GIF引用页": gifs, "含计时树页": timed, "外部关系": links, "PDF页数": pages,
            "错误": errors, "待核": todo,
            "局限": "仅做文件检查。链接能否打开、GIF 是否运动、正文是否泄题、平台是否更新需实测。"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pptx", type=Path)
    parser.add_argument("--role", required=True, choices=["teacher", "screen"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    try:
        report = inspect(**vars(args))
    except (OSError, ValueError, KeyError, ET.ParseError, BadZipFile, RuntimeError) as exc:
        print("文件检查失败", exc, file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["错误"] else (2 if report["待核"] else 0)


if __name__ == "__main__":
    sys.exit(main())

"""Offline answer sheet management. No network or model calls."""
import argparse
import json
import os
import tempfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

ROOT = Path(__file__).resolve().parent
LIMIT = 8_000_000
INVALID = "该需求不能直接转换为FOFA搜索语句"


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Question(Record):
    题号: str = Field(pattern=r"^M\d{3}-S\d{3}$")
    自然语言输入: str = Field(pattern=r"\S")


class Entry(Record):
    题号: str
    查询语句: str


class Sheet(Record):
    选手名称: str
    参赛包编号: str = Field(pattern=r"^pkg-[a-zA-Z0-9_-]+$")
    答案: list[Entry]


def read_text(path):
    if path.suffix != ".docx":
        return path.read_text(encoding="utf-8-sig")
    with ZipFile(path) as archive:
        root = ElementTree.fromstring(archive.read("word/document.xml"))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    return "\n".join("".join(t.text or "" for t in p.iter(ns + "t"))
                     for p in root.iter(ns + "p"))


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(encode(value))
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def check_ids(questions, sheet):
    ids = [q.题号 for q in questions]
    actual = [a.题号 for a in sheet.答案]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("题库为空或题号重复")
    if len(actual) != len(set(actual)):
        raise ValueError("答案中有重复题号")
    if set(actual) != set(ids):
        raise ValueError(f"缺题 {sorted(set(ids)-set(actual))}，未知 {sorted(set(actual)-set(ids))}")


def load(folder):
    def source(stem, suffix=".json"):
        path = folder / (stem + suffix)
        return read_text(path if path.exists() else path.with_suffix(".docx"))

    questions = TypeAdapter(list[Question]).validate_json(source("题目"))
    template = Sheet.model_validate_json(source("答案模板"))
    package = source("参赛包", ".txt").strip().splitlines()
    if not package or package[0].strip() != template.参赛包编号:
        raise ValueError("参赛包编号与模板不一致")
    check_ids(questions, template)
    return questions, template


def report(questions, template, sheet):
    check_ids(questions, sheet)
    if template.参赛包编号 != sheet.参赛包编号:
        raise ValueError("答卷参赛包编号不匹配")
    blank, issues = [], []
    for entry in sheet.答案:
        s = entry.查询语句
        if not s.strip():
            blank.append(entry.题号)
        elif (s != s.strip() or "```" in s or "\n" in s or "\r" in s
              or (INVALID in s and s != INVALID)):
            issues.append(entry.题号)
    size = len(encode(sheet.model_dump()))
    named = bool(sheet.选手名称.strip())
    return {"总题数": len(questions), "已填": len(questions)-len(blank),
            "缺少姓名": not named, "未填": blank, "格式异常": issues,
            "字节数": size, "超限": size > LIMIT,
            "允许导出": named and not blank and not issues and size <= LIMIT}


def run(root, args):
    data = root / "data"
    out = root / "outputs"
    progress = out / "progress.json"
    if args.action == "init":
        questions, template = load(args.folder)
        if (data / "题目.json").exists() or progress.exists():
            raise ValueError("已有参赛包，换包请指定新的 --workspace 目录")
        save(data / "题目.json", [q.model_dump() for q in questions])
        save(data / "答案模板.json", template.model_dump())
        (data / "参赛包.txt").write_text(template.参赛包编号, encoding="utf-8")
        save(progress, template.model_dump())

    questions, template = load(data)
    sheet = Sheet.model_validate_json(read_text(progress))
    check_ids(questions, sheet)
    if sheet.参赛包编号 != template.参赛包编号:
        raise ValueError("进度与参赛包不匹配")
    entries = {a.题号: a for a in sheet.答案}
    sheet.答案 = [entries[a.题号] for a in template.答案]
    if args.action == "review":
        if args.id and args.id not in entries:
            raise ValueError("未知题号")
        print("回车跳过，/no 填固定文本，/clear 清空，/quit 退出，每题自动保存")
        for q in questions:
            entry = entries[q.题号]
            if args.id and args.id != q.题号:
                continue
            if not args.id and not args.all and entry.查询语句.strip():
                continue
            print(q.题号, q.自然语言输入, "\n当前答案", entry.查询语句)
            answer = input("> ").strip()
            if answer == "/quit":
                break
            if answer:
                entry.查询语句 = {"/no": INVALID, "/clear": ""}.get(answer, answer)
                save(progress, sheet.model_dump())
    if args.action == "export" and args.name:
        sheet.选手名称 = args.name.strip()
        save(progress, sheet.model_dump())
    result = report(questions, template, sheet)
    save(out / "validation.json", result)
    print(sheet.参赛包编号, f"{result['已填']}/{len(questions)}", out / "validation.json")
    if args.action == "export":
        if not result["允许导出"]:
            raise ValueError("未通过校验，未写入答卷，请查看上方报告")
        target = out / "答案.json"
        save(target, sheet.model_dump())
        print("已导出", target)
    return int(args.action == "check" and not result["允许导出"])


def main():
    parser = argparse.ArgumentParser(description="离线答卷管理")
    parser.add_argument("--workspace", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init").add_argument("folder", type=Path)
    review = commands.add_parser("review")
    review.add_argument("--id")
    review.add_argument("--all", action="store_true")
    commands.add_parser("check")
    commands.add_parser("export").add_argument("--name")
    args = parser.parse_args()
    try:
        return run(args.workspace, args)
    except (ValueError, OSError, BadZipFile, ElementTree.ParseError, KeyError) as exc:
        parser.exit(1, f"错误　{exc}\n")
    except (EOFError, KeyboardInterrupt):
        parser.exit(130, "已退出，已录入的答案已保存\n")


if __name__ == "__main__":
    raise SystemExit(main())

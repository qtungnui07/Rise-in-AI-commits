"""Gán nhãn thủ công cho các comment AI trong data/interim.

Chạy: python src/annotate.py [-a <tên>]
Mỗi câu trả lời được lưu ngay; chạy lại script để làm tiếp.
"""
import argparse
import csv
import os
import pydoc
import random
import re
import sys
from datetime import datetime
from pathlib import Path

# Sửa nhãn ở đây. "nhãn": "ghi chú" (ghi chú chỉ hiển thị, không được lưu)
LABELS = {
    "AI_task_type": {
        "Implementation": "",
        "Enhancement": "includes bug fixing",
        "Testing": "",
        "Other/Indeterminate": "",
        "False Positive": "",
    },
    "AI_contribution_type": {
        "Implementation": "",
        "Support": 'includes "ChatGPT suggested this" and code completion',
        "Other/Indeterminate/Mention": "mentions AI but does not suggest AI contributed",
        "False Positive": "",
    },
}

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
SOURCE = DATA_DIR / "interim" / "latest_standardized_data.csv"
OUTPUT = DATA_DIR / "processed" / "commit_annotations_manual.csv"
# Cùng cột với commit_annotations.csv
FIELDS = ["position", "id", "dup_ids", "repo", "language", "file", "commit_url", "comment", *LABELS, "note", "annotated_at"]
CONTEXT = 15  # số dòng code hiển thị trước và sau comment

csv.field_size_limit(2**31 - 1)


def load_items():
    """Gộp các dòng có cùng khối code và comment, rồi xáo trộn với seed cố định."""
    groups = {}
    with SOURCE.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            comment = row["id"].split("::", 3)[3]
            groups.setdefault((row["repo"], row["file"], row["code_block"], comment), []).append(row)
    items = [{**rows[0], "comment": key[3], "dup_ids": "|".join(r["id"] for r in rows[1:])} for key, rows in groups.items()]
    random.Random(42).shuffle(items)
    for position, item in enumerate(items, 1):
        item["position"] = position
    return items


def output_path(annotator):
    return OUTPUT.with_name(f"commit_annotations_{annotator}.csv")


def load_done():
    if not OUTPUT.exists():
        return {}
    with OUTPUT.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        # Vd. "-a llm" trỏ tới file nhãn LLM, không phải file do script này tạo
        if reader.fieldnames != FIELDS:
            sys.exit(f"{OUTPUT} has different columns, so it was not made by this script. Use another name.")
        return {row["id"]: row for row in reader}


def save(done):
    # Ghi ra file tạm rồi thay thế, để không mất nhãn cũ nếu bị ngắt giữa chừng
    tmp = OUTPUT.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(done.values())
    os.replace(tmp, OUTPUT)


def has_current_labels(row):
    return all(row[column] in labels for column, labels in LABELS.items())


def parse_answer(text):
    """'1 2 ghi chú' -> nhãn và note; None nếu không hợp lệ."""
    parts = text.split(maxsplit=len(LABELS))
    if len(parts) < len(LABELS):
        return None
    answer = {"note": parts[len(LABELS)].strip() if len(parts) > len(LABELS) else ""}
    for (column, labels), part in zip(LABELS.items(), parts):
        if part not in map(str, range(1, len(labels) + 1)):
            return None
        answer[column] = list(labels)[int(part) - 1]
    return answer


def words(text):
    return set(re.findall(r"[^\W_]+", text.lower()))


def find_comment(item, lines):
    """Dòng khớp nhất với mẫu tìm kiếm trong id, sau đó với toàn bộ comment; None nếu khối code không chứa comment."""
    pattern, comment = words(item["id"].split("__")[1]), words(item["comment"])
    best = max(range(len(lines)), key=lambda i: (len(pattern & words(lines[i])), len(comment & words(lines[i]))))
    return best if pattern & words(lines[best]) else None


def show(item, previous, n_done, n_items):
    lines = item["code_block"].split("\\n")
    hit = find_comment(item, lines)
    print("\n" + "=" * 80)
    print(f"#{item['position']} | {n_done}/{n_items} done | {item['repo']} | {item['file']}")
    print(item["commit_url"] + "\n")
    if hit is None:
        print("(comment not found in this code block, showing its start)")
    center = CONTEXT if hit is None else hit
    for i in range(max(0, center - CONTEXT), min(len(lines), center + CONTEXT + 1)):
        print(f"{'>' if i == hit else ' '}{i + 1:5} {lines[i][:200]}")
    print(f"\nComment: {item['comment']}\n")
    for column, labels in LABELS.items():
        print(f"{column}:")
        for number, (label, hint) in enumerate(labels.items(), 1):
            print(f"  {number} {label}" + (f" ({hint})" if hint else ""))
    if previous:
        print("Saved:", " | ".join(previous[column] for column in [*LABELS, "note"]))


def main():
    done, items = load_done(), load_items()
    index = {item["id"]: i for i, item in enumerate(items)}
    outdated = sum(not has_current_labels(row) for row in done.values())
    if outdated:
        print(f"{outdated} saved items use labels that are no longer in LABELS. They will be shown again.")

    def next_todo(start):
        return next((i for i in range(start, len(items)) if items[i]["id"] not in done or not has_current_labels(done[items[i]["id"]])), None)

    history = [index[id_] for id_ in done if id_ in index]
    current = next_todo(0)
    while current is not None:
        item = items[current]
        show(item, done.get(item["id"]), len(done), len(items))
        while True:
            text = input("<task> <contribution> [note] | s skip | b back | jump <position/latest> | f full code | q quit: ").strip()
            if text == "q":
                return
            if text == "f":
                pydoc.pager(item["code_block"].replace("\\n", "\n"))
            elif text == "b" and history:
                current = history.pop()
                break
            elif text == "s":
                history.append(current)
                current = next_todo(current + 1)
                break
            elif text == "jump latest":  # mục chưa gán nhãn đầu tiên sau mục đã gán nhãn xa nhất
                history.append(current)
                current = next_todo(max((index.get(id_, -1) for id_ in done), default=-1) + 1)
                break
            elif (jump := re.fullmatch(r"jump\s+([0-9]+)", text)) and 1 <= int(jump[1]) <= len(items):
                history.append(current)
                current = int(jump[1]) - 1
                break
            elif answer := parse_answer(text):
                row = {**item, **answer, "annotated_at": datetime.now().isoformat(timespec="seconds")}
                done[item["id"]] = {field: row[field] for field in FIELDS}
                save(done)
                history.append(current)
                current = next_todo(current + 1)
                break
            else:
                print("Invalid input. Example: 1 2 optional note")
    print("No items left after this point. Run again to see skipped items.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-a", "--annotator", metavar="NAME", type=output_path, default="manual", help="save to commit_annotations_<NAME>.csv (default: %(default)s)")
    OUTPUT = parser.parse_args().annotator
    sys.stdout.reconfigure(errors="replace")  # console Windows không in được mọi ký tự
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()

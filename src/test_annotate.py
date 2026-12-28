"""Chạy: python src/test_annotate.py"""
import csv
import tempfile
from pathlib import Path
from unittest.mock import patch

import annotate

COLUMNS = ["id", "repo", "language", "commit_url", "file", "code_block"]


def run(*answers):
    with patch("builtins.input", side_effect=answers):
        annotate.main()
    return list(annotate.load_done().values())


with tempfile.TemporaryDirectory() as folder:
    annotate.SOURCE, annotate.OUTPUT = Path(folder, "in.csv"), Path(folder, "out.csv")
    with annotate.SOURCE.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for n, line in [(1, 5), (1, 6), (2, 5), (3, 5)]:  # hai dòng đầu là cùng một comment
            writer.writerow([f"python__by_gpt__{n}__x__{line}::1::1::made by gpt {n}", "r", "python", "", f"{n}.py", f"x = 1\\n# made by GPT {n}\\ny = 2"])

    items = annotate.load_items()
    assert len(items) == 3 and sum(bool(i["dup_ids"]) for i in items) == 1
    assert annotate.find_comment(items[0], ["x = 1", "# made by GPT", "y"]) == 1
    assert annotate.find_comment(items[0], ["x = 1"]) is None
    assert all(annotate.parse_answer(t) is None for t in ["", "1", "0 1", "6 1", "1 5", "a b", "12"])

    rows = run("9 9", "1 2 a, note", "q")
    assert [(r["AI_task_type"], r["AI_contribution_type"], r["note"]) for r in rows] == [("Implementation", "Support", "a, note")]
    # Chạy lại: b mở lại mục đã lưu và ghi đè, không tạo dòng trùng
    rows = run("b", "2 1", "s", "3 3")
    assert [r["AI_task_type"] for r in rows] == ["Enhancement", "Testing"] and rows[0]["id"] == items[0]["id"]
    # Đổi nhãn: mục dùng nhãn cũ được hỏi lại, nhãn cũ vẫn còn cho đến khi trả lời
    with patch.dict(annotate.LABELS, {"AI_task_type": {"Implementation": "", "Testing": ""}}):
        assert run("q")[0]["AI_task_type"] == "Enhancement"
        assert run("2 1", "q")[0]["AI_task_type"] == "Testing"

    # jump: vị trí sai bị từ chối; latest bỏ qua mục 1 chưa gán nhãn; mục đã lưu được ghi đè; b quay lại chỗ cũ
    annotate.OUTPUT = Path(folder, "jump.csv")
    rows = run("jump", "jump 0", "jump 4", "jump x", "jump 2", "1 1", "jump 1", "jump latest", "3 3")
    assert [r["id"] for r in rows] == [items[1]["id"], items[2]["id"]]
    assert run("jump 2", "2 1")[0]["AI_task_type"] == "Enhancement"
    assert run("jump 2", "b", "1 1")[-1]["id"] == items[0]["id"]

    assert annotate.output_path("an") == Path(folder, "commit_annotations_an.csv")
    # File có cột khác (vd. nhãn LLM) bị từ chối và giữ nguyên
    annotate.OUTPUT.write_text("id,model\n1,m\n", encoding="utf-8")
    try:
        run("1 1", "q")
        raise AssertionError("file with other columns was accepted")
    except SystemExit:
        assert annotate.OUTPUT.read_text(encoding="utf-8") == "id,model\n1,m\n"

print("OK")

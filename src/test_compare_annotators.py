"""Chạy: python src/test_compare_annotators.py"""
import contextlib
import io
import tempfile
from pathlib import Path

import annotate
import compare_annotators


def write(name, labels):
    annotate.OUTPUT = annotate.output_path(name)
    annotate.save({id_: {**dict.fromkeys(annotate.FIELDS, ""), "id": id_, "AI_task_type": task, "AI_contribution_type": "Support" if task == "Testing" else "Implementation"} for id_, task in labels.items()})


with tempfile.TemporaryDirectory() as folder:
    annotate.OUTPUT = Path(folder, "out.csv")
    # Khác thứ tự dòng; "e" chỉ có ở một người; "f" dùng nhãn cũ
    write("an", {"a": "Testing", "b": "Testing", "c": "Implementation", "d": "Implementation", "e": "Testing", "f": "Documentation"})
    write("binh", {"d": "Testing", "c": "Implementation", "b": "Testing", "a": "Testing", "f": "Testing"})
    with contextlib.redirect_stdout(io.StringIO()) as out:
        compare_annotators.main("an", "binh")
    assert "an 5, binh 5, both 4" in out.getvalue()
    # po = 3/4, pe = 1/2 -> kappa = 0.5
    assert "AI_task_type: agreement 75.0%, Cohen's kappa 0.50" in out.getvalue()

    try:
        compare_annotators.main("an", "missing")
        raise AssertionError("missing annotator was accepted")
    except SystemExit:
        pass

print("OK")

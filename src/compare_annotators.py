"""So sánh độ đồng thuận giữa hai người gán nhãn.

Chạy: python src/compare_annotators.py <tên 1> <tên 2>
"""
import argparse
import sys

import pandas as pd
from sklearn.metrics import cohen_kappa_score

import annotate


def load(name):
    annotate.OUTPUT = annotate.output_path(name)
    # Nhãn cũ (không còn trong LABELS) sẽ được annotate.py hỏi lại, nên không tính
    return {id_: row for id_, row in annotate.load_done().items() if annotate.has_current_labels(row)}


def main(name_a, name_b):
    a, b = load(name_a), load(name_b)
    shared = [id_ for id_ in a if id_ in b]
    print(f"Items with current labels: {name_a} {len(a)}, {name_b} {len(b)}, both {len(shared)}")
    if not shared:
        sys.exit("Nothing to compare.")
    for column in annotate.LABELS:
        x = pd.Series([a[id_][column] for id_ in shared], name=name_a)
        y = pd.Series([b[id_][column] for id_ in shared], name=name_b)
        print(f"\n{column}: agreement {(x == y).mean():.1%}, Cohen's kappa {cohen_kappa_score(x, y):.2f}")
        print(pd.crosstab(x, y).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs=2, metavar="NAME", help="reads commit_annotations_<NAME>.csv")
    main(*parser.parse_args().names)

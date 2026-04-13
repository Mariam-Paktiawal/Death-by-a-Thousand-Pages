#!/usr/bin/env python3
"""Validate student's submitted benchmark results."""

import csv
import os
import sys


def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <results-dir>", file=sys.stderr)
        sys.exit(1)

    results_dir = sys.argv[1]
    passed = True

    csv_path = os.path.join(results_dir, 'synthetic_results.csv')
    try:
        with open(csv_path) as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            if len(rows) < 3:
                print("FAIL: synthetic_results.csv must have at least 3 data rows.")
                passed = False
            else:
                print(f"{'Op':<30}", end="")
                for col in reader.fieldnames:
                    if col not in ('op', 'count'):
                        print(f"  {col:>14}", end="")
                print()
                print('-' * 100)

                ratios = []
                for row in rows:
                    print(f"{row['op']:<30}", end="")
                    for col in reader.fieldnames:
                        if col not in ('op', 'count'):
                            print(f"  {row[col]:>14}", end="")
                    print()

                    for col in reader.fieldnames:
                        if col.endswith('_ratio') and 'sabotaged' in col:
                            try:
                                ratios.append(float(row[col]))
                            except (ValueError, KeyError):
                                pass

                print()
                if not ratios:
                    print("FAIL: No sabotaged ratio columns found.")
                    passed = False
                else:
                    slower_count = sum(1 for r in ratios if r > 1.0)
                    avg_ratio = sum(ratios) / len(ratios)
                    if slower_count < len(ratios) / 2:
                        print(f"FAIL: Sabotaged kernel should be slower in most operations.")
                        print(f"      Only {slower_count}/{len(ratios)} ops show ratio > 1.0")
                        passed = False
                    elif avg_ratio <= 1.0:
                        print(f"FAIL: Average ratio {avg_ratio:.2f} should be > 1.0")
                        passed = False
                    else:
                        print(f"PASS: Synthetic results show sabotaged kernel is slower.")
                        print(f"      Slower in {slower_count}/{len(ratios)} ops, "
                              f"average ratio: {avg_ratio:.2f}")

    except FileNotFoundError:
        print(f"FAIL: File not found: {csv_path}")
        passed = False
    except Exception as e:
        print(f"FAIL: Error reading CSV: {e}")
        passed = False

    for fname in ['performance.png', 'memory.png']:
        path = os.path.join(results_dir, fname)
        if not os.path.isfile(path):
            print(f"FAIL: Missing {fname}")
            passed = False
        elif fname.endswith('.png'):
            with open(path, 'rb') as f:
                header = f.read(8)
            if header[:4] != b'\x89PNG':
                print(f"FAIL: {fname} is not a valid PNG.")
                passed = False
            else:
                print(f"PASS: {fname} exists and is a valid PNG")
        else:
            print(f"PASS: {fname} exists")

    for fname in ['fork_exec_comparison.csv', 'memory_probe_summary.csv']:
        path = os.path.join(results_dir, fname)
        if not os.path.isfile(path):
            print(f"FAIL: Missing {fname}")
            passed = False
        elif os.path.getsize(path) == 0:
            print(f"FAIL: {fname} is empty")
            passed = False
        else:
            print(f"PASS: {fname} exists ({os.path.getsize(path)} bytes)")

    analysis_path = os.path.join(results_dir, 'Analysis.md')
    if not os.path.isfile(analysis_path):
        print(f"FAIL: Missing Analysis.md")
        passed = False
    elif os.path.getsize(analysis_path) == 0:
        print(f"FAIL: Analysis.md is empty")
        passed = False
    else:
        print(f"PASS: Analysis.md exists ({os.path.getsize(analysis_path)} bytes)")

    print()
    if passed:
        print("PASS: All student results validated successfully.")
    else:
        print("FAIL: Some checks failed. See details above.")
        sys.exit(1)


if __name__ == '__main__':
    main()

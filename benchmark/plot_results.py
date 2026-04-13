#!/usr/bin/env python3
"""
plot_results.py: summarize Project 3 benchmark outputs.

Parses section-delimited output files produced by run_benchmark.sh
(one file per kernel) and generates comparison summaries and plots.

Each input file contains three sections separated by markers:
```
    === SYNTHETIC ===
    === FORK_EXEC ===
    === MEMORY_PROBE ===
```

Usage:
    python3 plot_results.py <stock.txt> <sabotaged.txt> <output_dir> [maple.txt]
"""

import csv
import io
import os
import sys


def parse_sections(path):
    sections = {}
    current = None
    lines = []
    with open(path) as f:
        for line in f:
            stripped = line.strip()
            if stripped in ("=== SYNTHETIC ===", "=== FORK_EXEC ===",
                            "=== MEMORY_PROBE ==="):
                if current:
                    sections[current] = "\n".join(lines)
                current = stripped.replace("=== ", "").replace(" ===", "")
                lines = []
            elif current:
                lines.append(line.rstrip())
    if current:
        sections[current] = "\n".join(lines)
    return sections


def parse_synthetic(text):
    data = {}
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        data[row["op"]] = {
            "count": int(row["count"]),
            "time_us": float(row["time_us"]),
        }
    return data


def parse_fork_exec(text):
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        return {"count": int(row["count"]), "time_us": float(row["time_us"])}
    return None


def parse_memory_probe(text):
    rows = {}
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        rows[row["phase"]] = {
            "kmalloc_32": int(row["kmalloc_32"]),
            "vm_area_struct": int(row["vm_area_struct"]),
            "maple_node": int(row["maple_node"]),
        }
    return rows


def write_synthetic_summary(all_data, labels, outdir):
    ops = sorted(set().union(*(d.keys() for d in all_data.values())))
    path = os.path.join(outdir, "synthetic_results.csv")
    with open(path, "w") as f:
        header = "op,count"
        for label in labels:
            header += f",{label}_us"
        for label in labels:
            if label != labels[0]:
                header += f",{label}_ratio"
        f.write(header + "\n")

        for op in ops:
            base_time = all_data[labels[0]].get(op, {}).get("time_us", 0)
            count = all_data[labels[0]].get(op, {}).get("count", 0)
            row = f"{op},{count}"
            for label in labels:
                t = all_data[label].get(op, {}).get("time_us", 0)
                row += f",{t:.1f}"
            for label in labels:
                if label != labels[0]:
                    t = all_data[label].get(op, {}).get("time_us", 0)
                    ratio = t / base_time if base_time else float("inf")
                    row += f",{ratio:.2f}"
            f.write(row + "\n")
    return path


def write_fork_exec_summary(all_data, labels, outdir):
    path = os.path.join(outdir, "fork_exec_comparison.csv")
    with open(path, "w") as f:
        f.write("label,count,time_us,ratio\n")
        base_time = all_data[labels[0]]["time_us"] if labels[0] in all_data else 0
        for label in labels:
            d = all_data.get(label)
            if not d:
                continue
            ratio = d["time_us"] / base_time if base_time else float("inf")
            f.write(f"{label},{d['count']},{d['time_us']:.1f},{ratio:.2f}\n")
    return path


def write_memory_summary(all_data, labels, outdir):
    path = os.path.join(outdir, "memory_probe_summary.csv")
    with open(path, "w") as f:
        header = "metric"
        for label in labels:
            header += f",{label}_delta"
        for label in labels:
            if label != labels[0]:
                header += f",{label}_ratio"
        f.write(header + "\n")

        for metric in ("kmalloc_32", "vm_area_struct", "maple_node"):
            row = metric
            deltas = {}
            for label in labels:
                probe = all_data.get(label, {})
                base_val = probe.get("base", {}).get(metric, 0)
                peak_val = probe.get("peak", {}).get(metric, 0)
                delta = peak_val - base_val
                deltas[label] = delta
                row += f",{delta}"

            base_delta = deltas.get(labels[0], 0)
            for label in labels:
                if label != labels[0]:
                    d = deltas.get(label, 0)
                    if base_delta != 0:
                        ratio = d / base_delta
                    elif d != 0:
                        ratio = float("inf")
                    else:
                        ratio = 1.0
                    row += f",{ratio:.2f}"
            f.write(row + "\n")
    return path


NICE_OP = {
    "fork": "fork\n(200x)",
    "fork_with_10_large": "fork w/ 10x10 MB\nmaps (50x)",
    "mmap_4k": "mmap\n4 KB (2000x)",
    "munmap_4k": "munmap\n4 KB (2000x)",
    "mmap_10m": "mmap\n10 MB (20x)",
    "munmap_10m": "munmap\n10 MB (20x)",
}

LABEL_NAMES = {"stock": "5.15 Stock (RB-tree)",
               "sabotaged": "5.15 Sabotaged (hash)",
               "maple": "6.8 Stock (Maple Tree)"}
COLORS = {"stock": "#4363d8", "sabotaged": "#e6194b", "maple": "#3cb44b"}
FALLBACK = ["#4363d8", "#e6194b", "#3cb44b", "#f58231", "#911eb4"]


def _c(label, i=0):
    return COLORS.get(label, FALLBACK[i % len(FALLBACK)])


def _n(label):
    return LABEL_NAMES.get(label, label)


def plot_performance(synth_data, fork_data, labels, outdir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7),
                                    gridspec_kw={"width_ratios": [3, 2]})
    fig.suptitle("Performance", fontsize=15, fontweight="bold", y=0.98)

    ops = sorted(set().union(*(d.keys() for d in synth_data.values())))
    n_ops = len(ops)
    n_labels = len(labels)
    width = 0.75 / n_labels

    for i, label in enumerate(labels):
        vals = [max(synth_data[label].get(op, {}).get("time_us", 0), 0.5)
                for op in ops]
        positions = [x + (i - n_labels / 2 + 0.5) * width for x in range(n_ops)]
        ax1.bar(positions, vals, width, label=_n(label), color=_c(label, i))

    ax1.set_yscale("log")
    ax1.set_xticks(range(n_ops))
    ax1.set_xticklabels([NICE_OP.get(op, op) for op in ops], fontsize=8)
    ax1.set_ylabel("Time (microseconds, log scale)")
    ax1.set_title("Synthetic VMA Operations", fontsize=11)
    ax1.set_ylim(top=ax1.get_ylim()[1] * 5)
    ax1.legend(fontsize=8, loc="upper left")
    ax1.grid(True, axis="y", which="major", alpha=0.3)
    ax1.grid(True, axis="y", which="minor", alpha=0.1)

    base_fe = fork_data.get(labels[0], {}).get("time_us", 1)
    y_pos = list(range(len(labels)))
    fe_vals = [fork_data.get(l, {}).get("time_us", 0) for l in labels]

    bars = ax2.barh(y_pos, fe_vals, height=0.5,
                    color=[_c(l) for l in labels])
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([_n(l) for l in labels], fontsize=9)
    ax2.set_xlabel("Total time (microseconds)")
    ax2.set_title("fork+exec Loop (200 iterations)", fontsize=11)
    ax2.grid(True, axis="x", alpha=0.3)

    for bar, val in zip(bars, fe_vals):
        ratio = val / base_fe if base_fe else 0
        txt = f"{val / 1e6:.1f}s" if val >= 1e6 else f"{val / 1e3:.0f}ms"
        if ratio > 1.05:
            txt += f"  ({ratio:.0f}x)"
        ax2.text(bar.get_width() + max(fe_vals) * 0.01,
                 bar.get_y() + bar.get_height() / 2,
                 txt, va="center", fontsize=9, fontweight="bold")

    ax2.set_xlim(0, max(fe_vals) * 1.25)

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    path = os.path.join(outdir, "performance.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def plot_memory(mem_data, labels, outdir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 5),
                                    gridspec_kw={"width_ratios": [3, 2]})
    fig.suptitle("Memory Usage (Slab Growth After 200 x 10 MB Mappings)",
                 fontsize=15, fontweight="bold", y=0.98)

    y_pos = list(range(len(labels)))

    km_vals = []
    for label in labels:
        probe = mem_data.get(label, {})
        base_val = probe.get("base", {}).get("kmalloc_32", 0)
        peak_val = probe.get("peak", {}).get("kmalloc_32", 0)
        km_vals.append(peak_val - base_val)

    bars = ax1.barh(y_pos, km_vals, height=0.5,
                    color=[_c(l) for l in labels])
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels([_n(l) for l in labels], fontsize=9)
    ax1.set_xlabel("New slab objects allocated")
    ax1.set_title("kmalloc-32 (hash entry overhead)", fontsize=11)
    ax1.grid(True, axis="x", alpha=0.3)

    for bar, val in zip(bars, km_vals):
        ax1.text(max(bar.get_width(), max(km_vals) * 0.005) + max(km_vals) * 0.01,
                 bar.get_y() + bar.get_height() / 2,
                 f"{val:,}", va="center", fontsize=9, fontweight="bold")

    ax1.set_xlim(0, max(km_vals) * 1.18)

    vma_vals = []
    for label in labels:
        probe = mem_data.get(label, {})
        base_val = probe.get("base", {}).get("vm_area_struct", 0)
        peak_val = probe.get("peak", {}).get("vm_area_struct", 0)
        vma_vals.append(peak_val - base_val)

    bars = ax2.barh(y_pos, vma_vals, height=0.5,
                    color=[_c(l) for l in labels])
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels([_n(l) for l in labels], fontsize=9)
    ax2.set_xlabel("New slab objects allocated")
    ax2.set_title("vm_area_struct (same across all kernels)", fontsize=11)
    ax2.grid(True, axis="x", alpha=0.3)

    for bar, val in zip(bars, vma_vals):
        ax2.text(max(bar.get_width(), max(vma_vals) * 0.005) + max(vma_vals) * 0.01,
                 bar.get_y() + bar.get_height() / 2,
                 f"{val:,}", va="center", fontsize=9, fontweight="bold")

    if max(vma_vals) > 0:
        ax2.set_xlim(0, max(vma_vals) * 1.25)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    path = os.path.join(outdir, "memory.png")
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def main():
    if len(sys.argv) < 4:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(1)

    stock_path = sys.argv[1]
    sabotaged_path = sys.argv[2]
    outdir = sys.argv[3]
    maple_path = sys.argv[4] if len(sys.argv) > 4 else None

    os.makedirs(outdir, exist_ok=True)

    paths = {"stock": stock_path, "sabotaged": sabotaged_path}
    if maple_path:
        paths["maple"] = maple_path
    labels = list(paths.keys())

    synth_data = {}
    fork_data = {}
    mem_data = {}

    for label, path in paths.items():
        sections = parse_sections(path)
        if "SYNTHETIC" in sections:
            synth_data[label] = parse_synthetic(sections["SYNTHETIC"])
        if "FORK_EXEC" in sections:
            fork_data[label] = parse_fork_exec(sections["FORK_EXEC"])
        if "MEMORY_PROBE" in sections:
            mem_data[label] = parse_memory_probe(sections["MEMORY_PROBE"])

    if synth_data:
        csv_path = write_synthetic_summary(synth_data, labels, outdir)
        print(f"Summary written to {csv_path}")

    if fork_data:
        csv_path = write_fork_exec_summary(fork_data, labels, outdir)
        print(f"Summary written to {csv_path}")

    if mem_data:
        csv_path = write_memory_summary(mem_data, labels, outdir)
        print(f"Summary written to {csv_path}")

    if synth_data and fork_data:
        path = plot_performance(synth_data, fork_data, labels, outdir)
        if path:
            print(f"Plot written to {path}")

    if mem_data:
        path = plot_memory(mem_data, labels, outdir)
        if path:
            print(f"Plot written to {path}")


if __name__ == "__main__":
    main()

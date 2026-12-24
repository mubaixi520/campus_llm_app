import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parent.parent
REPORTS = BASE / "reports"


def load_json(name):
    path = REPORTS / name
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_logreg_key(key):
    parts = {}
    for item in key.split(","):
        k, v = item.split("=")
        parts[k] = float(v)
    return parts["lr"], parts["l2"]


def plot_logreg():
    data = load_json("logreg_convergence.json")
    histories = data["histories"]

    curves = {}
    for key, values in histories.items():
        lr, l2 = parse_logreg_key(key)
        curves[(lr, l2)] = values

    lr_values = sorted({key[0] for key in curves})
    l2_values = sorted({key[1] for key in curves})

    fig, axes = plt.subplots(len(l2_values), 1, figsize=(10, 11), sharex=True)
    if len(l2_values) == 1:
        axes = [axes]

    for ax, l2 in zip(axes, l2_values):
        for lr in lr_values:
            values = curves[(lr, l2)]
            ax.semilogy(range(1, len(values) + 1), values,
                        linewidth=1.4, label=f"lr={lr:g}")
        ax.set_title(f"L2 = {l2:g}", fontsize=11)
        ax.set_ylabel("Loss (log scale)")
        ax.grid(alpha=0.3)
        ax.legend(title="Learning rate", fontsize=8, title_fontsize=9)

    axes[-1].set_xlabel("Epoch")
    fig.suptitle("Logistic Regression Training Convergence", fontsize=14)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    out = REPORTS / "logreg_convergence.png"
    fig.savefig(out, dpi=160)
    plt.close(fig)
    print("saved", out)


def plot_kmeans():
    data = load_json("kmeans_convergence.json")
    histories = data["histories"]
    ks = sorted(histories, key=int)

    fig, ax = plt.subplots(figsize=(9, 5.5))
    for k in ks:
        values = histories[k]
        ax.plot(range(1, len(values) + 1), values,
                marker="o", markersize=3, linewidth=1.4, label=f"k={k}")

    ax.set_title("K-Means Convergence (Inertia per Iteration)", fontsize=13)
    ax.set_xlabel("Iteration")
    ax.set_ylabel("Inertia")
    ax.grid(alpha=0.3)
    ax.legend(title="Number of clusters")
    fig.tight_layout()
    out = REPORTS / "kmeans_convergence.png"
    fig.savefig(out, dpi=160)
    plt.close(fig)
    print("saved", out)


if __name__ == "__main__":
    plot_logreg()
    plot_kmeans()
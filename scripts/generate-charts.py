#!/usr/bin/env python3
"""Generate real performance and autoscaling charts from Locust & HPA CSV telemetry."""
import csv
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT_DIR = "docs/charts"
os.makedirs(OUT_DIR, exist_ok=True)


def load_locust_aggregated(csv_path):
    if not os.path.exists(csv_path):
        return None
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("Name") == "Aggregated":
                return {
                    "requests": int(float(row.get("Request Count", 0))),
                    "failures": int(float(row.get("Failure Count", 0))),
                    "rps": float(row.get("Requests/s", 0)),
                    "avg_ms": float(row.get("Average Response Time", 0)),
                    "median_ms": float(row.get("Median Response Time", 0)),
                    "p95_ms": float(row.get("95%", 0)),
                    "p99_ms": float(row.get("99%", 0)),
                }
    return None


def make_hpa_chart():
    path = "reports/hpa_telemetry.csv"
    if not os.path.exists(path):
        return
    xs, cpu, cur_rep, des_rep = [], [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            xs.append(int(row["elapsed_s"]))
            cpu.append(int(row["cpu_percent"]))
            cur_rep.append(int(row["current_replicas"]))
            des_rep.append(int(row["desired_replicas"]))
    if not xs:
        return

    fig, ax1 = plt.subplots(figsize=(9, 4.8))
    ax1.set_title("Kubernetes HPA Autoscaling — analytics-service Under Load", fontsize=12, fontweight="bold")
    ax1.set_xlabel("Elapsed Time (seconds)")
    ax1.set_ylabel("CPU Utilization (% of 100m request)", color="#0f56d9")
    l1, = ax1.plot(xs, cpu, color="#0f56d9", linewidth=2.2, marker="o", markersize=4, label="CPU Utilization (%)")
    ax1.axhline(45, color="#dc2626", linestyle="--", linewidth=1.2, label="HPA Target (45%)")
    ax1.tick_params(axis="y", labelcolor="#0f56d9")
    ax1.grid(alpha=0.25)

    ax2 = ax1.twinx()
    ax2.set_ylabel("Replica Count", color="#166534")
    l2, = ax2.step(xs, cur_rep, where="post", color="#166534", linewidth=2.4, label="Current Replicas")
    l3, = ax2.step(xs, des_rep, where="post", color="#ea580c", linestyle=":", linewidth=1.8, label="Desired Replicas")
    ax2.set_ylim(0, max(max(cur_rep + des_rep, default=4), 4) + 0.6)
    ax2.set_yticks(range(0, max(max(cur_rep + des_rep, default=4), 4) + 1))
    ax2.tick_params(axis="y", labelcolor="#166534")

    lines = [l1, l2, l3]
    labels = [l.get_label() for l in lines]
    ax1.legend(lines + [ax1.lines[1]], labels + ["HPA Target (45%)"], loc="upper left", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "hpa_autoscaling.png"), dpi=160)
    plt.close(fig)


def make_comparison_chart():
    normal = load_locust_aggregated("reports/locust_normal_stats.csv")
    before = load_locust_aggregated("reports/locust_heavy_before_hpa_stats.csv")
    after = load_locust_aggregated("reports/locust_heavy_after_hpa_stats.csv")
    if not (normal and before and after):
        return

    labels = ["Normal\n(5 users, 1 pod)", "Heavy BEFORE HPA\n(25 users, 1 pod)", "Heavy AFTER HPA\n(25 users, scaled)"]
    avg_vals = [normal["avg_ms"], before["avg_ms"], after["avg_ms"]]
    p95_vals = [normal["p95_ms"], before["p95_ms"], after["p95_ms"]]
    rps_vals = [normal["rps"], before["rps"], after["rps"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.6))
    x = range(len(labels))
    w = 0.35

    b1 = ax1.bar([i - w / 2 for i in x], avg_vals, width=w, color="#0f56d9", label="Avg Latency (ms)")
    b2 = ax1.bar([i + w / 2 for i in x], p95_vals, width=w, color="#f59e0b", label="p95 Latency (ms)")
    ax1.set_title("Response Time Comparison (ms)", fontweight="bold")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(labels, fontsize=8.5)
    ax1.set_ylabel("Milliseconds (lower is better)")
    ax1.legend(fontsize=8.5)
    ax1.grid(axis="y", alpha=0.25)
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width() / 2, h + 1, f"{h:.0f}", ha="center", va="bottom", fontsize=7.5)

    b3 = ax2.bar(list(x), rps_vals, width=0.5, color=["#64748b", "#dc2626", "#16a34a"])
    ax2.set_title("Throughput Comparison (req/s)", fontweight="bold")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels(labels, fontsize=8.5)
    ax2.set_ylabel("Requests / second (higher is better)")
    ax2.grid(axis="y", alpha=0.25)
    for bar in b3:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.3, f"{h:.1f}", ha="center", va="bottom", fontsize=8.5)

    fig.suptitle("TaskPulse Performance Evaluation — Before vs After Horizontal Scaling", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "performance_comparison.png"), dpi=160)
    plt.close(fig)


def make_rollout_chart():
    path = "reports/rolling_update_probes.csv"
    if not os.path.exists(path):
        return
    t0 = None
    xs, ok, v2 = [], [], []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ts = float(row["timestamp"])
            if t0 is None:
                t0 = ts
            xs.append(ts - t0)
            code = row["http_code"]
            ok.append(1 if code in ("200", "401") else 0)
            v2.append(2 if row["version_header"].startswith("2.") else 1)
    if not xs:
        return

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 4.6), sharex=True)
    ax1.set_title("Zero-Downtime Rolling Update (v1.0.0 → v2.0.0)", fontweight="bold")
    ax1.scatter(xs, ok, c=["#16a34a" if o else "#dc2626" for o in ok], s=18)
    ax1.set_yticks([0, 1])
    ax1.set_yticklabels(["Error", "Healthy\n(200/401)"])
    ax1.set_ylim(-0.2, 1.3)
    ax1.grid(alpha=0.25)

    ax2.step(xs, v2, where="post", color="#0f56d9", linewidth=2.2)
    ax2.set_yticks([1, 2])
    ax2.set_yticklabels(["v1.0.0", "v2.0.0"])
    ax2.set_ylim(0.7, 2.3)
    ax2.set_xlabel("Elapsed Time (seconds)")
    ax2.set_ylabel("Served Version")
    ax2.grid(alpha=0.25)

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "rolling_update.png"), dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    make_hpa_chart()
    make_comparison_chart()
    make_rollout_chart()
    print("Charts generated in", OUT_DIR)

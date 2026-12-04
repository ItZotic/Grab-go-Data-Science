"""Grab&Go data science pipeline.

Real data  -> shape of lunch demand, day-to-day variability, customer-side cancellation rate.
Assumptions -> campus volume (DAILY_LUNCH_ORDERS), number of stalls, cap, cook-ahead buffer.
Every assumption is a parameter below and is printed in the summary.
Run:  python run_analysis.py            (live Hugging Face API)
      python run_analysis.py --csv outputs/grabgo_transformed_orders.csv   (offline)
"""
import os, sys
from collections import deque
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

# ---------------- ASSUMPTIONS ----------------
SLOT_CAP = 20                 # orders per stall per 10-min slot (Grab&Go admin default)
N_STALLS = 4                  # stalls in the modelled canteen
DAILY_LUNCH_ORDERS = 1200     # ASSUMED lunch orders/day for the whole canteen (replace with your own estimate)
SENSITIVITY = [400, 800, 1200, 1600]
COOK_BUFFER = 0.25            # blind batch = expected demand x (1 + buffer)
PREORDER_BUFFER = 0.05        # Grab&Go prep = confirmed pre-orders x (1 + buffer)
N_SIM_DAYS = 300
SEED = 42
CUSTOMER_SIDE = ["Customer changed mind", "Customer unreachable at delivery"]

os.makedirs("outputs", exist_ok=True)
sns.set_theme(style="whitegrid")
rng = np.random.default_rng(SEED)

# ---------------- LOAD ----------------
if "--csv" in sys.argv:
    df = pd.read_csv(sys.argv[sys.argv.index("--csv") + 1], parse_dates=["pickup_time"])
else:
    from api_connector import GrabGoAPIConnector
    df, summary = GrabGoAPIConnector().build_grabgo_dataset(per_stall_slot_cap=SLOT_CAP)
    df.to_csv("outputs/grabgo_transformed_orders.csv", index=False)

df["order_date"] = df["pickup_time"].dt.date
df["hour"] = df["pickup_time"].dt.hour
df["slot_label"] = df["pickup_time"].dt.floor("10min").dt.strftime("%H:%M")
lunch = df[(df["hour"] >= 11) & (df["hour"] < 14)].copy()
slots = [f"{h:02d}:{m:02d}" for h in (11, 12, 13) for m in range(0, 60, 10)]

# ---------------- REAL-DATA FACTS ----------------
n_days = df["order_date"].nunique()
daily = lunch.groupby("order_date").size().reindex(df["order_date"].unique(), fill_value=0)
day_factor = (daily / daily.mean()).to_numpy()                 # real day-to-day variability
shape = lunch.groupby("slot_label").size().reindex(slots, fill_value=0)
p = (shape / shape.sum()).to_numpy()                            # real share of lunch orders per slot
rush_share = shape[["12:00", "12:10", "12:20"]].sum() / shape.sum()
real_day_slot_max = lunch.groupby(["order_date", "slot_label"]).size().max()
cancel_all = (df["status"] == "cancelled").mean()
cust_side = df["cancellation_reason"].isin(CUSTOMER_SIDE).mean() if "cancellation_reason" in df else float("nan")

# ---------------- SIMULATION ----------------
def run_day(total_stall, cap):
    """One stall, one day: FIFO queue, at most `cap` served per slot."""
    arrivals = rng.multinomial(total_stall, p)
    q, delays, served, backlog = deque(), [], [], []
    t = 0
    while t < len(slots) or q:
        if t < len(slots) and arrivals[t]:
            q.append([t, int(arrivals[t])])
        room, s = cap, 0
        while room > 0 and q:
            take = min(room, q[0][1])
            delays.extend([t - q[0][0]] * take)
            q[0][1] -= take; room -= take; s += take
            if q[0][1] == 0:
                q.popleft()
        served.append(s); backlog.append(sum(c for _, c in q))
        t += 1
    return np.array(delays), np.array(served), np.array(backlog), arrivals

def scenario(daily_orders, cap=SLOT_CAP):
    res = dict(delays=[], arr=np.zeros(len(slots)), srv=np.zeros(len(slots)), peak_q=[])
    for _ in range(N_SIM_DAYS):
        total = rng.poisson(daily_orders * rng.choice(day_factor)) // N_STALLS
        d, s, b, a = run_day(total, cap)
        res["delays"].append(d); res["arr"] += a; res["peak_q"].append(b.max())
        res["srv"][:min(len(s), len(slots))] += s[:len(slots)]
    d = np.concatenate(res["delays"]) * 10
    return dict(
        daily=daily_orders, per_stall_peak=round(float((res["arr"] / N_SIM_DAYS).max()), 1),
        redirected_pct=round(100 * float((d > 0).mean()), 1),
        avg_shift_min=round(float(d.mean()), 1), p90_shift_min=float(np.percentile(d, 90)),
        max_shift_min=float(d.max()), avg_peak_queue=round(float(np.mean(res["peak_q"])), 1),
    ), res

main, main_res = scenario(DAILY_LUNCH_ORDERS)
sens = pd.DataFrame([scenario(x)[0] for x in SENSITIVITY])

# ---------------- CHART 1: demand vs capped slots (per stall, scaled scenario) ----------------
arr = main_res["arr"] / N_SIM_DAYS
srv = main_res["srv"] / N_SIM_DAYS
plt.figure(figsize=(10, 5))
plt.bar(slots, arr, color="#C0392B", alpha=0.45, label="Unscheduled walk-in demand (per stall)")
plt.bar(slots, srv[:len(slots)], color="#2E7D32", alpha=0.85, width=0.5, label="Grab&Go confirmed (capped)")
plt.axhline(SLOT_CAP, color="#333", ls="--", lw=1.2, label=f"Cap = {SLOT_CAP} per stall per slot")
plt.title(f"Figure 1: Per-Stall Demand vs. 10-Min Cap (scaled to {DAILY_LUNCH_ORDERS} lunch orders/day, {N_STALLS} stalls)", fontsize=11, fontweight="bold")
plt.xlabel("10-Minute Pickup Window"); plt.ylabel("Avg orders per stall per slot")
plt.xticks(rotation=45); plt.legend(); plt.tight_layout()
plt.savefig("outputs/chart1_slot_congestion_reduction.png", dpi=300); plt.close()

# ---------------- CHART 2: sensitivity of redirect rate to canteen volume ----------------
plt.figure(figsize=(8, 4.5))
plt.bar(sens["daily"].astype(str), sens["redirected_pct"], color="#E67E22")
for i, r in sens.iterrows():
    plt.text(i, r["redirected_pct"] + 0.5, f'avg shift {r["avg_shift_min"]} min', ha="center", fontsize=9)
plt.title("Figure 2: Orders Moved to a Later Slot by the Cap, by Assumed Daily Volume", fontsize=11, fontweight="bold")
plt.xlabel("Assumed lunch orders per day (whole canteen)"); plt.ylabel("% of orders redirected")
plt.tight_layout(); plt.savefig("outputs/chart2_cap_sensitivity.png", dpi=300); plt.close()

# ---------------- WASTE MODEL (blind batch vs pre-order prep) ----------------
expected = DAILY_LUNCH_ORDERS / N_STALLS
blind_batch = int(np.ceil(expected * (1 + COOK_BUFFER)))
demand = np.array([rng.poisson(DAILY_LUNCH_ORDERS * rng.choice(day_factor)) // N_STALLS for _ in range(N_SIM_DAYS)])
blind_left = np.maximum(blind_batch - demand, 0)
blind_short = np.maximum(demand - blind_batch, 0)
gg_left = np.ceil(demand * PREORDER_BUFFER)
waste = dict(blind_batch=blind_batch, blind_leftover=round(float(blind_left.mean()), 1),
             blind_unmet=round(float(blind_short.mean()), 1), gg_leftover=round(float(gg_left.mean()), 1))

plt.figure(figsize=(8, 4.5))
plt.bar(["Blind batch\n(cook ahead)", "Grab&Go\n(prep to pre-orders)"], [waste["blind_leftover"], waste["gg_leftover"]], color=["#C0392B", "#2E7D32"])
plt.title("Figure 3: Avg Leftover Servings per Stall per Day (modelled)", fontsize=11, fontweight="bold")
plt.ylabel("Leftover servings"); plt.tight_layout()
plt.savefig("outputs/chart3_waste_model.png", dpi=300); plt.close()

# ---------------- CHART 4: real data heatmap (stall = restaurant_id mod N_STALLS) ----------------
df["stall"] = "Stall " + (df["restaurant_id"] % N_STALLS + 1).astype(str)
hm = df.pivot_table(index="stall", columns="hour", values="order_timestamp", aggfunc="count", fill_value=0) / n_days
plt.figure(figsize=(10, 4))
sns.heatmap(hm, annot=True, fmt=".1f", cmap="YlOrRd")
plt.title("Figure 4: Avg Orders per Day by Hour and Stall (real data, 30 days)", fontsize=11, fontweight="bold")
plt.tight_layout(); plt.savefig("outputs/chart4_admin_stall_heatmap.png", dpi=300); plt.close()

# ---------------- SUMMARY ----------------
print("=== REAL DATA ===")
print(f"days in dataset: {n_days} | operating-hour orders: {len(df)} | lunch orders: {len(lunch)} (avg {len(lunch)/n_days:.1f}/day)")
print(f"max orders in ONE real 10-min slot on ONE day (all stalls): {real_day_slot_max}")
print(f"share of lunch orders in 12:00-12:30: {rush_share:.1%}")
print(f"all cancellations: {cancel_all:.2%} | customer-side cancellations: {cust_side:.2%}")
print("=== ASSUMPTIONS ===")
print(f"cap={SLOT_CAP}/stall/slot, stalls={N_STALLS}, daily lunch orders={DAILY_LUNCH_ORDERS}, cook buffer={COOK_BUFFER:.0%}, pre-order buffer={PREORDER_BUFFER:.0%}")
print("=== SIMULATION (main scenario) ===")
for k, v in main.items(): print(f"{k}: {v}")
print("=== SENSITIVITY ===")
print(sens.to_string(index=False))
print("=== WASTE MODEL ===")
for k, v in waste.items(): print(f"{k}: {v}")
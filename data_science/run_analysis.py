import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from api_connector import GrabGoAPIConnector

os.makedirs("outputs", exist_ok=True)
sns.set_theme(style="whitegrid")

SLOT_CAP = 20

# 1. Fetch and transform via reusable Hugging Face REST API connector
connector = GrabGoAPIConnector()
df, summary = connector.build_grabgo_dataset(per_stall_slot_cap=SLOT_CAP)
df.to_csv("outputs/grabgo_transformed_orders.csv", index=False)

# Filter midday lunch rush (11:00 AM - 2:00 PM)
lunch_df = df[(df["pickup_time"].dt.hour >= 11) & (df["pickup_time"].dt.hour < 14)].copy()

# --- CHART 1: Unscheduled Walk-In Spike vs. Grab&Go 10-Minute Capped Slots ---
slot_counts = lunch_df.groupby("slot_label").agg(
    unscheduled_demand=("slot_sequence", "count"),
    slotted_accepted=("slot_status", lambda s: (s == "CONFIRMED").sum()),
).reset_index()

peak_orders = int(slot_counts["unscheduled_demand"].max()) if not slot_counts.empty else 0
overload_ratio = round(peak_orders / SLOT_CAP, 2) if SLOT_CAP else 0

plt.figure(figsize=(10, 5))
plt.plot(
    slot_counts["slot_label"],
    slot_counts["unscheduled_demand"],
    marker="o",
    linewidth=2.5,
    color="#A61C1C",
    label="Unscheduled Walk-In Queue",
)
plt.bar(
    slot_counts["slot_label"],
    slot_counts["slotted_accepted"],
    alpha=0.8,
    color="#2E7D32",
    label="Grab&Go Capped 10-Min Slots",
)
plt.axhline(SLOT_CAP, color="#333333", linestyle="--", linewidth=1.2, label=f"Counter Capacity Limit ({SLOT_CAP}/slot)")
plt.title("Figure 1: Order Arrival Rate vs. Counter Capacity Limit (11:00 AM - 2:00 PM)", fontsize=13, fontweight="bold")
plt.xlabel("10-Minute Pickup Window")
plt.ylabel("Orders per 10-Minute Slot")
plt.xticks(rotation=45)
plt.legend()
plt.tight_layout()
plt.savefig("outputs/chart1_slot_congestion_reduction.png", dpi=300)
plt.close()

# --- CHART 2: Live Tray Inventory Depletion Curve (stall/stock.dart) ---
top_stall = lunch_df["name"].value_counts().idxmax()
stall_orders = lunch_df[lunch_df["name"] == top_stall].sort_values("pickup_time").copy()
initial_servings = 60
stall_orders["remaining_servings"] = np.maximum(initial_servings - np.arange(1, len(stall_orders) + 1), 0)

sold_out_rows = stall_orders[stall_orders["remaining_servings"] == 0]
sold_out_time = sold_out_rows["pickup_time"].iloc[0].strftime("%I:%M %p") if not sold_out_rows.empty else "Not Sold Out"

plt.figure(figsize=(10, 4.5))
plt.step(
    stall_orders["pickup_time"].dt.strftime("%H:%M"),
    stall_orders["remaining_servings"],
    where="post",
    linewidth=2.5,
    color="#E67E22",
)
plt.axhline(0, color="#A61C1C", linestyle="--", label="Sold Out (Live Tray Counter = 0)")
plt.title(f"Figure 2: Live Tray Inventory Depletion - {top_stall} (stall/stock.dart)", fontsize=13, fontweight="bold")
plt.xlabel("Order Time")
plt.ylabel("Remaining Servings")
tick_step = max(1, len(stall_orders) // 12)
plt.xticks(stall_orders["pickup_time"].dt.strftime("%H:%M")[::tick_step], rotation=45)
plt.legend()
plt.tight_layout()
plt.savefig("outputs/chart2_live_tray_depletion.png", dpi=300)
plt.close()

# --- CHART 3: Pay-at-Counter QR Claim vs. Expiry Breakdown (stall/verify.dart) ---
claim_summary = lunch_df.groupby(["slot_label", "claim_status"]).size().unstack(fill_value=0)
for col in ["CLAIMED", "EXPIRED_UNCLAIMED"]:
    if col not in claim_summary.columns:
        claim_summary[col] = 0
claim_summary = claim_summary[["CLAIMED", "EXPIRED_UNCLAIMED"]]

claim_summary.plot(kind="bar", stacked=True, figsize=(10, 5), color=["#2E7D32", "#C0392B"])
plt.title("Figure 3: Pay-at-Counter QR Claim vs. Expiry (stall/verify.dart)", fontsize=13, fontweight="bold")
plt.xlabel("10-Minute Pickup Window")
plt.ylabel("Number of Orders")
plt.xticks(rotation=45)
plt.legend(["Verified & Claimed", "Expired Unclaimed (Stock Recycled)"])
plt.tight_layout()
plt.savefig("outputs/chart3_qr_claim_expiry.png", dpi=300)
plt.close()

# --- CHART 4: Main Admin Hourly Load Heatmap (admin/reports.dart) ---
df["hour"] = df["pickup_time"].dt.hour
top_stalls = df["name"].value_counts().head(8).index
heatmap_data = df[df["name"].isin(top_stalls)].pivot_table(
    index="name", columns="hour", values="slot_sequence", aggfunc="count", fill_value=0
)

plt.figure(figsize=(10, 5))
sns.heatmap(heatmap_data, annot=True, fmt="d", cmap="YlOrRd")
plt.title("Figure 4: Main Admin Hourly Order Load Across Top Stalls (7 AM - 7 PM)", fontsize=13, fontweight="bold")
plt.xlabel("Hour of Day (24-Hour Format)")
plt.ylabel("Cafeteria Stall")
plt.tight_layout()
plt.savefig("outputs/chart4_admin_stall_heatmap.png", dpi=300)
plt.close()

print("=== Grab&Go Data Science Pipeline Summary ===")
for k, v in summary.items():
    print(f"- {k}: {v}")
print(f"- lunch_orders_count: {len(lunch_df)}")
print(f"- peak_10min_orders: {peak_orders} ({overload_ratio}x vs {SLOT_CAP}/slot cap)")
print(f"- top_stall_sold_out_time: {sold_out_time}")
print("Outputs saved to data_science/outputs/.")

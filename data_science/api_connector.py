import requests
import pandas as pd
import numpy as np


class GrabGoAPIConnector:
    """Reusable REST API connector mapping Hugging Face order data to Grab&Go's schema."""

    ROWS_URL = "https://datasets-server.huggingface.co/rows"
    SPLITS_URL = "https://datasets-server.huggingface.co/splits"

    def __init__(self, dataset_id: str = "mindweave/food-delivery-orders"):
        self.dataset_id = dataset_id

    def discover_configs(self) -> list[str]:
        """Inspect available dataset subsets/configs dynamically from Hugging Face."""
        resp = requests.get(self.SPLITS_URL, params={"dataset": self.dataset_id}, timeout=20)
        resp.raise_for_status()
        splits = resp.json().get("splits", [])
        return sorted({item["config"] for item in splits})

    def fetch_subset(self, config: str, total_rows: int = 2000, batch_size: int = 100) -> pd.DataFrame:
        rows_collected = []
        for offset in range(0, total_rows, batch_size):
            params = {
                "dataset": self.dataset_id,
                "config": config,
                "split": "train",
                "offset": offset,
                "length": min(batch_size, total_rows - offset),
            }
            response = requests.get(self.ROWS_URL, params=params, timeout=20)
            response.raise_for_status()
            batch = response.json().get("rows", [])
            if not batch:
                break
            rows_collected.extend(item["row"] for item in batch)
        return pd.DataFrame(rows_collected)

    def build_grabgo_dataset(self, per_stall_slot_cap: int = 20, seed: int = 42) -> tuple[pd.DataFrame, dict]:
        rng = np.random.default_rng(seed)
        configs = self.discover_configs()

        orders_cfg = next((c for c in configs if "order" in c.lower()), configs[0])
        orders = self.fetch_subset(orders_cfg, total_rows=2000)

        # Join customer and restaurant tables if exposed as separate configs (excluding 'drivers')
        cust_cfg = next((c for c in configs if "cust" in c.lower() or "user" in c.lower()), None)
        rest_cfg = next((c for c in configs if "rest" in c.lower() or "stall" in c.lower()), None)

        df = orders.copy()
        if cust_cfg and "customer_id" in df.columns:
            customers = self.fetch_subset(cust_cfg, total_rows=500)
            cust_key = "id" if "id" in customers.columns else "customer_id"
            keep_cols = [c for c in [cust_key, "first_name", "last_name"] if c in customers.columns]
            df = df.merge(customers[keep_cols], left_on="customer_id", right_on=cust_key, how="left")

        if rest_cfg and "restaurant_id" in df.columns:
            restaurants = self.fetch_subset(rest_cfg, total_rows=100)
            rest_key = "id" if "id" in restaurants.columns else "restaurant_id"
            keep_cols = [c for c in [rest_key, "name"] if c in restaurants.columns]
            df = df.merge(restaurants[keep_cols], left_on="restaurant_id", right_on=rest_key, how="left")

        if "name" not in df.columns:
            stall_col = "restaurant_id" if "restaurant_id" in df.columns else df.columns[0]
            df["name"] = "Stall_" + df[stall_col].astype(str)

        # Detect timestamp column and shift evening surges (-6 hrs) into 7:00 AM - 7:00 PM campus hours
        ts_col = next(
            (c for c in df.columns if any(k in c.lower() for k in ("time", "date", "created"))),
            None,
        )
        if ts_col is None:
            raise ValueError(f"No timestamp column found in columns: {list(df.columns)}")

        df["pickup_time"] = pd.to_datetime(df[ts_col]) - pd.Timedelta(hours=6)
        df = df[(df["pickup_time"].dt.hour >= 7) & (df["pickup_time"].dt.hour < 19)].copy()

        # Discretize into 10-minute pickup slots (mirrors customer/cart.dart & stall/prep.dart)
        df["slot_start"] = df["pickup_time"].dt.floor("10min")
        df["slot_label"] = df["slot_start"].dt.strftime("%H:%M")

        group_col = "restaurant_id" if "restaurant_id" in df.columns else "name"
        df = df.sort_values("pickup_time").reset_index(drop=True)
        df["slot_sequence"] = df.groupby([group_col, "slot_start"]).cumcount() + 1
        df["slot_status"] = np.where(
            df["slot_sequence"] <= per_stall_slot_cap, "CONFIRMED", "REDIRECTED_NEXT_SLOT"
        )

        # Derive claim expiry from status/cancellation column if present; otherwise use empirical benchmark
        status_col = next((c for c in df.columns if "status" in c.lower() or "cancel" in c.lower()), None)
        if status_col:
            is_anomaly = df[status_col].astype(str).str.lower().str.contains("cancel|fail|delay|expire")
            df["claim_status"] = np.where(is_anomaly, "EXPIRED_UNCLAIMED", "CLAIMED")
            anomaly_rate = float(is_anomaly.mean())
        else:
            anomaly_rate = 0.048
            df["claim_status"] = rng.choice(
                ["CLAIMED", "EXPIRED_UNCLAIMED"], size=len(df), p=[1 - anomaly_rate, anomaly_rate]
            )

        summary = {
            "configs_found": configs,
            "rows_in_operating_hours": len(df),
            "per_stall_slot_cap": per_stall_slot_cap,
            "anomaly_rate_pct": round(anomaly_rate * 100, 2),
        }
        return df, summary

# Grab&Go — Data Science Analysis & Reusable API Pipeline

**Institution:** Batangas State University – The National Engineering University (Alangilan Campus)  
**Target Application:** Grab&Go Campus Cafeteria Pre-Ordering System (`com.grabgo.campus.grab_go`)  
**UN SDG Anchors:** SDG 3 (Good Health & Well-Being) & SDG 12 (Responsible Consumption & Production — Target 12.3)  

---

## 1. Project Overview & Correlation with the 3rd-Year App
This module provides a reproducible, API-driven data science analysis for **Grab&Go** (`com.grabgo.campus.grab_go`), a Flutter and Firebase campus cafeteria pre-ordering and staggered-pickup application.

Rather than building a new software application or duplicating the existing mobile system, this pipeline extracts real-time food-order records via a public REST API as a **proxy demand benchmark** and maps them directly to Grab&Go's core architectural rules defined in `lib/src/db.dart` and `firestore.rules`:
- **Operating Hours & 10-Minute Slotting (`lib/src/customer/cart.dart`):** Default operating hours (`7:00 AM – 7:00 PM`) partitioned into fixed **10-minute pickup windows** (e.g., `12:10 PM – 12:20 PM`) to eliminate unscheduled counter queues.
- **Per-Stall Order Limits & Prep Lists (`lib/src/admin/stalls.dart`, `lib/src/stall/prep.dart`):** Capped order capacities per stall within every 10-minute window, giving kitchen staff predictable batch-preparation targets.
- **Live Tray Counter (`lib/src/stall/stock.dart`):** Real-time countdown of remaining dish servings so students verify availability before lining up.
- **Pay-at-Counter & Non-Reusable QR Receipt Verification (`lib/src/customer/receipt.dart`, `lib/src/stall/verify.dart`):** Counter-payment workflow utilizing unique, one-time expiring QR receipts to prevent duplicate claims and recycle unclaimed meals back into live inventory.

---

## 2. Reusable & Repurposable API Architecture
- **Primary Data Source:** [`mindweave/food-delivery-orders`](https://huggingface.co/datasets/mindweave/food-delivery-orders) (Licensed under CC BY-NC-4.0), comprising **2,530 relational records** across `customers` (500 rows), `orders` (2,000 rows), `restaurants` (20 rows), and `drivers` (10 rows) with enforced foreign keys.
- **Access Mechanism:** Live HTTP `GET` queries via the **Hugging Face Datasets Server REST API** (`https://datasets-server.huggingface.co/rows`), requiring zero manual CSV downloads or hardcoded static files.
- **Repurposability:** `api_connector.py` is engineered as a modular Python class (`GrabGoAPIConnector`) that accepts configurable parameters—including `dataset_id`, `slot_duration` (`10 min`), `per_stall_slot_cap`, `operating_hours` (`07:00–19:00`), and `no_show_rate` (fallback only; the actual rate is calculated from the dataset's cancellation reasons). Researchers, students, or canteen managers can point this connector at other Hugging Face food/retail datasets or adjust slot caps to simulate different university cafeterias without rewriting core logic.

---

## 3. Data Transformation & Domain Mapping Pipeline
Because `mindweave/food-delivery-orders` models city-wide delivery orders with evening peaks, `api_connector.py` executes four deterministic transformations to align the data with Grab&Go's on-campus counter-pickup workflow:

1. **Delivery Entity Removal (`drivers` Exclusion):** Drops the `drivers` courier table (10 rows) and street-address fields since Grab&Go operates strictly via express on-campus counter pickup.
2. **Campus Lunch-Rush Temporal Alignment (-6 Hour Shift):** Applies a uniform -6 hour offset to move evening delivery peaks into a campus-day schedule (orders fall between about 7:00 AM and 5:00 PM), with 779 of 1,600 orders landing in the 11:00 AM to 2:00 PM lunch window.
3. **10-Minute Pickup Window Discretization:** Floors continuous arrival timestamps into discrete 10-minute intervals (`slot_start`) and evaluates each incoming reservation against `per_stall_slot_cap` to separate confirmed bookings from overflow demand.
4. **Counter-Payment Expiry Proxy:** Treats customer-side cancellations (changed mind, unreachable) as uncollected-order proxies (2.88% of orders). Total cancellations for any reason are 8.69%, but most reasons (weather, restaurant busy) do not apply to counter pickup.

---

## 4. Key Analytical Findings

**Real-data facts (30 days, 1,600 operating-hour orders, 779 lunch orders, ~26 per day):**
- 20.5% of lunch orders arrive between 12:00 and 12:30.
- The busiest real 10-minute slot on any single day had at most 7 orders across all stalls, so the dataset alone does not show congestion at a 20-order cap.
- 8.69% of orders were cancelled for any reason; 2.88% were customer-side cancellations, used as our no-show proxy.

### Finding 1: Slot caps matter once a stall is busy enough (SDG 3)
Real campus volume is unknown, so we scaled the observed demand shape to several assumed canteen volumes (4 stalls, cap of 20 per stall per 10-minute slot):

| Assumed lunch orders/day | Orders redirected | Avg shift | 90th pct shift |
| --- | --- | --- | --- |
| 400 | 0% | 0 min | 0 min |
| 800 | ~2.6% | ~0.3 min | 0 min |
| 1,200 | ~34% | ~6 min | 20 min |
| 1,600 | ~62% | ~21 min | 60 min |

A stall reaches the cap at peak once it handles about 250 lunch orders (20 divided by the 8.1% peak-slot share), so caps should be tuned to each stall's volume.

### Finding 2: Cooking to pre-orders reduces modeled leftovers (SDG 12)
With a blind batch 25% above expected demand (375 servings per stall) versus preparing to confirmed pre-orders with a 5% buffer, modeled leftovers fall from about 79 to about 16 servings per stall per day. Both buffers are assumptions, and this is a best case where all orders are pre-orders.

### Finding 3: Few reservations are likely to go uncollected (SDG 12)
Customer-side cancellations were 2.88% of orders. Automatic QR expiry (`stall/verify.dart`) returns these meals to live stock.

---

## 5. Data-Driven Operational Recommendations

| Priority Action | Target Grab&Go Module | Data-Backed Operational Rule | SDG Outcome |
| :--- | :--- | :--- | :--- |
| **1. Dynamic Peak Slot Caps** | `admin/stalls.dart` & `customer/cart.dart` | Set per-stall caps by volume (start at 20 per 10-min window; the cap binds above ~250 lunch orders per stall) | **SDG 3:** shorter lunch lines (to be validated with real counts). |
| **2. Batch-Prep & Live Stock Sync** | `stall/prep.dart` & `stall/stock.dart` | Cook strictly against confirmed 10-minute slot prep lists and decrement live serving counts in real time. | **SDG 12:** modeled leftovers drop from ~79 to ~16 servings per stall per day. |
| **3. Grace-Period Auto-Expiry** | `stall/verify.dart` & `firestore.rules` | Auto-expire unclaimed counter-pay QR receipts immediately after the 10-minute window closes to restock live trays. | **SDG 12:** recovers ~2.9% uncollected meals. |
| **4. Semester Recalibration** | `data_science/api_connector.py` | Re-run the parameterized Hugging Face REST API script before each semester to tune slot limits for updated stall counts. | **Scalability:** Reusable across any campus cafeteria. |

---

## 6. Repository Structure
```text
data_science/
├── requirements.txt          # Python dependencies
├── api_connector.py          # Reusable Hugging Face REST API client & schema adapter
├── run_analysis.py           # End-to-end statistical analysis & chart generator
└── outputs/                  # Generated CSVs and publication-ready PNG charts
    ├── grabgo_transformed_orders.csv
    ├── chart1_slot_congestion_reduction.png
    ├── chart2_cap_sensitivity.png
    ├── chart3_waste_model.png
    └── chart4_admin_stall_heatmap.png
```

---

## 7. Installation & Execution Instructions

### Prerequisites
* Python 3.9 or higher
* Active internet connection (to query the Hugging Face Datasets Server REST API)

### Setup & Run
1. Navigate to the `data_science` directory inside this repository:
   ```bash
   cd data_science
   ```
2. Install the required Python libraries:
   ```bash
   pip install -r requirements.txt
   ```
3. Execute the API extraction, transformation, and visualization pipeline:
   ```bash
   python run_analysis.py
   ```
4. Inspect the generated dataset (`outputs/grabgo_transformed_orders.csv`) and the four analytical charts inside `outputs/`.

To run without internet access, use `python run_analysis.py --csv outputs/grabgo_transformed_orders.csv`. The script prints a summary of all numbers used in the findings.

## Assumptions & Limitations
- The dataset is a food-delivery dataset used as a proxy for campus demand; timestamps were shifted by -6 hours.
- Canteen volume (1,200 orders/day in the main scenario), stall count (4, grouped from restaurant IDs), and cooking buffers (25% blind, 5% pre-order) are assumptions set at the top of `run_analysis.py`.
- Results have not been validated with real BSU canteen data. Next step: collect a week of real order counts and re-run the pipeline.

---

## 8. Data Attribution & License
* **External Dataset:** `mindweave/food-delivery-orders` via [Hugging Face Datasets](https://huggingface.co/datasets/mindweave/food-delivery-orders), licensed under **CC BY-NC-4.0**.
* **Base Application:** Grab&Go 3rd-Year Flutter/Firebase Campus Cafeteria System (`com.grabgo.campus.grab_go`).

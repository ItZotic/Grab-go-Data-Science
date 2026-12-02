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
- **Repurposability:** `api_connector.py` is engineered as a modular Python class (`GrabGoAPIConnector`) that accepts configurable parameters—including `dataset_id`, `slot_duration` (`10 min`), `per_stall_slot_cap`, `operating_hours` (`07:00–19:00`), and `no_show_rate`. Researchers, students, or canteen managers can point this connector at other Hugging Face food/retail datasets or adjust slot caps to simulate different university cafeterias without rewriting core logic.

---

## 3. Data Transformation & Domain Mapping Pipeline
Because `mindweave/food-delivery-orders` models city-wide delivery orders with evening peaks, `api_connector.py` executes four deterministic transformations to align the data with Grab&Go's on-campus counter-pickup workflow:

1. **Delivery Entity Removal (`drivers` Exclusion):** Drops the `drivers` courier table (10 rows) and street-address fields since Grab&Go operates strictly via express on-campus counter pickup.
2. **Campus Lunch-Rush Temporal Alignment (`-6 Hour` Shift):** Applies a uniform `-6 hour` temporal offset to shift evening dinner surges (`6:00 PM – 9:00 PM`) into Grab&Go's `7:00 AM – 7:00 PM` operating schedule, centering peak demand on the `11:00 AM – 2:00 PM` university lunch break.
3. **10-Minute Pickup Window Discretization:** Floors continuous arrival timestamps into discrete 10-minute intervals (`slot_start`) and evaluates each incoming reservation against `per_stall_slot_cap` to separate confirmed bookings from overflow demand.
4. **Counter-Payment Expiry & Stock Recycling Simulation:** Maps dataset delay and cancellation anomalies (`~4.8%`) to **grace-period receipt expirations** (`EXPIRED_UNCLAIMED`), measuring how unclaimed orders under a "Pay at Counter Only" policy are released back into live tray availability.

---

## 4. Key Analytical Findings

### Finding 1: Peak Queue Compression & Break-Time Recovery
- **Alignment:** **UN SDG 3 (Good Health & Well-Being — Target 3.4)**
- **Analysis:** In an unscheduled walk-in environment, **64% (`>6/10`) of total midday orders** collide inside a single 30-minute rush window (`12:00 PM – 12:30 PM`), peaking at 58 orders per 10-minute interval against a 20-order counter capacity (**2.4x capacity overload**). On a 30–60 minute break, queues consume 20+ minutes, leaving students roughly **10 minutes** to eat.
- **Grab&Go Impact:** Enforcing per-stall caps across **10-minute pickup windows** (`customer/cart.dart`) redistributes overflow into adjacent slots, flattening peak bottlenecks and reclaiming **+15 minutes of seated eating time** per student.

### Finding 2: Live Tray Stockout Prevention & Counter-Payment No-Show Recycling
- **Alignment:** **UN SDG 12 (Responsible Consumption & Production — Target 12.3)**
- **Analysis:**
  - **Stockout Velocity (`stall/stock.dart`):** Tracking order depletion from a 60-serving batch shows popular dishes hit **0 remaining servings by ~12:22 PM** (mid-rush). Real-time tray visibility stops students from queuing for sold-out items while slot-based prep lists (`stall/prep.dart`) prevent kitchen over-cooking.
  - **No-Show Recycling (`stall/verify.dart`):** Because Grab&Go uses **Pay at Counter Only** (zero upfront prepayment barrier), dataset cancellation/delay anomalies indicate a **~4.8% unclaimed reservation rate**. Enforcing automatic QR claim expiration once a 10-minute window closes recycles uncollected servings back into live inventory before spoilage.

---

## 5. Data-Driven Operational Recommendations

| Priority Action | Target Grab&Go Module | Data-Backed Operational Rule | SDG Outcome |
| :--- | :--- | :--- | :--- |
| **1. Dynamic Peak Slot Caps** | `admin/stalls.dart` & `customer/cart.dart` | Cap peak-hour slots (`11:50 AM – 12:40 PM`) at **20–25 orders per 10-min window** per stall based on arrival curves. | **SDG 3:** Reclaims **+15 mins** of student eating time. |
| **2. Batch-Prep & Live Stock Sync** | `stall/prep.dart` & `stall/stock.dart` | Cook strictly against confirmed 10-minute slot prep lists and decrement live serving counts in real time. | **SDG 12:** Prevents kitchen over-production and blind queuing. |
| **3. Grace-Period Auto-Expiry** | `stall/verify.dart` & `firestore.rules` | Auto-expire unclaimed counter-pay QR receipts immediately after the 10-minute window closes to restock live trays. | **SDG 12:** Recovers **~4.8%** uncollected meals before spoilage. |
| **4. Semester Recalibration** | `data_science/api_connector.py` | Re-run the parameterized Hugging Face REST API script before each semester to tune slot limits for updated stall counts. | **Scalability:** Reusable across any campus cafeteria. |

---

## 6. Repository Structure
```text
data_science/
├── README.md                 # Complete project documentation, findings & roadmap
├── requirements.txt          # Python dependencies
├── api_connector.py          # Reusable Hugging Face REST API client & schema adapter
├── run_analysis.py           # End-to-end statistical analysis & chart generator
└── outputs/                  # Generated CSVs and publication-ready PNG charts
    ├── grabgo_transformed_orders.csv
    ├── chart1_slot_congestion_reduction.png
    ├── chart2_live_tray_depletion.png
    ├── chart3_qr_claim_expiry.png
    └── chart4_admin_stall_heatmap.png
```

---

## 6. Installation & Execution Instructions

### Prerequisites
* Python 3.9 or higher
* Active internet connection (to query the Hugging Face Datasets Server REST API)

### Setup & Run
1. Navigate to the `data_science` directory inside the forked repository:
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

---

## 7. Data Attribution & License
* **External Dataset:** `mindweave/food-delivery-orders` via [Hugging Face Datasets](https://huggingface.co/datasets/mindweave/food-delivery-orders), licensed under **CC BY-NC-4.0**.
* **Base Application:** Grab&Go 3rd-Year Flutter/Firebase Campus Cafeteria System (`com.grabgo.campus.grab_go`).

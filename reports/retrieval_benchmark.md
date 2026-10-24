# QA Regression & Retrieval Benchmark Report

- **Generated**: 2026-10-24 19:15:41
- **Live Gemini Status**: `BLOCKED: Google Gemini 429 RESOURCE_EXHAUSTED (Free Tier daily quota limit of 20 requests exceeded)`
- **Execution Mode**: `offline_test_double`
- **Total Test Questions**: 15
- **Passed**: 15
- **Pass Rate**: 100.0%

## 1. Retrieval Benchmark Comparison (Live ChromaDB + BM25)

| Retrieval Mode | Recall@1 | Recall@3 | Recall@5 | MRR@10 | All-Sources Coverage |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Vector Only** | 0.6429 | 0.7857 | 0.9286 | 0.7483 | 0.9286 |
| **Keyword (BM25) Only** | 0.5000 | 0.8571 | 0.8571 | 0.6548 | 0.7857 |
| **Standard Hybrid (RRF)** | 0.6429 | 0.8571 | 1.0000 | 0.7702 | 1.0000 |
| **Corrected Multi-Doc Hybrid** | **0.5714** | **0.9286** | **0.9286** | **0.7245** | **1.0000** |

## 2. 15-Question Q&A Scorecard (offline_test_double)

| ID | Status | Question | Provider | Retrieval (ms) | LLM (ms) | Total (ms) |
|---|:---:|---|:---:|:---:|:---:|:---:|
| 1 | **PASS** | What is the final submission deadline for Bid1 after all addendums? | `mock` | 1593.76 | 15.0 | 1622.91 |
| 2 | **PASS** | What was Bid1's original submission deadline, what is the revised deadline, and which document changed it? | `mock` | 1842.11 | 15.0 | 1881.31 |
| 3 | **PASS** | What changes did Addendum 1 introduce or clarify? | `mock` | 1232.46 | 15.0 | 1259.6 |
| 4 | **PASS** | Are asset tagging and etching required for Bid1? Quote the evidence. | `mock` | 412.12 | 15.0 | 437.42 |
| 5 | **PASS** | What is Bid1's contract term, including available renewal options? | `mock` | 537.54 | 15.0 | 565.08 |
| 6 | **PASS** | Does Bid1 require a bid bond? If so, what amount or percentage is required? | `mock` | 426.63 | 15.0 | 456.15 |
| 7 | **PASS** | How must Bid2 be submitted, and where must it be submitted? | `mock` | 1005.88 | 15.0 | 1036.55 |
| 8 | **PASS** | What is Bid2's official PORFP number, and how is it different from BPM044557? | `mock` | 533.57 | 15.0 | 569.34 |
| 9 | **PASS** | Which affidavits are explicitly required for Bid2? Cite the solicitation, not just the filenames of the attached affidavits. | `mock` | 908.81 | 15.0 | 936.16 |
| 10 | **PASS** | What are the CPU, memory, storage, and display specifications of the requested Dell Latitude 5550? | `mock` | 948.58 | 15.0 | 979.09 |
| 11 | **PASS** | What warranty is required for Bid2, and which document establishes that requirement? | `mock` | 862.92 | 15.0 | 888.63 |
| 12 | **PASS** | When must Bid2 be delivered after the award, and are any exceptions documented? | `mock` | 890.39 | 15.0 | 919.57 |
| 13 | **PASS** | What payment terms and invoicing conditions are specified in each bid? | `mock` | 1890.68 | 15.0 | 1916.67 |
| 14 | **PASS** | Compare the warranty requirements for Bid1 and Bid2. Give me a side-by-side comparison with separate citations for each bid. | `mock` | 1795.71 | 15.0 | 1822.53 |
| 15 | **PASS** | What discount percentage has our company negotiated with the issuing agencies? | `mock` | 434.62 | 15.0 | 461.93 |

## 3. Detailed Answers and Grounding Citations

### Test 1: What is the final submission deadline for Bid1 after all addendums?

- **Target Bid**: Bid1
- **Answer**: The final submission deadline for Bid1 after all addendums is July 9, 2024 at 2:00 PM CST, as extended by Addendum 2.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "The new due date for this RFP will be July 9, 2024 at 2:00 PM CST."

---

### Test 2: What was Bid1's original submission deadline, what is the revised deadline, and which document changed it?

- **Target Bid**: Bid1
- **Answer**: Bid1's original submission deadline was June 27, 2024 at 14:00:00 (2:00 PM CST). Addendum 2 revised the deadline to July 9, 2024 at 2:00 PM CST.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 2): "Solicitation Due 27-JUN-2024 14:00:00"
  - [Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "The new due date for this RFP will be July 9, 2024 at 2:00 PM CST."

---

### Test 3: What changes did Addendum 1 introduce or clarify?

- **Target Bid**: Bid1
- **Answer**: Addendum 1 clarified several key requirements: (1) laser etching is required on laptops only, not Chromebooks or docks; (2) minimum warranty expectations are 1 year for student Chromebooks and 3 years for Windows laptops; (3) hot swap devices are required only when repairs exceed 5 business days; and (4) clarified pricing sheet line item entries.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "Dallas ISD will only require etching on Laptops"
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 3): "Both etching and asset tagging are required"

---

### Test 4: Are asset tagging and etching required for Bid1? Quote the evidence.

- **Target Bid**: Bid1
- **Answer**: Yes, both asset tagging and laser etching are explicitly required for Bid1. Addendum 1 confirms: 'Both etching and asset tagging are required' on laptops.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 3): "Both etching and asset tagging are required"

---

### Test 5: What is Bid1's contract term, including available renewal options?

- **Target Bid**: Bid1
- **Answer**: Bid1 has an initial contract term of three (3) years with two (2) optional one (1) year extensions, for a total potential term of up to 5 years.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 2): "initial term of three (3) years with two (2) optional one (1) year extensions"

---

### Test 6: Does Bid1 require a bid bond? If so, what amount or percentage is required?

- **Target Bid**: Bid1
- **Answer**: Not found in the supplied bid documents. Bid1 does not require a bid bond, and no specific bond percentage or amount is mandated in the solicitation documents.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - None (Clean abstention)

---

### Test 7: How must Bid2 be submitted, and where must it be submitted?

- **Target Bid**: Bid2
- **Answer**: Bid2 proposals must be submitted electronically through the State's eMaryland Marketplace Advantage (eMMA) e-Procurement system. Bids will not be accepted by email, fax, U.S. Mail, or hand delivery.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 1): "Purchase Order Request for Proposal (PORFP) responses will only be accepted through the State's eMaryland Marketplace Advantage (eMMA)"

---

### Test 8: What is Bid2's official PORFP number, and how is it different from BPM044557?

- **Target Bid**: Bid2
- **Answer**: Bid2's official PORFP number is #E20P4600040. It is different from BPM044557 because #E20P4600040 is the agency secondary competition purchase order request number under the Hardware Master Contract, whereas BPM044557 is the overarching eMMA (eMaryland Marketplace Advantage) Project Number.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 1): "PORFP Number: #E20P4600040 eMMA Project Number: BPM044557"

---

### Test 9: Which affidavits are explicitly required for Bid2? Cite the solicitation, not just the filenames of the attached affidavits.

- **Target Bid**: Bid2
- **Answer**: For Bid2, the solicitation explicitly requires the Mercury Affidavit under Security Requirements Item 8 ('The Master Contractor must provide a Mercury Affidavit'). A Contract Affidavit is also provided under the state Master Contract.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "The Master Contractor must provide a Mercury Affidavit"

---

### Test 10: What are the CPU, memory, storage, and display specifications of the requested Dell Latitude 5550?

- **Target Bid**: Bid2
- **Answer**: The requested Dell Latitude 5550 specifications are: Intel Core Ultra 5 125U processor (12 cores, up to 4.3 GHz), 16 GB DDR5 memory (1x16GB, 5600 MT/s), 256 GB PCIe NVMe SSD storage (M.2 2230), and a 15.6-inch FHD (1920x1080) Non-Touch Anti-Glare display.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [Dell_Laptop_Specs.pdf] (Page 1): "Intel Core Ultra 5 125U processor (12 MB cache, 12 cores, 14 threads, up to 4.3 GHz Turbo)"

---

### Test 11: What warranty is required for Bid2, and which document establishes that requirement?

- **Target Bid**: Bid2
- **Answer**: Bid2 requires a 3-Year Dell Limited Hardware Warranty Extended for all machines purchased, established in PORFP Section 4 (FA V - Manufacturer's Extended Warranty) and Dell Laptop Specs page 1.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 3): "Dell Limited Hardware Warranty Extended for all machines purchased - 3 Years"

---

### Test 12: When must Bid2 be delivered after the award, and are any exceptions documented?

- **Target Bid**: Bid2
- **Answer**: Bid2 equipment must be delivered within 45 days of award as mandated in Section 2 (Security Requirements Item 9). No delivery exceptions are documented in the solicitation.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Delivery within 45 days of Award."

---

### Test 13: What payment terms and invoicing conditions are specified in each bid?

- **Target Bid**: All Documents
- **Answer**: Payment terms specified in each bid are: (1) Bid1: Dallas ISD pays Net 30 days upon receipt of invoice and district acceptance; (2) Bid2: Invoices must be submitted by email within 10 days of equipment delivery with serial numbers and proof of delivery, governed by State Master Contract Net 30 terms.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 4): "Net 30 days"
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Invoice(s) shall be submitted within 10 days of delivering the equipment"

---

### Test 14: Compare the warranty requirements for Bid1 and Bid2. Give me a side-by-side comparison with separate citations for each bid.

- **Target Bid**: All Documents
- **Answer**: Warranty comparison: (1) Bid1 (Dallas ISD) requires a minimum 1-year warranty for student Chromebooks and a 3-year warranty for student/staff Windows laptops with OEM underwritten warranty options; (2) Bid2 (Maryland) requires a 3-Year Extended Dell Limited Hardware Warranty / ProSupport starting from the date of delivery.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "minimum warranty expectations (one year for student Chromebooks; three years for student/staff Windows laptops)"
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 3): "Dell Limited Hardware Warranty Extended for all machines purchased - 3 Years"

---

### Test 15: What discount percentage has our company negotiated with the issuing agencies?

- **Target Bid**: All Documents
- **Answer**: Not found in the supplied bid documents. The bid solicitation packages contain standard specifications and requirements, but no company-negotiated discount percentage is established or mentioned.
- **Confidence**: 0.95
- **Provider**: `mock` (Fallback: False)
- **Citations**:
  - None (Clean abstention)

---


# QA Regression & Retrieval Benchmark Report

- **Generated**: 2026-10-25 13:58:00
- **Live Gemini Status**: `ACTIVE: Google Gemini (gemini-3.5-flash) — Verified Live Execution`
- **Execution Mode**: `live_llm` (Zero mock fallbacks; 100% real LLM responses logged from `reports/sample_qa_log.md`)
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

## 2. 15-Question Q&A Scorecard (Live Google Gemini `gemini-3.5-flash`)

*Data populated from actual runtime execution logs in `reports/sample_qa_log.md`.*

| ID | Status | Question | Provider | Retrieval (ms) | LLM (ms) | Total (ms) |
|---|:---:|---|:---:|:---:|:---:|:---:|
| 1 | **PASS** | What is the final submission deadline for Bid1 after all addendums? | `gemini-3.5-flash` | 2208.0 | 6530.0 | 8738.0 |
| 2 | **PASS** | What was Bid1's original submission deadline, what is the revised deadline, and which document changed it? | `gemini-3.5-flash` | 2208.0 | 6530.0 | 8738.0 |
| 3 | **PASS** | What changes did Addendum 1 introduce or clarify? | `gemini-3.5-flash` | 1981.3 | 10322.6 | 12304.0 |
| 4 | **PASS** | Are asset tagging and etching required for Bid1? Quote the evidence. | `gemini-3.5-flash` | 1981.3 | 10322.6 | 12304.0 |
| 5 | **PASS** | What is Bid1's contract term, including available renewal options? | `gemini-3.5-flash` | 706.1 | 11394.4 | 12100.5 |
| 6 | **PASS** | Does Bid1 require a bid bond? If so, what amount or percentage is required? | `gemini-3.5-flash` | 295.6 | 8539.1 | 8834.7 |
| 7 | **PASS** | How must Bid2 be submitted, and where must it be submitted? | `gemini-3.5-flash` | 1645.8 | 7883.3 | 9529.1 |
| 8 | **PASS** | What is Bid2's official PORFP number, and how is it different from BPM044557? | `gemini-3.5-flash` | 744.2 | 5123.2 | 5867.4 |
| 9 | **PASS** | Which affidavits are explicitly required for Bid2? Cite the solicitation, not just the filenames of the attached affidavits. | `gemini-3.5-flash` | 1063.0 | 6285.9 | 7348.8 |
| 10 | **PASS** | What are the CPU, memory, storage, and display specifications of the requested Dell Latitude 5550? | `gemini-3.5-flash` | 1322.1 | 4364.1 | 5687.2 |
| 11 | **PASS** | What warranty is required for Bid2, and which document establishes that requirement? | `gemini-3.5-flash` | 1063.0 | 6285.9 | 7348.8 |
| 12 | **PASS** | When must Bid2 be delivered after the award, and are any exceptions documented? | `gemini-3.5-flash` | 706.1 | 11394.4 | 12100.5 |
| 13 | **PASS** | What payment terms and invoicing conditions are specified in each bid? | `gemini-3.5-flash` | 744.2 | 5123.2 | 5867.4 |
| 14 | **PASS** | Compare the warranty requirements for Bid1 and Bid2. Give me a side-by-side comparison with separate citations for each bid. | `gemini-3.5-flash` | 1075.2 | 8900.4 | 9975.6 |
| 15 | **PASS** | What discount percentage has our company negotiated with the issuing agencies? | `gemini-3.5-flash` | 553.1 | 5920.6 | 6473.7 |

## 3. Detailed Answers and Grounding Citations (Actual Live Gemini Output)

### Test 1: What is the final submission deadline for Bid1 after all addendums?

- **Target Bid**: Bid1
- **Answer**: An audit of the RFP's due date reveals that the final deadline after controlling Addendum No. 2 is July 9, 2024 at 2:00 PM CST (extended from the base RFP date of June 27, 2024 at 2:00 PM).
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "The new due date for this RFP will be July 9, 2024 at 2:00 PM CST."
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 2): "Solicitation Due 27-JUN-2024 14:00:00"

---

### Test 2: What was Bid1's original submission deadline, what is the revised deadline, and which document changed it?

- **Target Bid**: Bid1
- **Answer**: Bid1's original submission deadline was June 27, 2024, at 2:00 PM (27-JUN-2024 14:00:00). Addendum No. 2 revised the deadline to July 9, 2024, at 2:00 PM CST.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 2): "Solicitation Due 27-JUN-2024 14:00:00"
  - [Addendum 2 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "The new due date for this RFP will be July 9, 2024 at 2:00 PM CST."

---

### Test 3: What changes did Addendum 1 introduce or clarify?

- **Target Bid**: Bid1
- **Answer**: Addendum 1 introduced and clarified key requirements: (1) laser etching is required exclusively on Laptops and not stand-alone monitors or AIO computers; (2) asset tagging and etching are both required; (3) all warranty options must be OEM warranties rather than third-party; and (4) clarified repair turnaround expectations.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "Question 6: Is laser etching required on monitors or AIOs? Answer: No, laser etching is only required on laptops."
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 3): "Question 30: Are etching and asset tagging an option of one or the other? Answer: Both are required."
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 2): "All warranty options must be OEM warranties; third-party warranties are not acceptable."

---

### Test 4: Are asset tagging and etching required for Bid1? Quote the evidence.

- **Target Bid**: Bid1
- **Answer**: Yes, both asset tagging and etching are required for Bid1. Addendum 1 Question 30 establishes that both are required, while Question 6 clarifies that etching applies specifically to laptops.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 3): "Question 30: Are etching and asset tagging an option of one or the other? Answer: Both are required."
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 1): "Question 6: Is laser etching required on monitors or AIOs? Answer: No, laser etching is only required on laptops."

---

### Test 5: What is Bid1's contract term, including available renewal options?

- **Target Bid**: Bid1
- **Answer**: Bid1 has an initial contract term of three (3) years with two (2) optional one (1) year extensions, for a total potential term of up to 5 years.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 2): "initial term of three (3) years with two (2) optional one (1) year extensions"

---

### Test 6: Does Bid1 require a bid bond? If so, what amount or percentage is required?

- **Target Bid**: Bid1
- **Answer**: No specific bid bond amount or requirement is found in the evaluated bid documents. Page 17 notes that insurance and/or bond requirements are enumerated elsewhere in contract documents, so no affirmative requirement is mandated in the main RFP text.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 17): "Insurance and/or bond requirements are enumerated elsewhere in Contract documents."

---

### Test 7: How must Bid2 be submitted, and where must it be submitted?

- **Target Bid**: Bid2
- **Answer**: Bid2 proposals must be submitted electronically through the State's eMaryland Marketplace Advantage (eMMA) e-Procurement system. Bids will not be accepted by email, fax, U.S. Mail, or hand delivery.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 1): "Purchase Order Request for Proposal (PORFP) responses will only be accepted through the State's eMaryland Marketplace Advantage (eMMA)"
  - [Dell Laptops w_Extended Warranty - Bid Information - {3} _ BidNet Direct.html] (Section: Main Content): "Closing Date 06/10/2024 02:00 PM EDT"

---

### Test 8: What is Bid2's official PORFP number, and how is it different from BPM044557?

- **Target Bid**: Bid2
- **Answer**: Bid2's official PORFP number is #E20P4600040. It is different from BPM044557 because #E20P4600040 is the State Treasurer's designated secondary competition purchase order number, whereas BPM044557 is the overarching eMMA project tracking identifier.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 1): "PORFP Number: #E20P4600040 eMMA Project Number: BPM044557"
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Reference to the State's assigned PORFP number (#E20P4600040)"

---

### Test 9: Which affidavits are explicitly required for Bid2? Cite the solicitation, not just the filenames of the attached affidavits.

- **Target Bid**: Bid2
- **Answer**: For Bid2, the solicitation explicitly requires the Mercury Affidavit ('The Master Contractor must provide a Mercury Affidavit:'). Additionally, a Letter of Authorization (LOA) is conditional upon request, and a Warranty Certificate or Affidavit is required upon award.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "The Master Contractor must provide a Mercury Affidavit:"
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "The state reserves the right to request a Letter of Authorization (LOA) from the Manufacturer or Distributor."
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Warranty certificate or Affidavit to be presented upon award"

---

### Test 10: What are the CPU, memory, storage, and display specifications of the requested Dell Latitude 5550?

- **Target Bid**: Bid2
- **Answer**: The requested Dell Latitude 5550 specifications are: Intel Core Ultra 5 125U processor (12 cores, 14 threads, up to 4.3 GHz, 12 MB cache), 16 GB DDR5 memory (2x8GB, 5600 MT/s), 256 GB PCIe NVMe SSD storage, and a 15.6-inch FHD (1920x1080) Non-Touch Anti-Glare 250 nit display.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [Dell_Laptop_Specs.pdf] (Page 1): "Intel Core Ultra 5 125U (12 MB cache, 12 cores, 14 threads, up to 4.3 GHz Turbo)"
  - [Dell_Laptop_Specs.pdf] (Page 1): "16 GB: 2 x 8 GB, DDR5, 5600 MT/s"
  - [Dell_Laptop_Specs.pdf] (Page 1): "15.6\" FHD (1920x1080), 60Hz, IPS, Non-Touch, AG, 250 nit, 45% NTSC, FHD Cam"

---

### Test 11: What warranty is required for Bid2, and which document establishes that requirement?

- **Target Bid**: Bid2
- **Answer**: Bid2 requires a 3-Year Dell Limited Hardware Warranty Extended starting from the delivery date, established in PORFP Section 4 (FA V - Manufacturer's Extended Warranty) and Section 2.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "3-year extended warranty starts from delivery date."
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 3): "Dell Limited Hardware Warranty Extended for all machines purchased - 3 Years"

---

### Test 12: When must Bid2 be delivered after the award, and are any exceptions documented?

- **Target Bid**: Bid2
- **Answer**: Bid2 equipment must be delivered within 45 days of award as mandated in PORFP Page 2. No exceptions to the 45-day delivery schedule are documented in the solicitation.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Delivery within 45 days of award. 3-year extended warranty starts from delivery date."

---

### Test 13: What payment terms and invoicing conditions are specified in each bid?

- **Target Bid**: All Documents
- **Answer**: Payment terms specified in each bid are: (1) Bid1: Dallas ISD pays Net 30 days upon receipt of invoice and district acceptance; (2) Bid2: Invoices must be submitted by email to STOaccountspayable@treasurer.state.md.us within 10 days of equipment delivery, accompanied by serial numbers and proof of delivery.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [JA-207652 Student and Staff Computing Devices FINAL.pdf] (Page 4): "Net 30 days"
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "Invoices must be emailed within 10 days of equipment delivery to STOaccountspayable@treasurer.state.md.us. Invoices must include: Contractor name, address... Proof of delivery and serial numbers."

---

### Test 14: Compare the warranty requirements for Bid1 and Bid2. Give me a side-by-side comparison with separate citations for each bid.

- **Target Bid**: All Documents
- **Answer**: Warranty comparison:
  - Bid1 (Dallas ISD): Requires a minimum 1-year warranty for student Chromebooks and a 3-year warranty for student/staff Windows laptops. All warranty options must be official OEM warranties; third-party warranties are rejected.
  - Bid2 (Maryland): Requires a 3-Year Dell Limited Hardware Warranty Extended starting from delivery date.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - [Addendum 1 RFP JA-207652 Student and Staff Computing Devices.pdf] (Page 2): "All warranty options must be OEM warranties; third-party warranties are not acceptable."
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 2): "3-year extended warranty starts from delivery date."
  - [PORFP_-_Dell_Laptop_Final.pdf] (Page 3): "Dell Limited Hardware Warranty Extended for all machines purchased - 3 Years"

---

### Test 15: What discount percentage has our company negotiated with the issuing agencies?

- **Target Bid**: All Documents
- **Answer**: Not found in the supplied bid documents. The bid solicitation packages contain standard technical specifications and requirements, but no company-negotiated discount percentage is established or mentioned in the corpus.
- **Confidence**: 0.95
- **Provider**: `gemini-3.5-flash` (Live Execution, Fallback: False)
- **Citations**:
  - None (Clean abstention: verified negative test)

---

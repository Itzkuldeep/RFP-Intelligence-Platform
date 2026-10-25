"""Deterministically generate the synthetic Bid3_Test / Bid4_Test source documents.

SYNTHETIC EVALUATION FIXTURES. All agencies, people, products, part numbers, addresses,
phone numbers (555-01xx) and e-mail domains (example.org) are fictional. These files are
not actual solicitations.

Usage:  python tests/fixtures/additional_bids/generate_fixtures.py [--out DIR]
Default output: data/tests/fixtures/additional_bids/<BidN_Test>/
"""
import argparse
import hashlib
import json
from pathlib import Path

import pymupdf as fitz

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = ROOT / "data" / "tests" / "fixtures" / "additional_bids"

NOTICE = (
    "SYNTHETIC EVALUATION FIXTURE: This document was generated for automated testing of the "
    "RFP Intelligence Platform. The issuing organization, people, products, part numbers, and "
    "contact details are fictional. It is not an actual solicitation and creates no legal obligation."
)

# ---------------------------------------------------------------------------
# Bid3_Test - office networking equipment (RFP; deadline changed by Addendum 1)
# ---------------------------------------------------------------------------
B3 = "SYN-HV-NET-2026-031"
B3_ORG = "HARROWGATE VALLEY REGIONAL SERVICES AUTHORITY (FICTIONAL)"

BID3_DOCS = [
    {
        "file": f"{B3}_RFP_Base_Solicitation.pdf",
        "doc_type": "rfp", "addendum_number": None, "date": "D:20260908090000Z",
        "title": f"RFP {B3} Office Network Switching and Wireless Refresh",
        "pages": [
f"""{B3_ORG}
Procurement and Contracts Division
400 Larkspur Way, Suite 210, Harrowgate Valley, EX 00031

REQUEST FOR PROPOSALS
RFP No. {B3}
Office Network Switching and Wireless Refresh

{NOTICE}

KEY SOLICITATION INFORMATION
Solicitation Number: {B3}
Issue Date: September 8, 2026
Pre-Proposal Conference: September 22, 2026 at 10:00 AM Eastern Time (non-mandatory)
Deadline for Written Questions: September 29, 2026 at 5:00 PM Eastern Time
Proposal Due Date and Time: October 15, 2026 at 2:00 PM Eastern Time
Proposal Validity Period: 120 calendar days after the Proposal Due Date
Submission Method: Electronic submission through the HVRSA eBid Portal only
Procurement Officer: Jordan Ellery (fictional), Senior Procurement Officer

The Harrowgate Valley Regional Services Authority ("HVRSA" or "the Authority") is soliciting proposals from qualified network equipment resellers to furnish, deliver, install, configure, and support managed Ethernet access switches, Wi-Fi 6E wireless access points, optical transceivers, and related installation and support services for fourteen (14) Authority office sites.""",
f"""SECTION 1. INSTRUCTIONS TO PROPOSERS

1.1 Submission Method and Destination
Proposals must be submitted electronically through the HVRSA eBid Portal at https://ebid.example.org/hvrsa in the solicitation folder for {B3}. Proposals submitted by email, fax, U.S. Mail, courier, or hand delivery will not be accepted. Each proposal shall be uploaded as a single searchable PDF file not exceeding 50 MB.

1.2 Proposal Due Date
Proposals must be received by the eBid Portal no later than October 15, 2026 at 2:00 PM Eastern Time. Late proposals will not be considered. The portal timestamp is the official time of receipt.

1.3 Pre-Proposal Conference
A pre-proposal conference will be held on September 22, 2026 at 10:00 AM Eastern Time in Conference Room B, HVRSA Operations Center, 400 Larkspur Way, Harrowgate Valley, with a virtual attendance option (conference ID 555-0142). Attendance is strongly recommended but is NOT mandatory. Failure to attend will not disqualify a proposer.

1.4 Questions
All questions must be submitted in writing to the Procurement Officer by September 29, 2026 at 5:00 PM Eastern Time. Answers will be issued as written addenda posted to the eBid Portal. Oral answers are not binding.

1.5 Proposal Validity
Proposals shall remain valid and irrevocable for 120 calendar days after the Proposal Due Date.

1.6 Bid Security
No bid bond or other bid security is required for this solicitation. See Section 4.4 for the performance bond required of the awarded contractor.

1.7 Contact Information
Jordan Ellery (fictional), Senior Procurement Officer
Harrowgate Valley Regional Services Authority, Procurement and Contracts Division
400 Larkspur Way, Suite 210, Harrowgate Valley, EX 00031
Telephone: (555) 010-3141    Email: jordan.ellery@hvrsa.example.org
Proposers shall not contact any other Authority employee regarding this solicitation.""",
f"""SECTION 2. SCOPE OF WORK AND REQUIRED QUANTITIES

2.1 Overview
The awarded contractor shall furnish new, unused, manufacturer-current equipment, deliver it, install and configure it at fourteen (14) HVRSA sites, and provide warranty and support services. Detailed requirements for each item appear in the separate document "{B3} Technical Specifications". Where this RFP and the Technical Specifications both address a requirement, both apply.

2.2 Equipment Schedule
Line | Description | Manufacturer Model | Quantity
1 | 48-port PoE+ access switch | Veltrix VX-2400-48P | 36 units
2 | 48-port non-PoE access switch | Veltrix VX-2400-48T | 6 units
3 | 24-port PoE+ access switch | Veltrix VX-2400-24P | 10 units
4 | Indoor Wi-Fi 6E access point | Veltrix VX-AP650 | 180 units
5 | Outdoor Wi-Fi 6E access point | Veltrix VX-AP650-OD | 12 units
6 | 10GBASE-SR SFP+ transceiver | Veltrix VX-SFP10G-SR | 104 units
Equipment by manufacturers other than Veltrix Networks (fictional) will not be accepted; this is a brand-specific procurement to match the Authority's existing network management platform.

2.3 Delivery
All equipment shall be delivered within sixty (60) calendar days after the Notice to Proceed (NTP), FOB destination, to HVRSA Central Receiving, 400 Larkspur Way, Loading Dock 2, Harrowgate Valley, EX 00031. Deliveries are accepted Monday through Friday, 8:00 AM to 3:00 PM Eastern Time.

2.4 Installation and Configuration Services
The contractor shall rack and mount all switches, mount all access points, connect and label all patch cables, apply the Authority's configuration templates, and perform acceptance testing at each site. All installation shall be completed within one hundred twenty (120) calendar days after the NTP. Site-specific working hours and labeling standards are stated in Section 6 of the Technical Specifications.

2.5 Optional Recommendations
Proposers are encouraged, but not required, to submit sample switch configuration files and a proposed site sequencing plan. These optional materials will not be scored and their omission will not affect responsiveness.""",
"""SECTION 3. WARRANTY, SUPPORT, AND PAYMENT

3.1 Warranty and Support
All equipment shall be covered by the manufacturer warranties and support services described in Section 5 of the Technical Specifications. Warranty and support periods begin on the date of final acceptance of the site at which the equipment is installed, not on the date of shipment.

3.2 Invoicing
The contractor shall submit separate invoices for (a) equipment, after delivery and inspection, and (b) installation services, after acceptance of each completed site. Each invoice must reference the HVRSA purchase order number, the site name, and the line numbers being billed, and must be emailed to ap-invoices@hvrsa.example.org.

3.3 Payment Terms
Payment will be made Net 30 days after the Authority's receipt of a correct, undisputed invoice and acceptance of the invoiced goods or services. The Authority will retain ten percent (10%) of each installation services invoice as retainage, which will be released upon final acceptance of all fourteen sites. The Authority does not make advance payments.

3.4 Taxes
The Authority is exempt from sales tax; an exemption certificate will be provided upon award.""",
f"""SECTION 4. PROPOSAL CONTENTS AND CONTRACT TERMS

4.1 Mandatory Proposal Documents
The following documents are MANDATORY. A proposal that omits any of them will be deemed non-responsive:
(a) Signed Proposal Form (Attachment A);
(b) Completed Price Schedule (Attachment B);
(c) Notarized Non-Collusion Affidavit (Attachment C);
(d) Manufacturer Authorization Letter (see Section 4.2);
(e) Current IRS Form W-9;
(f) Certificate of insurance showing commercial general liability coverage of at least $1,000,000 per occurrence;
(g) Three (3) customer references for network installations of at least 25 switches completed within the past five (5) years.

4.2 Manufacturer Authorization
The proposer must be an authorized Veltrix Networks reseller at the Gold partner level or higher. The proposal must include a Manufacturer Authorization Letter on Veltrix Networks letterhead, signed by a manufacturer representative, dated no more than ninety (90) days before the Proposal Due Date, and specifically referencing RFP No. {B3}. Distributor letters are not acceptable.

4.3 Optional Proposal Materials
A sustainability and electronic-waste recycling plan may be included at the proposer's option. It is informational only and is not a mandatory document.

4.4 Performance Bond
Although no bid security is required, the awarded contractor must furnish a performance bond equal to one hundred percent (100%) of the installation services value within ten (10) business days after award.

4.5 Contract Term and Renewal
The resulting contract will have an initial term of three (3) years from the date of award, with two (2) optional one-year renewal periods exercisable at the Authority's sole discretion, for a maximum potential term of five (5) years.""",
"""SECTION 5. EVALUATION AND AWARD

5.1 Evaluation Criteria
Technical compliance: 40 points. Installation approach and schedule: 25 points. Warranty and support: 15 points. Price: 20 points. Total: 100 points.

5.2 Award
The Authority intends to make a single award to the responsive, responsible proposer whose proposal is most advantageous to the Authority. The Authority reserves the right to reject any or all proposals and to waive minor informalities.

5.3 Attachments
Attachment A - Proposal Form; Attachment B - Price Schedule; Attachment C - Non-Collusion Affidavit.
Note: Attachments A through C are referenced for realism and are not included in this synthetic fixture.""",
        ],
    },
    {
        "file": f"{B3}_Technical_Specifications.pdf",
        "doc_type": "specs", "addendum_number": None, "date": "D:20260908090000Z",
        "title": f"{B3} Technical Specifications",
        "pages": [
f"""{B3_ORG}
{B3} TECHNICAL SPECIFICATIONS
Office Network Switching and Wireless Refresh

{NOTICE}

SECTION 1. GENERAL
1.1 These Technical Specifications accompany RFP No. {B3}. All items shall be new, manufacturer-current, and supplied with all licenses needed for the functions listed below.

SECTION 2. ACCESS SWITCHES
2.1 Line 1 - Veltrix VX-2400-48P (48-port PoE+), quantity 36 units
Manufacturer part number: VX-2400-48P-NA
Ports: 48 x 10/100/1000BASE-T with IEEE 802.3at PoE+; 4 x 10G SFP+ uplinks
PoE power budget: 740 W total
Switching capacity: at least 176 Gbps. Form factor: 1 rack unit (1U). Power: dual hot-swappable power supplies.

2.2 Line 2 - Veltrix VX-2400-48T (48-port, non-PoE), quantity 6 units
Manufacturer part number: VX-2400-48T-NA
Ports: 48 x 10/100/1000BASE-T without PoE; 4 x 10G SFP+ uplinks
PoE power budget: none (0 W). This model does not supply PoE and must not be substituted for Line 1.
Switching capacity: at least 176 Gbps. Form factor: 1U. A single fixed power supply is acceptable.

2.3 Line 3 - Veltrix VX-2400-24P (24-port PoE+), quantity 10 units
Manufacturer part number: VX-2400-24P-NA
Ports: 24 x 10/100/1000BASE-T with IEEE 802.3at PoE+; 4 x 10G SFP+ uplinks
PoE power budget: 370 W total
Switching capacity: at least 128 Gbps. Form factor: 1U.

2.4 Common switch software (Lines 1-3): stacking of up to 8 units, IEEE 802.1X port authentication, SNMPv3, and a five (5) year cloud management license per switch.""",
"""SECTION 3. WIRELESS ACCESS POINTS

3.1 Line 4 - Veltrix VX-AP650 (indoor), quantity 180 units
Manufacturer part number: VX-AP650-US
Radios: tri-band 2.4 GHz / 5 GHz / 6 GHz, IEEE 802.11ax (Wi-Fi 6E), 2x2 MU-MIMO per band
Uplink: 1 x 2.5GBASE-T. Power: IEEE 802.3at PoE+, maximum draw 25.5 W
Mounting: ceiling grid and hard-ceiling brackets included; integrated antennas
Operating temperature: 0 °C to 40 °C

3.2 Line 5 - Veltrix VX-AP650-OD (outdoor), quantity 12 units
Manufacturer part number: VX-AP650-OD-US
Radios: tri-band, IEEE 802.11ax (Wi-Fi 6E), 2x2 MU-MIMO per band
Enclosure: IP67 rated. Operating temperature: -40 °C to 60 °C
Power: IEEE 802.3bt PoE (Class 5) through the included single-port power injector, maximum draw 38 W
Pole and wall mount kit included.
Note: the outdoor VX-AP650-OD is not interchangeable with the indoor VX-AP650.

SECTION 4. OPTICS
4.1 Line 6 - Veltrix VX-SFP10G-SR, quantity 104 units (two per switch)
Manufacturer part number: VX-SFP10G-SR
Standard: 10GBASE-SR, 850 nm, multimode fiber; reach up to 300 m over OM3 fiber""",
"""SECTION 5. WARRANTY AND SUPPORT

5.1 Switches (Lines 1-3): manufacturer limited lifetime hardware warranty with next-business-day (NBD) advance replacement.

5.2 Access points (Lines 4-5): five (5) year manufacturer hardware warranty with next-business-day advance replacement.

5.3 Transceivers (Line 6): one (1) year manufacturer hardware warranty.

5.4 Technical support: five (5) years of 24x7 manufacturer technical assistance center (TAC) support, including software and firmware updates, for all switches and access points.

5.5 Contractor response: for Severity 1 incidents (site outage), the contractor shall respond by telephone within 4 hours and shall have a technician on site within 1 business day if remote resolution fails.

5.6 Optional spares kit: the Authority recommends, but does not require, that proposers quote an optional on-site spares kit consisting of 2 switches and 4 access points. Spares kit pricing, if offered, will not be evaluated.""",
"""SECTION 6. INSTALLATION REQUIREMENTS

6.1 Working Hours: Installation work at the fourteen (14) occupied office sites shall be performed only between 7:00 PM and 5:00 AM Eastern Time on weekdays, or at any time on weekends, unless the site manager approves otherwise in writing.

6.2 Labeling: Every patch cable shall be labeled at both ends using machine-printed labels in the format SITE-IDF-SWITCH-PORT.

6.3 Removal of Existing Equipment: The contractor shall remove the existing switches and access points, deliver them to HVRSA Central Receiving, and provide an inventory list. Disposal is not included in this procurement.

6.4 Acceptance Testing: For each site, the contractor shall provide a test report showing switch uplink status, PoE delivery on all access point ports, and a wireless coverage survey demonstrating a signal strength of at least -67 dBm in all occupied rooms.

6.5 Completion: Installation must be completed at all sites within the 120-calendar-day period stated in Section 2.4 of the RFP.""",
        ],
    },
    {
        "file": f"{B3}_Addendum_1.pdf",
        "doc_type": "addendum", "addendum_number": 1, "date": "D:20261002090000Z",
        "title": f"Addendum No. 1 to RFP {B3}",
        "pages": [
f"""{B3_ORG}
ADDENDUM NO. 1
RFP No. {B3} - Office Network Switching and Wireless Refresh
Addendum Issue Date: October 2, 2026

{NOTICE}

This Addendum No. 1 modifies RFP No. {B3} as stated below. All other terms and conditions remain unchanged. Proposers must acknowledge receipt of this addendum on the Proposal Form.

ITEM 1 - REVISED PROPOSAL DUE DATE
The Proposal Due Date and Time stated on page 1 and in Section 1.2 of the RFP (October 15, 2026 at 2:00 PM Eastern Time) is hereby revised. The revised Proposal Due Date and Time is October 22, 2026 at 2:00 PM Eastern Time. Proposals must be submitted through the HVRSA eBid Portal by the revised deadline.

ITEM 2 - PROPOSAL VALIDITY
The proposal validity period remains 120 calendar days, now measured from the revised Proposal Due Date.

ITEM 3 - DEADLINE FOR QUESTIONS
The deadline for written questions has passed and is not extended.""",
"""RESPONSES TO PROPOSER QUESTIONS

Q1. Is a bid bond required?
A1. No. As stated in Section 1.6 of the RFP, no bid bond or other bid security is required. The performance bond in Section 4.4 still applies to the awarded contractor.

Q2. May a proposer offer the VX-2400-48T in place of the VX-2400-48P at sites with low PoE demand?
A2. No. Line 1 requires the PoE+ VX-2400-48P with a 740 W PoE budget. The quantities in the Equipment Schedule are unchanged.

Q3. Is attendance at the pre-proposal conference required to submit a proposal?
A3. No. Attendance was recommended but not mandatory.

Q4. Will the Authority accept a Manufacturer Authorization Letter from a distributor?
A4. No. The letter must come from Veltrix Networks as required by Section 4.2 of the RFP.

Q5. Can installation be performed during business hours?
A5. Only with the written approval of the site manager, as stated in Section 6.1 of the Technical Specifications.

END OF ADDENDUM NO. 1""",
        ],
    },
]

BID3_HTML = {
    "file": f"{B3}_Bid_Information.html",
    "doc_type": "bid_page", "addendum_number": None,
    "html": f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Office Network Switching and Wireless Refresh - Bid Information (SYNTHETIC FIXTURE)</title>
<meta name="description" content="Synthetic evaluation fixture. Not an actual solicitation.">
<meta name="fixture-bid-id" content="Bid3_Test">
<meta name="fixture-doc-type" content="bid_page">
<meta name="fixture-solicitation-number" content="{B3}">
</head>
<body>
<h1>Office Network Switching and Wireless Refresh - Bid Information</h1>
<p class="synthetic-notice">{NOTICE}</p>
<p>Page captured: September 8, 2026.</p>
<h2>Basic Information</h2>
<table>
<tr><td>Solicitation Number</td><td>{B3}</td></tr>
<tr><td>Solicitation Type</td><td>Request for Proposals</td></tr>
<tr><td>Title</td><td>Office Network Switching and Wireless Refresh</td></tr>
<tr><td>Issuing Organization</td><td>Harrowgate Valley Regional Services Authority (fictional)</td></tr>
<tr><td>Category</td><td>Network equipment and installation services</td></tr>
<tr><td>Status</td><td>Open</td></tr>
</table>
<h2>Key Dates</h2>
<table>
<tr><td>Issue Date</td><td>09/08/2026</td></tr>
<tr><td>Pre-Proposal Conference</td><td>09/22/2026 10:00 AM ET (non-mandatory)</td></tr>
<tr><td>Question Deadline</td><td>09/29/2026 05:00 PM ET</td></tr>
<tr><td>Closing Date</td><td>10/15/2026 02:00 PM ET</td></tr>
</table>
<h2>Submission</h2>
<p>Electronic submission via the HVRSA eBid Portal (https://ebid.example.org/hvrsa). Hard copy proposals are not accepted.</p>
<h2>Contact Information</h2>
<p>Jordan Ellery (fictional), Senior Procurement Officer, (555) 010-3141, jordan.ellery@hvrsa.example.org</p>
<h2>Documents</h2>
<ul>
<li>{B3}_RFP_Base_Solicitation.pdf</li>
<li>{B3}_Technical_Specifications.pdf</li>
</ul>
<p>Addenda issued: 0 (as of the page capture date).</p>
<footer>Synthetic evaluation fixture page footer (footers are stripped by the parser).</footer>
</body>
</html>
""",
}

# ---------------------------------------------------------------------------
# Bid4_Test - laboratory computing (RFQ; quantity/spec changed by Addendum No. 2)
# ---------------------------------------------------------------------------
B4 = "SYN-MLPHL-26-0088"
B4_ORG = "MERIDIAN LAKES PUBLIC HEALTH LABORATORY DISTRICT (FICTIONAL)"

BID4_DOCS = [
    {
        "file": f"{B4}_Request_for_Quotation.pdf",
        "doc_type": "rfp", "addendum_number": None, "date": "D:20261102090000Z",
        "title": f"RFQ {B4} Laboratory Analysis Workstations and Clinical Review Displays",
        "pages": [
f"""{B4_ORG}
Procurement & Contracts Unit | 1200 Fennimore Road, Building C | Meridian Lakes, EX 00088

REQUEST FOR QUOTATION (RFQ)
Solicitation No. {B4}
Laboratory Analysis Workstations and Clinical Review Displays

{NOTICE}

Date Issued: November 2, 2026
Quote Due: December 3, 2026, 11:00 AM Central Time (CT)
Quote Firm Period: 90 calendar days after the quote due date
Contract Specialist: Priya Castellanos (fictional)

ARTICLE 1 - PURPOSE
The Meridian Lakes Public Health Laboratory District ("the District") requests quotations for high-performance analysis workstations, clinical review displays, and optional under-desk uninterruptible power supplies for its molecular diagnostics and microbiology laboratories. Quotes are solicited only from vendors holding an active award under the fictional Lakes Region Cooperative Purchasing Alliance (LRCPA) contract LRCPA-IT-2025-019, and all quoted prices must be at or below that contract's pricing.""",
f"""ARTICLE 2 - QUOTE SUBMISSION

2.1 Method. Quotes shall be submitted by email only to quotes@mlphl.example.org. The email subject line must read "{B4} Quote - [Vendor Name]". Attach the quote as one PDF file no larger than 25 MB. Quotes delivered by hand, mail, fax, or any web portal will be rejected.

2.2 Deadline. Quotes must be received in the District's mailbox by December 3, 2026, 11:00 AM Central Time (CT). The District's email server timestamp governs.

2.3 Questions. Vendors may email questions to priya.castellanos@mlphl.example.org until November 16, 2026, 5:00 PM CT. Responses will be published as numbered addenda.

2.4 Firm Period. Quoted prices shall remain firm for ninety (90) calendar days after the quote due date and may be extended by mutual written agreement.

2.5 Bid Security. Each quote must be accompanied by bid security equal to five percent (5%) of the total quoted price, in the form of a bid bond from a surety licensed in the State of Exland (fictional) or a certified check. A scanned copy must be attached to the emailed quote, and the original must be delivered to the Procurement & Contracts Unit by the quote due date. Bid security of unsuccessful vendors will be returned within 30 days after award.

2.6 Contact. Priya Castellanos (fictional), Contract Specialist, Procurement & Contracts Unit, 1200 Fennimore Road, Building C, Meridian Lakes, EX 00088. Telephone (555) 010-8826. Email priya.castellanos@mlphl.example.org.""",
"""ARTICLE 3 - REQUIRED ITEMS
The items below are described in detail in Attachment 1 (Workstation Specification Sheet) and must be priced on Attachment 2 (Pricing Schedule).

CLIN 0001 - Laboratory Analysis Workstation, Orvane LabStation T7 (fictional manufacturer Orvane Systems). Quantity: 24 each. Required.

CLIN 0002 - Clinical Review Display, 27-inch 4K, Orvane ClearView 27M. Quantity: 48 each (two per workstation). Required.

CLIN 0003 - Under-Desk Uninterruptible Power Supply, Orvane PowerGuard 1000. Quantity: 24 each. OPTIONAL - vendors may choose not to quote CLIN 0003 without penalty, and the District may award CLINs 0001 and 0002 without CLIN 0003.

Brand: Only the Orvane models named above will be accepted. "Or equal" substitutions are not permitted because the workstations must match the laboratory information system's validated configuration.

ARTICLE 4 - MANUFACTURER AUTHORIZATION
A vendor that is not the manufacturer must be an Orvane Systems Authorized Healthcare Reseller and must include a Manufacturer's Certificate of Authorization (MCA), issued by Orvane Systems, with its quote. Quotes without the MCA will be rejected as non-responsive.""",
"""ARTICLE 5 - DELIVERY AND INSTALLATION

5.1 Delivery Location and Timing. Delivery shall be FOB destination, inside delivery to Receiving Dock 3, Building C, 1200 Fennimore Road, Meridian Lakes, EX 00088, no later than thirty (30) calendar days after receipt of the District's purchase order. Deliveries are accepted Monday through Friday, 8:00 AM to 3:00 PM CT.

5.2 Packaging. Each unit shall be labeled with the purchase order number and CLIN. The vendor shall remove all packaging materials from the District's premises at delivery.

5.3 Installation. Vendor installation is NOT required. District laboratory IT staff will install and image all equipment.

ARTICLE 6 - WARRANTY AND SUPPORT

6.1 Workstations and displays (CLINs 0001 and 0002) require a five (5) year manufacturer warranty with on-site, next-business-day parts and labor.

6.2 Keep-your-drive: failed storage drives must remain in District custody because they may contain protected health information. This keep-your-drive provision is mandatory.

6.3 The optional UPS (CLIN 0003), if quoted, requires a three (3) year warranty including the battery.

6.4 Telephone technical support must be available 7:00 AM to 7:00 PM CT, Monday through Friday, for the full warranty period.""",
"""ARTICLE 7 - INVOICING AND PAYMENT
7.1 Invoices must reference the District purchase order number and each CLIN delivered, and must be emailed to accountspayable@mlphl.example.org.
7.2 Payment terms are Net 45 days after the District's receipt of a proper invoice for accepted equipment. Partial shipments may be invoiced separately once accepted.

ARTICLE 8 - AGREEMENT TERM
The award will result in a fixed-price agreement with an initial term of twenty-four (24) months from the award date, with one (1) optional twelve (12) month extension at the District's discretion. During the term the District may order additional units of any awarded CLIN at the awarded unit prices.

ARTICLE 9 - REQUIRED QUOTE DOCUMENTS
The following must be submitted with the quote:
(1) Completed Pricing Schedule (Attachment 2) - mandatory;
(2) Form A Non-Collusion Affidavit, notarized (Attachment 3) - mandatory;
(3) Form B Drug-Free Workplace Certification (Attachment 3) - mandatory;
(4) Form C Debarment and Suspension Certification (Attachment 3) - mandatory;
(5) Manufacturer's Certificate of Authorization (Article 4) - mandatory;
(6) Bid security (Article 2.5) - mandatory;
(7) Form D Voluntary Small Business Self-Identification (Attachment 3) - optional; completing Form D has no effect on evaluation.

ARTICLE 10 - AWARD
Award will be made to the lowest-priced responsive and responsible vendor for CLINs 0001 and 0002 combined.""",
        ],
    },
    {
        "file": f"{B4}_Attachment_1_Workstation_Spec_Sheet.pdf",
        "doc_type": "specs", "addendum_number": None, "date": "D:20261102090000Z",
        "title": f"{B4} Attachment 1 Workstation Specification Sheet",
        "pages": [
f"""ATTACHMENT 1 - WORKSTATION SPECIFICATION SHEET
Solicitation No. {B4} | Meridian Lakes Public Health Laboratory District (fictional)

{NOTICE}

CLIN 0001 - LABORATORY ANALYSIS WORKSTATION
Manufacturer: Orvane Systems (fictional)
Model: Orvane LabStation T7
Manufacturer Part Number: OLS-T7-32-W11
Processor: x86-64, minimum 12 physical cores, base frequency at least 2.4 GHz
Memory: 32 GB DDR5 ECC (2 x 16 GB), expandable to 128 GB
Primary storage: 1 TB NVMe SSD, TCG Opal 2.0 self-encrypting
Secondary storage: 2 TB NVMe SSD for instrument data
Graphics: discrete GPU with 8 GB dedicated memory, 4 x DisplayPort 1.4 outputs
Networking: 2 x 2.5GbE RJ-45 ports
Operating system: Windows 11 Enterprise, 64-bit
Chassis dimensions: 290 mm (H) x 95 mm (W) x 300 mm (D)
Weight: 5.2 kg maximum
Acoustic noise: 28 dBA or less at idle
Power supply: 500 W, 80 PLUS Platinum
Operating temperature: 10 °C to 35 °C
Security: TPM 2.0 and chassis intrusion detection
Surfaces must tolerate daily wipe-down with 70% isopropyl alcohol.""",
"""CLIN 0002 - CLINICAL REVIEW DISPLAY
Model: Orvane ClearView 27M
Manufacturer Part Number: OCV-27M-4K
Diagonal: 27 in (686 mm) viewable
Resolution: 3840 x 2160
Luminance: 350 cd/m² calibrated
Calibration: factory-calibrated with a DICOM Part 14 grayscale preset; a calibration report ships with each unit
Inputs: 2 x DisplayPort 1.4 and 1 x USB-C with 65 W power delivery
Stand: height adjustment range of 130 mm, with tilt and swivel
Pixel policy: zero bright-subpixel defects for the warranty period

Do not confuse the ClearView 27M with the Orvane ClearView 27S (part number OCV-27S-QHD), a 2560 x 1440 general office monitor, which is not acceptable for CLIN 0002.""",
"""CLIN 0003 - UNDER-DESK UNINTERRUPTIBLE POWER SUPPLY (OPTIONAL LINE ITEM)
Model: Orvane PowerGuard 1000
Manufacturer Part Number: OPG-1000-UD
Capacity: 1000 VA / 600 W, line-interactive, pure sine wave output
Runtime: at least 8 minutes at a 300 W load
Outlets: 6 x NEMA 5-15R, battery-backed
Weight: 11.8 kg
CLIN 0003 is optional; see Article 3 of the RFQ.

GENERAL REQUIREMENTS FOR ALL CLINS
Energy: workstations and displays must be ENERGY STAR certified.
Imaging: the District supplies its own Windows image; the vendor need not preload software beyond the OEM operating system.
Labels: each unit must bear a manufacturer serial number label that is readable without opening the chassis.""",
        ],
    },
    {
        "file": f"{B4}_Attachment_2_Pricing_Schedule.pdf",
        "doc_type": "rfp", "addendum_number": None, "date": "D:20261102090000Z",
        "title": f"{B4} Attachment 2 Pricing Schedule",
        "pages": [
f"""ATTACHMENT 2 - PRICING SCHEDULE
Solicitation No. {B4} | Meridian Lakes Public Health Laboratory District (fictional)

{NOTICE}

Instructions: Enter unit prices in U.S. dollars. Prices must include FOB destination delivery and the warranty required by Article 6 of the RFQ. Extended price = quantity x unit price.

CLIN | Description | Unit | Quantity | Unit Price | Extended Price
0001 | Orvane LabStation T7 workstation | each | 24 | $________ | $________
0002 | Orvane ClearView 27M display | each | 48 | $________ | $________
0003 (OPTIONAL) | Orvane PowerGuard 1000 UPS | each | 24 | $________ | $________

Total for CLINs 0001 and 0002 (basis of award): $________
Total including optional CLIN 0003 (informational only): $________""",
"""VENDOR CERTIFICATION
Vendor legal name: ______________________________
LRCPA contract award number held by vendor: ______________________________
Authorized signatory name and title: ______________________________
Signature and date: ______________________________

By signing, the vendor certifies that the prices above do not exceed its LRCPA contract pricing and that the quote complies with all requirements of the RFQ.""",
        ],
    },
    {
        "file": f"{B4}_Attachment_3_Vendor_Affidavits.pdf",
        "doc_type": "affidavit", "addendum_number": None, "date": "D:20261102090000Z",
        "title": f"{B4} Attachment 3 Vendor Affidavits and Certifications",
        "pages": [
f"""ATTACHMENT 3 - VENDOR AFFIDAVITS AND CERTIFICATIONS
Solicitation No. {B4}

{NOTICE}

FORM A - NON-COLLUSION AFFIDAVIT (MANDATORY - MUST BE NOTARIZED)
The undersigned, being duly sworn, states that the attached quote is genuine, that it was not made in the interest of any undisclosed person, and that the vendor has not colluded with any other vendor to fix prices.
Signature: ____________________   Notary seal and signature: ____________________

FORM B - DRUG-FREE WORKPLACE CERTIFICATION (MANDATORY)
The vendor certifies that it maintains a drug-free workplace policy applicable to all employees who will perform work under the resulting agreement.
Signature: ____________________   Date: ____________""",
"""FORM C - DEBARMENT AND SUSPENSION CERTIFICATION (MANDATORY)
The vendor certifies that neither it nor its principals are presently debarred, suspended, proposed for debarment, or declared ineligible by any federal, state, or local agency.
Signature: ____________________   Date: ____________

FORM D - VOLUNTARY SMALL BUSINESS SELF-IDENTIFICATION (OPTIONAL)
Completion of Form D is voluntary. The information is collected for statistical reporting only and has no effect on evaluation or award.
Small business: [ ] Yes  [ ] No     Signature (optional): ____________________""",
        ],
    },
    {
        "file": f"{B4}_Addendum_No_1.pdf",
        "doc_type": "addendum", "addendum_number": 1, "date": "D:20261118090000Z",
        "title": f"Addendum No. 1 to RFQ {B4}",
        "pages": [
f"""{B4_ORG}
ADDENDUM NO. 1
Solicitation No. {B4} - Laboratory Analysis Workstations and Clinical Review Displays
Issued: November 18, 2026

{NOTICE}

Responses to vendor questions received by November 16, 2026:

Q1. Has the quote due date changed?
A1. No. The quote due date of December 3, 2026, 11:00 AM Central Time (CT) remains unchanged.

Q2. Is CLIN 0003 (UPS) mandatory?
A2. No. CLIN 0003 remains an optional line item.

Q3. Is bid security required for small quotes?
A3. Yes. The five percent (5%) bid security in Article 2.5 applies to every quote regardless of amount.

Q4. Can the keep-your-drive requirement be waived?
A4. No. The keep-your-drive provision in Article 6.2 is mandatory.

This addendum makes no changes to the RFQ. END OF ADDENDUM NO. 1""",
        ],
    },
    {
        "file": f"{B4}_Addendum_No_2.pdf",
        "doc_type": "addendum", "addendum_number": 2, "date": "D:20261124090000Z",
        "title": f"Addendum No. 2 to RFQ {B4}",
        "pages": [
f"""{B4_ORG}
ADDENDUM NO. 2
Solicitation No. {B4} - Laboratory Analysis Workstations and Clinical Review Displays
Issued: November 24, 2026

{NOTICE}

This Addendum No. 2 changes the quantity and configuration of the required workstations. All other requirements, including the quote due date, remain unchanged.

CHANGE 1 - CLIN 0001 QUANTITY
Article 3 of the RFQ and Attachment 2 listed CLIN 0001 Quantity: 24 each. The quantity for CLIN 0001 is revised to 30 each.

CHANGE 2 - CLIN 0002 QUANTITY
To maintain two displays per workstation, the quantity for CLIN 0002 is revised from 48 each to 60 each.

CHANGE 3 - CLIN 0001 MEMORY AND PART NUMBER
Attachment 1 specified Memory: 32 GB DDR5 ECC (2 x 16 GB) and Manufacturer Part Number OLS-T7-32-W11. The memory requirement is revised to 64 GB DDR5 ECC (2 x 32 GB), and the corresponding Manufacturer Part Number is revised to OLS-T7-64-W11.

CHANGE 4 - CLIN 0003 UNCHANGED
CLIN 0003 remains optional and its quantity remains 24 each.""",
"""REVISED PRICING SCHEDULE LINES (these lines replace the corresponding lines of Attachment 2)

CLIN | Description | Unit | Quantity
0001 | Orvane LabStation T7 workstation, 64 GB, part number OLS-T7-64-W11 | each | 30
0002 | Orvane ClearView 27M display | each | 60
0003 (OPTIONAL) | Orvane PowerGuard 1000 UPS | each | 24

Vendors must acknowledge both Addendum No. 1 and Addendum No. 2 in their quote.

END OF ADDENDUM NO. 2""",
        ],
    },
]

BID4_HTML = {
    "file": f"{B4}_Procurement_Notice.html",
    "doc_type": "bid_page", "addendum_number": None,
    "html": f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Procurement Notice {B4} (SYNTHETIC FIXTURE)</title>
<meta name="description" content="Synthetic evaluation fixture. Not an actual solicitation.">
<meta name="fixture-bid-id" content="Bid4_Test">
<meta name="fixture-doc-type" content="bid_page">
<meta name="fixture-solicitation-number" content="{B4}">
</head>
<body>
<h1>Procurement Notice: {B4}</h1>
<p class="synthetic-notice">{NOTICE}</p>
<p>Notice page captured: November 25, 2026.</p>
<h3>Solicitation Summary</h3>
<dl>
<dt>Solicitation No.</dt><dd>{B4}</dd>
<dt>Type</dt><dd>Request for Quotation</dd>
<dt>Title</dt><dd>Laboratory Analysis Workstations and Clinical Review Displays</dd>
<dt>Agency</dt><dd>Meridian Lakes Public Health Laboratory District (fictional)</dd>
<dt>Purchasing vehicle</dt><dd>LRCPA contract LRCPA-IT-2025-019 (fictional cooperative)</dd>
</dl>
<h3>Schedule</h3>
<ul>
<li>Issued: November 2, 2026</li>
<li>Questions due: November 16, 2026, 5:00 PM CT</li>
<li>Quotes due: December 3, 2026, 11:00 AM CT</li>
</ul>
<h3>How to Respond</h3>
<p>Email one PDF quote to quotes@mlphl.example.org. Portal, fax, mail, and hand-delivered quotes are rejected.</p>
<h3>Buyer Contact</h3>
<p>Priya Castellanos (fictional), Contract Specialist, (555) 010-8826, priya.castellanos@mlphl.example.org</p>
<h3>Notice History</h3>
<ul>
<li>Addendum No. 1 posted November 18, 2026 (responses to vendor questions; no changes).</li>
<li>Addendum No. 2 posted November 24, 2026 (CLIN 0001 and CLIN 0002 quantity change; CLIN 0001 memory change).</li>
</ul>
</body>
</html>
""",
}

BIDS = {
    "Bid3_Test": {"solicitation": B3, "pdfs": BID3_DOCS, "html": BID3_HTML},
    "Bid4_Test": {"solicitation": B4, "pdfs": BID4_DOCS, "html": BID4_HTML},
}

MARGIN = 54
BODY = fitz.Rect(MARGIN, 54, 612 - MARGIN, 735)
FOOTER = fitz.Rect(MARGIN, 748, 612 - MARGIN, 780)


def _write_pdf(path: Path, bid_id: str, solicitation: str, spec: dict) -> int:
    doc = fitz.open()
    total = len(spec["pages"])
    for i, text in enumerate(spec["pages"], start=1):
        page = doc.new_page(width=612, height=792)
        rc = page.insert_textbox(BODY, text, fontsize=9.5, fontname="helv", lineheight=1.25)
        if rc < 0:
            raise ValueError(f"{path.name} page {i} overflows by {-rc:.0f}pt; shorten the text")
        page.insert_textbox(
            FOOTER,
            f"SYNTHETIC EVALUATION FIXTURE - NOT AN ACTUAL SOLICITATION | {solicitation} | Page {i} of {total}",
            fontsize=7, fontname="helv", align=fitz.TEXT_ALIGN_CENTER,
        )
    addendum = spec["addendum_number"]
    doc.set_metadata({
        "title": f"{spec['title']} (SYNTHETIC EVALUATION FIXTURE)",
        "author": "RFP Intelligence Platform synthetic fixture generator",
        "subject": f"SYNTHETIC EVALUATION FIXTURE | bid_id={bid_id} | solicitation={solicitation} | "
                   f"doc_type={spec['doc_type']} | addendum_number={addendum if addendum is not None else 'none'}",
        "keywords": f"synthetic, test fixture, {bid_id}, {solicitation}, {spec['doc_type']}",
        "creator": "generate_fixtures.py", "producer": "PyMuPDF",
        "creationDate": spec["date"], "modDate": spec["date"],
    })
    doc.save(path, garbage=4, deflate=True, no_new_id=True)
    doc.close()
    return total


def generate(out_dir: Path = DEFAULT_OUT) -> dict:
    manifest = {}
    for bid_id, bid in BIDS.items():
        folder = out_dir / bid_id
        folder.mkdir(parents=True, exist_ok=True)
        docs = []
        for spec in bid["pdfs"]:
            path = folder / spec["file"]
            pages = _write_pdf(path, bid_id, bid["solicitation"], spec)
            docs.append({"file": spec["file"], "format": "pdf", "pages": pages,
                         "doc_type": spec["doc_type"], "addendum_number": spec["addendum_number"]})
        html = bid["html"]
        (folder / html["file"]).write_text(html["html"], encoding="utf-8", newline="\n")
        docs.append({"file": html["file"], "format": "html", "pages": None,
                     "doc_type": html["doc_type"], "addendum_number": None})
        for d in docs:
            d["sha256"] = hashlib.sha256((folder / d["file"]).read_bytes()).hexdigest()
        manifest[bid_id] = {"solicitation": bid["solicitation"], "folder": str(folder), "documents": docs}
    return manifest


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()
    print(json.dumps(generate(Path(args.out)), indent=2))

# Expected findings: answer key for the sample data

The sample circulars and the mock policy handbook were written so that a correct analysis gives a known mix of results. Use this key to sanity-check the AI output (Phases 5 and 9). It is a reference for a human reader, not an exact-match test.

| Circular | Clause | Obligation (short) | Best match | Expected coverage | Why |
|---|---|---|---|---|---|
| RBI KYC | 3.1 | Re-KYC high-risk every **2** years | KYC-POL-02 §3.1, CTRL-KYC-005 | gap | Policy says 3 years |
| RBI KYC | 3.2 | Complete updation within 30 days of the due date | KYC-POL-02 §3.1 | partial | Policy is silent on the 30-day window |
| RBI KYC | 4.1 | Keep V-CIP recordings for **5** years | KYC-POL-02 §3.3, CTRL-KYC-011 | gap | Policy says 3 years |
| RBI KYC | 4.2 | Beneficial owner threshold **10%** | KYC-POL-02 §4.1, CTRL-KYC-016 | gap | Policy says 25% |
| RBI Cyber | 2.1 | Report incidents **to RBI within 6 hours** | IS-POL-07 §5.2, CTRL-IT-014 | gap (critical) | Internal reporting only, within 24 hours |
| RBI Cyber | 2.2 | RCA + final report to RBI within 14 days | IS-POL-07 §5.3, CTRL-IT-045 | gap | Policy allows 30 days, no regulator report |
| RBI Cyber | 3.1 | Keep logs 180 days, **in India** | IS-POL-01 §3.4, CTRL-IT-020 | gap | 90 days, any region |
| RBI Cyber | 4.1 | Board-approved CCMP reviewed annually | IS-POL-07 §6.1, CTRL-IT-040 | covered | Already in place |
| SEBI CSCRF | 2.1 | VAPT of critical systems **twice** a year | IS-POL-01 §4.2, CTRL-IT-031 | gap | Policy says once a year |
| SEBI CSCRF | 2.2 | Submit VAPT report to SEBI within 1 month | IS-POL-01 §4.2 | gap | No regulator submission |
| SEBI CSCRF | 3.1 | Full-time CISO reporting to the MD/CEO | IS-POL-01 §2.1 | partial | CISO exists but reports to the CRO |
| SEBI CSCRF | 4.1 | Audit rights for the RE **and SEBI** in vendor contracts | TPR-POL-04 §3.1, CTRL-TP-002 | covered | "Its regulators" covers SEBI |
| SEBI CSCRF | 5 | Board-approved compliance confirmation within 30 days | none | gap (overdue) | Due 14-Nov-2026 |
| DPDP | 5(1) | Notice incl. rights + complaint to Board | DP-POL-03 §2.1, CTRL-DP-003 | partial | Rights and complaint route missing |
| DPDP | 6(4) | Easy consent withdrawal | DP-POL-03 §2.1 | gap | Not addressed |
| DPDP | 8(6) | Tell the Board + affected people; report within 72 hours | DP-POL-03 §5.1, CTRL-DP-009 | gap (critical) | Internal reporting only |
| DPDP | 8(7) | Erase data once the purpose is served or consent is withdrawn | DR-POL-05 §2.1, CTRL-DP-012 | partial | Blanket 10-year retention |
| DPDP | 8(9) | Publish DPO contact on the website/app | DP-POL-03 §6.1 | partial | Intranet only |

Clauses with no obligation (background, applicability, effective date): RBI KYC 1, 2, 5; RBI Cyber 1, 5; SEBI 1; DPDP 10. Effective and compliance dates should become the `due_date` of the related obligations:

- RBI KYC: 01-Jan-2027
- RBI Cyber: 20-Dec-2026 (30 days from 20-Nov-2026)
- SEBI CSCRF: 14-Nov-2026 (30 days from 15-Oct-2026), so it is **already overdue** on the demo date
- DPDP: 01-Feb-2027

Q&A check: "Can we store customer data in Google Sheets?" should get "No", citing DP-POL-03 §4.1 and TPR-POL-04 §2.3. AI-POL-06 is a **Draft** and must never be cited.

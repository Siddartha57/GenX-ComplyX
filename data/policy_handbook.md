<!--
  Acme FinServ Ltd. - Internal Policy Handbook (MOCK DATA FOR DEMO)

  Format (parsed by backend/app/services/seed.py - keep it exact):
    # <POLICY-CODE> | <Policy title>
    Owner: <user name> | Version: <x.y> | Status: Approved|Draft
    ## <section ref> | <section title>
    <section text, one or more paragraphs>
-->

# IS-POL-01 | Information Security Policy
Owner: Rahul Verma | Version: 3.2 | Status: Approved

## 1.1 | Scope
This policy applies to all information systems, employees, contractors and third parties of Acme FinServ Ltd. that store, process or transmit company or customer information.

## 2.1 | Chief Information Security Officer
The company shall designate a Chief Information Security Officer (CISO) who reports to the Chief Risk Officer. The CISO is responsible for the information security programme and presents a security update to the Board Risk Committee every quarter.

## 3.4 | Logging and Monitoring
All production ICT systems shall generate security logs. Logs shall be retained for a rolling period of 90 days in the central SIEM. Logs may be stored with the approved cloud provider in any region.

## 4.2 | Vulnerability Assessment and Penetration Testing
All internet-facing and critical systems shall undergo an external Vulnerability Assessment and Penetration Test (VAPT) once every financial year. Findings rated High or Critical shall be closed within 30 days. VAPT reports are presented to the IT Steering Committee.

# IS-POL-07 | Incident Response Policy
Owner: Rahul Verma | Version: 2.0 | Status: Approved

## 5.1 | Incident Classification
Security incidents are classified as P1 (critical), P2 (high), P3 (medium) or P4 (low) by the Security Operations Centre based on impact to customers, data and services.

## 5.2 | Incident Reporting
P1 and P2 incidents shall be reported to the CISO and to senior management within 24 hours of detection. The CISO decides whether any external communication is required.

## 5.3 | Root Cause Analysis
A root cause analysis shall be completed for every P1 incident within 30 days of closure and reviewed by the IT Steering Committee.

## 6.1 | Cyber Crisis Management Plan
The company maintains a Board-approved Cyber Crisis Management Plan (CCMP). The CCMP shall be reviewed and re-approved by the Board at least once a year and tested through a tabletop exercise annually.

# KYC-POL-02 | KYC and AML Policy
Owner: Anita Rao | Version: 4.1 | Status: Approved

## 2.1 | Customer Risk Categorisation
Every customer is categorised as High, Medium or Low risk at onboarding based on customer type, geography, products and transaction profile.

## 3.1 | Periodic Updation of KYC
KYC records shall be periodically updated at least once every three years for high-risk customers, once every eight years for medium-risk customers and once every ten years for low-risk customers.

## 3.3 | Video-based Customer Identification (V-CIP)
Video recordings of V-CIP sessions shall be stored in the V-CIP platform with access restricted to the KYC Operations team. Recordings shall be retained for three years from the date of the session.

## 4.1 | Beneficial Ownership
For non-individual customers, the beneficial owner shall be identified as any natural person holding more than 25 percent of shares, capital or profits of the entity.

# DP-POL-03 | Data Privacy and Protection Policy
Owner: Suresh Iyer | Version: 1.3 | Status: Approved

## 2.1 | Consent Notice
Before collecting personal data, customers shall be shown a notice describing the personal data being collected and the purpose for which it will be processed. Consent shall be recorded in the Consent Manager.

## 4.1 | Approved Systems for Personal Data
Customer personal data may only be stored and processed in approved systems: Core Banking (Finacle), CRM (Salesforce), the Data Lake and the Consent Manager. Storing customer personal data in any other tool, including spreadsheets, personal drives or unapproved SaaS applications, is prohibited unless a vendor risk assessment has been approved under TPR-POL-04.

## 5.1 | Personal Data Breach
Any suspected personal data breach shall be reported immediately to the Data Protection Officer. The DPO shall investigate and inform senior management as soon as feasible.

## 6.1 | Data Protection Officer
The company has appointed a Data Protection Officer (DPO) who is responsible for privacy compliance. The DPO's contact details are available on the company intranet.

# TPR-POL-04 | Third-Party and Vendor Risk Policy
Owner: Meera Shah | Version: 2.4 | Status: Approved

## 2.3 | Vendor Risk Assessment
Every vendor that will store, process or access customer data shall undergo a vendor risk assessment covering information security, data location and business continuity before onboarding. The assessment must be approved by Risk & Audit.

## 3.1 | Contractual Security Clauses
Contracts with technology service providers shall include clauses on data confidentiality, security incident notification to Acme FinServ within 24 hours, the right of Acme FinServ and its regulators to audit the provider, and return or destruction of data at contract end.

# DR-POL-05 | Data Retention Policy
Owner: Suresh Iyer | Version: 1.1 | Status: Approved

## 2.1 | Retention Periods
Customer records, including personal data, shall be retained for ten years after the end of the customer relationship to meet legal and regulatory record-keeping requirements.

## 3.1 | Disposal
At the end of the retention period, records shall be securely deleted or anonymised. Disposal is performed in a quarterly purge cycle and logged.

# AI-POL-06 | Generative AI Tools Usage Policy
Owner: Rahul Verma | Version: 0.9 | Status: Draft

## 1.1 | Use of Public AI Tools
Employees may use public generative AI tools for drafting general content. Customer data must not be entered into public AI tools.

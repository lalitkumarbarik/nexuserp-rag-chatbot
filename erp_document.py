"""Hardcoded 3-page Enterprise Software Development (ERP) reference document."""

from langchain_core.documents import Document

DOCUMENT_TITLE = "NexusERP v4.2 — Enterprise Software Development & Architecture Playbook"

ERP_PAGES: list[dict[str, str | int]] = [
    {
        "page": 1,
        "title": "Page 1: Core ERP Architecture, Multi-Tenancy & Domain Modules",
        "content": """# NexusERP v4.2 — Enterprise Software Development & Architecture Playbook
## Page 1: Core ERP Architecture, Multi-Tenancy & Domain Modules

### 1.1 Platform Scope & Canonical Domain Modules
NexusERP v4.2 is a cloud-native Enterprise Resource Planning (ERP) platform engineered for mid-market and global enterprises. The codebase is organized into five bounded-context domain services backed by an event-driven core:
- **GL-Core (General Ledger & Multi-Entity Finance):** Multi-currency accounting, automated intercompany eliminations, consolidation, fixed assets, and period-close orchestration.
- **P2P-Suite (Procure-to-Pay):** Requisitions, purchase order lifecycle, 3-way invoice matching (PO, Goods Receipt, Vendor Invoice), and vendor payment runs.
- **O2C-Engine (Order-to-Cash):** Quote-to-order conversion, contract billing schedules, revenue recognition (ASC 606 / IFRS 15), and accounts receivable dunning.
- **WMS-Edge (Inventory & Warehouse Management):** Lot/serial traceability, bin-level cycle counting, ASN receiving, and automated reorder replenishment.
- **HCM-Pulse (Human Capital & Payroll):** Organization trees, time-and-attendance ingestion, statutory payroll tax calculation, and cost-center labor allocation.

### 1.2 Multi-Tenancy & Data Isolation Model
NexusERP supports two strict tenant isolation topologies on PostgreSQL 16:
1. **Standard Enterprise Tier (Shared Schema + Row-Level Security):** All tenant rows carry a mandatory non-nullable `tenant_id` UUID column. Isolation is enforced at two layers: an ORM query-interceptor that injects `tenant_id` into every `SELECT`/`UPDATE`/`DELETE` predicate, and PostgreSQL Row-Level Security (RLS) policies bound to `app.current_tenant_id`.
2. **Regulated Tier (Dedicated Schema-per-Tenant):** Customers subject to HIPAA, FedRAMP, or strict SOX segmentation receive an isolated database schema (`tenant_<uuid>`) with dedicated KMS-managed envelope encryption keys.

### 1.3 Financial Ledger Immutability & Distributed Transactions
To preserve an auditable financial trail, **posted journal entries (`status = 'POSTED'`) in GL-Core are strictly immutable**. Database triggers block any `UPDATE` or `DELETE` on posted ledger lines. Corrections must be issued as a **Reversal Journal Entry** referencing `reverses_entry_id` with a mandatory `reason_code` and approver stamp.

Cross-module workflows (such as Goods Receipt in `WMS-Edge` -> Accrued Liability in `P2P-Suite` -> General Ledger posting in `GL-Core`) never use distributed two-phase commit (2PC). Instead, every domain service writes state changes and domain events atomically in the same local database transaction using the **Transactional Outbox Pattern**, publishing to Kafka topic `erp.ledger.events.v2`. Downstream failures trigger **Saga compensating transactions**. All financial write APIs require an `Idempotency-Key` (UUIDv4) cached in Redis with a **24-hour TTL** to prevent duplicate postings during network retries.""",
    },
    {
        "page": 2,
        "title": "Page 2: Clean-Core Extensions, API Governance & Legacy Data Migration",
        "content": """## Page 2: Clean-Core Extensions, API Governance & Legacy Data Migration

### 2.1 The Clean-Core Extension Policy
Direct modification of core NexusERP source code, core domain tables, or shared internal libraries for customer-specific customizations is **strictly prohibited**. All tenant customizations must follow the **Clean-Core Extension Architecture** using one of three sanctioned mechanisms:
1. **Custom Field Metadata (`cf_*`):** Tenants can define custom attributes stored in a validated JSONB `custom_fields` column, with a hard ceiling of **40 indexed custom fields per business entity** (e.g., SalesOrder, PurchaseOrder, Vendor).
2. **Event Webhooks:** Outbound signed HMAC-SHA256 webhooks fired asynchronously on lifecycle events (`order.approved`, `invoice.posted`, `stock.below_threshold`).
3. **Out-of-Process Extension Microservices:** Built with the official **`@nexuserp/ext-sdk` (v3.4)**, communicating solely through versioned public APIs and OAuth 2.1 client credentials.

### 2.2 Synchronous vs. Asynchronous API Limits
To protect interactive ERP screens (such as POS checkout, warehouse pick-pack scanning, and financial close dashboards), all synchronous REST and GraphQL APIs enforce:
- A hard **15-second API gateway timeout**.
- A per-tenant rate limit of **500 requests per minute** (burst limit: 100 requests/second).
- Maximum synchronous payload size of **1,000 records** per request.

Bulk ERP imports and exports exceeding **1,000 records** (e.g., master vendor loads, annual budget uploads, historical GL balances) must use the **Async Batch Job API (`/api/v2/batch-jobs`)**. The batch worker streams Parquet or CSV files from object storage and validates records in deterministic chunks of **2,500 rows per batch**, returning a row-level error manifest for any failed records without rolling back valid batches unless `atomic_mode=true` is explicitly requested.

### 2.3 Legacy ERP Data Migration & Valuation Rules
Enterprise ERP cutovers from legacy systems (SAP ECC, Oracle E-Business Suite, or Microsoft Dynamics) follow the mandatory **3-Dress-Rehearsal Rule**:
- **Mock-1 (Schema & Mapping Dry Run):** Validates master data transformations (Chart of Accounts, Vendor Master, Item Master) on a 10% representative sample.
- **Mock-2 (Full-Volume Performance Rehearsal):** Executes 100% production volume migration within the target **8-hour weekend cutover window**.
- **Mock-3 (Zero-Defect Go/No-Go Sign-Off):** Must achieve **0.00 currency variance** reconciling Legacy Trial Balance, AR/AP sub-ledger aging, and Inventory Valuation before production cutover is authorized.

NexusERP v4.2 supports **FIFO (First-In, First-Out)** and **Weighted Average** inventory costing methods configured per legal entity. **LIFO (Last-In, First-Out) is not supported** in NexusERP v4.2; migrating LIFO entities must convert opening inventory layers to FIFO or Weighted Average prior to Mock-2.""",
    },
    {
        "page": 3,
        "title": "Page 3: Quality Gates, Release Management, SOX Compliance & SLAs",
        "content": """## Page 3: Quality Gates, Release Management, SOX Compliance & SLAs

### 3.1 Release Cadence & Zero-Downtime Database Migrations
NexusERP operates on a predictable enterprise release calendar:
- **Monthly Minor Releases:** Deployed on the **First Tuesday of each month between 02:00 and 04:00 UTC** via zero-downtime blue/green traffic shifting.
- **Quarterly Major Schema Releases:** All database changes must follow the **Expand-Contract Migration Pattern** (add nullable columns/dual-write -> backfill -> switch reads -> drop legacy columns in a subsequent release). Schema changes must maintain backward compatibility for at least **2 release cycles**.
- **Emergency Hotfixes:** Require dual sign-off from both the **ERP Release Captain** and the **Domain Architect**.

### 3.2 Engineering Quality Gates & Financial Precision
Every pull request modifying `GL-Core`, `P2P-Suite`, or `O2C-Engine` must pass three automated CI quality gates before merge:
1. **Deterministic Financial Rounding Suite:** All monetary calculations must use decimal arithmetic (never IEEE-754 binary floats) with **4 decimal places internally** and **half-up banker's rounding to 2 decimal places** at presentation/currency-settlement time.
2. **Synthetic End-to-End Reconciliation:** Automated O2C and P2P scenarios must execute end-to-end and assert that `SUM(debits) == SUM(credits)` across all generated sub-ledger and GL entries.
3. **Code Coverage Floor:** Domain service packages must maintain at least **85% branch test coverage**.

### 3.3 SOX Compliance & Segregation of Duties (SoD)
NexusERP enforces **Segregation of Duties (SoD)** natively inside its RBAC policy engine to satisfy Sarbanes-Oxley (SOX) audit controls:
- No single user or service account may simultaneously hold **`vendor.create` and `payment.approve`** permissions.
- No single user or service account may simultaneously hold **`journal.prepare` and `journal.post`** permissions.
- All privileged configuration changes (tax jurisdiction rules, Chart of Accounts edits, approval matrix thresholds, and role grants) are streamed to an **append-only WORM (Write-Once-Read-Many) audit log** retained for **7 years**.

### 3.4 Production Incident SLAs & Month-End Close Freeze
- **Severity 1 (Month-End Close blocker, GL posting outage, or P1 payroll run failure):** **15-minute response SLA**, **2-hour mitigation target**, and automatic paging of the on-call Domain Architect + incident war-room bridge.
- **Severity 2 (Single-module degradation with an operational workaround):** **1-hour response SLA**, **8-hour resolution target**.
- **Month-End Close Freeze:** An automated deployment freeze takes effect from **Business Day -2 through Business Day +3** of every fiscal month-end, blocking all non-emergency schema, workflow, and configuration deployments unless overridden by a VP of Engineering + Controller dual waiver.""",
    },
]


def get_erp_documents() -> list[Document]:
    """Return the 3-page ERP playbook as LangChain Document objects."""
    return [
        Document(
            page_content=str(page["content"]),
            metadata={
                "source": DOCUMENT_TITLE,
                "page": int(page["page"]),
                "page_title": str(page["title"]),
            },
        )
        for page in ERP_PAGES
    ]


def get_full_document_markdown() -> str:
    """Return the complete 3-page document concatenated as readable markdown."""
    return "\n\n---\n\n".join(str(page["content"]) for page in ERP_PAGES)

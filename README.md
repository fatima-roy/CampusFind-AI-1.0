# CampusFind AI — University of Lahore Lost & Found Platform

CampusFind AI is a full-stack, locally verifiable lost and found web application built exclusively for **University of Lahore (UOL)** students using **Python**, **Streamlit**, **SQLite**, and **Sentence Transformers (`all-MiniLM-L6-v2`)**.

---

## Key Features

- **UOL Access & Role Separation**
  - Dedicated **Student Login**, **Student Registration**, and **Admin Login** portals.
  - Registration enforces `@student.uol.edu.pk` **email-domain validation** (live SMTP OTP email verification is intentionally disabled/optional; accounts record `is_email_verified = 0` to distinguish domain validation from email verification).
  - Passwords hashed with `bcrypt` (`password_hash` is stripped from session state).
  - Every page is protected via `require_login()` / `require_admin()`, preventing unauthenticated access and blocking students from admin routes even via direct URL navigation.
- **Finder Flow & Private Details Isolation**
  - Report found items with public details, an optional validated photo (`JPG`/`PNG`, max 5 MB, Pillow integrity verification + safe UUID filenames), and separate **private identifying details** (marks/scratches, contents, unique identifiers, additional notes).
  - Private details are stored in a dedicated SQLite table (`private_details`), excluded from public searches, excluded from claimant/admin queries, and accessible only to the finder and the local AI matcher.
  - Finders can edit and delete their own active listings (with automatic image cleanup).
- **Loser Flow & 100% Local AI Verification**
  - Search active listings by keyword, category, colour, location found, and date range.
  - Submit natural-language ownership verification answers.
  - Local NLP matching (`sentence-transformers` `all-MiniLM-L6-v2` + cosine similarity, zero external/paid APIs) scores each populated private field, normalizes weights across populated fields, and categorizes each field as **Matching information**, **Inconsistent information**, or **Missing information** alongside an overall consistency assessment (`High` / `Medium` / `Low`) and local summary.
  - Finders always make the final Accept / Reject decision.
- **Private 1-to-1 Chat, Notifications & Dual Return Confirmation**
  - Accepting a claim pauses other pending claims on that item and opens a participant-restricted SQLite chat between the finder and accepted claimant.
  - In-app notifications track new claims, claim decisions, new messages, and return confirmations with unread counts.
  - Both the finder and claimant must click **Confirm Return** before the item transitions to `returned` (removed from active search while preserved for admin audit).
- **Admin Moderation Panel**
  - Platform statistics (students, active listings, returned items, pending claims, total items, total claims).
  - Search and manage users, listings, and claim metadata without exposing finder private details.

---

## Project Structure

```text
campusfind/
├── app.py                   # Entry point: Student Login, Register, and Admin Login portals
├── auth.py                  # bcrypt hashing, @student.uol.edu.pk domain validation, login helpers
├── database.py              # Parameterized SQLite layer, schema creation, transactions, demo seeding
├── ai_matcher.py            # Local Sentence Transformers (all-MiniLM-L6-v2) similarity & breakdown
├── utils.py                 # Maroon/white CSS theme, session/role guards, Pillow image security
├── pages/
│   ├── 01_Dashboard.py      # 5-tab Student Dashboard, AI claim review, private chat, returns, alerts
│   ├── 02_Report_Found.py   # Finder flow: report found item + manage active listings
│   ├── 03_Search_Items.py   # Loser flow: search active items + submit verification claim
│   └── 04_Admin.py          # Admin panel (role-protected, privacy-respecting moderation)
├── tests/                   # Automated unit, integration, security, and Streamlit AppTest suites
├── .streamlit/config.toml   # Maroon (#800000) & white Streamlit theme + 5 MB upload limit
├── .env.example             # Safe environment template
├── .gitignore               # Excludes .env, SQLite DB, uploads/, venv/, caches
└── requirements.txt         # Python dependencies
```

---

## Requirements

- **Python** 3.10+ (tested on Python 3.12)
- Dependencies listed in `requirements.txt`:
  - `streamlit>=1.35.0`
  - `bcrypt>=4.1.0`
  - `sentence-transformers>=2.6.0`
  - `python-dotenv>=1.0.0`
  - `Pillow>=10.0.0`
  - `numpy>=1.24.0`
  - `torch>=2.0.0`

---

## Installation Instructions

1. **Navigate to the project directory:**
   ```bash
   cd campusfind
   ```

2. **Create and activate a virtual environment:**
   - **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

---

## Environment Configuration

1. Copy `.env.example` to `.env`:
   - **Windows (PowerShell):** `Copy-Item .env.example .env`
   - **macOS / Linux:** `cp .env.example .env`
2. Edit `.env` and configure your administrator credentials:
   ```env
   ADMIN_EMAIL=admin@uol.edu.pk
   ADMIN_PASSWORD=Admin@CampusFind2024
   ADMIN_NAME=System Administrator

   # Optional future Gmail SMTP OTP verification (disabled by default)
   SMTP_ENABLED=false
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=
   SMTP_PASSWORD=
   ```
   > **Note:** Keep `.env` private (it is listed in `.gitignore`). Student registration validates the `@student.uol.edu.pk` domain without requiring SMTP configuration.

---

## Database Initialization

- SQLite (`campusfind.db`) and all 7 relational tables (`users`, `items`, `private_details`, `claims`, `messages`, `notifications`, `return_confirmations`) are created automatically on first run when `app.py` calls `database.init_db()`.
- Foreign keys (`PRAGMA foreign_keys = ON`) are enforced on every connection.
- On first startup on a fresh database, `init_db()` automatically seeds:
  - **1 Admin account** from `.env` (`ADMIN_EMAIL` / `ADMIN_PASSWORD`)
  - **4 Sample student accounts** (`Password@123`):
    - `ahmed.hassan@student.uol.edu.pk`
    - `fatima.ali@student.uol.edu.pk`
    - `usman.malik@student.uol.edu.pk`
    - `sara.nawaz@student.uol.edu.pk`
  - **4 Sample found items** with isolated private details for immediate demonstration.

---

## AI Model Setup (`all-MiniLM-L6-v2`)

- CampusFind AI runs **100% locally** using `sentence-transformers` with `all-MiniLM-L6-v2` — **no OpenAI, Gemini, or OpenRouter API keys are needed or used**.
- On the first claim evaluation, `sentence-transformers` downloads the `all-MiniLM-L6-v2` weights (~90 MB) from Hugging Face Hub into the local Hugging Face cache and caches the model in memory via `@st.cache_resource` so subsequent claims evaluate immediately without re-downloading.

---

## How to Run the Application

```bash
streamlit run app.py
```

Open the local URL printed in the terminal (typically `http://localhost:8501`).

### Admin Login Setup
- Open the **🛡️ Admin Login** tab on the home page.
- Sign in using the `ADMIN_EMAIL` and `ADMIN_PASSWORD` configured in `.env` (default in `.env`: `admin@uol.edu.pk` / `Admin@CampusFind2024`).

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## Streamlit Community Cloud Deployment

1. Upload the project folder contents to a GitHub repository. Keep `.env`, `.streamlit/secrets.toml`, `campusfind.db`, and `uploads/` out of GitHub.
2. In Streamlit Community Cloud, create an app from the repository and set the main file path to `app.py`.
3. In **App settings → Secrets**, add:

   ```toml
   ADMIN_EMAIL = "admin@uol.edu.pk"
   ADMIN_PASSWORD = "use-a-unique-strong-password"
   ADMIN_NAME = "CampusFind Administrator"
   SMTP_ENABLED = "false"
   ```

4. Select Python 3.11 in the app's deployment settings if the option is available. The AI model downloads on its first use and may take several minutes.
5. After deployment, test student registration, login, reporting an item, image upload, search, claim submission, finder decision, messaging, and admin access.

**Important hosting limitation:** Streamlit Community Cloud's local filesystem is not durable storage. The SQLite database and uploaded images may be reset when the app is redeployed or its environment is recycled. This package is suitable for a short classroom demonstration, but not for reliable long-term use by a whole university. For persistent use, configure an external database and object/file storage.

**Demo accounts:** On a fresh database, the application seeds sample student accounts. Their demo password is `Password@123`. Change/remove these accounts before any public or real-world use. If the database has already been initialized, changing `ADMIN_PASSWORD` in Secrets does not automatically change the existing admin user's password.

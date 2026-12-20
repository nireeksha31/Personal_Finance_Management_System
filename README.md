# Personal Finance Management System — FinLedger

A complete, modern, secure, and fully functional Personal Finance Management System built strictly with **Python, Flask, SQLite, HTML5, CSS3, Bootstrap 5, Vanilla JavaScript, Bootstrap Icons, and Chart.js**.

---

## Features

- **Authentication & Security:** Registration (defaults to `Regular User`), Login/Logout, scrypt password hashing, session hardening, CSRF protection, password change, profile management, and practical SHA-256 single-use Forgot Password flow (optional SMTP or clearly-labeled local dev reset link).
- **Role-Based Access Control (RBAC):**
  - **Admin:** Manage users, assign roles, activate/deactivate accounts, manage global default categories, view aggregate system statistics, audit logs, and app settings. **Cannot** view users' private financial records (strictly blocked with `403 Forbidden`).
  - **Regular User:** Complete personal finance suite with strict ownership isolation. Can explicitly grant/revoke read-only section access to Viewer accounts.
  - **Viewer:** Dedicated read-only dashboard showing only sections explicitly shared with them. Cannot add, edit, delete records, or modify settings/roles.
- **Core Finance Modules:** Income & Expense CRUD (synced atomically to a unified `transactions` ledger), CSV Bank Statement Import with auto-detection, auto-categorization keyword rules, interactive preview/edit, SHA-256 duplicate prevention, and import history.
- **Planning & Wealth:** Monthly/category Budgets with configurable warning thresholds and alerts, Savings Goals with contributions and completion tracking, manual Investments & Mutual Funds tracking with P&L and return %, Insurance policies with renewal alerts, Income Allocation planner (with 50/30/20 and custom presets), Reminders & in-app Notifications.
- **Analytics & Reports:** Dynamic Chart.js dashboards, Daily/Weekly/Monthly/Yearly/Income/Expense/Category/Savings/Investment reports, printable layout, and formula-injection-safe CSV exports.
- **Modern UI:** Responsive sidebar navigation, top bar, notifications center, and Light/Dark mode persisted per user.

---

## Initial Demo Accounts

On the first run, the application seeds Admin, Regular User, and Viewer demo accounts with unique randomly generated passwords. In development, credentials are written locally to `instance/.demo_credentials`, which is excluded from Git. Production never writes generated credentials to a file; create or reset the Admin account using the deployment instructions below.

---

## Installation & Execution (Windows PowerShell)

### 1. Open the project in VS Code
```powershell
cd C:\Users\admin\OneDrive\Desktop\Personal_Finance_Management_System
code .
```

### 2. Check Python installation
```powershell
python --version
```
(Python 3.10 or newer is recommended.)

### 3. Create a virtual environment
```powershell
python -m venv .venv
```

### 4. Activate the virtual environment
```powershell
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.)*

### 5. Install dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 6. Initialize the SQLite database
The database initializes and seeds automatically on first startup, or you can initialize it explicitly with:
```powershell
python -c "from app import create_app; create_app(); print('Database ready at database/finance.db')"
```

### 7. Run the Flask application
```powershell
python app.py
```

### 8. Open the application in your browser
Navigate to:
```
http://127.0.0.1:5000
```

---

## Running Automated Tests

```powershell
pytest -v
```

The test suite covers authentication, password reset, CSRF protection, RBAC decorators, Admin privacy isolation, Viewer read-only enforcement, user data isolation, income/expense CRUD, CSV bank statement upload & duplicate prevention, budgets & alerts, savings goals, investments, insurance, income allocations, reports, CSV exports, and database persistence across restarts.

---

## Optional SMTP Configuration (Forgot Password Emails)

By default (`APP_ENV=development`), when no SMTP server is configured, the forgot-password page displays a clearly-labeled local single-use reset link for testing. To send real emails, set environment variables before running `python app.py`:

```powershell
$env:APP_ENV="production"
$env:MAIL_SERVER="smtp.example.com"
$env:MAIL_PORT="587"
$env:MAIL_USERNAME="your-user"
$env:MAIL_PASSWORD="your-app-password"
$env:MAIL_FROM="no-reply@example.com"
```

---

## Render Deployment

Use the following Render build command:

```text
pip install -r requirements.txt
```

Use this production start command:

```text
gunicorn --workers 1 --bind 0.0.0.0:$PORT app:app
```

Attach a persistent disk mounted at `/var/data`, then set these environment variables in Render:

| Variable | Value |
| :--- | :--- |
| `APP_ENV` | `production` |
| `SECRET_KEY` | A securely generated, stable value of at least 32 characters |
| `SESSION_COOKIE_SECURE` | `1` |
| `DATABASE_PATH` | `/var/data/finance.db` |
| `UPLOAD_FOLDER` | `/var/data/uploads` |

Set `SECRET_KEY` in Render's environment settings; do not put it in source control. Both the SQLite database and uploaded statement files must use the persistent disk or they can be lost when the service restarts or redeploys. Keep the service to one instance when using SQLite.

To securely create or reset an Admin account after setting the production environment variables, open the Render Shell and run:

```text
flask --app app create-admin
```

The command prompts for account details and a password without echoing the password. On a new database, use the seeded Admin username to reset that account, or enter another unused username to create an Admin. The password is stored only as a hash in SQLite and is not printed.
## Live Demo

My Personal Finance Management System is deployed and available online.

**Live Website:** https://personal-finance-management-system-w7du.onrender.com

# Waste Management System

A Python Flask and SQLite web application for managing customers, waste collection requests, collection teams, waste processing records, reports and users.

## Requirements
- Python 3.10+
- pip

## Installation
Open a terminal in this folder and run:

```bash
python -m venv venv
```

Activate the virtual environment:

Windows:
```bash
venv\\Scripts\\activate
```

macOS/Linux:
```bash
source venv/bin/activate
```

Install packages:
```bash
pip install -r requirements.txt
```

Run the application:
```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

## Initial login
- Username: `admin`
- Password: `Admin@123`

Change the default password and set a strong `SECRET_KEY` before deployment. The app creates `waste_management.db` automatically on first run.

## Notes
This is a local-development starter application. Before production use, add CSRF protection, password-change functionality, stronger validation, secure deployment configuration, backups, audit logging and HTTPS. Chart.js is loaded from a CDN, so dashboard charts require internet access.

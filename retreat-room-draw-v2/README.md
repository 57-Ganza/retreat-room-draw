# Retreat Room Draw V2

A Flask app for random retreat room assignments with a private admin portal.

## Login

- Username: `admin`
- Password: `admin123`

## Run locally

```powershell
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

Admin:

```text
http://127.0.0.1:5000/login
```

## Important

Do not open the HTML files with Live Server. Use Flask at port 5000.

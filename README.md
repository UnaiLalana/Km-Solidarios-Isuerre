# 🚴 Km Solidarios

**Km Solidarios** is a web-based bicycle reservation system designed for solidarity events and charity runs. Built with **Django**, it provides a streamlined way for participants to book specific time slots on available bicycles, ensuring a smooth and organized event experience.

---

## ✨ Key Features

- **Interactive Grid View**: A clear, real-time visualization of all bicycles and their assigned time slots.
- **Smart Reservation States**:
  - 🟢 **Libre (Free)**: Available for booking.
  - 🟡 **Bloqueada (Blocked)**: Temporarily held for 2 minutes while a participant fills out their details to prevent double bookings.
  - 🔴 **Ocupada (Occupied)**: Successfully reserved and confirmed.
- **DNI Validation**: Integrated logic to validate Spanish DNI numbers, ensuring participant data accuracy.
- **Admin Management**: Secure routes for event administrators to view participant details and cancel reservations if necessary.
- **Auto-Cleanup**: Automatically releases expired temporary blocks to keep slots available.

---

## 🛠️ Tech Stack

- **Framework**: [Django 6.0+](https://www.djangoproject.com/)
- **Language**: [Python 3.13+](https://www.python.org/)
- **Package Manager**: [uv](https://github.com/astral-sh/uv)
- **Database**: SQLite (development), PostgreSQL (production)
- **Styling**: Tailwind CSS

---

## 🚀 Getting Started

### 1. Prerequisites
Ensure you have **Python 3.13+** and **uv** installed. If you don't have `uv`, you can install it via:
```bash
curl -LsSf https://astral-sh/uv/install.sh | sh
```

### 2. Installation
Clone the repository and sync the environment:
```bash
git clone https://github.com/your-username/km_solidarios.git
cd km_solidarios
uv sync
```

### 3. Database Setup
Run migrations to create the database schema:
```bash
uv run python manage.py migrate
```

Populate the database with initial bicycles and time slots:
```bash
uv run python manage.py shell < populate_db.py
```

*(Optional) Create a superuser for admin access:*
```bash
uv run python manage.py createsuperuser
```

### 4. Running the Project
Start the development server:
```bash
uv run python manage.py runserver
```
Visit `http://127.0.0.1:8000` in your browser to see the application in action.

---

## 📂 Project Structure

- `inscripciones/`: Core app containing models, views, and reservation logic.
- `config/`: Project settings and main URL configuration.
- `templates/`: HTML templates for the grid view, reservation form, and admin tools.
- `static/`: CSS and assets for the frontend.
- `populate_db.py`: Script to initialize bicycles and time slots.

---

## Future Features

- Deploy in Render and connect to a PostgreSQL database.
- Add more time slots.
- Add more features.
- Scale to bigger website
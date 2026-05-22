# 📈 Trade Performance Tracker

A modern AI-powered trading journal and performance analytics platform built with Django and Python.

This platform helps traders:

- Track and analyze trades
- Monitor strategy performance
- Journal emotions and psychology
- Visualize equity growth
- Detect behavioral patterns
- Improve discipline and consistency

Designed for discretionary traders, prop firm traders, and systematic traders who want deeper insights into their trading performance.

---

# ✨ Features

## 📊 Trading Dashboard

- Equity curve visualization
- Total P&L tracking
- Win rate analytics
- Average trade statistics
- Strategy consistency gauge
- Trade filtering system

---

## 📓 Smart Trading Journal

- Journal every trade
- Upload chart screenshots
- Track emotions during trades
- Session tagging (London, NY, Asia)
- AI-generated psychological feedback

---

## 🧠 AI Trading Psychology Feedback

Integrated AI system that analyzes:

- Emotional state
- Revenge trading
- Fear / hesitation
- Missed opportunities
- Trading discipline

The system provides personalized feedback based on journal entries.

---

## 🎯 Strategy Performance Tracking

Track:

- Wins / losses per strategy
- Total strategy P&L
- Strategy consistency
- Followed vs emotional trades

This helps traders identify:

✅ profitable habits  
❌ emotional mistakes

---

## 🔄 MT5 Trade Auto Collection

Automatically import trade history from MetaTrader 5.

Features include:

- MT5 deal aggregation
- Duplicate trade prevention
- Real trade reconstruction
- Position-based trade tracking

The system converts raw MT5 deals into clean closed trades like:

```text
BUY 1.00 XAUUSD @ 2400 → TP @ 2410 = +100
SELL 0.50 EURUSD @ 1.09000 → SL @ 1.09100 = -50
```

---

# 🛠 Tech Stack

## Backend

- Python
- Django
- SQLite / PostgreSQL
- MT5 Python API

---

## Frontend

- HTML
- Tailwind CSS
- JavaScript
- Chart.js

---

## AI Integration

- OpenAI-compatible APIs
- DeepSeek V3

---

# 🚀 Installation

## 1️⃣ Clone Repository

```bash
git clone https://github.com/yourusername/trade-performance-tracker.git
cd trade-performance-tracker
```

---

## 2️⃣ Create Virtual Environment

```bash
python -m venv venv
```

Activate environment:

### Windows

```bash
venv\Scripts\activate
```

### Linux / Mac

```bash
source venv/bin/activate
```

---

## 3️⃣ Install Dependencies

```bash
pip install -r requirements.txt
```

---

## 4️⃣ Configure Environment Variables

Create a `.env` file:

```env
API_TOKEN=your_api_key
```

---

## 5️⃣ Run Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

---

## 6️⃣ Create Superuser

```bash
python manage.py createsuperuser
```

---

## 7️⃣ Run Server

```bash
python manage.py runserver
```

---

# 📂 Project Structure

```text
trade_tracker/
│
├── trading/
│   ├── models.py
│   ├── views.py
│   ├── forms.py
│   ├── signals.py
│   ├── utils.py
│   ├── templates/
│   └── static/
│
├── media/
├── db.sqlite3
└── manage.py
```

---

# 🧠 Future Roadmap

## Planned Features

- ML pattern recognition
- Mobile application
- Risk management engine
- Trade replay system
- Broker API integrations
- Advanced analytics
- AI trade review assistant
- Trading discipline scoring
- Cloud synchronization

---

# 🎯 Vision

The goal of this project is to become a complete:

> Trading Operating System

A platform that combines:

- psychology
- analytics
- journaling
- automation
- AI insights
- strategy optimization

into one integrated environment.

---

# 🤝 Contributing

Contributions are welcome.

Ideas:
- UI improvements
- Analytics systems
- ML models
- Broker integrations
- Security improvements

---

# 📜 License

MIT License

---

# 👨‍💻 Author

Built by a self-taught developer and trader focused on combining:

- trading
- AI
- analytics
- automation
- psychology

into one modern platform.

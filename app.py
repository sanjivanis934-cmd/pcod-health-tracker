from googleapiclient.discovery import build
from flask import Flask, render_template, request, redirect, session, send_file
import sqlite3
from datetime import datetime, timedelta
from collections import Counter
from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import random
from config import *

import requests

app = Flask(__name__)
app.secret_key = "secret123"


# =========================
# DATABASE
# =========================
def init_db():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            password TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS tracker (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            date TEXT,
            symptoms TEXT,
            mood TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS daily_routine (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            date TEXT,
            water INTEGER,
            exercise TEXT,
            sleep INTEGER,
            food TEXT,
            exercise_done TEXT,
            diet_done TEXT,
            water_done TEXT,
            sleep_done TEXT,
            score INTEGER
        )
    ''')

    conn.commit()
    conn.close()


def upgrade_daily_routine():
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    columns_to_add = [
        "exercise TEXT",
        "exercise_done TEXT",
        "diet_done TEXT",
        "water_done TEXT",
        "sleep_done TEXT",
        "score INTEGER"
    ]

    for column in columns_to_add:
        try:
            c.execute(f"ALTER TABLE daily_routine ADD COLUMN {column}")
        except sqlite3.OperationalError:
            pass

    conn.commit()
    conn.close()


init_db()
upgrade_daily_routine()



def get_weather(city="Pune"):
    API_KEY = WEATHER_API_KEY

    url = f"https://api.openweathermap.org/data/2.5/weather?q={city}&appid={API_KEY}&units=metric"

    try:
        response = requests .get(url)
        data = response.json()

        temp = data["main"]["temp"]
        humidity = data["main"]["humidity"]
        weather = data["weather"][0]["main"]

        # Water recommendation
        if temp >= 35:
            water_goal = 4000
        elif temp >= 30:
            water_goal = 3500
        elif temp >= 25:
            water_goal = 3000
        else:
            water_goal = 2500

        return {
            "city": city,   
            "temp": temp,
            
            "humidity": humidity,
            "weather": weather,
            "water_goal": water_goal
        }

    except Exception:
        return {
            "city": city,
            "temp": "--",
            
            "humidity": "--",
            "weather": "Unavailable",
            "water_goal": 2000
        }
    


    def get_youtube_videos(query):
 
     API_KEY = YOUTUBE_API_KEY

    youtube = build(
        "youtube",
        "v3",
        developerKey=API_KEY
    )

    request = youtube.search().list(
        q=query,
        part="snippet",
        maxResults=4,
        type="video"
    )

    response = request.execute()

    videos = []

    for item in response["items"]:

        videos.append({

            "title": item["snippet"]["title"],

            "thumbnail": item["snippet"]["thumbnails"]["high"]["url"],

            "url": "https://www.youtube.com/watch?v=" + item["id"]["videoId"]

        })

    return videos

def analyze_food(food_name):

    url = "https://api.nal.usda.gov/fdc/v1/foods/search"

    params = {
        "api_key": USDA_API_KEY,
        "query": food_name,
        "pageSize": 1
    }

    try:
        response = requests.get(url, params=params)

        data = response.json()

        if "foods" not in data or len(data["foods"]) == 0:
            return None

        food = data["foods"][0]

        nutrients = {}

        for nutrient in food.get("foodNutrients", []):

            name = nutrient.get("nutrientName")

            value = nutrient.get("value")

            nutrients[name] = value

        return {

            "name": food.get("description"),

            "calories": nutrients.get("Energy", 0),

            "protein": nutrients.get("Protein", 0),

            "carbs": nutrients.get("Carbohydrate, by difference", 0),

            "fat": nutrients.get("Total lipid (fat)", 0)

        }

    except Exception as e:

        print(e)

        return None
    

    

# =========================
# HOME / DASHBOARD
# =========================
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM tracker WHERE user_id=? ORDER BY date", (session['user_id'],))
    data = c.fetchall()

    # -------- DEFAULT VALUES --------
    next_period = None
    days_left = None
    cycle_type = None
    ovulation_date = None
    fertile_start = None
    fertile_end = None
    risk_alert = None

    suggestions = []
    frequent_symptoms = []
    all_symptoms = []
    cycle_lengths = []

    # -------- SYMPTOMS --------
    for row in data:
        if row[3]:
            for s in row[3].split(','):
                all_symptoms.append(s.strip())

    if all_symptoms:
        count = Counter(all_symptoms)
        frequent_symptoms = [k for k, v in count.items() if v >= 2]

    # -------- CYCLE CALC --------
    if len(data) >= 2:
        for i in range(1, len(data)):
            try:
                d1 = datetime.strptime(data[i - 1][2], "%Y-%m-%d")
                d2 = datetime.strptime(data[i][2], "%Y-%m-%d")
                cycle_lengths.append((d2 - d1).days)
            except Exception:
                continue

    if cycle_lengths:
        avg_cycle = sum(cycle_lengths) // len(cycle_lengths)

        last_date = datetime.strptime(data[-1][2], "%Y-%m-%d")
        next_date = last_date + timedelta(days=avg_cycle)

        next_period = next_date.strftime("%Y-%m-%d")
        days_left = (next_date - datetime.today()).days

        ovulation = next_date - timedelta(days=14)
        ovulation_date = ovulation.strftime("%Y-%m-%d")

        fertile_start = (ovulation - timedelta(days=2)).strftime("%Y-%m-%d")
        fertile_end = (ovulation + timedelta(days=2)).strftime("%Y-%m-%d")

        cycle_type = "Regular" if max(cycle_lengths) - min(cycle_lengths) <= 5 else "Irregular"

    # -------- SUGGESTIONS --------
    for sym in frequent_symptoms:
        s = sym.lower()
        if "acne" in s:
            suggestions.append("Avoid oily food & drink more water")
        if "weight" in s:
            suggestions.append("Exercise daily")
        if "hair" in s:
            suggestions.append("Increase protein intake")
        if "stress" in s or "mood" in s:
            suggestions.append("Meditation & proper sleep")

    # -------- DIET --------
    diet_plan = []
    avoid_foods = []
    lifestyle_tips = []

    for sym in frequent_symptoms:
        s = sym.lower()

        if "acne" in s:
            diet_plan.append("Eat fruits & vegetables")
            avoid_foods.append("Avoid oily & junk food")

        if "weight" in s:
            diet_plan.append("High fiber diet (oats, salad)")
            avoid_foods.append("Avoid sugar & processed food")

        if "hair" in s:
            diet_plan.append("Protein rich foods (eggs, sprouts, nuts)")

        if "irregular" in s:
            diet_plan.append("Iron rich foods (spinach, dates)")
            lifestyle_tips.append("Maintain daily routine")

        if "stress" in s or "mood" in s:
            lifestyle_tips.append("Yoga, meditation & proper sleep")

    # -------- RISK --------
    if cycle_type == "Irregular":
        risk_alert = "⚠️ Irregular cycle detected"

    # -------- COMPANION --------
    companion_message = "💜 Take care of yourself today!"

    lower_symptoms = [s.lower() for s in frequent_symptoms]

    if cycle_type == "Irregular":
        companion_message = "⚠️ Your cycle looks irregular. Don’t worry, small lifestyle changes can help 💜"
    elif any("stress" in s for s in lower_symptoms):
        companion_message = "😌 You seem stressed. Take a deep breath & relax!"
    elif any("hair" in s for s in lower_symptoms):
        companion_message = "💡 Hair fall detected. Increase protein intake 💜"
    elif next_period:
        if days_left is not None and days_left <= 2:
            companion_message = "🩸 Your period is near. Stay prepared!"
        else:
            companion_message = "🌸 You're doing great! Keep tracking your health 💜"

    # -------- HEALTH SCORE --------
    health_score = 100
    if any("stress" in s for s in lower_symptoms):
        health_score -= 20
    if any("weight gain" in s for s in lower_symptoms):
        health_score -= 15
    if cycle_type == "Irregular":
        health_score -= 25

    # -------- DAILY TIP --------
    tips = [
        "Drink at least 2L water 💧",
        "Do 20 min walking 🚶‍♀️",
        "Sleep 7-8 hours 😴",
        "Avoid junk food 🍔"
    ]
    daily_tip = random.choice(tips)

    # -------- DAILY STREAK FOR DASHBOARD --------
    c.execute("""
        SELECT date FROM daily_routine
        WHERE user_id=? AND exercise_done='Yes'
        ORDER BY date DESC
    """, (session['user_id'],))
    streak_dates = [row[0] for row in c.fetchall()]

    daily_streak = 0
    today = datetime.today()

    for i, d in enumerate(streak_dates):
        if datetime.strptime(d, "%Y-%m-%d").date() == (today - timedelta(days=i)).date():
            daily_streak += 1
        else:
            break

    # -------- DAILY HEALTH SUMMARY --------
    c.execute("""
        SELECT date, water_done, exercise_done, sleep_done, diet_done, score
        FROM daily_routine
        WHERE user_id=?
        ORDER BY date DESC
        LIMIT 1
    """, (session['user_id'],))
    today_data = c.fetchone()

    today_score = 0
    water_status = "Not tracked"
    exercise_status = "Not tracked"
    sleep_status = "Not tracked"
    diet_status = "Not tracked"
    daily_message = "Track your daily routine to see your health summary 💜"

    if today_data:
        water_status = today_data[1] if today_data[1] else "No"
        exercise_status = today_data[2] if today_data[2] else "No"
        sleep_status = today_data[3] if today_data[3] else "No"
        diet_status = today_data[4] if today_data[4] else "No"
        today_score = today_data[5] if today_data[5] is not None else 0

        if today_score == 100:
            daily_message = "Amazing 💜 You completed all daily health goals today!"
        elif today_score >= 75:
            daily_message = "Great job ✨ You are doing really well today."
        elif today_score >= 50:
            daily_message = "Good start 🌸 Try to complete a few more goals."
        else:
            daily_message = "Let’s improve step by step 💪 Start with water and sleep."

    conn.close()

    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("SELECT city FROM users WHERE id=?", (session['user_id'],))
    row = c.fetchone()

    city = row[0] if row and row[0] else "Pune"

    conn.close()

    weather = get_weather(city)


    return render_template(
        'index.html',
        data=data,
        next_period=next_period,
        days_left=days_left,
        cycle_type=cycle_type,
        ovulation_date=ovulation_date,
        fertile_start=fertile_start,
        fertile_end=fertile_end,
        frequent_symptoms=frequent_symptoms,
        suggestions=suggestions,
        risk_alert=risk_alert,
        diet_plan=diet_plan,
        avoid_foods=avoid_foods,
        lifestyle_tips=lifestyle_tips,
        companion_message=companion_message,
        health_score=health_score,
        daily_tip=daily_tip,
        today_score=today_score,
        water_status=water_status,
        exercise_status=exercise_status,
        sleep_status=sleep_status,
        diet_status=diet_status,
        daily_streak=daily_streak,
        daily_message=daily_message,
        weather=weather,
        )


# =========================
# REPORTS
# =========================
@app.route('/reports')
def reports():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM tracker WHERE user_id=? ORDER BY date", (session['user_id'],))
    data = c.fetchall()
    conn.close()

    cycle_lengths = []
    all_symptoms = []

    for i in range(1, len(data)):
        try:
            d1 = datetime.strptime(data[i - 1][2], "%Y-%m-%d")
            d2 = datetime.strptime(data[i][2], "%Y-%m-%d")
            cycle_lengths.append((d2 - d1).days)
        except Exception:
            continue

    avg_cycle = sum(cycle_lengths) // len(cycle_lengths) if cycle_lengths else 0

    for row in data:
        if row[3]:
            for s in row[3].split(','):
                all_symptoms.append(s.strip())

    count = Counter(all_symptoms)
    labels = list(count.keys())
    values = list(count.values())

    cycle_labels = []
    cycle_values = []

    for i in range(1, len(data)):
        try:
            d1 = datetime.strptime(data[i - 1][2], "%Y-%m-%d")
            d2 = datetime.strptime(data[i][2], "%Y-%m-%d")
            cycle_labels.append(data[i][2])
            cycle_values.append((d2 - d1).days)
        except Exception:
            continue

    suggestions = []
    for sym in labels:
        if "Acne" in sym:
            suggestions.append("Avoid oily food & drink more water")
        if "Weight Gain" in sym:
            suggestions.append("Exercise regularly")
        if "Stress" in sym:
            suggestions.append("Try meditation")

    return render_template(
        'reports.html',
        avg_cycle=avg_cycle,
        labels=labels,
        values=values,
        cycle_labels=cycle_labels,
        cycle_values=cycle_values,
        suggestions=suggestions,
        data=data
    )


# =========================
# ADD ENTRY
# =========================
@app.route('/add', methods=['POST'])
def add():
    if 'user_id' not in session:
        return redirect('/login')

    date = request.form['date']
    symptoms = request.form.get('symptoms')
    custom_symptoms = request.form.get('custom_symptoms')

    if custom_symptoms:
        symptoms = (symptoms + ", " if symptoms else "") + custom_symptoms

    mood = request.form.get('mood')
    custom_mood = request.form.get('custom_mood')

    if custom_mood:
        mood = (mood + ", " if mood else "") + custom_mood

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute(
        "INSERT INTO tracker (user_id, date, symptoms, mood) VALUES (?, ?, ?, ?)",
        (session['user_id'], date, symptoms, mood)
    )
    conn.commit()
    conn.close()

    return redirect('/')


# =========================
# DAILY ROUTINE
# =========================
@app.route('/daily', methods=['GET', 'POST'])
def daily():
    if 'user_id' not in session:
        return redirect('/login')
    nutrition = None

    if request.method == 'POST':

        # Get form data
        water = int(request.form.get('water', 0))
        sleep = int(request.form.get('sleep', 0))
        food = request.form.get('food', '')
        nutrition = analyze_food(food)

        exercise_done = request.form.get('exercise_done')
        diet_done = request.form.get('diet_done')

        exercise_done = "Yes" if exercise_done == "Yes" else "No"
        diet_done = "Yes" if diet_done == "Yes" else "No"

        # Targets
        water_target = 2000
        sleep_target = 8

        water_done = "Yes" if water >= water_target else "No"
        sleep_done = "Yes" if sleep >= sleep_target else "No"

        # Health Score
        score = 0

        if water_done == "Yes":
            score += 25

        if sleep_done == "Yes":
            score += 25

        if exercise_done == "Yes":
            score += 25

        if diet_done == "Yes":
            score += 25

        conn = sqlite3.connect('database.db')
        c = conn.cursor()

        c.execute("""
        INSERT INTO daily_routine
        (user_id, date, water, exercise, sleep, food,
        exercise_done, water_done, sleep_done, diet_done, score)

        VALUES
        (?, date('now'), ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session['user_id'],
            water,
            exercise_done,
            sleep,
            food,
            exercise_done,
            water_done,
            sleep_done,
            diet_done,
            score
        ))

        conn.commit()
        conn.close()

        return redirect('/daily')

    # -----------------------------
    # Load History
    # -----------------------------

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT date, water_done, exercise_done, sleep_done, diet_done, score
        FROM daily_routine
        WHERE user_id=?
        ORDER BY date DESC
    """, (session['user_id'],))

    history = c.fetchall()

    labels = [row[0] for row in reversed(history)]
    scores = [row[5] if row[5] is not None else 0 for row in reversed(history)]

    # -----------------------------
    # User Symptoms
    # -----------------------------

    c.execute("""
        SELECT symptoms
        FROM tracker
        WHERE user_id=?
        ORDER BY date DESC
    """, (session['user_id'],))

    symptom_rows = c.fetchall()

    conn.close()

    all_symptoms = []

    for row in symptom_rows:
        if row[0]:
            for s in row[0].split(','):
                all_symptoms.append(s.strip().lower())

    all_symptoms = list(set(all_symptoms))

    print("Symptoms:", all_symptoms)

    # -----------------------------
# Fetch Live YouTube Videos
# -----------------------------

    video_links = []

    if all_symptoms:

    # First symptom ke basis par videos fetch karenge
     query = f"PCOS {all_symptoms[0]} exercise"

    try:
     video_links = get_youtube_videos(query)

    except Exception as e:
        print("YouTube API Error:", e)
        video_links = []

    


    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("SELECT city FROM users WHERE id=?", (session['user_id'],))
    row = c.fetchone()

    city = row[0] if row else "Pune"

    conn.close()

    weather = get_weather(city)

    return render_template(
        'daily.html',
        video_links=video_links,
        history=history,
        labels=labels,
        scores=scores,
        weather=weather,
        nutrition=nutrition
    )

# =========================
# PROGRESS PAGE
# =========================
@app.route('/progress')
def progress():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("""
        SELECT date, water_done, exercise_done, sleep_done, diet_done, score
        FROM daily_routine
        WHERE user_id=?
        ORDER BY date DESC
        LIMIT 1
    """, (session['user_id'],))
    today_data = c.fetchone()

    c.execute("""
        SELECT date, water_done, exercise_done, sleep_done, diet_done, score
        FROM daily_routine
        WHERE user_id=?
        ORDER BY date DESC
    """, (session['user_id'],))
    history = c.fetchall()

    labels = [row[0] for row in reversed(history)]
    scores = [row[5] if row[5] is not None else 0 for row in reversed(history)]

    today_score = None
    water_status = "Not tracked yet"
    exercise_status = "Not tracked yet"
    sleep_status = "Not tracked yet"
    diet_status = "Not tracked yet"
    daily_streak = 0
    smart_insight = "Start tracking your daily routine to unlock personalized health insights 💜"

    if today_data:
        water_status = today_data[1] if today_data[1] else "No"
        exercise_status = today_data[2] if today_data[2] else "No"
        sleep_status = today_data[3] if today_data[3] else "No"
        diet_status = today_data[4] if today_data[4] else "No"
        today_score = today_data[5] if today_data[5] is not None else 0

    c.execute("""
        SELECT date FROM daily_routine
        WHERE user_id=? AND score > 0
        ORDER BY date DESC
    """, (session['user_id'],))
    streak_dates = [row[0] for row in c.fetchall()]
    conn.close()

    today = datetime.today()
    for i, d in enumerate(streak_dates):
        if datetime.strptime(d, "%Y-%m-%d").date() == (today - timedelta(days=i)).date():
            daily_streak += 1
        else:
            break

    if history:
        water_yes = sum(1 for row in history if row[1] == "Yes")
        sleep_yes = sum(1 for row in history if row[3] == "Yes")
        exercise_yes = sum(1 for row in history if row[2] == "Yes")
        diet_yes = sum(1 for row in history if row[4] == "Yes")

        total_days = len(history)

        if total_days > 0:
            if sleep_yes < total_days // 2:
                smart_insight = "You are doing okay, but sleep needs improvement 😴"
            elif exercise_yes < total_days // 2:
                smart_insight = "Exercise consistency is low. Try to stay active daily 🏃"
            elif water_yes < total_days // 2:
                smart_insight = "Water intake is falling behind. Hydration needs attention 💧"
            elif diet_yes < total_days // 2:
                smart_insight = "Diet consistency is low. Try cleaner meals more often 🥗"
            else:
                smart_insight = "Wonderful consistency! Your routine looks balanced ✨"

                # ---------- Calendar ----------

    calendar_days = []

    for i in range(30):

     if i < len(history):

        if history[i][5] is not None and history[i][5] >= 70:
            calendar_days.append(1)
        else:
            calendar_days.append(0)

    else:
        calendar_days.append(-1)


# ---------- XP ----------

    xp = daily_streak * 20

    level = xp // 100 + 1

    xp_percent = xp % 100

    return render_template(
        'progress.html',
        today_score=today_score,
        water_status=water_status,
        exercise_status=exercise_status,
        sleep_status=sleep_status,
        diet_status=diet_status,
        daily_streak=daily_streak,
        smart_insight=smart_insight,
        history=history,
        labels=labels,
        scores=scores,
        
        calendar_days=calendar_days,
        xp=xp,
        level=level,
        xp_percent=xp_percent
    )


# =========================
# DOWNLOAD PDF
# =========================
@app.route('/download-report')
def download_report():
    file_path = "report.pdf"

    doc = SimpleDocTemplate(file_path)
    styles = getSampleStyleSheet()

    content = []
    content.append(Paragraph("PCOD Health Report", styles['Title']))
    content.append(Paragraph("This report shows your tracked health data.", styles['Normal']))

    doc.build(content)

    return send_file(file_path, as_attachment=True)


# =========================
# AUTH
# =========================
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute(
            "INSERT INTO users (username, password, city) VALUES (?, ?, ?)",
            (request.form['username'], request.form['password'], request.form['city']  )
        )
        conn.commit()
        conn.close()
        return redirect('/login')

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (request.form['username'], request.form['password'])
        )
        user = c.fetchone()
        conn.close()

        if user:
            session['user_id'] = user[0]
            return redirect('/')
        return "Invalid credentials"

    return render_template('login.html')


@app.route('/form')
def form():
    return render_template('form.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


@app.route('/reset-data')
def reset_data():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    c.execute("DELETE FROM tracker WHERE user_id=?", (session['user_id'],))
    c.execute("DELETE FROM daily_routine WHERE user_id=?", (session['user_id'],))

    conn.commit()
    conn.close()

    return redirect('/')


@app.route('/settings')
def settings():
    if 'user_id' not in session:
        return redirect('/login')
    return render_template('settings.html')






@app.route('/change-password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return redirect('/login')

    new_password = request.form['new_password']

    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("UPDATE users SET password=? WHERE id=?", (new_password, session['user_id']))
    conn.commit()
    conn.close()

    return redirect('/settings')



if __name__ == '__main__':
    app.run(debug=True)
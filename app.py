from werkzeug.security import generate_password_hash, check_password_hash
from googleapiclient.discovery import build
from flask import Flask, render_template, request, redirect, session, send_file

import psycopg
from datetime import datetime, timedelta
from collections import Counter

from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet

import random
import requests
import os

from config import *

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")


# =========================
# DATABASE CONNECTION
# =========================

def get_db_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured.")

    return psycopg.connect(DATABASE_URL)


# =========================
# WEATHER
# =========================

def get_weather(city="Pune"):

    API_KEY = WEATHER_API_KEY

    url = (
        f"https://api.openweathermap.org/data/2.5/weather"
        f"?q={city}&appid={API_KEY}&units=metric"
    )

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()

        data = response.json()

        temp = data["main"]["temp"]
        humidity = data["main"]["humidity"]
        weather = data["weather"][0]["main"]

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

    except Exception as e:
        print("Weather API Error:", e)

        return {
            "city": city,
            "temp": "--",
            "humidity": "--",
            "weather": "Unavailable",
            "water_goal": 2000
        }


# =========================
# YOUTUBE VIDEOS
# =========================

def get_youtube_videos(query):

    API_KEY = YOUTUBE_API_KEY

    youtube = build(
        "youtube",
        "v3",
        developerKey=API_KEY
    )

    youtube_request = youtube.search().list(
        q=query,
        part="snippet",
        maxResults=4,
        type="video"
    )

    response = youtube_request.execute()

    videos = []

    for item in response.get("items", []):

        videos.append({
            "title": item["snippet"]["title"],
            "thumbnail": item["snippet"]["thumbnails"]["high"]["url"],
            "url": "https://www.youtube.com/watch?v=" + item["id"]["videoId"]
        })

    return videos


# =========================
# FOOD ANALYSIS
# =========================

def analyze_food(food_name):

    url = "https://api.nal.usda.gov/fdc/v1/foods/search"

    params = {
        "api_key": USDA_API_KEY,
        "query": food_name,
        "pageSize": 1
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=10
        )

        response.raise_for_status()
        data = response.json()

        if not data.get("foods"):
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
        print("Food API Error:", e)
        return None


# =========================
# HOME / DASHBOARD
# =========================

@app.route("/")
def index():

    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                SELECT * FROM tracker
                WHERE user_id=%s
                ORDER BY date
                """,
                (user_id,)
            )

            data = c.fetchall()

            # Default values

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

            # Symptoms

            for row in data:
                if row[3]:
                    for symptom in row[3].split(","):
                        all_symptoms.append(symptom.strip())

            if all_symptoms:
                count = Counter(all_symptoms)

                frequent_symptoms = [
                    k for k, v in count.items() if v >= 2
                ]

            # Cycle calculation

            if len(data) >= 2:

                for i in range(1, len(data)):

                    try:
                        d1 = datetime.strptime(
                            data[i - 1][2], "%Y-%m-%d"
                        )

                        d2 = datetime.strptime(
                            data[i][2], "%Y-%m-%d"
                        )

                        cycle_lengths.append((d2 - d1).days)

                    except Exception:
                        continue

            if cycle_lengths:

                avg_cycle = sum(cycle_lengths) // len(cycle_lengths)

                last_date = datetime.strptime(
                    data[-1][2], "%Y-%m-%d"
                )

                next_date = last_date + timedelta(days=avg_cycle)

                next_period = next_date.strftime("%Y-%m-%d")

                days_left = (next_date - datetime.today()).days

                ovulation = next_date - timedelta(days=14)

                ovulation_date = ovulation.strftime("%Y-%m-%d")

                fertile_start = (
                    ovulation - timedelta(days=2)
                ).strftime("%Y-%m-%d")

                fertile_end = (
                    ovulation + timedelta(days=2)
                ).strftime("%Y-%m-%d")

                cycle_type = (
                    "Regular"
                    if max(cycle_lengths) - min(cycle_lengths) <= 5
                    else "Irregular"
                )

            # Suggestions

            for sym in frequent_symptoms:

                s = sym.lower()

                if "acne" in s:
                    suggestions.append(
                        "Avoid oily food & drink more water"
                    )

                if "weight" in s:
                    suggestions.append("Exercise daily")

                if "hair" in s:
                    suggestions.append("Increase protein intake")

                if "stress" in s or "mood" in s:
                    suggestions.append(
                        "Meditation & proper sleep"
                    )

            # Diet

            diet_plan = []
            avoid_foods = []
            lifestyle_tips = []

            for sym in frequent_symptoms:

                s = sym.lower()

                if "acne" in s:
                    diet_plan.append(
                        "Eat fruits & vegetables"
                    )
                    avoid_foods.append(
                        "Avoid oily & junk food"
                    )

                if "weight" in s:
                    diet_plan.append(
                        "High fiber diet (oats, salad)"
                    )
                    avoid_foods.append(
                        "Avoid sugar & processed food"
                    )

                if "hair" in s:
                    diet_plan.append(
                        "Protein rich foods (eggs, sprouts, nuts)"
                    )

                if "irregular" in s:
                    diet_plan.append(
                        "Iron rich foods (spinach, dates)"
                    )
                    lifestyle_tips.append(
                        "Maintain daily routine"
                    )

                if "stress" in s or "mood" in s:
                    lifestyle_tips.append(
                        "Yoga, meditation & proper sleep"
                    )

            # Risk

            if cycle_type == "Irregular":
                risk_alert = "⚠️ Irregular cycle detected"

            # Companion

            companion_message = "💜 Take care of yourself today!"

            lower_symptoms = [
                s.lower() for s in frequent_symptoms
            ]

            if cycle_type == "Irregular":

                companion_message = (
                    "⚠️ Your cycle looks irregular. "
                    "Don’t worry, small lifestyle changes can help 💜"
                )

            elif any("stress" in s for s in lower_symptoms):

                companion_message = (
                    "😌 You seem stressed. Take a deep breath & relax!"
                )

            elif any("hair" in s for s in lower_symptoms):

                companion_message = (
                    "💡 Hair fall detected. Increase protein intake 💜"
                )

            elif next_period:

                if days_left is not None and days_left <= 2:
                    companion_message = (
                        "🩸 Your period is near. Stay prepared!"
                    )
                else:
                    companion_message = (
                        "🌸 You're doing great! Keep tracking your health 💜"
                    )

            # Health score

            health_score = 100

            if any("stress" in s for s in lower_symptoms):
                health_score -= 20

            if any("weight gain" in s for s in lower_symptoms):
                health_score -= 15

            if cycle_type == "Irregular":
                health_score -= 25

            # Daily tip

            tips = [
                "Drink at least 2L water 💧",
                "Do 20 min walking 🚶‍♀️",
                "Sleep 7-8 hours 😴",
                "Avoid junk food 🍔"
            ]

            daily_tip = random.choice(tips)

            # Daily streak

            c.execute(
                """
                SELECT date FROM daily_routine
                WHERE user_id=%s AND exercise_done='Yes'
                ORDER BY date DESC
                """,
                (user_id,)
            )

            streak_dates = [
                row[0] for row in c.fetchall()
            ]

            daily_streak = 0
            today = datetime.today()

            for i, d in enumerate(streak_dates):

                if datetime.strptime(
                    d, "%Y-%m-%d"
                ).date() == (
                    today - timedelta(days=i)
                ).date():

                    daily_streak += 1

                else:
                    break

            # Daily health summary

            c.execute(
                """
                SELECT date, water_done, exercise_done,
                       sleep_done, diet_done, score
                FROM daily_routine
                WHERE user_id=%s
                ORDER BY date DESC
                LIMIT 1
                """,
                (user_id,)
            )

            today_data = c.fetchone()

            today_score = 0
            water_status = "Not tracked"
            exercise_status = "Not tracked"
            sleep_status = "Not tracked"
            diet_status = "Not tracked"

            daily_message = (
                "Track your daily routine to see your health summary 💜"
            )

            if today_data:

                water_status = today_data[1] or "No"
                exercise_status = today_data[2] or "No"
                sleep_status = today_data[3] or "No"
                diet_status = today_data[4] or "No"

                today_score = (
                    today_data[5]
                    if today_data[5] is not None
                    else 0
                )

                if today_score == 100:
                    daily_message = (
                        "Amazing 💜 You completed all daily health goals today!"
                    )

                elif today_score >= 75:
                    daily_message = (
                        "Great job ✨ You are doing really well today."
                    )

                elif today_score >= 50:
                    daily_message = (
                        "Good start 🌸 Try to complete a few more goals."
                    )

                else:
                    daily_message = (
                        "Let’s improve step by step 💪 "
                        "Start with water and sleep."
                    )

            # User city

            c.execute(
                "SELECT city FROM users WHERE id=%s",
                (user_id,)
            )

            row = c.fetchone()

            city = row[0] if row and row[0] else "Pune"

    weather = get_weather(city)

    return render_template(
        "index.html",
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
        weather=weather
    )


# =========================
# REPORTS
# =========================

@app.route("/reports")
def reports():

    if "user_id" not in session:
        return redirect("/login")

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                SELECT * FROM tracker
                WHERE user_id=%s
                ORDER BY date
                """,
                (session["user_id"],)
            )

            data = c.fetchall()

    cycle_lengths = []
    all_symptoms = []

    for i in range(1, len(data)):

        try:
            d1 = datetime.strptime(
                data[i - 1][2], "%Y-%m-%d"
            )

            d2 = datetime.strptime(
                data[i][2], "%Y-%m-%d"
            )

            cycle_lengths.append((d2 - d1).days)

        except Exception:
            continue

    avg_cycle = (
        sum(cycle_lengths) // len(cycle_lengths)
        if cycle_lengths else 0
    )

    for row in data:

        if row[3]:
            for s in row[3].split(","):
                all_symptoms.append(s.strip())

    count = Counter(all_symptoms)

    labels = list(count.keys())
    values = list(count.values())

    cycle_labels = []
    cycle_values = []

    for i in range(1, len(data)):

        try:
            d1 = datetime.strptime(
                data[i - 1][2], "%Y-%m-%d"
            )

            d2 = datetime.strptime(
                data[i][2], "%Y-%m-%d"
            )

            cycle_labels.append(data[i][2])
            cycle_values.append((d2 - d1).days)

        except Exception:
            continue

    suggestions = []

    for sym in labels:

        if "Acne" in sym:
            suggestions.append(
                "Avoid oily food & drink more water"
            )

        if "Weight Gain" in sym:
            suggestions.append("Exercise regularly")

        if "Stress" in sym:
            suggestions.append("Try meditation")

    return render_template(
        "reports.html",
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

@app.route("/add", methods=["POST"])
def add():

    if "user_id" not in session:
        return redirect("/login")

    entry_date = request.form["date"]

    symptoms = request.form.get("symptoms")
    custom_symptoms = request.form.get("custom_symptoms")

    if custom_symptoms:
        symptoms = (
            (symptoms + ", ") if symptoms else ""
        ) + custom_symptoms

    mood = request.form.get("mood")
    custom_mood = request.form.get("custom_mood")

    if custom_mood:
        mood = (
            (mood + ", ") if mood else ""
        ) + custom_mood

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                INSERT INTO tracker
                (user_id, date, symptoms, mood)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    entry_date,
                    symptoms,
                    mood
                )
            )

    return redirect("/")


# =========================
# DAILY ROUTINE
# =========================

@app.route("/daily", methods=["GET", "POST"])
def daily():

    if "user_id" not in session:
        return redirect("/login")

    nutrition = None

    if request.method == "POST":

        water = int(request.form.get("water", 0))
        sleep = int(request.form.get("sleep", 0))

        food = request.form.get("food", "")

        nutrition = analyze_food(food)

        exercise_done = request.form.get("exercise_done")
        diet_done = request.form.get("diet_done")

        exercise_done = (
            "Yes" if exercise_done == "Yes" else "No"
        )

        diet_done = (
            "Yes" if diet_done == "Yes" else "No"
        )

        # Targets

        water_target = 2000
        sleep_target = 8

        water_done = (
            "Yes" if water >= water_target else "No"
        )

        sleep_done = (
            "Yes" if sleep >= sleep_target else "No"
        )

        # Health score

        score = 0

        if water_done == "Yes":
            score += 25

        if sleep_done == "Yes":
            score += 25

        if exercise_done == "Yes":
            score += 25

        if diet_done == "Yes":
            score += 25

        with get_db_connection() as conn:
            with conn.cursor() as c:

                c.execute(
                    """
                    INSERT INTO daily_routine
                    (
                        user_id, date, water, exercise,
                        sleep, food, exercise_done,
                        water_done, sleep_done,
                        diet_done, score
                    )
                    VALUES (
                        %s, CURRENT_DATE::text, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        session["user_id"],
                        water,
                        exercise_done,
                        sleep,
                        food,
                        exercise_done,
                        water_done,
                        sleep_done,
                        diet_done,
                        score
                    )
                )

        return redirect("/daily")

    # Load history

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                SELECT date, water_done, exercise_done,
                       sleep_done, diet_done, score
                FROM daily_routine
                WHERE user_id=%s
                ORDER BY date DESC
                """,
                (session["user_id"],)
            )

            history = c.fetchall()

            labels = [
                row[0] for row in reversed(history)
            ]

            scores = [
                row[5] if row[5] is not None else 0
                for row in reversed(history)
            ]

            # User symptoms

            c.execute(
                """
                SELECT symptoms
                FROM tracker
                WHERE user_id=%s
                ORDER BY date DESC
                """,
                (session["user_id"],)
            )

            symptom_rows = c.fetchall()

            # User city

            c.execute(
                "SELECT city FROM users WHERE id=%s",
                (session["user_id"],)
            )

            row = c.fetchone()

            city = row[0] if row and row[0] else "Pune"

    all_symptoms = []

    for row in symptom_rows:

        if row[0]:
            for s in row[0].split(","):
                all_symptoms.append(s.strip().lower())

    all_symptoms = list(set(all_symptoms))

    print("Symptoms:", all_symptoms)

    # YouTube videos

    video_links = []

    if all_symptoms:

        query = f"PCOS {all_symptoms[0]} exercise"

        try:
            video_links = get_youtube_videos(query)

        except Exception as e:
            print("YouTube API Error:", e)
            video_links = []

    weather = get_weather(city)

    return render_template(
        "daily.html",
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

@app.route("/progress")
def progress():

    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                SELECT date, water_done, exercise_done,
                       sleep_done, diet_done, score
                FROM daily_routine
                WHERE user_id=%s
                ORDER BY date DESC
                LIMIT 1
                """,
                (user_id,)
            )

            today_data = c.fetchone()

            c.execute(
                """
                SELECT date, water_done, exercise_done,
                       sleep_done, diet_done, score
                FROM daily_routine
                WHERE user_id=%s
                ORDER BY date DESC
                """,
                (user_id,)
            )

            history = c.fetchall()

            labels = [
                row[0] for row in reversed(history)
            ]

            scores = [
                row[5] if row[5] is not None else 0
                for row in reversed(history)
            ]

            today_score = None

            water_status = "Not tracked yet"
            exercise_status = "Not tracked yet"
            sleep_status = "Not tracked yet"
            diet_status = "Not tracked yet"

            daily_streak = 0

            smart_insight = (
                "Start tracking your daily routine "
                "to unlock personalized health insights 💜"
            )

            if today_data:

                water_status = today_data[1] or "No"
                exercise_status = today_data[2] or "No"
                sleep_status = today_data[3] or "No"
                diet_status = today_data[4] or "No"

                today_score = (
                    today_data[5]
                    if today_data[5] is not None
                    else 0
                )

            c.execute(
                """
                SELECT date FROM daily_routine
                WHERE user_id=%s AND score > 0
                ORDER BY date DESC
                """,
                (user_id,)
            )

            streak_dates = [
                row[0] for row in c.fetchall()
            ]

    # Daily streak

    today = datetime.today()

    for i, d in enumerate(streak_dates):

        if datetime.strptime(
            d, "%Y-%m-%d"
        ).date() == (
            today - timedelta(days=i)
        ).date():

            daily_streak += 1

        else:
            break

    # Smart insights

    if history:

        water_yes = sum(
            1 for row in history if row[1] == "Yes"
        )

        sleep_yes = sum(
            1 for row in history if row[3] == "Yes"
        )

        exercise_yes = sum(
            1 for row in history if row[2] == "Yes"
        )

        diet_yes = sum(
            1 for row in history if row[4] == "Yes"
        )

        total_days = len(history)

        if total_days > 0:

            if sleep_yes < total_days // 2:

                smart_insight = (
                    "You are doing okay, but sleep needs improvement 😴"
                )

            elif exercise_yes < total_days // 2:

                smart_insight = (
                    "Exercise consistency is low. "
                    "Try to stay active daily 🏃"
                )

            elif water_yes < total_days // 2:

                smart_insight = (
                    "Water intake is falling behind. "
                    "Hydration needs attention 💧"
                )

            elif diet_yes < total_days // 2:

                smart_insight = (
                    "Diet consistency is low. "
                    "Try cleaner meals more often 🥗"
                )

            else:

                smart_insight = (
                    "Wonderful consistency! "
                    "Your routine looks balanced ✨"
                )

    # Calendar

    calendar_days = []

    for i in range(30):

        if i < len(history):

            if (
                history[i][5] is not None
                and history[i][5] >= 70
            ):
                calendar_days.append(1)

            else:
                calendar_days.append(0)

        else:
            calendar_days.append(-1)

    # XP

    xp = daily_streak * 20

    level = xp // 100 + 1

    xp_percent = xp % 100

    return render_template(
        "progress.html",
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

@app.route("/download-report")
def download_report():

    file_path = "report.pdf"

    doc = SimpleDocTemplate(file_path)

    styles = getSampleStyleSheet()

    content = []

    content.append(
        Paragraph(
            "PCOD Health Report",
            styles["Title"]
        )
    )

    content.append(
        Paragraph(
            "This report shows your tracked health data.",
            styles["Normal"]
        )
    )

    doc.build(content)

    return send_file(
        file_path,
        as_attachment=True
    )


# =========================
# SIGNUP
# =========================

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]
        city = request.form["city"]

        hashed_password = generate_password_hash(password)

        with get_db_connection() as conn:
            with conn.cursor() as c:

                c.execute(
                    """
                    INSERT INTO users
                    (username, password, city)
                    VALUES (%s, %s, %s)
                    """,
                    (username, hashed_password, city)
                )

        return redirect("/login")

    return render_template("signup.html")


# =========================
# LOGIN
# =========================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        with get_db_connection() as conn:
            with conn.cursor() as c:

                c.execute(
                    "SELECT * FROM users WHERE username=%s",
                    (username,)
                )

                user = c.fetchone()

                if user:
                    stored_password = user[2]

                    # Check old plain-text password
                    if stored_password == password:
                        password_ok = True

                        # Convert old password into hashed password
                        hashed_password = generate_password_hash(password)

                        c.execute(
                            "UPDATE users SET password=%s WHERE id=%s",
                            (hashed_password, user[0])
                        )

                    # Check already hashed password
                    else:
                        try:
                            password_ok = check_password_hash(
                                stored_password, password
                            )
                        except (ValueError, TypeError):
                            password_ok = False

                    if password_ok:
                        session["user_id"] = user[0]
                        return redirect("/")

        return "Invalid credentials"

    return render_template("login.html")
# =========================
# FORM
# =========================

@app.route("/form")
def form():
    return render_template("form.html")


@app.route("/track-period")
def track_period():
    if "user_id" not in session:
        return redirect("/login")

    return render_template("form.html")


# =========================
# LOGOUT
# =========================

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# =========================
# RESET DATA
# =========================

@app.route("/reset-data")
def reset_data():

    if "user_id" not in session:
        return redirect("/login")

    user_id = session["user_id"]

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                "DELETE FROM tracker WHERE user_id=%s",
                (user_id,)
            )

            c.execute(
                "DELETE FROM daily_routine WHERE user_id=%s",
                (user_id,)
            )

    return redirect("/")


# =========================
# SETTINGS
# =========================

@app.route("/settings")
def settings():

    if "user_id" not in session:
        return redirect("/login")

    return render_template("settings.html")


# =========================
# CHANGE PASSWORD
# =========================

@app.route("/change-password", methods=["POST"])
def change_password():

    if "user_id" not in session:
        return redirect("/login")

    new_password = request.form["new_password"]

    with get_db_connection() as conn:
        with conn.cursor() as c:

            c.execute(
                """
                UPDATE users
                SET password=%s
                WHERE id=%s
                """,
                (new_password, session["user_id"])
            )

    return redirect("/settings")


# =========================
# RUN APPLICATION
# =========================

if __name__ == "__main__":
    app.run(debug=True)

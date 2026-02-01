#!/usr/bin/env python3
"""
Bike Weather Checker
Sends daily email reports with suitable biking conditions for Eastchester, NY
Cross-checks Google Calendar for conflicts and suggests rescheduling.
"""

import os
import json
import requests
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from pathlib import Path

# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / '.env')

# Google Calendar imports
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# Configuration
# Set these as environment variables or in a .env file (never commit secrets!)
CONFIG = {
    # OpenWeatherMap API (get free key at https://openweathermap.org/api)
    "OPENWEATHER_API_KEY": os.environ.get("OPENWEATHER_API_KEY", ""),

    # Location (default: Eastchester, NY)
    "CITY": os.environ.get("CITY", "Eastchester"),
    "STATE": os.environ.get("STATE", "NY"),
    "COUNTRY": os.environ.get("COUNTRY", "US"),
    "LAT": float(os.environ.get("LAT", "40.9526")),
    "LON": float(os.environ.get("LON", "-73.8087")),

    # Email settings (for Gmail, use App Password: https://myaccount.google.com/apppasswords)
    "EMAIL_FROM": os.environ.get("EMAIL_FROM", ""),
    "EMAIL_TO": os.environ.get("EMAIL_TO", ""),
    "EMAIL_PASSWORD": os.environ.get("EMAIL_PASSWORD", ""),
    "SMTP_SERVER": os.environ.get("SMTP_SERVER", "smtp.gmail.com"),
    "SMTP_PORT": int(os.environ.get("SMTP_PORT", "587")),

    # Biking conditions
    "MIN_TEMP_NO_PRECIP": int(os.environ.get("MIN_TEMP_NO_PRECIP", "33")),
    "MIN_TEMP_WITH_PRECIP": int(os.environ.get("MIN_TEMP_WITH_PRECIP", "45")),

    # Daylight riding hours (24-hour format)
    "RIDE_START_HOUR": int(os.environ.get("RIDE_START_HOUR", "6")),
    "RIDE_END_HOUR": int(os.environ.get("RIDE_END_HOUR", "19")),
}

# Google Calendar API scopes
SCOPES = ['https://www.googleapis.com/auth/calendar.readonly']

# Cities with major airports to check for travel (sorted roughly by distance from NYC)
TRAVEL_CITIES = [
    {"city": "Philadelphia", "state": "PA", "airport": "PHL", "lat": 39.9526, "lon": -75.1652},
    {"city": "Washington", "state": "DC", "airport": "DCA/IAD", "lat": 38.9072, "lon": -77.0369},
    {"city": "Boston", "state": "MA", "airport": "BOS", "lat": 42.3601, "lon": -71.0589},
    {"city": "Charlotte", "state": "NC", "airport": "CLT", "lat": 35.2271, "lon": -80.8431},
    {"city": "Atlanta", "state": "GA", "airport": "ATL", "lat": 33.7490, "lon": -84.3880},
    {"city": "Miami", "state": "FL", "airport": "MIA", "lat": 25.7617, "lon": -80.1918},
    {"city": "Tampa", "state": "FL", "airport": "TPA", "lat": 27.9506, "lon": -82.4572},
    {"city": "Orlando", "state": "FL", "airport": "MCO", "lat": 28.5383, "lon": -81.3792},
    {"city": "Austin", "state": "TX", "airport": "AUS", "lat": 30.2672, "lon": -97.7431},
    {"city": "Dallas", "state": "TX", "airport": "DFW", "lat": 32.7767, "lon": -96.7970},
    {"city": "Houston", "state": "TX", "airport": "IAH", "lat": 29.7604, "lon": -95.3698},
    {"city": "Phoenix", "state": "AZ", "airport": "PHX", "lat": 33.4484, "lon": -112.0740},
    {"city": "San Diego", "state": "CA", "airport": "SAN", "lat": 32.7157, "lon": -117.1611},
    {"city": "Los Angeles", "state": "CA", "airport": "LAX", "lat": 34.0522, "lon": -118.2437},
    {"city": "San Francisco", "state": "CA", "airport": "SFO", "lat": 37.7749, "lon": -122.4194},
    {"city": "Denver", "state": "CO", "airport": "DEN", "lat": 39.7392, "lon": -104.9903},
    {"city": "Las Vegas", "state": "NV", "airport": "LAS", "lat": 36.1699, "lon": -115.1398},
    {"city": "Seattle", "state": "WA", "airport": "SEA", "lat": 47.6062, "lon": -122.3321},
    {"city": "Chicago", "state": "IL", "airport": "ORD", "lat": 41.8781, "lon": -87.6298},
    {"city": "Nashville", "state": "TN", "airport": "BNA", "lat": 36.1627, "lon": -86.7816},
]

def get_google_calendar_service():
    """Authenticate and return Google Calendar service."""
    creds = None
    token_path = Path(__file__).parent / 'token.json'
    credentials_path = Path(__file__).parent / 'credentials.json'

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not credentials_path.exists():
                print("ERROR: credentials.json not found!")
                print("Please download it from Google Cloud Console.")
                print("See setup instructions in README.md")
                return None
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
            creds = flow.run_local_server(port=0)

        with open(token_path, 'w') as token:
            token.write(creds.to_json())

    return build('calendar', 'v3', credentials=creds)

def get_calendar_events(service, start_date, end_date):
    """Get calendar events between start and end dates."""
    events_result = service.events().list(
        calendarId='primary',
        timeMin=start_date.isoformat() + 'Z',
        timeMax=end_date.isoformat() + 'Z',
        singleEvents=True,
        orderBy='startTime'
    ).execute()
    return events_result.get('items', [])

def get_weather_forecast():
    """Fetch 7-day weather forecast from OpenWeatherMap."""
    api_key = CONFIG["OPENWEATHER_API_KEY"]
    lat = CONFIG["LAT"]
    lon = CONFIG["LON"]

    # Using One Call API 3.0 for hourly forecast
    url = f"https://api.openweathermap.org/data/2.5/forecast?lat={lat}&lon={lon}&appid={api_key}&units=imperial"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        print(f"Error fetching weather: {e}")
        return None

def analyze_biking_conditions(weather_data):
    """
    Analyze weather data and return suitable biking windows.
    Returns list of dicts with date, time windows, and conditions.
    """
    if not weather_data or 'list' not in weather_data:
        return []

    suitable_windows = []

    # Group forecast by date
    daily_forecasts = {}
    for item in weather_data['list']:
        dt = datetime.fromtimestamp(item['dt'])
        date_str = dt.strftime('%Y-%m-%d')

        if date_str not in daily_forecasts:
            daily_forecasts[date_str] = []
        daily_forecasts[date_str].append(item)

    for date_str, forecasts in daily_forecasts.items():
        day_windows = []

        for forecast in forecasts:
            dt = datetime.fromtimestamp(forecast['dt'])
            hour = dt.hour

            # Only check during riding hours
            if hour < CONFIG["RIDE_START_HOUR"] or hour >= CONFIG["RIDE_END_HOUR"]:
                continue

            feels_like = forecast['main']['feels_like']

            # Check for precipitation
            has_precip = False
            precip_type = None
            if 'rain' in forecast:
                has_precip = True
                precip_type = 'rain'
            if 'snow' in forecast:
                has_precip = True
                precip_type = 'snow'

            # Check weather conditions
            weather_main = forecast['weather'][0]['main'].lower() if forecast['weather'] else ''
            weather_desc = forecast['weather'][0]['description'] if forecast['weather'] else ''

            if 'rain' in weather_main or 'drizzle' in weather_main:
                has_precip = True
                precip_type = 'rain'
            if 'snow' in weather_main:
                has_precip = True
                precip_type = 'snow'

            # Determine if conditions are suitable
            min_temp = CONFIG["MIN_TEMP_WITH_PRECIP"] if has_precip else CONFIG["MIN_TEMP_NO_PRECIP"]
            is_suitable = feels_like >= min_temp

            # Skip if snowing (regardless of temp)
            if precip_type == 'snow':
                is_suitable = False

            day_windows.append({
                'time': dt.strftime('%I:%M %p'),
                'hour': hour,
                'feels_like': round(feels_like),
                'has_precip': has_precip,
                'precip_type': precip_type,
                'weather': weather_desc,
                'is_suitable': is_suitable,
                'datetime': dt
            })

        if day_windows:
            suitable_count = sum(1 for w in day_windows if w['is_suitable'])
            suitable_windows.append({
                'date': date_str,
                'day_name': datetime.strptime(date_str, '%Y-%m-%d').strftime('%A'),
                'windows': day_windows,
                'has_suitable_time': suitable_count > 0,
                'suitable_count': suitable_count
            })

    return suitable_windows

def check_calendar_conflicts(service, biking_windows):
    """Cross-check biking windows with calendar events and suggest optimal ride times."""
    if not service:
        return biking_windows

    for day in biking_windows:
        date_obj = datetime.strptime(day['date'], '%Y-%m-%d')
        start_of_day = date_obj.replace(hour=0, minute=0, second=0)
        end_of_day = date_obj.replace(hour=23, minute=59, second=59)

        events = get_calendar_events(service, start_of_day, end_of_day)
        day['events'] = []
        day['conflicts'] = []
        day['suggested_ride_times'] = []

        # Parse calendar events into busy periods
        busy_periods = []
        for event in events:
            start = event.get('start', {})
            end = event.get('end', {})

            if 'date' in start:
                event_start = datetime.strptime(start['date'], '%Y-%m-%d')
                event_end = datetime.strptime(end['date'], '%Y-%m-%d')
                is_all_day = True
            else:
                event_start = datetime.fromisoformat(start.get('dateTime', '').replace('Z', '+00:00'))
                event_end = datetime.fromisoformat(end.get('dateTime', '').replace('Z', '+00:00'))
                event_start = event_start.replace(tzinfo=None)
                event_end = event_end.replace(tzinfo=None)
                is_all_day = False

            event_info = {
                'summary': event.get('summary', 'Busy'),
                'start': event_start,
                'end': event_end,
                'is_all_day': is_all_day
            }
            day['events'].append(event_info)

            if is_all_day:
                busy_periods.append((0, 24, event_info['summary']))
            else:
                busy_periods.append((event_start.hour + event_start.minute/60,
                                    event_end.hour + event_end.minute/60,
                                    event_info['summary']))

        # Check each suitable window for conflicts
        for window in day['windows']:
            if window['is_suitable']:
                window_hour = window['hour']
                is_free = True
                blocking_event = None

                for busy_start, busy_end, event_name in busy_periods:
                    if busy_start <= window_hour < busy_end:
                        is_free = False
                        blocking_event = event_name
                        day['conflicts'].append({
                            'window_time': window['time'],
                            'event': event_name,
                            'suggestion': f"'{event_name}' blocks {window['time']}"
                        })
                        break

                window['is_free'] = is_free
                if is_free:
                    day['suggested_ride_times'].append(window)

        # Generate ride recommendation
        if day['suggested_ride_times']:
            free_windows = sorted(day['suggested_ride_times'], key=lambda w: w['hour'])

            # Find the best continuous window
            best_start = free_windows[0]['hour']
            best_end = free_windows[0]['hour'] + 1
            best_temp = free_windows[0]['feels_like']

            current_start = best_start
            current_end = best_start + 1

            for i, w in enumerate(free_windows[1:], 1):
                if w['hour'] <= current_end + 2:  # Allow 3-hour gaps (weather data interval)
                    current_end = w['hour'] + 1
                    best_temp = max(best_temp, w['feels_like'])
                else:
                    if current_end - current_start > best_end - best_start:
                        best_start, best_end = current_start, current_end
                    current_start = w['hour']
                    current_end = w['hour'] + 1

            if current_end - current_start > best_end - best_start:
                best_start, best_end = current_start, current_end

            start_time = datetime.strptime(f"{best_start}:00", "%H:%M").strftime("%I:%M %p").lstrip("0")
            end_time = datetime.strptime(f"{min(best_end + 2, 19)}:00", "%H:%M").strftime("%I:%M %p").lstrip("0")

            day['ride_recommendation'] = {
                'start': start_time,
                'end': end_time,
                'best_temp': best_temp,
                'message': f"Ride between {start_time} - {end_time} ({best_temp}°F)"
            }
        elif day['has_suitable_time'] and day['conflicts']:
            day['ride_recommendation'] = {
                'message': "Good weather available but your calendar is full. Consider rescheduling!"
            }

    return biking_windows

def get_city_weather(city_info):
    """Fetch weather forecast for a specific city."""
    api_key = CONFIG["OPENWEATHER_API_KEY"]
    url = f"https://api.openweathermap.org/data/2.5/forecast?lat={city_info['lat']}&lon={city_info['lon']}&appid={api_key}&units=imperial"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return None

def check_city_biking_conditions(weather_data, city_info):
    """Check if a city has suitable biking weather in the next few days."""
    if not weather_data or 'list' not in weather_data:
        return None

    suitable_days = []
    daily_best = {}

    for item in weather_data['list']:
        dt = datetime.fromtimestamp(item['dt'])
        date_str = dt.strftime('%Y-%m-%d')
        hour = dt.hour

        # Only check during riding hours
        if hour < CONFIG["RIDE_START_HOUR"] or hour >= CONFIG["RIDE_END_HOUR"]:
            continue

        feels_like = item['main']['feels_like']

        # Check for precipitation
        has_precip = False
        precip_type = None
        weather_main = item['weather'][0]['main'].lower() if item['weather'] else ''

        if 'rain' in weather_main or 'drizzle' in weather_main or 'rain' in item:
            has_precip = True
            precip_type = 'rain'
        if 'snow' in weather_main or 'snow' in item:
            has_precip = True
            precip_type = 'snow'

        # Determine if conditions are suitable
        min_temp = CONFIG["MIN_TEMP_WITH_PRECIP"] if has_precip else CONFIG["MIN_TEMP_NO_PRECIP"]
        is_suitable = feels_like >= min_temp and precip_type != 'snow'

        if date_str not in daily_best:
            daily_best[date_str] = {
                'date': date_str,
                'day_name': dt.strftime('%A'),
                'best_temp': feels_like,
                'has_suitable': is_suitable,
                'weather': item['weather'][0]['description'] if item['weather'] else '',
                'has_precip': has_precip
            }
        else:
            if feels_like > daily_best[date_str]['best_temp']:
                daily_best[date_str]['best_temp'] = feels_like
            if is_suitable:
                daily_best[date_str]['has_suitable'] = True

    # Count suitable days
    suitable_count = sum(1 for d in daily_best.values() if d['has_suitable'])

    if suitable_count > 0:
        return {
            'city': city_info['city'],
            'state': city_info['state'],
            'airport': city_info['airport'],
            'suitable_days': suitable_count,
            'daily_forecast': list(daily_best.values())[:5],  # First 5 days
            'best_day': max(daily_best.values(), key=lambda x: x['best_temp'])
        }
    return None

def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two points in miles using Haversine formula."""
    from math import radians, sin, cos, sqrt, atan2

    R = 3959  # Earth's radius in miles

    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))

    return R * c

def find_travel_destinations():
    """Find closest cities with suitable biking weather."""
    print("Checking travel destinations...")
    suitable_destinations = []

    home_lat = CONFIG["LAT"]
    home_lon = CONFIG["LON"]

    for city in TRAVEL_CITIES:
        weather = get_city_weather(city)
        result = check_city_biking_conditions(weather, city)
        if result:
            # Calculate distance from home
            distance = calculate_distance(home_lat, home_lon, city['lat'], city['lon'])
            result['distance_miles'] = round(distance)
            suitable_destinations.append(result)

        # Small delay to avoid API rate limits
        import time
        time.sleep(0.2)

    # Sort by distance (closest first)
    suitable_destinations.sort(key=lambda x: x['distance_miles'])

    return suitable_destinations[:5]  # Return 5 closest with good weather

def generate_email_report(biking_windows, travel_destinations=None):
    """Generate HTML email report."""
    today = datetime.now().strftime('%A, %B %d, %Y')

    html = f"""
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }}
            h1 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
            h2 {{ color: #34495e; margin-top: 30px; }}
            .day {{ background: #f8f9fa; border-radius: 10px; padding: 15px; margin: 15px 0; }}
            .day-header {{ font-size: 18px; font-weight: bold; color: #2c3e50; }}
            .suitable {{ color: #27ae60; }}
            .unsuitable {{ color: #e74c3c; }}
            .window {{ padding: 5px 10px; margin: 5px 0; border-left: 3px solid #ddd; }}
            .window.good {{ border-left-color: #27ae60; background: #e8f5e9; }}
            .window.bad {{ border-left-color: #e74c3c; background: #ffebee; }}
            .conflict {{ background: #fff3cd; border: 1px solid #ffc107; padding: 10px; border-radius: 5px; margin: 10px 0; }}
            .conflict-icon {{ font-size: 20px; }}
            .temp {{ font-weight: bold; }}
            .legend {{ background: #eee; padding: 10px; border-radius: 5px; margin-bottom: 20px; }}
            .emoji {{ font-size: 24px; }}
        </style>
    </head>
    <body>
        <h1>🚴 Bike Weather Report</h1>
        <p><strong>Eastchester, NY</strong> - {today}</p>

        <div class="legend">
            <strong>Conditions:</strong>
            Feels like ≥33°F (no rain) or ≥45°F (with rain) = <span class="suitable">Good to ride!</span>
        </div>
    """

    good_days = []
    for day in biking_windows:
        suitable_windows = [w for w in day['windows'] if w['is_suitable']]
        conflicts = day.get('conflicts', [])

        day_emoji = "🌟" if day['has_suitable_time'] and not conflicts else "⚠️" if day['has_suitable_time'] else "❌"

        html += f"""
        <div class="day">
            <div class="day-header">{day_emoji} {day['day_name']} ({day['date']})</div>
        """

        if day['has_suitable_time']:
            good_days.append(day['day_name'])

            # Show ride recommendation prominently
            if 'ride_recommendation' in day and 'start' in day.get('ride_recommendation', {}):
                rec = day['ride_recommendation']
                html += f"""
                <div style="background: #d4edda; border: 2px solid #28a745; border-radius: 8px; padding: 12px; margin: 10px 0;">
                    <strong style="color: #155724; font-size: 16px;">🚴 Suggested Ride Time:</strong><br>
                    <span style="font-size: 20px; color: #155724;"><strong>{rec['start']} - {rec['end']}</strong></span>
                    <span style="color: #155724;">({rec['best_temp']}°F, calendar is free!)</span>
                </div>
                """
            elif 'ride_recommendation' in day:
                rec = day['ride_recommendation']
                html += f"""
                <div style="background: #fff3cd; border: 2px solid #ffc107; border-radius: 8px; padding: 12px; margin: 10px 0;">
                    <strong style="color: #856404;">⚠️ {rec['message']}</strong>
                </div>
                """

            html += f'<p class="suitable">Weather windows ({day["suitable_count"]} slots):</p>'

            for window in day['windows']:
                if window['is_suitable']:
                    precip_info = f" 🌧️ {window['precip_type']}" if window['has_precip'] else ""
                    is_free = window.get('is_free', True)
                    status = "✓ Free" if is_free else "✗ Busy"
                    status_color = "#27ae60" if is_free else "#e74c3c"
                    html += f"""
                    <div class="window {'good' if is_free else 'bad'}">
                        <strong>{window['time']}</strong> -
                        <span class="temp">{window['feels_like']}°F</span>
                        {precip_info} ({window['weather']})
                        <span style="float: right; color: {status_color}; font-weight: bold;">{status}</span>
                    </div>
                    """

            # Show conflicts summary
            if conflicts:
                html += '<div class="conflict"><span class="conflict-icon">📅</span> <strong>Blocked times:</strong><ul>'
                seen = set()
                for conflict in conflicts:
                    if conflict['suggestion'] not in seen:
                        html += f"<li>{conflict['suggestion']}</li>"
                        seen.add(conflict['suggestion'])
                html += '</ul></div>'
        else:
            html += '<p class="unsuitable">❌ No suitable biking weather this day</p>'

            # Show why
            if day['windows']:
                best_window = max(day['windows'], key=lambda w: w['feels_like'])
                html += f'<p>Best conditions: {best_window["time"]} at {best_window["feels_like"]}°F'
                if best_window['has_precip']:
                    html += f' with {best_window["precip_type"]}'
                html += '</p>'

        html += "</div>"

    # Summary
    if good_days:
        html += f"""
        <h2>📊 Summary</h2>
        <p>Good days to ride this week: <strong>{', '.join(good_days)}</strong></p>
        """
    else:
        html += """
        <h2>📊 Summary</h2>
        <p>Unfortunately, no ideal biking conditions in the next 7 days. Check back tomorrow!</p>
        """

    # Travel destinations section
    if travel_destinations:
        html += """
        <h2>✈️ Travel to Ride</h2>
        <p>If you went to the following cities, you would be able to ride:</p>
        <table style="width: 100%; border-collapse: collapse; margin: 15px 0;">
            <tr style="background: #3498db; color: white;">
                <th style="padding: 10px; text-align: left;">City</th>
                <th style="padding: 10px; text-align: center;">Airport</th>
                <th style="padding: 10px; text-align: center;">Distance</th>
                <th style="padding: 10px; text-align: center;">Good Days</th>
                <th style="padding: 10px; text-align: center;">Best Temp</th>
            </tr>
        """
        for i, dest in enumerate(travel_destinations):
            bg_color = "#f8f9fa" if i % 2 == 0 else "#ffffff"
            html += f"""
            <tr style="background: {bg_color};">
                <td style="padding: 10px;"><strong>{dest['city']}, {dest['state']}</strong></td>
                <td style="padding: 10px; text-align: center;">{dest['airport']}</td>
                <td style="padding: 10px; text-align: center;">{dest['distance_miles']} mi</td>
                <td style="padding: 10px; text-align: center;">{dest['suitable_days']} days</td>
                <td style="padding: 10px; text-align: center;">{dest['best_day']['best_temp']:.0f}°F</td>
            </tr>
            """
        html += "</table>"

        # Show closest destination details
        closest = travel_destinations[0]
        html += f"""
        <div style="background: #e8f5e9; border-left: 4px solid #27ae60; padding: 15px; margin: 15px 0;">
            <strong>🌟 Closest Option: {closest['city']}, {closest['state']}</strong><br>
            Fly into <strong>{closest['airport']}</strong> ({closest['distance_miles']} miles) - {closest['suitable_days']} great biking days!<br>
            Best day: <strong>{closest['best_day']['day_name']}</strong> with temps up to <strong>{closest['best_day']['best_temp']:.0f}°F</strong>
        </div>
        """

    html += """
        <hr>
        <p style="color: #888; font-size: 12px;">
            Generated by Bike Weather Checker 🚴<br>
            Conditions: No precip ≥33°F, With precip ≥45°F
        </p>
    </body>
    </html>
    """

    return html

def send_email(subject, html_content):
    """Send email using SMTP."""
    msg = MIMEMultipart('alternative')
    msg['Subject'] = subject
    msg['From'] = CONFIG['EMAIL_FROM']
    msg['To'] = CONFIG['EMAIL_TO']

    html_part = MIMEText(html_content, 'html')
    msg.attach(html_part)

    try:
        with smtplib.SMTP(CONFIG['SMTP_SERVER'], CONFIG['SMTP_PORT']) as server:
            server.starttls()
            server.login(CONFIG['EMAIL_FROM'], CONFIG['EMAIL_PASSWORD'])
            server.sendmail(CONFIG['EMAIL_FROM'], CONFIG['EMAIL_TO'], msg.as_string())
        print("Email sent successfully!")
        return True
    except Exception as e:
        print(f"Error sending email: {e}")
        return False

def main():
    print("🚴 Bike Weather Checker")
    print("=" * 40)

    # Get weather forecast
    print("Fetching weather forecast...")
    weather_data = get_weather_forecast()

    if not weather_data:
        print("Failed to fetch weather data. Check your API key.")
        return

    # Analyze conditions
    print("Analyzing biking conditions...")
    biking_windows = analyze_biking_conditions(weather_data)

    # Get Google Calendar service
    print("Connecting to Google Calendar...")
    calendar_service = get_google_calendar_service()

    # Check for conflicts
    if calendar_service:
        print("Checking calendar conflicts...")
        biking_windows = check_calendar_conflicts(calendar_service, biking_windows)
    else:
        print("Skipping calendar check (not configured)")

    # Find travel destinations with good weather
    travel_destinations = find_travel_destinations()

    # Generate report
    print("Generating report...")
    report = generate_email_report(biking_windows, travel_destinations)

    # Determine email subject
    good_days = sum(1 for day in biking_windows if day['has_suitable_time'])
    if good_days > 0:
        subject = f"🚴 {good_days} good biking day(s) this week in Eastchester!"
    else:
        subject = "🚴 Bike Weather Report - No ideal conditions this week"

    # Send email
    print("Sending email...")
    if send_email(subject, report):
        print("✅ Daily report sent!")
    else:
        print("❌ Failed to send email. Check your email settings.")

    # Also print summary to console
    print("\n📊 Quick Summary:")
    for day in biking_windows:
        status = "✅" if day['has_suitable_time'] else "❌"
        print(f"  {status} {day['day_name']}: {day['suitable_count']} suitable slots")

    if travel_destinations:
        print("\n✈️ Closest Cities with Good Weather:")
        for dest in travel_destinations:
            print(f"  🌟 {dest['city']}, {dest['state']} ({dest['airport']}) - {dest['distance_miles']} mi: {dest['suitable_days']} good days, up to {dest['best_day']['best_temp']:.0f}°F")

if __name__ == "__main__":
    main()

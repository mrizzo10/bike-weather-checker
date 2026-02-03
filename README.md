# 🚴 Bike Weather Checker

Daily email alerts for suitable biking conditions near you, with Google Calendar integration so you can cancel those meetings and get outside.

## Features

- 7-day weather forecast analysis
- Checks "feels like" temperature and precipitation
- Integrates with Google Calendar to find conflicts
- Sends beautiful HTML email reports
- Runs automatically every morning

## Biking Conditions

| Condition | Minimum "Feels Like" Temp |
|-----------|---------------------------|
| No precipitation | ≥ 33°F |
| With rain | ≥ 45°F |
| Snow | ❌ No riding |

## Setup Instructions

### Step 1: Install Python Dependencies

```bash
cd "/Users/rizzo/Library/CloudStorage/GoogleDrive-mrr318@gmail.com/My Drive/bike_weather_app"
pip3 install -r requirements.txt
```

### Step 2: Get OpenWeatherMap API Key (Free)

1. Go to https://openweathermap.org/api
2. Sign up for a free account
3. Go to "API Keys" in your account
4. Copy your API key

### Step 3: Set Up Gmail App Password

To send emails from Gmail, you need an "App Password":

1. Go to https://myaccount.google.com/apppasswords
2. You may need to enable 2-Factor Authentication first
3. Select "Mail" and "Mac" (or "Other")
4. Click "Generate"
5. Copy the 16-character password (no spaces)

### Step 4: Set Up Google Calendar API

1. Go to https://console.cloud.google.com/
2. Create a new project (or select existing)
3. Enable the "Google Calendar API":
   - Go to "APIs & Services" → "Library"
   - Search for "Google Calendar API"
   - Click "Enable"
4. Create OAuth credentials:
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "OAuth client ID"
   - Select "Desktop application"
   - Download the JSON file
5. Rename the downloaded file to `credentials.json`
6. Move it to this folder:
   ```
   /Users/rizzo/Library/CloudStorage/GoogleDrive-mrr318@gmail.com/My Drive/bike_weather_app/credentials.json
   ```

### Step 5: Configure the Script

Edit `bike_weather_checker.py` and update the CONFIG section:

```python
CONFIG = {
    "OPENWEATHER_API_KEY": "your_api_key_here",
    "EMAIL_FROM": "mrr318@gmail.com",
    "EMAIL_TO": "mrr318@gmail.com",
    "EMAIL_PASSWORD": "your_16_char_app_password",
    # ... rest of config
}
```

Or set environment variables:
```bash
export OPENWEATHER_API_KEY="your_key"
export EMAIL_FROM="mrr318@gmail.com"
export EMAIL_TO="mrr318@gmail.com"
export EMAIL_PASSWORD="your_app_password"
```

### Step 6: Test the Script

```bash
cd "/Users/rizzo/Library/CloudStorage/GoogleDrive-mrr318@gmail.com/My Drive/bike_weather_app"
python3 bike_weather_checker.py
```

The first time you run it, a browser window will open asking you to authorize Google Calendar access. After that, it will save a `token.json` file.

### Step 7: Schedule Daily Runs (Optional)

To run automatically every day at 6:00 AM:

1. Copy the launch agent:
```bash
cp com.rizzo.bikeweather.plist ~/Library/LaunchAgents/
```

2. Load it:
```bash
launchctl load ~/Library/LaunchAgents/com.rizzo.bikeweather.plist
```

To stop automatic runs:
```bash
launchctl unload ~/Library/LaunchAgents/com.rizzo.bikeweather.plist
```

## Sample Email Report

The email includes:
- 🌟 Days with suitable biking weather
- ⚠️ Days with conflicts
- ❌ Days with unsuitable weather
- Temperature and precipitation details
- Calendar conflict warnings with rescheduling suggestions

## Customization

Edit `CONFIG` in the script to change:
- Location (LAT/LON)
- Temperature thresholds
- Riding hours (default 6 AM - 7 PM)
- Email settings

## Troubleshooting

**"credentials.json not found"**
- Download OAuth credentials from Google Cloud Console

**"Error fetching weather"**
- Check your OpenWeatherMap API key
- Free tier has rate limits (60 calls/minute)

**"Error sending email"**
- Verify Gmail App Password (not your regular password)
- Make sure 2FA is enabled on your Google account

**Calendar not showing events**
- Re-run the script to refresh authentication
- Delete `token.json` and re-authorize

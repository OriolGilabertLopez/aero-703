import os
from datetime import datetime, timedelta
from garminconnect import Garmin
from supabase import create_client

# 1. Conectar con Supabase usando secretos de GitHub
sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

# 2. Iniciar sesión en Garmin Connect
garmin = Garmin(os.environ["GARMIN_EMAIL"], os.environ["GARMIN_PASSWORD"])
garmin.login()

# 3. Descargar últimas 15 actividades
activities = garmin.get_activities(0, 15)

def map_sport(type_key):
    t = (type_key or "").lower()
    if "run" in t: return "running"
    if "cycl" in t or "bik" in t: return "cycling"
    if "swim" in t: return "swimming"
    return "strength"

def format_pace(sport, dist_m, dur_sec):
    if not dist_m or not dur_sec or dist_m <= 0: return "-"
    if sport == "running":
        pace_sec = dur_sec / (dist_m / 1000)
        return f"{int(pace_sec // 60)}:{int(pace_sec % 60):02d} /km"
    if sport == "swimming":
        pace_sec = dur_sec / (dist_m / 100)
        return f"{int(pace_sec // 60)}:{int(pace_sec % 60):02d} /100m"
    if sport == "cycling":
        kmh = (dist_m / 1000) / (dur_sec / 3600)
        return f"{kmh:.1f} km/h"
    return "-"

for act in activities:
    sport = map_sport(act.get("activityType", {}).get("typeKey"))
    dist = act.get("distance", 0) or 0
    dur = int(act.get("duration", 0) or 0)
    avg_hr = act.get("averageHR")
    
    # Calcular zona rápida según tu FC Máx 197
    zone = "Z1"
    if avg_hr:
        if avg_hr >= 166: zone = "Z4"
        elif avg_hr >= 151: zone = "Z3"
        elif avg_hr >= 135: zone = "Z2"

    row = {
        "garmin_id": str(act["activityId"]),
        "sport_type": sport,
        "title": act.get("activityName", "Entrenamiento Garmin"),
        "start_time": act.get("startTimeGMT"),
        "distance_m": round(dist, 2),
        "duration_sec": dur,
        "avg_hr": int(avg_hr) if avg_hr else None,
        "max_hr": int(act["maxHR"]) if act.get("maxHR") else None,
        "avg_pace_or_speed": format_pace(sport, dist, dur),
        "zone_tag": zone
    }
    sb.table("garmin_activities").upsert(row).execute()

print(f"Sincronizadas {len(activities)} actividades correctamente.")

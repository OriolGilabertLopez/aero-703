import os
from datetime import datetime, timedelta, timezone
from garminconnect import Garmin
from supabase import create_client

# 1. Conectar con Supabase
sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

# 2. Iniciar sesión en Garmin Connect (usa tokens si existen para evitar error 429)
tokenstore = os.environ.get("GARMIN_TOKENS", "").strip()
garmin = Garmin(os.environ["GARMIN_EMAIL"], os.environ["GARMIN_PASSWORD"])

if tokenstore:
    garmin.login(tokenstore)
else:
    garmin.login()

# 3. Ventana estricta: SOLO últimos 2 días (hoy, ayer y anteayer por zonas horarias)
now_utc = datetime.now(timezone.utc)
start_date = (now_utc - timedelta(days=2)).strftime("%Y-%m-%d")
end_date = (now_utc + timedelta(days=1)).strftime("%Y-%m-%d")

print(f"Consultando Garmin Connect desde {start_date} hasta {end_date}...")
activities = garmin.get_activities_by_date(start_date, end_date)
print(f"Actividades encontradas en los últimos 2 días: {len(activities)}")

def map_sport(type_key):
    t = (type_key or "").lower()
    if "run" in t or "track" in t or "trail" in t:
        return "running"
    if "cycl" in t or "bik" in t or "virtual_ride" in t or "indoor_cycling" in t:
        return "cycling"
    if "swim" in t:
        return "swimming"
    return "strength"

def format_pace(sport, dist_m, dur_sec):
    if not dist_m or not dur_sec or dist_m <= 0:
        return "-"
    if sport == "running":
        pace_sec = dur_sec / (dist_m / 1000.0)
        return f"{int(pace_sec // 60)}:{int(pace_sec % 60):02d} /km"
    if sport == "swimming":
        pace_sec = dur_sec / (dist_m / 100.0)
        return f"{int(pace_sec // 60)}:{int(pace_sec % 60):02d} /100m"
    if sport == "cycling":
        kmh = (dist_m / 1000.0) / (dur_sec / 3600.0)
        return f"{kmh:.1f} km/h"
    return "-"

rows_to_upsert = []
for act in activities:
    sport = map_sport(act.get("activityType", {}).get("typeKey"))
    dist = float(act.get("distance") or 0.0)
    # Usar movingDuration o duration si existe
    dur = int(act.get("duration") or act.get("movingDuration") or 0)
    avg_hr = act.get("averageHR")
    max_hr = act.get("maxHR")

    # Formatear timestamp ISO limpio en UTC para PostgreSQL
    raw_gmt = act.get("startTimeGMT") or act.get("startTimeLocal")
    iso_time = raw_gmt.replace(" ", "T") + "Z" if raw_gmt and "T" not in raw_gmt else raw_gmt

    zone = "Z1"
    if avg_hr:
        if avg_hr >= 166: zone = "Z4"
        elif avg_hr >= 151: zone = "Z3"
        elif avg_hr >= 135: zone = "Z2"

    rows_to_upsert.append({
        "garmin_id": str(act["activityId"]),
        "sport_type": sport,
        "title": act.get("activityName") or "Entrenamiento Garmin",
        "start_time": iso_time,
        "distance_m": round(dist, 2),
        "elevation_m": round(float(act.get("elevationGain") or 0.0), 1),
        "duration_sec": dur,
        "avg_hr": int(avg_hr) if avg_hr else None,
        "max_hr": int(max_hr) if max_hr else None,
        "avg_pace_or_speed": format_pace(sport, dist, dur),
        "zone_tag": zone,
    })

if rows_to_upsert:
    # Upsert: inserta las nuevas y actualiza las existentes si las editaste en Garmin
    sb.table("garmin_activities").upsert(rows_to_upsert, on_conflict="garmin_id").execute()
    print(f"Upsert completado: {len(rows_to_upsert)} actividades insertadas/actualizadas.")
else:
    print("No hay actividades en los últimos 2 días para actualizar.")

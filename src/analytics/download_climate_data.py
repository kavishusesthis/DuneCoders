
import requests
import pandas as pd
from pathlib import Path

# Three Earth-based desert reference locations
locations = {
    "Sahara": (22.785, 5.522),
    "Arabian_Desert": (17.47, 47.10),
    "Mojave": (35.27, -116.07)
}

start_date = "20200101"
end_date = "20241231"

base_url = "https://power.larc.nasa.gov/api/temporal/daily/point"

all_data = []

for desert, (latitude, longitude) in locations.items():

    params = {
        "parameters": "T2M,WS10M,RH2M",
        "community": "SB",
        "longitude": longitude,
        "latitude": latitude,
        "start": start_date,
        "end": end_date,
        "format": "JSON",
        "time-standard": "UTC"
    }

    response = requests.get(base_url, params=params, timeout=60)
    response.raise_for_status()

    data = response.json()

    parameters = data["properties"]["parameter"]

    df = pd.DataFrame({
        "date": list(parameters["T2M"].keys()),
        "temperature": list(parameters["T2M"].values()),
        "wind_speed": list(parameters["WS10M"].values()),
        "moisture": list(parameters["RH2M"].values())
    })

    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    df["reference_region"] = desert

    all_data.append(df)

    print(f"Downloaded {len(df)} records for {desert}")

# Combine all locations
final_df = pd.concat(all_data, ignore_index=True)

# Replace NASA's missing-data marker
final_df = final_df.replace(-999, pd.NA)

# Save raw data
output_path = Path("data/raw/climate_data.csv")
output_path.parent.mkdir(parents=True, exist_ok=True)

final_df.to_csv(output_path, index=False)

print("\nDataset downloaded successfully!")
print(final_df.head())
print("\nDataset shape:", final_df.shape)
print("\nMissing values:\n", final_df.isnull().sum())

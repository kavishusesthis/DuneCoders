# Arrakis Pulse – The Spice & Sand Protocol


## Overview

On the unforgiving sands of Arrakis, survival depends on balancing scarce resources, predicting environmental threats, and preventing sabotage. **Arrakis Pulse** is a Desert Survival and Resource Intelligence System designed to optimize spice extraction, predict sandworm activity, predict sandstorm activity and manage water reserves.

## Core Idea

Desert operations face constantly changing weather, tight water reserves, spice quotas, and dynamic threats (sandstorms and sandworms). **Arrakis Pulse** unifies those signals into a single live simulation so operators can:
1. Forecast water demand and spice yield under different environmental scenarios.
2. Optimize water dispatch and spice extraction quotas with safety buffers.
3. Track real-time sandstorm intensity and sandworm movement across a sensor network.
4. Plan safe convoy routes that dynamically detour around active hazards.

---

## Key Features & How It Works

### 1. Environmental Scenarios
Switch between live conditions at the top of the dashboard:
- **Nominal**, **Heatwave**, **Sandstorm**, **Dry conditions**, and **High efficiency**
- Live telemetry displays **Temperature**, **Wind** (speed and direction), **Moisture**, and **Storm intensity**, updating total **Water demand (kL)**, **Reserve left (kL)**, and **Spice yield (t)** dynamically.

### 2. Water Distribution Optimization (`Water` tab)
- Uses a trained ML model (`water_demand_rf.joblib`) to predict settlement water demand.
- Runs the water optimizer to dispatch reserves from **Arrakeen Command** so settlements meet or exceed their safety buffer (e.g., `2.0-day` safety buffer).
- Shows each settlement’s current days of supply and exact liters dispatched (e.g., *Habbaniya Erg*, *The Great Flat*, *The Minor Erg*, *The Funeral Plain*, *Imperial Basin*).

### 3. Spice Yield & Quota Optimization (`Spice` tab)
- Predicts harvestable spice yield per zone (`spice_yield_model.joblib`) across extraction sites (*#1 Habbaniya Ridge*, *#2 Plastic Basin*, *#3 Hagga Basin*, *#4 Broken Land*, *#5 Cielago Depression*).
- Computes extraction quotas while enforcing yield caps and reserve buffers.

### 4. Threat Monitoring & Alerts (`Threats` tab)
- **Sandstorms:** Tracks overall threat level (*Low / Medium / High*), visibility, average intensity, and per-zone storm probability.
- **Sandworms:** Monitors seismic sensor hits across the grid to estimate current location, heading, speed (`cells/s`), predicted next position, and distance to settlements/zones—triggering **CAUTION** and **HIGH RISK** alerts when a worm closes in.

### 5. Hazard-Aware Route Planning (`Route` tab)
- Uses **A\*** pathfinding over the `50×50` logical grid to route between any origin and destination (e.g., *Arrakeen Command* → *Habbaniya Ridge*).
- Supports three routing profiles (**Fastest**, **Balanced**, **Safest**) and toggleable constraints (**Avoid the sandworm**, **Avoid strong storms**).
- Displays route length, shortest-route baseline, detour percentage, travel cost, strongest storm on route, and closest sandworm distance.

### 6. Interactive 3D Map
- Built with **React**, **Vite**, and **Three.js / React Three Fiber**.
- Layer toggles at the bottom let operators show/hide **Water**, **Spice**, **Storm map**, **Sensors**, **Sandworm**, and **Route**.
- Supports smooth orbit/pan/zoom controls and a **Whole map** reset button.

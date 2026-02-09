
# NH-SmartLight Grid — Desktop Dashboard (PoC)
A **Python desktop dashboard** for the NHAI Innovation Hackathon problem:
Centralized automation, monitoring, and intelligent management of National Highway street lighting.

## Features (PoC)
- Live monitoring table (48 poles, 3 zones)
- Zone ON/OFF control
- Brightness override (dimming)
- Fault injection (demo)
- Faults & Alerts log (timestamped)
- Map view (zone grid)
- Energy analytics graph
- CO₂ reduction + carbon credits estimate (demo)

## Requirements
- Windows 10 Pro
- Python 3.10+ recommended

## Setup (Windows)
1. Open CMD in this folder
2. Create venv:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```
3. Install:
   ```bash
   pip install -r requirements.txt
   ```
4. Run:
   ```bash
   python main.py
   ```

## Notes
This is a PoC simulation. In real deployment, poles would send data via LoRaWAN/NB-IoT/4G to the NHAI cloud.


import random
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum


class FaultType(str, Enum):
    LAMP_FAILURE = "Lamp Failure"
    OVERCURRENT = "Overcurrent"
    UNDERVOLTAGE = "Undervoltage"
    COMM_LOSS = "Communication Loss"
    ENERGY_THEFT = "Energy Theft (Anomaly)"


@dataclass
class Pole:
    pole_id: str
    zone: str
    is_on: bool = True
    brightness: int = 80
    voltage: float = 230.0
    current: float = 0.35
    power_w: float = 28.0
    energy_kwh_today: float = 0.0
    health: str = "NORMAL"  # NORMAL/DEGRADED/FAULT/OFFLINE
    fault_type: str = "-"
    last_seen: datetime = None

    # internal
    override_brightness: int | None = None
    offline_seconds: float = 0.0


class SmartLightSimulator:
    """
    Simulates 3 zones of highway streetlights.
    - Real-time status updates
    - Fault injection
    - Energy calculation
    - Dimming schedule (demo)
    """
    def __init__(self, poles=48, zones=("A","B","C"), seed=7):
        self.seed = seed
        self.rng = random.Random(seed)
        self.zones = zones
        self.total_poles = poles
        self.poles = []
        self.alert_log = []
        self.acked = set()

        # schedule
        self.schedule_enabled = False
        self.schedule = {
            "peak": 100,
            "offpeak": 55,
            "early": 75
        }

        self._history = {
            "minute": list(range(60)),
            "kwh": [0.0]*60,
            "faults": [0]*60
        }

        self._init_poles()

    def _init_poles(self):
        self.poles.clear()
        per_zone = self.total_poles // len(self.zones)
        idx = 1
        for z in self.zones:
            for _ in range(per_zone):
                pid = f"P-{idx:03d}"
                idx += 1
                # base values: assume 90W LED at 100% brightness
                # at 80% brightness power ~72W
                p = Pole(
                    pole_id=pid,
                    zone=z,
                    is_on=True,
                    brightness=80,
                    voltage=228 + self.rng.random()*6,
                    current=0.0,
                    power_w=0.0,
                    energy_kwh_today=0.0,
                    health="NORMAL",
                    fault_type="-",
                    last_seen=datetime.now()
                )
                self._recalc_power(p)
                self.poles.append(p)

    def reset(self):
        self.rng = random.Random(self.seed)
        self.alert_log.clear()
        self.acked.clear()
        self.schedule_enabled = False
        self._history["kwh"] = [0.0]*60
        self._history["faults"] = [0]*60
        self._init_poles()

    def _recalc_power(self, pole: Pole):
        if not pole.is_on:
            pole.power_w = 0.0
            pole.current = 0.0
            return

        # base: 90W at 100%
        base_w = 90.0
        # dimming approx linear
        pole.power_w = base_w * (pole.brightness / 100.0)

        # add small noise
        pole.power_w *= (0.97 + self.rng.random()*0.06)

        # current = P/V
        pole.current = pole.power_w / max(pole.voltage, 1.0)

    def set_zone_power(self, zone: str, is_on: bool):
        for p in self.poles:
            if zone == "ALL" or p.zone == zone:
                p.is_on = is_on
                self._recalc_power(p)

    def set_zone_brightness_override(self, zone: str, brightness: int):
        for p in self.poles:
            if p.zone == zone:
                p.override_brightness = int(brightness)
                p.brightness = int(brightness)
                self._recalc_power(p)

    def clear_zone_brightness_override(self, zone: str):
        for p in self.poles:
            if p.zone == zone:
                p.override_brightness = None

    def set_recommended_schedule(self):
        self.schedule_enabled = True

    def _apply_schedule(self):
        # Demo schedule based on local clock hour
        if not self.schedule_enabled:
            return
        h = datetime.now().hour

        if 18 <= h < 22:
            b = self.schedule["peak"]
        elif 22 <= h or h < 4:
            b = self.schedule["offpeak"]
        elif 4 <= h < 6:
            b = self.schedule["early"]
        else:
            # daytime
            b = 0

        for p in self.poles:
            if p.override_brightness is not None:
                continue
            if b == 0:
                p.is_on = False
            else:
                p.is_on = True
                p.brightness = b
            self._recalc_power(p)

    def inject_random_fault(self):
        # pick a normal pole
        candidates = [p for p in self.poles if p.health in ("NORMAL","DEGRADED")]
        if not candidates:
            return
        pole = self.rng.choice(candidates)
        f = self.rng.choice(list(FaultType))
        self._set_fault(pole, f)

    def _set_fault(self, pole: Pole, fault: FaultType):
        if fault == FaultType.COMM_LOSS:
            pole.health = "OFFLINE"
            pole.fault_type = fault.value
        else:
            pole.health = "FAULT"
            pole.fault_type = fault.value
            # faults often cause power abnormal
            if fault == FaultType.LAMP_FAILURE:
                pole.is_on = True
                pole.brightness = 100
                pole.power_w = 5.0
                pole.current = pole.power_w / max(pole.voltage, 1.0)
            elif fault == FaultType.OVERCURRENT:
                pole.is_on = True
                pole.brightness = 100
                pole.power_w = 140.0
                pole.current = pole.power_w / max(pole.voltage, 1.0)
            elif fault == FaultType.UNDERVOLTAGE:
                pole.voltage = 160 + self.rng.random()*20
                self._recalc_power(pole)
            elif fault == FaultType.ENERGY_THEFT:
                pole.is_on = True
                pole.brightness = 80
                pole.power_w = 160.0
                pole.current = pole.power_w / max(pole.voltage, 1.0)

        self._push_alert(pole, fault)

    def _push_alert(self, pole: Pole, fault: FaultType):
        sev = "HIGH" if fault in (FaultType.LAMP_FAILURE, FaultType.OVERCURRENT, FaultType.COMM_LOSS) else "MEDIUM"
        self.alert_log.insert(0, {
            "time": datetime.now(),
            "pole_id": pole.pole_id,
            "zone": pole.zone,
            "fault_type": fault.value,
            "severity": sev,
            "status": "OPEN"
        })

    def ack_all_alerts(self):
        for a in self.alert_log:
            a["status"] = "ACK"

    def clear_alert_log(self):
        self.alert_log.clear()

    def tick(self, dt_seconds: float):
        # apply schedule first
        self._apply_schedule()

        # random drift + occasional faults
        for p in self.poles:
            # last seen
            p.last_seen = datetime.now()

            # offline simulation
            if p.health == "OFFLINE":
                p.offline_seconds += dt_seconds
                # recover after some time
                if p.offline_seconds > 25 and self.rng.random() < 0.25:
                    p.health = "NORMAL"
                    p.fault_type = "-"
                    p.offline_seconds = 0.0
                continue

            # natural degradation
            if p.health == "NORMAL" and self.rng.random() < 0.001:
                p.health = "DEGRADED"
                p.fault_type = "Driver Aging"

            # degraded -> fault chance
            if p.health == "DEGRADED" and self.rng.random() < 0.0015:
                self._set_fault(p, self.rng.choice([FaultType.LAMP_FAILURE, FaultType.UNDERVOLTAGE]))

            # small voltage noise
            if p.health in ("NORMAL","DEGRADED"):
                p.voltage = 225 + self.rng.random()*10

            # compute power
            if p.health in ("NORMAL","DEGRADED"):
                self._recalc_power(p)

            # energy accumulation
            p.energy_kwh_today += (p.power_w / 1000.0) * (dt_seconds / 3600.0)

        # update history ring (minute)
        self._roll_history()

    def _roll_history(self):
        # every tick: approximate last-minute points
        total_kwh = sum(p.energy_kwh_today for p in self.poles)
        faults = sum(1 for p in self.poles if p.health in ("FAULT","OFFLINE"))

        self._history["kwh"].pop(0)
        self._history["faults"].pop(0)
        self._history["kwh"].append(total_kwh)
        self._history["faults"].append(faults)

    def get_poles(self):
        out = []
        for p in self.poles:
            out.append({
                "pole_id": p.pole_id,
                "zone": p.zone,
                "is_on": p.is_on,
                "brightness": p.brightness if p.is_on else 0,
                "voltage": p.voltage,
                "current": p.current,
                "power_w": p.power_w,
                "energy_kwh_today": p.energy_kwh_today,
                "health": p.health,
                "fault_type": p.fault_type,
                "last_seen": p.last_seen
            })
        return out

    def get_alert_log(self, limit=250):
        return self.alert_log[:limit]

    def get_summary(self):
        poles = self.get_poles()
        total = len(poles)
        on_count = sum(1 for p in poles if p["is_on"])
        fault_count = sum(1 for p in poles if p["health"] == "FAULT")
        offline_count = sum(1 for p in poles if p["health"] == "OFFLINE")

        energy_kwh_today = sum(p["energy_kwh_today"] for p in poles)

        # estimate savings: compare against always-100% ON for night hours
        # For PoC, compute "saved" as difference from 90W baseline at ON poles.
        saved = 0.0
        for p in poles:
            if not p["is_on"]:
                # assume baseline would be ON at 90W (night)
                saved += (90.0/1000.0) * (1/60.0)  # rough per-minute equivalent
            else:
                baseline_w = 90.0
                saved_w = max(0.0, baseline_w - p["power_w"])
                saved += (saved_w/1000.0) * (1/60.0)

        return {
            "total_poles": total,
            "on_count": on_count,
            "fault_count": fault_count,
            "offline_count": offline_count,
            "energy_kwh_today": energy_kwh_today,
            "energy_saved_kwh_today": max(0.0, saved * 60),  # scaled
            "co2_saved_kg_today": 0.0
        }

    def get_history(self, minutes=60):
        return {
            "minute": list(range(-59, 1)),
            "kwh": self._history["kwh"][-minutes:],
            "faults": self._history["faults"][-minutes:]
        }

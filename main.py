
import sys
import math
import random
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QLineEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QFrame, QSpinBox, QSlider, QGroupBox, QMessageBox, QCheckBox,
    QAbstractItemView, QSizePolicy
)

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from simulator import SmartLightSimulator, FaultType
from utils import (
    kwh_to_co2_kg, co2_kg_to_carbon_credits, format_dt, money_inr
)


APP_TITLE = "NH-SmartLight Grid — NHAI Streetlight Dashboard (PoC)"
REFRESH_MS = 1200


class MplCanvas(FigureCanvas):
    def __init__(self, width=5, height=3, dpi=100):
        self.fig = Figure(figsize=(width, height), dpi=dpi)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.updateGeometry()


def make_card(title: str, value: str, subtitle: str = "") -> QWidget:
    card = QFrame()
    card.setFrameShape(QFrame.StyledPanel)
    card.setStyleSheet("""
        QFrame {
            background: white;
            border: 1px solid #d6d6d6;
            border-radius: 12px;
        }
        QLabel#title {
            color: #444;
            font-size: 12px;
        }
        QLabel#value {
            color: #111;
            font-size: 22px;
            font-weight: 700;
        }
        QLabel#subtitle {
            color: #666;
            font-size: 11px;
        }
    """)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 12, 14, 12)
    t = QLabel(title); t.setObjectName("title")
    v = QLabel(value); v.setObjectName("value")
    s = QLabel(subtitle); s.setObjectName("subtitle")
    layout.addWidget(t)
    layout.addWidget(v)
    if subtitle:
        layout.addWidget(s)
    return card


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1280, 760)

        # --- Simulator ---
        self.sim = SmartLightSimulator(poles=48, zones=("A", "B", "C"), seed=7)
        self.last_tick = datetime.now()

        # --- UI ---
        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self._build_overview_tab()
        self._build_live_tab()
        self._build_control_tab()
        self._build_alerts_tab()
        self._build_map_tab()
        self._build_analytics_tab()

        self._apply_light_govt_theme()
        self._build_menu()

        # --- Timer ---
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.on_tick)
        self.timer.start(REFRESH_MS)

        self.on_tick()

    # ---------------------- UI BUILDERS ----------------------
    def _apply_light_govt_theme(self):
        # Light, clean, govt-dashboard look
        self.setStyleSheet("""
            QMainWindow { background: #f4f6f9; }
            QTabWidget::pane { border: 0; }
            QTabBar::tab {
                background: #e9edf5;
                border: 1px solid #d6d6d6;
                padding: 10px 14px;
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                margin-right: 6px;
                color: #111;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background: white;
                border-bottom-color: white;
            }
            QGroupBox {
                border: 1px solid #d6d6d6;
                border-radius: 12px;
                margin-top: 10px;
                background: white;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px 0 6px;
                color: #222;
                font-weight: 700;
            }
            QPushButton {
                background: #1f5aa6;
                color: white;
                border: 0;
                border-radius: 10px;
                padding: 10px 14px;
                font-weight: 700;
            }
            QPushButton:hover { background: #184a8a; }
            QPushButton:disabled { background: #9bb6d8; }
            QPushButton#danger { background: #b3261e; }
            QPushButton#danger:hover { background: #8f1f19; }
            QPushButton#ghost {
                background: transparent;
                color: #1f5aa6;
                border: 1px solid #c9d7ee;
            }
            QPushButton#ghost:hover { background: #eaf1ff; }
            QLabel { color: #111; }
            QLineEdit, QComboBox, QSpinBox {
                background: white;
                border: 1px solid #cfcfcf;
                border-radius: 10px;
                padding: 8px 10px;
            }
            QSlider::groove:horizontal {
                border: 1px solid #cfcfcf;
                height: 8px;
                background: #e9edf5;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #1f5aa6;
                border: 0;
                width: 18px;
                margin: -6px 0;
                border-radius: 9px;
            }
            QTableWidget {
                background: white;
                border: 1px solid #d6d6d6;
                border-radius: 12px;
                gridline-color: #e6e6e6;
                selection-background-color: #d9e8ff;
            }
            QHeaderView::section {
                background: #f0f3f8;
                border: 0;
                padding: 8px;
                font-weight: 700;
                color: #222;
            }
        """)

    def _build_menu(self):
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")

        act_export = QAction("Export Current Snapshot (CSV)", self)
        act_export.triggered.connect(self.export_csv)
        file_menu.addAction(act_export)

        act_reset = QAction("Reset Simulator", self)
        act_reset.triggered.connect(self.reset_sim)
        file_menu.addAction(act_reset)

        file_menu.addSeparator()
        act_exit = QAction("Exit", self)
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)

        help_menu = menu.addMenu("&Help")
        act_about = QAction("About", self)
        act_about.triggered.connect(self.about)
        help_menu.addAction(act_about)

    def _build_overview_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # header
        header = QFrame()
        header.setStyleSheet("""
            QFrame { background: white; border: 1px solid #d6d6d6; border-radius: 14px; }
        """)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 12, 14, 12)

        title = QLabel("NHAI — Centralized Streetlight Monitoring & Control (PoC)")
        title.setFont(QFont("Segoe UI", 14, QFont.Weight.Bold))

        self.lbl_clock = QLabel("")
        self.lbl_clock.setStyleSheet("color:#555; font-weight:600;")
        hl.addWidget(title)
        hl.addStretch(1)
        hl.addWidget(self.lbl_clock)

        root.addWidget(header)

        # cards row
        cards = QHBoxLayout()
        cards.setSpacing(12)

        self.card_total = make_card("Total Poles", "0", "Across all zones")
        self.card_on = make_card("Lights ON", "0", "Currently powered")
        self.card_fault = make_card("Faults", "0", "Requires maintenance")
        self.card_offline = make_card("Offline", "0", "No communication")
        self.card_energy = make_card("Energy Today (kWh)", "0.0", "Estimated")
        self.card_co2 = make_card("CO₂ Saved Today (kg)", "0.0", "Grid emission factor")

        for c in [self.card_total, self.card_on, self.card_fault, self.card_offline, self.card_energy, self.card_co2]:
            cards.addWidget(c)

        root.addLayout(cards)

        # quick actions
        actions = QGroupBox("Quick Actions")
        al = QHBoxLayout(actions)
        al.setContentsMargins(14, 14, 14, 14)
        al.setSpacing(10)

        self.btn_all_on = QPushButton("Turn ON All Zones")
        self.btn_all_off = QPushButton("Turn OFF All Zones")
        self.btn_inject_fault = QPushButton("Inject Random Fault (Demo)")
        self.btn_inject_fault.setObjectName("danger")

        self.btn_all_on.clicked.connect(lambda: self.sim.set_zone_power("ALL", True))
        self.btn_all_off.clicked.connect(lambda: self.sim.set_zone_power("ALL", False))
        self.btn_inject_fault.clicked.connect(self.sim.inject_random_fault)

        al.addWidget(self.btn_all_on)
        al.addWidget(self.btn_all_off)
        al.addStretch(1)
        al.addWidget(self.btn_inject_fault)

        root.addWidget(actions)

        self.tabs.addTab(w, "Overview")

    def _build_live_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        top = QGroupBox("Live Monitoring")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 14, 14, 14)
        tl.setSpacing(10)

        tl.addWidget(QLabel("Zone:"))
        self.cmb_zone = QComboBox()
        self.cmb_zone.addItems(["ALL"] + list(self.sim.zones))
        self.cmb_zone.currentTextChanged.connect(lambda _: self.refresh_table())
        tl.addWidget(self.cmb_zone)

        tl.addWidget(QLabel("Search Pole ID:"))
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("e.g., P-012")
        self.txt_search.textChanged.connect(lambda _: self.refresh_table())
        tl.addWidget(self.txt_search)

        self.chk_only_faults = QCheckBox("Show only Fault/Offline")
        self.chk_only_faults.stateChanged.connect(lambda _: self.refresh_table())
        tl.addWidget(self.chk_only_faults)

        tl.addStretch(1)

        self.lbl_last_refresh = QLabel("")
        self.lbl_last_refresh.setStyleSheet("color:#666; font-weight:600;")
        tl.addWidget(self.lbl_last_refresh)

        root.addWidget(top)

        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "Pole ID", "Zone", "Status", "Brightness %", "Voltage (V)",
            "Current (A)", "Power (W)", "Energy Today (kWh)", "Health", "Last Seen"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        root.addWidget(self.table)

        self.tabs.addTab(w, "Live Monitoring")

    def _build_control_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        box = QGroupBox("Zone Control (Centralized Automation)")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 14, 14, 14)
        bl.setSpacing(12)

        row1 = QHBoxLayout()
        row1.setSpacing(10)
        row1.addWidget(QLabel("Select Zone:"))
        self.cmb_control_zone = QComboBox()
        self.cmb_control_zone.addItems(["A", "B", "C"])
        row1.addWidget(self.cmb_control_zone)

        self.btn_zone_on = QPushButton("Zone ON")
        self.btn_zone_off = QPushButton("Zone OFF")
        self.btn_zone_off.setObjectName("danger")

        self.btn_zone_on.clicked.connect(self.on_zone_on)
        self.btn_zone_off.clicked.connect(self.on_zone_off)

        row1.addWidget(self.btn_zone_on)
        row1.addWidget(self.btn_zone_off)
        row1.addStretch(1)

        bl.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(10)
        row2.addWidget(QLabel("Brightness (Manual Override):"))

        self.sld_brightness = QSlider(Qt.Horizontal)
        self.sld_brightness.setRange(10, 100)
        self.sld_brightness.setValue(80)

        self.lbl_brightness = QLabel("80%")
        self.lbl_brightness.setStyleSheet("color:#444; font-weight:800;")

        self.sld_brightness.valueChanged.connect(self.on_brightness_changed)

        self.btn_apply_brightness = QPushButton("Apply to Zone")
        self.btn_apply_brightness.clicked.connect(self.apply_brightness_zone)

        self.btn_clear_override = QPushButton("Clear Override (Auto)")
        self.btn_clear_override.setObjectName("ghost")
        self.btn_clear_override.clicked.connect(self.clear_override_zone)

        row2.addWidget(self.sld_brightness, 1)
        row2.addWidget(self.lbl_brightness)
        row2.addWidget(self.btn_apply_brightness)
        row2.addWidget(self.btn_clear_override)

        bl.addLayout(row2)

        note = QLabel(
            "Note: In a real deployment, brightness control would be via LED driver (0-10V/DALI/PWM) and schedules based on sunset/sunrise, traffic, and weather."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#666;")
        bl.addWidget(note)

        root.addWidget(box)

        # schedule demo
        sched = QGroupBox("Smart Dimming Schedule (Demo)")
        sl = QVBoxLayout(sched)
        sl.setContentsMargins(14, 14, 14, 14)
        sl.setSpacing(10)

        self.btn_apply_schedule = QPushButton("Apply Recommended Schedule (6PM-6AM)")
        self.btn_apply_schedule.clicked.connect(self.apply_recommended_schedule)

        self.lbl_schedule = QLabel("Schedule: Not Applied")
        self.lbl_schedule.setStyleSheet("color:#333; font-weight:700;")

        sl.addWidget(self.btn_apply_schedule)
        sl.addWidget(self.lbl_schedule)

        root.addWidget(sched)
        root.addStretch(1)

        self.tabs.addTab(w, "Zone Control")

    def _build_alerts_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        top = QGroupBox("Faults & Alerts (Real-Time)")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(14, 14, 14, 14)
        tl.setSpacing(10)

        self.btn_ack_all = QPushButton("Acknowledge All (Demo)")
        self.btn_ack_all.setObjectName("ghost")
        self.btn_ack_all.clicked.connect(self.ack_all)

        self.btn_clear_log = QPushButton("Clear Log")
        self.btn_clear_log.setObjectName("danger")
        self.btn_clear_log.clicked.connect(self.clear_log)

        tl.addWidget(QLabel("Tip: Use 'Inject Random Fault' in Overview for demo."))
        tl.addStretch(1)
        tl.addWidget(self.btn_ack_all)
        tl.addWidget(self.btn_clear_log)

        root.addWidget(top)

        self.alert_table = QTableWidget(0, 6)
        self.alert_table.setHorizontalHeaderLabels([
            "Time", "Pole ID", "Zone", "Fault Type", "Severity", "Status"
        ])
        self.alert_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.alert_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.alert_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.alert_table.setAlternatingRowColors(True)
        root.addWidget(self.alert_table)

        self.tabs.addTab(w, "Faults & Alerts")

    def _build_map_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        box = QGroupBox("Map View (Zone Grid — PoC)")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 14, 14, 14)
        bl.setSpacing(10)

        info = QLabel("Green = Normal | Yellow = Degraded | Red = Fault | Grey = Offline")
        info.setStyleSheet("color:#555; font-weight:700;")
        bl.addWidget(info)

        self.map_table = QTableWidget(0, 0)
        self.map_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.map_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.map_table.horizontalHeader().setVisible(False)
        self.map_table.verticalHeader().setVisible(False)
        self.map_table.setShowGrid(True)
        self.map_table.setStyleSheet("""
            QTableWidget {
                background: white;
                border: 1px solid #d6d6d6;
                border-radius: 12px;
                gridline-color: #e8e8e8;
            }
        """)
        bl.addWidget(self.map_table)

        root.addWidget(box)
        self.tabs.addTab(w, "Map View")

    def _build_analytics_tab(self):
        w = QWidget()
        root = QVBoxLayout(w)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        box = QGroupBox("Energy Analytics + CO₂ + Carbon Credits")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(14, 14, 14, 14)
        bl.setSpacing(10)

        # stats row
        row = QHBoxLayout()
        row.setSpacing(12)

        self.card_kwh = make_card("Total kWh Today", "0.0", "All zones")
        self.card_saved = make_card("Estimated kWh Saved", "0.0", "By dimming & optimization")
        self.card_co2a = make_card("CO₂ Reduction (kg)", "0.0", "Estimated today")
        self.card_cc = make_card("Carbon Credits", "0.0", "1 credit ≈ 1 ton CO₂")

        for c in [self.card_kwh, self.card_saved, self.card_co2a, self.card_cc]:
            row.addWidget(c)

        bl.addLayout(row)

        # charts
        charts = QHBoxLayout()
        charts.setSpacing(12)

        self.canvas_energy = MplCanvas(width=5, height=3)
        self.canvas_energy.ax.set_title("Energy (kWh) — Last 60 minutes (simulated)")
        self.canvas_energy.ax.set_xlabel("Minutes")
        self.canvas_energy.ax.set_ylabel("kWh")

        self.canvas_faults = MplCanvas(width=5, height=3)
        self.canvas_faults.ax.set_title("Fault Count — Last 60 minutes (simulated)")
        self.canvas_faults.ax.set_xlabel("Minutes")
        self.canvas_faults.ax.set_ylabel("Faults")

        charts.addWidget(self.canvas_energy)
        charts.addWidget(self.canvas_faults)

        bl.addLayout(charts)

        note = QLabel(
            "Note: This PoC estimates energy savings based on dimming schedules. In real deployment, savings will be computed using smart meter readings."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#666;")
        bl.addWidget(note)

        root.addWidget(box)
        self.tabs.addTab(w, "Analytics")

    # ---------------------- ACTIONS ----------------------
    def on_zone_on(self):
        z = self.cmb_control_zone.currentText()
        self.sim.set_zone_power(z, True)

    def on_zone_off(self):
        z = self.cmb_control_zone.currentText()
        self.sim.set_zone_power(z, False)

    def on_brightness_changed(self, v):
        self.lbl_brightness.setText(f"{v}%")

    def apply_brightness_zone(self):
        z = self.cmb_control_zone.currentText()
        v = self.sld_brightness.value()
        self.sim.set_zone_brightness_override(z, v)

    def clear_override_zone(self):
        z = self.cmb_control_zone.currentText()
        self.sim.clear_zone_brightness_override(z)

    def apply_recommended_schedule(self):
        # Simple schedule: peak 100%, off-peak 55%
        self.sim.set_recommended_schedule()
        self.lbl_schedule.setText("Schedule: Applied (6PM-10PM=100%, 10PM-4AM=55%, 4AM-6AM=75%)")

    def ack_all(self):
        self.sim.ack_all_alerts()

    def clear_log(self):
        self.sim.clear_alert_log()
        self.refresh_alerts()

    def reset_sim(self):
        self.sim.reset()
        QMessageBox.information(self, "Reset", "Simulator reset successfully.")

    def about(self):
        QMessageBox.information(
            self,
            "About",
            "NH-SmartLight Grid (PoC)\n\n"
            "A desktop dashboard prototype for NHAI Innovation Hackathon.\n"
            "Features: centralized control, live monitoring, fault alerts, map view, energy & CO₂ analytics.\n\n"
            "Tech: Python + PySide6 + Matplotlib"
        )

    def export_csv(self):
        # Simple CSV snapshot in project folder
        import csv, os
        fname = f"snapshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path = fname
        poles = self.sim.get_poles()

        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "pole_id","zone","is_on","brightness","voltage","current","power_w","energy_kwh_today",
                "health","fault_type","last_seen"
            ])
            for p in poles:
                w.writerow([
                    p["pole_id"], p["zone"], p["is_on"], p["brightness"], f"{p['voltage']:.1f}",
                    f"{p['current']:.2f}", f"{p['power_w']:.1f}", f"{p['energy_kwh_today']:.4f}",
                    p["health"], p["fault_type"], p["last_seen"].strftime("%Y-%m-%d %H:%M:%S")
                ])
        QMessageBox.information(self, "Export", f"CSV snapshot exported:\n{path}")

    # ---------------------- REFRESH LOOP ----------------------
    def on_tick(self):
        now = datetime.now()
        dt = (now - self.last_tick).total_seconds()
        self.last_tick = now

        # tick simulation
        self.sim.tick(dt_seconds=dt)

        self.lbl_clock.setText("Local Time: " + now.strftime("%d %b %Y, %I:%M:%S %p"))

        self.refresh_overview()
        self.refresh_table()
        self.refresh_alerts()
        self.refresh_map()
        self.refresh_analytics()

    def refresh_overview(self):
        s = self.sim.get_summary()

        self._set_card(self.card_total, str(s["total_poles"]))
        self._set_card(self.card_on, str(s["on_count"]))
        self._set_card(self.card_fault, str(s["fault_count"]))
        self._set_card(self.card_offline, str(s["offline_count"]))
        self._set_card(self.card_energy, f"{s['energy_kwh_today']:.2f}")
        self._set_card(self.card_co2, f"{s['co2_saved_kg_today']:.2f}")

    def refresh_table(self):
        poles = self.sim.get_poles()
        zone = self.cmb_zone.currentText()
        q = self.txt_search.text().strip().upper()
        only_faults = self.chk_only_faults.isChecked()

        # filter
        filtered = []
        for p in poles:
            if zone != "ALL" and p["zone"] != zone:
                continue
            if q and q not in p["pole_id"]:
                continue
            if only_faults and p["health"] not in ("FAULT", "OFFLINE"):
                continue
            filtered.append(p)

        self.table.setRowCount(len(filtered))
        for r, p in enumerate(filtered):
            self._set_cell(r, 0, p["pole_id"])
            self._set_cell(r, 1, p["zone"])
            self._set_cell(r, 2, "ON" if p["is_on"] else "OFF")
            self._set_cell(r, 3, str(p["brightness"]))
            self._set_cell(r, 4, f"{p['voltage']:.1f}")
            self._set_cell(r, 5, f"{p['current']:.2f}")
            self._set_cell(r, 6, f"{p['power_w']:.1f}")
            self._set_cell(r, 7, f"{p['energy_kwh_today']:.4f}")
            self._set_cell(r, 8, p["health"])
            self._set_cell(r, 9, p["last_seen"].strftime("%H:%M:%S"))

            # row styling by health
            if p["health"] == "FAULT":
                self._style_row(r, bg="#fde2e1", fg="#7a1b16")
            elif p["health"] == "OFFLINE":
                self._style_row(r, bg="#ececec", fg="#333")
            elif p["health"] == "DEGRADED":
                self._style_row(r, bg="#fff1cc", fg="#6a4b00")
            else:
                self._style_row(r, bg="white", fg="#111")

        self.lbl_last_refresh.setText("Last refresh: " + datetime.now().strftime("%H:%M:%S"))

    def refresh_alerts(self):
        alerts = self.sim.get_alert_log(limit=250)
        self.alert_table.setRowCount(len(alerts))

        for r, a in enumerate(alerts):
            self.alert_table.setItem(r, 0, QTableWidgetItem(a["time"].strftime("%d-%b %H:%M:%S")))
            self.alert_table.setItem(r, 1, QTableWidgetItem(a["pole_id"]))
            self.alert_table.setItem(r, 2, QTableWidgetItem(a["zone"]))
            self.alert_table.setItem(r, 3, QTableWidgetItem(a["fault_type"]))
            self.alert_table.setItem(r, 4, QTableWidgetItem(a["severity"]))
            self.alert_table.setItem(r, 5, QTableWidgetItem(a["status"]))

            # Center align all cells
            for c in range(6):
                item = self.alert_table.item(r, c)
                item.setTextAlignment(Qt.AlignCenter)

            # Style by severity
            if a["severity"] == "HIGH":
                bg, fg = "#fde2e1", "#7a1b16"
            elif a["severity"] == "MEDIUM":
                bg, fg = "#fff1cc", "#6a4b00"
            else:
                bg, fg = "white", "#111"

            from PySide6.QtGui import QColor
            for c in range(6):
                item = self.alert_table.item(r, c)
                item.setBackground(QColor(bg))
                item.setForeground(QColor(fg))

            # style by severity
            if a["severity"] == "HIGH":
                self._style_row(self.alert_table, r, bg="#fde2e1", fg="#7a1b16")
            elif a["severity"] == "MEDIUM":
                self._style_row(self.alert_table, r, bg="#fff1cc", fg="#6a4b00")
            else:
                self._style_row(self.alert_table, r, bg="white", fg="#111")

    def refresh_map(self):
        # grid: 3 zones, each zone has 16 poles (48 total) => 3 rows x 16 cols
        poles = self.sim.get_poles()
        zones = list(self.sim.zones)
        per_zone = len(poles) // len(zones)

        cols = per_zone
        rows = len(zones)

        self.map_table.setRowCount(rows)
        self.map_table.setColumnCount(cols)
        self.map_table.setFixedHeight(260)

        for r, z in enumerate(zones):
            zone_poles = [p for p in poles if p["zone"] == z]
            zone_poles.sort(key=lambda x: x["pole_id"])

            for c in range(cols):
                if c >= len(zone_poles):
                    continue
                p = zone_poles[c]
                item = QTableWidgetItem(p["pole_id"])
                item.setTextAlignment(Qt.AlignCenter)
                self.map_table.setItem(r, c, item)

                # color by health
                if p["health"] == "FAULT":
                    item.setBackground(Qt.GlobalColor.red)
                    item.setForeground(Qt.GlobalColor.white)
                elif p["health"] == "OFFLINE":
                    item.setBackground(Qt.GlobalColor.lightGray)
                    item.setForeground(Qt.GlobalColor.black)
                elif p["health"] == "DEGRADED":
                    item.setBackground(Qt.GlobalColor.yellow)
                    item.setForeground(Qt.GlobalColor.black)
                else:
                    item.setBackground(Qt.GlobalColor.green)
                    item.setForeground(Qt.GlobalColor.white)

        # label rows as zones
        self.map_table.verticalHeader().setVisible(True)
        self.map_table.verticalHeader().setDefaultSectionSize(36)
        self.map_table.horizontalHeader().setDefaultSectionSize(64)
        for r, z in enumerate(zones):
            self.map_table.setVerticalHeaderItem(r, QTableWidgetItem(f"Zone {z}"))

    def refresh_analytics(self):
        s = self.sim.get_summary()

        kwh = s["energy_kwh_today"]
        saved = s["energy_saved_kwh_today"]
        co2 = kwh_to_co2_kg(saved)
        credits = co2_kg_to_carbon_credits(co2)

        self._set_card(self.card_kwh, f"{kwh:.2f}")
        self._set_card(self.card_saved, f"{saved:.2f}")
        self._set_card(self.card_co2a, f"{co2:.2f}")
        self._set_card(self.card_cc, f"{credits:.3f}")

        # update charts
        hist = self.sim.get_history(minutes=60)

        self.canvas_energy.ax.clear()
        self.canvas_energy.ax.set_title("Energy (kWh) — Last 60 minutes (simulated)")
        self.canvas_energy.ax.set_xlabel("Minutes")
        self.canvas_energy.ax.set_ylabel("kWh")
        self.canvas_energy.ax.plot(hist["minute"], hist["kwh"])
        self.canvas_energy.fig.tight_layout()
        self.canvas_energy.draw()

        self.canvas_faults.ax.clear()
        self.canvas_faults.ax.set_title("Fault Count — Last 60 minutes (simulated)")
        self.canvas_faults.ax.set_xlabel("Minutes")
        self.canvas_faults.ax.set_ylabel("Faults")
        self.canvas_faults.ax.plot(hist["minute"], hist["faults"])
        self.canvas_faults.fig.tight_layout()
        self.canvas_faults.draw()

    # ---------------------- HELPERS ----------------------
    def _set_card(self, card: QWidget, value: str):
        # card layout: title, value, subtitle
        layout = card.layout()
        if layout and layout.count() >= 2:
            w = layout.itemAt(1).widget()
            if isinstance(w, QLabel):
                w.setText(value)

    def _set_cell(self, row, col, text):
        item = QTableWidgetItem(str(text))
        item.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(row, col, item)

    def _style_row(self, *args, **kwargs):
        # Overload:
        # (row, bg, fg) for self.table
        # or (table, row, bg, fg)
        if isinstance(args[0], QTableWidget):
            table = args[0]; row = args[1]
            bg = kwargs.get("bg"); fg = kwargs.get("fg")
        else:
            table = self.table; row = args[0]
            bg = kwargs.get("bg"); fg = kwargs.get("fg")

        for c in range(table.columnCount()):
            it = table.item(row, c)
            if not it:
                continue
            it.setBackground(Qt.GlobalColor.white)
            it.setForeground(Qt.GlobalColor.black)
            # custom
            from PySide6.QtGui import QColor
            it.setBackground(QColor(bg))
            it.setForeground(QColor(fg))


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

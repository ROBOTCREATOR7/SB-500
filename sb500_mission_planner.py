"""
SB-500 Mission Planner v1.0

A self-contained Tkinter desktop application for computing a structured
mission fuel assessment for the SB-500 aircraft. The module uses a compact
Model-View-Controller style: immutable mission data classes model the domain,
MissionCalculator owns business rules, MissionController validates user input,
and MissionPlannerApp renders a premium aerospace command-center interface.
"""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import messagebox, ttk
from typing import Callable, Dict, Final, Mapping, Optional, Sequence, Tuple


WEATHER_PENALTIES: Final[Dict[str, float]] = {
    "Clear": 0.00,
    "Rain": 0.02,
    "Snow": 0.04,
    "Heavy Headwind": 0.08,
    "Thunderstorm": 0.12,
}

DEFAULT_WEATHER: Final[str] = "Clear"
LABEL_WIDTH: Final[int] = 20
REPORT_WIDTH: Final[int] = 72
SPEED_OF_SOUND_KMH: Final[float] = 1234.8

THEME: Final[Dict[str, str]] = {
    "background": "#0A0A0A",
    "shadow": "#020303",
    "panel": "#111416",
    "panel_dark": "#0D0F10",
    "panel_mid": "#15191A",
    "glass": "#171D1D",
    "glass_soft": "#1C2322",
    "input": "#090D0C",
    "input_soft": "#0F1513",
    "border": "#263B31",
    "border_soft": "#1A2A23",
    "border_glow": "#5D9570",
    "accent": "#7FB58E",
    "accent_strong": "#A6D7AF",
    "accent_dim": "#315E43",
    "accent_dark": "#173524",
    "text": "#EDF4EF",
    "muted": "#87958D",
    "subtle": "#58665D",
    "blue": "#7194A6",
    "warning": "#D4B76A",
    "danger": "#D96B6B",
    "danger_dark": "#7C2930",
    "amber": "#B99B55",
    "white": "#F7FAF7",
}


@dataclass(frozen=True)
class MissionConstants:
    """Static SB-500 performance and payload constants."""

    aircraft_model: str = "SB-500"
    cruise_speed_mach: float = 1.7
    passenger_capacity: int = 240
    base_fuel_burn_rate_tonnes_per_km: float = 0.013
    passenger_mass_standard_kg: int = 100


@dataclass(frozen=True)
class MissionInput:
    """Validated input values captured from the user interface."""

    passenger_count: int
    route_distance_km: float
    fuel_loaded_tonnes: float
    weather_condition: str


@dataclass(frozen=True)
class MissionResult:
    """Computed mission report values."""

    mission_input: MissionInput
    total_passenger_weight_kg: int
    weather_penalty: float
    adjusted_burn_rate: float
    fuel_needed_tonnes: float
    fuel_remaining_tonnes: float
    status: str
    is_possible: bool


@dataclass(frozen=True)
class DashboardReadout:
    """Presentation-only values for the dashboard widgets."""

    readiness_score: int
    fuel_margin_percent: float
    fuel_efficiency_km_per_tonne: float
    flight_duration_hours: float
    payload_percent: float
    risk_label: str
    risk_color: str
    weather_label: str
    weather_color: str
    system_health: str
    system_health_color: str


class InputValidationError(ValueError):
    """Validation failure intended to be displayed as a professional alert."""

    def __init__(self, title: str, message: str, field_name: str) -> None:
        super().__init__(message)
        self.title = title
        self.message = message
        self.field_name = field_name


class MissionCalculator:
    """Pure business logic for SB-500 mission calculations."""

    def __init__(
        self,
        constants: MissionConstants,
        weather_penalties: Mapping[str, float],
    ) -> None:
        self._constants = constants
        self._weather_penalties = weather_penalties

    def calculate(self, mission_input: MissionInput) -> MissionResult:
        weather_penalty = self._weather_penalties[mission_input.weather_condition]
        total_passenger_weight_kg = (
            mission_input.passenger_count
            * self._constants.passenger_mass_standard_kg
        )
        adjusted_burn_rate = (
            self._constants.base_fuel_burn_rate_tonnes_per_km
            * (1.0 + weather_penalty)
        )
        fuel_needed_tonnes = mission_input.route_distance_km * adjusted_burn_rate
        fuel_remaining_tonnes = (
            mission_input.fuel_loaded_tonnes - fuel_needed_tonnes
        )
        is_possible = fuel_remaining_tonnes >= 0.0
        status = "MISSION POSSIBLE" if is_possible else "INSUFFICIENT FUEL"

        return MissionResult(
            mission_input=mission_input,
            total_passenger_weight_kg=total_passenger_weight_kg,
            weather_penalty=weather_penalty,
            adjusted_burn_rate=adjusted_burn_rate,
            fuel_needed_tonnes=fuel_needed_tonnes,
            fuel_remaining_tonnes=fuel_remaining_tonnes,
            status=status,
            is_possible=is_possible,
        )


class MissionController:
    """Coordinates validation and calculation without knowing about widgets."""

    def __init__(
        self,
        constants: MissionConstants,
        calculator: MissionCalculator,
        weather_penalties: Mapping[str, float],
    ) -> None:
        self._constants = constants
        self._calculator = calculator
        self._weather_penalties = weather_penalties

    def build_result(
        self,
        passenger_count_text: str,
        route_distance_text: str,
        fuel_loaded_text: str,
        weather_condition: str,
    ) -> MissionResult:
        mission_input = MissionInput(
            passenger_count=self._parse_passenger_count(passenger_count_text),
            route_distance_km=self._parse_route_distance(route_distance_text),
            fuel_loaded_tonnes=self._parse_fuel_loaded(fuel_loaded_text),
            weather_condition=self._parse_weather(weather_condition),
        )
        return self._calculator.calculate(mission_input)

    def _parse_passenger_count(self, raw_value: str) -> int:
        cleaned = raw_value.strip()
        try:
            if cleaned == "":
                raise ValueError("Passenger count is required.")
            if cleaned.startswith("+"):
                cleaned = cleaned[1:]
            if not cleaned.isdigit():
                raise ValueError("Passenger count must be a whole number.")

            passenger_count = int(cleaned)
        except (TypeError, ValueError) as exc:
            raise InputValidationError(
                title="Invalid Passenger Count",
                message=(
                    "Enter a whole number of passengers from 0 through "
                    f"{self._constants.passenger_capacity}."
                ),
                field_name="passengers",
            ) from exc

        if not 0 <= passenger_count <= self._constants.passenger_capacity:
            raise InputValidationError(
                title="Passenger Count Out of Range",
                message=(
                    "Passenger count must be between 0 and "
                    f"{self._constants.passenger_capacity} inclusive."
                ),
                field_name="passengers",
            )
        return passenger_count

    def _parse_route_distance(self, raw_value: str) -> float:
        return self._parse_float(
            raw_value=raw_value,
            title="Invalid Route Distance",
            empty_message="Route distance is required.",
            invalid_message="Route distance must be a finite positive number.",
            field_name="distance",
            minimum=0.0,
            inclusive_minimum=False,
            unit_label="kilometers",
        )

    def _parse_fuel_loaded(self, raw_value: str) -> float:
        return self._parse_float(
            raw_value=raw_value,
            title="Invalid Fuel Loaded",
            empty_message="Fuel loaded is required.",
            invalid_message="Fuel loaded must be a finite number of tonnes.",
            field_name="fuel",
            minimum=0.0,
            inclusive_minimum=True,
            unit_label="tonnes",
        )

    def _parse_float(
        self,
        raw_value: str,
        title: str,
        empty_message: str,
        invalid_message: str,
        field_name: str,
        minimum: float,
        inclusive_minimum: bool,
        unit_label: str,
    ) -> float:
        cleaned = raw_value.strip().replace(",", "")
        if cleaned == "":
            raise InputValidationError(
                title=title,
                message=f"{empty_message} Use {unit_label} as the unit.",
                field_name=field_name,
            )

        try:
            value = float(cleaned)
            if not math.isfinite(value):
                raise ValueError(invalid_message)
        except (TypeError, ValueError, OverflowError) as exc:
            raise InputValidationError(
                title=title,
                message=f"{invalid_message} Use {unit_label} as the unit.",
                field_name=field_name,
            ) from exc

        meets_minimum = value >= minimum if inclusive_minimum else value > minimum
        if not meets_minimum:
            comparator = "greater than or equal to" if inclusive_minimum else "greater than"
            raise InputValidationError(
                title=title,
                message=(
                    f"The value must be {comparator} {minimum:g} "
                    f"{unit_label}."
                ),
                field_name=field_name,
            )
        return value

    def _parse_weather(self, raw_value: str) -> str:
        weather = raw_value.strip()
        if weather not in self._weather_penalties:
            valid_options = ", ".join(self._weather_penalties.keys())
            raise InputValidationError(
                title="Invalid Weather Selection",
                message=f"Select one of the supported weather profiles: {valid_options}.",
                field_name="weather",
            )
        return weather


class CockpitButton(tk.Frame):
    """A small custom button with cockpit-style hover and press states."""

    VARIANTS: Final[Dict[str, Tuple[str, str, str]]] = {
        "primary": (THEME["accent"], THEME["accent_strong"], THEME["background"]),
        "secondary": (THEME["border"], THEME["border_glow"], THEME["text"]),
        "danger": (THEME["danger_dark"], THEME["danger"], THEME["white"]),
    }

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
        font: tkfont.Font,
        variant: str = "secondary",
        width: int = 18,
    ) -> None:
        border_color, hover_color, foreground = self.VARIANTS[variant]
        super().__init__(
            parent,
            bg=THEME["shadow"],
            highlightbackground=border_color,
            highlightthickness=1,
            bd=0,
            cursor="hand2",
        )
        self._command = command
        self._normal_border = border_color
        self._hover_border = hover_color
        self._normal_bg = THEME["panel_mid"]
        self._hover_bg = THEME["glass_soft"]
        self._pressed_bg = THEME["input"]
        self._foreground = foreground
        self._font = font

        self._label = tk.Label(
            self,
            text=text,
            bg=self._normal_bg,
            fg=foreground,
            font=font,
            padx=16,
            pady=8,
            width=width,
            anchor="center",
            cursor="hand2",
        )
        self._label.pack(fill=tk.BOTH, expand=True, padx=( 2), pady=(2))
        self._bind_button_events(self)
        self._bind_button_events(self._label)

    def set_text(self, text: str) -> None:
        self._label.configure(text=text)

    def _bind_button_events(self, widget: tk.Widget) -> None:
        widget.bind("<Enter>", self._on_enter)
        widget.bind("<Leave>", self._on_leave)
        widget.bind("<ButtonPress-1>", self._on_press)
        widget.bind("<ButtonRelease-1>", self._on_release)

    def _on_enter(self, _event: tk.Event) -> None:
        self.configure(highlightbackground=self._hover_border)
        self._label.configure(bg=self._hover_bg)

    def _on_leave(self, _event: tk.Event) -> None:
        self.configure(highlightbackground=self._normal_border)
        self._label.configure(bg=self._normal_bg)

    def _on_press(self, _event: tk.Event) -> None:
        self._label.configure(bg=self._pressed_bg)

    def _on_release(self, event: tk.Event) -> None:
        self._label.configure(bg=self._hover_bg)
        if self.winfo_containing(event.x_root, event.y_root) is not None:
            self._command()


class MissionPlannerApp(tk.Tk):
    """Tkinter view and event layer for the SB-500 Mission Planner."""

    def __init__(self) -> None:
        super().__init__()

        self.constants = MissionConstants()
        calculator = MissionCalculator(self.constants, WEATHER_PENALTIES)
        self.controller = MissionController(
            self.constants,
            calculator,
            WEATHER_PENALTIES,
        )

        self.passenger_var = tk.StringVar()
        self.distance_var = tk.StringVar()
        self.fuel_var = tk.StringVar()
        self.weather_var = tk.StringVar(value=DEFAULT_WEATHER)

        self._entry_widgets: Dict[str, tk.Widget] = {}
        self._fonts: Dict[str, tkfont.Font] = {}
        self._dashboard_vars: Dict[str, tk.StringVar] = {}
        self._dashboard_labels: Dict[str, tk.Label] = {}
        self._telemetry_vars: Dict[str, tk.StringVar] = {}
        self._status_vars: Dict[str, tk.StringVar] = {}
        self._status_lights: Dict[str, tk.Canvas] = {}

        self._configure_window()
        self._configure_fonts()
        self._configure_styles()
        self._configure_dashboard_vars()
        self._build_layout()
        self._bind_events()
        self.clear_form()

    def _configure_window(self) -> None:
        self.title("SB-500 Mission Planner v1.0")
        self.geometry("1240x860")
        self.minsize(1080, 760)
        self.configure(bg=THEME["background"])
        self.protocol("WM_DELETE_WINDOW", self.exit_application)

    def _configure_fonts(self) -> None:
        display_family = self._select_font_family(
            ("Orbitron", "Rajdhani", "Inter", "Segoe UI", "Arial", "Helvetica")
        )
        ui_family = self._select_font_family(
            ("Inter", "Rajdhani", "Segoe UI", "Arial", "Helvetica")
        )
        mono_family = self._select_font_family(
            ("Cascadia Mono", "JetBrains Mono", "Consolas", "Courier New", "Menlo")
        )

        self._fonts = {
            "brand": tkfont.Font(family=display_family, size=20, weight="bold"),
            "brand_small": tkfont.Font(family=ui_family, size=8, weight="bold"),
            "section": tkfont.Font(family=display_family, size=10, weight="bold"),
            "section_small": tkfont.Font(family=ui_family, size=8, weight="bold"),
            "label": tkfont.Font(family=ui_family, size=8, weight="bold"),
            "value": tkfont.Font(family=display_family, size=16, weight="bold"),
            "value_small": tkfont.Font(family=display_family, size=11, weight="bold"),
            "control": tkfont.Font(family=ui_family, size=9, weight="bold"),
            "input": tkfont.Font(family=ui_family, size=10),
            "popup_status": tkfont.Font(family=display_family, size=18, weight="bold"),
            "mono": tkfont.Font(family=mono_family, size=10),
            "mono_bold": tkfont.Font(family=mono_family, size=10, weight="bold"),
        }

    def _select_font_family(self, candidates: Sequence[str]) -> str:
        available_families = set(tkfont.families(self))
        for family in candidates:
            if family in available_families:
                return family
        return "TkDefaultFont"

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Mission.TCombobox", arrowsize=14)
        style.configure(
            "Mission.TCombobox",
            fieldbackground=THEME["input"],
            background=THEME["input_soft"],
            foreground=THEME["text"],
            arrowcolor=THEME["accent"],
            bordercolor=THEME["border_soft"],
            lightcolor=THEME["border_soft"],
            darkcolor=THEME["border_soft"],
            padding=(6, 3),
            font=self._fonts["input"],
        )
        style.map(
            "Mission.TCombobox",
            fieldbackground=[("readonly", THEME["input"])],
            foreground=[("readonly", THEME["text"])],
            bordercolor=[("focus", THEME["border_glow"])],
        )

        self.option_add("*TCombobox*Listbox.background", THEME["input"])
        self.option_add("*TCombobox*Listbox.foreground", THEME["text"])
        self.option_add("*TCombobox*Listbox.selectBackground", THEME["accent_dark"])
        self.option_add("*TCombobox*Listbox.selectForeground", THEME["white"])

    def _configure_dashboard_vars(self) -> None:
        self._dashboard_vars = {
            "readiness": tk.StringVar(value="00"),
            "readiness_detail": tk.StringVar(value="NO FLIGHT PLAN"),
            "efficiency": tk.StringVar(value="0.0 KM/T"),
            "risk": tk.StringVar(value="STANDBY"),
            "duration": tk.StringVar(value="--:--"),
            "payload": tk.StringVar(value="0%"),
            "weather": tk.StringVar(value="LEVEL 0"),
            "health": tk.StringVar(value="NOMINAL"),
            "fuel_margin": tk.StringVar(value="0.0%"),
            "status": tk.StringVar(value="AWAITING DATA"),
        }
        self._telemetry_vars = {
            "fuel": tk.StringVar(value="--"),
            "payload": tk.StringVar(value="--"),
            "risk": tk.StringVar(value="STANDBY"),
            "eta": tk.StringVar(value="--:--"),
        }
        self._status_vars = {
            "connection": tk.StringVar(value="CONNECTED"),
            "navigation": tk.StringVar(value="WAITING"),
            "telemetry": tk.StringVar(value="IDLE"),
            "aircraft": tk.StringVar(value="SB-500 READY"),
        }

    def _build_layout(self) -> None:
        root = tk.Frame(self, bg=THEME["background"])
        root.pack(fill=tk.BOTH, expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)

        self._build_command_bar(root)

        dashboard = tk.Frame(root, bg=THEME["background"], padx=22, pady=(22))
        dashboard.grid(row=1, column=0, sticky="nsew")
        dashboard.columnconfigure(0, weight=1)
        dashboard.rowconfigure(0, weight=1)
        dashboard.rowconfigure(2, weight=2)

        top_grid = tk.Frame(dashboard, bg=THEME["background"])
        top_grid.grid(row=0, column=0, sticky="nsew")
        top_grid.columnconfigure(0, weight=9, minsize=350)
        top_grid.columnconfigure(1, weight=12, minsize=430)
        top_grid.columnconfigure(2, weight=8, minsize=310)
        top_grid.rowconfigure(0, weight=1)

        self._build_mission_parameters(top_grid)
        self._build_aircraft_and_gauges(top_grid)
        self._build_system_monitor(top_grid)
        self._build_control_bar(dashboard)
        self._build_report_area(dashboard)

    def _build_command_bar(self, parent: tk.Frame) -> None:
        wrapper, bar = self._create_card(
            parent,
            bg=THEME["panel_dark"],
            border=THEME["border"],
            padx=14,
            pady=12,
        )
        wrapper.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 14))
        bar.columnconfigure(1, weight=1)

        logo_area = tk.Frame(bar, bg=THEME["panel_dark"])
        logo_area.grid(row=0, column=0, sticky="w")
        logo_canvas = tk.Canvas(
            logo_area,
            width=66,
            height=58,
            bg=THEME["panel_dark"],
            highlightthickness=0,
        )
        logo_canvas.pack(side=tk.LEFT, padx=(14))
        self._draw_logo(logo_canvas)

        brand = tk.Frame(logo_area, bg=THEME["panel_dark"])
        brand.pack(side=tk.LEFT)
        tk.Label(
            brand,
            text="SB-500 MISSION PLANNER",
            bg=THEME["panel_dark"],
            fg=THEME["text"],
            font=self._fonts["brand"],
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="ADVANCED AEROSPACE COMMAND SYSTEM // v1.0",
            bg=THEME["panel_dark"],
            fg=THEME["accent"],
            font=self._fonts["brand_small"],
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        status_strip = tk.Frame(bar, bg=THEME["panel_dark"])
        status_strip.grid(row=0, column=1, sticky="e", padx=(18))
        self._create_status_light(status_strip, "connection", "LINK", THEME["accent"])
        self._create_status_light(status_strip, "navigation", "NAV", THEME["warning"])
        self._create_status_light(status_strip, "telemetry", "TLM", THEME["blue"])
        self._create_status_light(status_strip, "aircraft", "AIRFRAME", THEME["accent"])

    def _create_status_light(
        self,
        parent: tk.Frame,
        key: str,
        label: str,
        color: str,
    ) -> None:
        cell = tk.Frame(parent, bg=THEME["panel_dark"], padx=10)
        cell.pack(side=tk.LEFT)
        light = tk.Canvas(
            cell,
            width=14,
            height=14,
            bg=THEME["panel_dark"],
            highlightthickness=0,
        )
        light.grid(row=0, column=0, rowspan=2, padx=(7))
        self._status_lights[key] = light
        self._paint_status_light(key, color)

        tk.Label(
            cell,
            text=label,
            bg=THEME["panel_dark"],
            fg=THEME["subtle"],
            font=self._fonts["label"],
        ).grid(row=0, column=1, sticky="w")
        tk.Label(
            cell,
            textvariable=self._status_vars[key],
            bg=THEME["panel_dark"],
            fg=THEME["text"],
            font=self._fonts["section_small"],
        ).grid(row=1, column=1, sticky="w")

    def _paint_status_light(self, key: str, color: str) -> None:
        canvas = self._status_lights.get(key)
        if canvas is None:
            return
        canvas.delete("all")
        canvas.create_oval(1, 1, 13, 13, outline=color, fill=THEME["accent_dark"])
        canvas.create_oval(4, 4, 10, 10, outline="", fill=color)

    def _build_mission_parameters(self, parent: tk.Frame) -> None:
        wrapper, panel = self._create_card(parent, padx=15, pady=15)
        wrapper.grid(row=0, column=0, sticky="nsew", padx=(14))
        panel.columnconfigure(0, weight=1)

        self._section_header(
            panel,
            row=0,
            title="MISSION PARAMETERS",
            subtitle="FLIGHT PLAN INPUT MATRIX",
        )

        self._entry_widgets["passengers"] = self._create_parameter_card(
            panel,
            row=1,
            icon_type="pax",
            label_text="PASSENGER COUNT",
            text_variable=self.passenger_var,
            unit_text="PAX",
            helper_text="0 - 240 maximum cabin load",
        )
        self._entry_widgets["distance"] = self._create_parameter_card(
            panel,
            row=2,
            icon_type="distance",
            label_text="ROUTE DISTANCE",
            text_variable=self.distance_var,
            unit_text="KM",
            helper_text="Mission route length",
        )
        self._entry_widgets["fuel"] = self._create_parameter_card(
            panel,
            row=3,
            icon_type="fuel",
            label_text="FUEL LOADED",
            text_variable=self.fuel_var,
            unit_text="TONNES",
            helper_text="Available fuel mass",
        )
        self._entry_widgets["weather"] = self._create_weather_card(panel, row=4)

    def _create_parameter_card(
        self,
        parent: tk.Frame,
        row: int,
        icon_type: str,
        label_text: str,
        text_variable: tk.StringVar,
        unit_text: str,
        helper_text: str,
    ) -> tk.Entry:
        wrapper, card = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=12,
            pady=10,
        )
        wrapper.grid(row=row, column=0, sticky="ew", pady=( 10))
        card.columnconfigure(1, weight=1)
        self._bind_card_hover(card)

        icon = tk.Canvas(
            card,
            width=38,
            height=38,
            bg=THEME["glass"],
            highlightthickness=0,
        )
        icon.grid(row=0, column=0, rowspan=3, sticky="n", padx=( 12), pady=( 0))
        self._draw_field_icon(icon, icon_type)

        tk.Label(
            card,
            text=label_text,
            bg=THEME["glass"],
            fg=THEME["muted"],
            font=self._fonts["label"],
            anchor="w",
        ).grid(row=0, column=1, sticky="ew")

        field_shell = tk.Frame(
            card,
            bg=THEME["input"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
            padx=8,
            pady=3,
        )
        field_shell.grid(row=1, column=1, sticky="ew", pady=(5, 4))
        field_shell.columnconfigure(0, weight=1)

        entry = tk.Entry(
            field_shell,
            textvariable=text_variable,
            bg=THEME["input"],
            fg=THEME["text"],
            insertbackground=THEME["accent"],
            relief=tk.FLAT,
            borderwidth=0,
            highlightthickness=0,
            font=self._fonts["input"],
        )
        entry.grid(row=0, column=0, sticky="ew")
        tk.Label(
            field_shell,
            text=unit_text,
            bg=THEME["input"],
            fg=THEME["accent"],
            font=self._fonts["label"],
        ).grid(row=0, column=1, sticky="e", padx=(8, ))

        tk.Label(
            card,
            text=helper_text,
            bg=THEME["glass"],
            fg=THEME["subtle"],
            font=self._fonts["brand_small"],
            anchor="w",
        ).grid(row=2, column=1, sticky="ew")

        self._bind_focus_effect(entry, field_shell, card)
        return entry

    def _create_weather_card(self, parent: tk.Frame, row: int) -> ttk.Combobox:
        wrapper, card = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=12,
            pady=10,
        )
        wrapper.grid(row=row, column=0, sticky="ew", pady=( 2))
        card.columnconfigure(1, weight=1)
        self._bind_card_hover(card)

        icon = tk.Canvas(
            card,
            width=38,
            height=38,
            bg=THEME["glass"],
            highlightthickness=0,
        )
        icon.grid(row=0, column=0, rowspan=3, sticky="n", padx=( 12), pady=(2, 0))
        self._draw_field_icon(icon, "weather")

        tk.Label(
            card,
            text="WEATHER CONDITION",
            bg=THEME["glass"],
            fg=THEME["muted"],
            font=self._fonts["label"],
            anchor="w",
        ).grid(row=0, column=1, sticky="ew")

        field_shell = tk.Frame(
            card,
            bg=THEME["input"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
            padx=8,
            pady=2,
        )
        field_shell.grid(row=1, column=1, sticky="ew", pady=(5, 4))
        field_shell.columnconfigure(0, weight=1)

        combo = ttk.Combobox(
            field_shell,
            textvariable=self.weather_var,
            values=tuple(WEATHER_PENALTIES.keys()),
            state="readonly",
            style="Mission.TCombobox",
            font=self._fonts["input"],
        )
        combo.grid(row=0, column=0, sticky="ew")

        tk.Label(
            card,
            text="Burn penalty profile",
            bg=THEME["glass"],
            fg=THEME["subtle"],
            font=self._fonts["brand_small"],
            anchor="w",
        ).grid(row=2, column=1, sticky="ew")

        self._bind_focus_effect(combo, field_shell, card)
        return combo

    def _build_aircraft_and_gauges(self, parent: tk.Frame) -> None:
        center = tk.Frame(parent, bg=THEME["background"])
        center.grid(row=0, column=1, sticky="nsew", padx=( 14))
        center.columnconfigure(0, weight=1)
        center.rowconfigure(0, weight=3)
        center.rowconfigure(1, weight=2)

        self._build_aircraft_panel(center)
        self._build_gauge_panel(center)

    def _build_aircraft_panel(self, parent: tk.Frame) -> None:
        wrapper, panel = self._create_card(parent, padx=15, pady=15)
        wrapper.grid(row=0, column=0, sticky="nsew", pady=( 14))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        self._section_header(
            panel,
            row=0,
            title="AIRCRAFT VISUALIZATION",
            subtitle="SB-500 SUPERSONIC AIRFRAME",
        )

        canvas = tk.Canvas(
            panel,
            height=218,
            bg=THEME["input"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
        )
        canvas.grid(row=1, column=0, sticky="nsew")
        canvas.bind("<Configure>", lambda event: self._draw_aircraft_silhouette(canvas))

        spec_row = tk.Frame(panel, bg=THEME["panel"])
        spec_row.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        spec_row.columnconfigure((0, 1, 2), weight=1, uniform="aircraft_specs")
        self._create_spec_chip(spec_row, 0, "MODEL", self.constants.aircraft_model)
        self._create_spec_chip(
            spec_row,
            1,
            "CRUISE",
            f"MACH {self.constants.cruise_speed_mach:.1f}",
        )
        self._create_spec_chip(
            spec_row,
            2,
            "CAPACITY",
            f"{self.constants.passenger_capacity} PAX",
        )

    def _build_gauge_panel(self, parent: tk.Frame) -> None:
        wrapper, panel = self._create_card(parent, padx=15, pady=15)
        wrapper.grid(row=1, column=0, sticky="nsew")
        panel.columnconfigure((0, 1), weight=1, uniform="gauge_columns")
        panel.rowconfigure(1, weight=1)

        self._section_header(
            panel,
            row=0,
            title="MISSION READINESS",
            subtitle="DERIVED COCKPIT ANALYTICS",
        )

        readiness = self._create_gauge_cell(panel, 0, "READINESS SCORE")
        self.readiness_canvas = tk.Canvas(
            readiness,
            width=190,
            height=154,
            bg=THEME["glass"],
            highlightthickness=0,
        )
        self.readiness_canvas.pack(fill=tk.BOTH, expand=True)

        efficiency = self._create_gauge_cell(panel, 1, "FUEL EFFICIENCY")
        self.efficiency_canvas = tk.Canvas(
            efficiency,
            width=190,
            height=154,
            bg=THEME["glass"],
            highlightthickness=0,
        )
        self.efficiency_canvas.pack(fill=tk.BOTH, expand=True)

    def _create_gauge_cell(
        self,
        parent: tk.Frame,
        column: int,
        label: str,
    ) -> tk.Frame:
        wrapper, card = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=10,
            pady=10,
        )
        wrapper.grid(row=1, column=column, sticky="nsew", padx=(0 if column == 0 else 10, 0))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)
        tk.Label(
            card,
            text=label,
            bg=THEME["glass"],
            fg=THEME["muted"],
            font=self._fonts["label"],
            anchor="w",
        ).pack(anchor="w", pady=( 6))
        return card

    def _build_system_monitor(self, parent: tk.Frame) -> None:
        wrapper, panel = self._create_card(parent, padx=15, pady=15)
        wrapper.grid(row=0, column=2, sticky="nsew")
        panel.columnconfigure(0, weight=1)

        self._section_header(
            panel,
            row=0,
            title="SYSTEM MONITOR",
            subtitle="READINESS AND RISK ASSESSMENT",
        )

        stats = (
            ("risk", "RISK ASSESSMENT", "Mission hazard profile"),
            ("duration", "FLIGHT DURATION", "Cruise-speed estimate"),
            ("payload", "PAYLOAD STATUS", "Passenger mass utilization"),
            ("weather", "WEATHER SEVERITY", "Atmospheric burn penalty"),
            ("fuel_margin", "FUEL MARGIN", "Remaining reserve ratio"),
            ("health", "SYSTEM HEALTH", "Flight planning state"),
        )
        for index, (key, title, subtitle) in enumerate(stats, start=1):
            self._create_monitor_row(panel, index, key, title, subtitle)

    def _create_monitor_row(
        self,
        parent: tk.Frame,
        row: int,
        key: str,
        title: str,
        subtitle: str,
    ) -> None:
        wrapper, card = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=11,
            pady=9,
        )
        wrapper.grid(row=row, column=0, sticky="ew", pady=( 9))
        card.columnconfigure(0, weight=1)
        card.columnconfigure(1, weight=0)

        tk.Label(
            card,
            text=title,
            bg=THEME["glass"],
            fg=THEME["muted"],
            font=self._fonts["label"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        tk.Label(
            card,
            text=subtitle,
            bg=THEME["glass"],
            fg=THEME["subtle"],
            font=self._fonts["brand_small"],
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(2, 0))

        value = tk.Label(
            card,
            textvariable=self._dashboard_vars[key],
            bg=THEME["glass"],
            fg=THEME["accent"],
            font=self._fonts["value_small"],
            anchor="e",
        )
        value.grid(row=0, column=1, rowspan=2, sticky="e", padx=(10))
        self._dashboard_labels[key] = value

    def _build_control_bar(self, parent: tk.Frame) -> None:
        wrapper, strip = self._create_card(
            parent,
            bg=THEME["panel_dark"],
            border=THEME["border_soft"],
            padx=14,
            pady=11,
        )
        wrapper.grid(row=1, column=0, sticky="ew", pady=14)
        strip.columnconfigure(0, weight=1)

        status = tk.Frame(strip, bg=THEME["panel_dark"])
        status.grid(row=0, column=0, sticky="w")
        tk.Label(
            status,
            text="COCKPIT COMMAND STRIP",
            bg=THEME["panel_dark"],
            fg=THEME["muted"],
            font=self._fonts["label"],
        ).pack(anchor="w")
        tk.Label(
            status,
            textvariable=self._dashboard_vars["status"],
            bg=THEME["panel_dark"],
            fg=THEME["accent"],
            font=self._fonts["section"],
        ).pack(anchor="w", pady=(2, 0))

        actions = tk.Frame(strip, bg=THEME["panel_dark"])
        actions.grid(row=0, column=1, sticky="e")
        CockpitButton(
            actions,
            text="CALCULATE",
            command=self.calculate_mission,
            font=self._fonts["control"],
            variant="primary",
            width=15,
        ).pack(side=tk.LEFT, padx=( 10))
        CockpitButton(
            actions,
            text="CLEAR",
            command=self.clear_form,
            font=self._fonts["control"],
            variant="secondary",
            width=12,
        ).pack(side=tk.LEFT, padx=( 10))
        CockpitButton(
            actions,
            text="EXIT",
            command=self.exit_application,
            font=self._fonts["control"],
            variant="danger",
            width=10,
        ).pack(side=tk.LEFT)

    def _build_report_area(self, parent: tk.Frame) -> None:
        wrapper, panel = self._create_card(parent, padx=15, pady=15)
        wrapper.grid(row=2, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(2, weight=1)

        self._section_header(
            panel,
            row=0,
            title="MISSION TELEMETRY CONSOLE",
            subtitle="STRUCTURED FLIGHT REPORT AND HUD DIAGNOSTICS",
        )

        segment_row = tk.Frame(panel, bg=THEME["panel"])
        segment_row.grid(row=1, column=0, sticky="ew", pady=( 12))
        segment_row.columnconfigure((0, 1, 2, 3), weight=1, uniform="segments")
        self._create_telemetry_segment(segment_row, 0, "FUEL", "fuel")
        self._create_telemetry_segment(segment_row, 1, "PAYLOAD", "payload")
        self._create_telemetry_segment(segment_row, 2, "RISK", "risk")
        self._create_telemetry_segment(segment_row, 3, "ETA", "eta")

        console_shell = tk.Frame(
            panel,
            bg=THEME["input"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
        )
        console_shell.grid(row=2, column=0, sticky="nsew")
        console_shell.columnconfigure(0, weight=1)
        console_shell.rowconfigure(1, weight=1)

        scanline = tk.Canvas(
            console_shell,
            height=18,
            bg=THEME["input"],
            highlightthickness=0,
        )
        scanline.grid(row=0, column=0, sticky="ew")
        scanline.bind("<Configure>", lambda event: self._draw_scanline(scanline))

        self.report_text = tk.Text(
            console_shell,
            bg=THEME["input"],
            fg=THEME["text"],
            insertbackground=THEME["accent"],
            selectbackground=THEME["accent_dark"],
            selectforeground=THEME["white"],
            relief=tk.FLAT,
            padx=16,
            pady=10,
            wrap=tk.NONE,
            state=tk.DISABLED,
            font=self._fonts["mono"],
            height=12,
        )
        self.report_text.grid(row=1, column=0, sticky="nsew")

        scrollbar = ttk.Scrollbar(
            console_shell,
            orient=tk.VERTICAL,
            command=self.report_text.yview,
        )
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.report_text.configure(yscrollcommand=scrollbar.set)

        self.report_text.tag_configure("muted", foreground=THEME["subtle"])
        self.report_text.tag_configure("accent", foreground=THEME["accent"])
        self.report_text.tag_configure("success", foreground=THEME["accent_strong"])
        self.report_text.tag_configure("danger", foreground=THEME["danger"])
        self.report_text.tag_configure("warning", foreground=THEME["warning"])
        self.report_text.tag_configure("bold", font=self._fonts["mono_bold"])

    def _create_telemetry_segment(
        self,
        parent: tk.Frame,
        column: int,
        title: str,
        variable_key: str,
    ) -> None:
        wrapper, card = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=10,
            pady=8,
        )
        wrapper.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 10, 0))
        tk.Label(
            card,
            text=title,
            bg=THEME["glass"],
            fg=THEME["subtle"],
            font=self._fonts["label"],
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            card,
            textvariable=self._telemetry_vars[variable_key],
            bg=THEME["glass"],
            fg=THEME["accent"],
            font=self._fonts["value_small"],
            anchor="w",
        ).pack(anchor="w", pady=(4, 0))

    def _create_card(
        self,
        parent: tk.Misc,
        bg: str = THEME["panel"],
        border: str = THEME["border"],
        padx: int = 12,
        pady: int = 12,
    ) -> Tuple[tk.Frame, tk.Frame]:
        wrapper = tk.Frame(parent, bg=THEME["shadow"])
        card = tk.Frame(
            wrapper,
            bg=bg,
            highlightbackground=border,
            highlightthickness=1,
            bd=0,
            padx=padx,
            pady=pady,
        )
        card.pack(fill=tk.BOTH, expand=True, padx=( 2), pady=( 2))
        return wrapper, card

    def _section_header(
        self,
        parent: tk.Frame,
        row: int,
        title: str,
        subtitle: str,
    ) -> None:
        header = tk.Frame(parent, bg=parent.cget("bg"))
        header.grid(row=row, column=0, sticky="ew", pady=( 12))
        header.columnconfigure(0, weight=1)

        tk.Label(
            header,
            text=title,
            bg=parent.cget("bg"),
            fg=THEME["text"],
            font=self._fonts["section"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")
        tk.Label(
            header,
            text=subtitle,
            bg=parent.cget("bg"),
            fg=THEME["subtle"],
            font=self._fonts["brand_small"],
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(2, 0))

        tk.Frame(header, bg=THEME["accent_dim"], height=1).grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(8, 0),
        )

    def _create_spec_chip(
        self,
        parent: tk.Frame,
        column: int,
        label: str,
        value: str,
    ) -> None:
        chip = tk.Frame(
            parent,
            bg=THEME["glass"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        chip.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 8, 0))
        tk.Label(
            chip,
            text=label,
            bg=THEME["glass"],
            fg=THEME["subtle"],
            font=self._fonts["label"],
        ).pack(anchor="w")
        tk.Label(
            chip,
            text=value,
            bg=THEME["glass"],
            fg=THEME["accent"],
            font=self._fonts["value_small"],
        ).pack(anchor="w", pady=(3, 0))

    def _bind_card_hover(self, card: tk.Frame) -> None:
        def enter(_event: tk.Event) -> None:
            card.configure(highlightbackground=THEME["border_glow"])

        def leave(_event: tk.Event) -> None:
            card.configure(highlightbackground=THEME["border_soft"])

        card.bind("<Enter>", enter)
        card.bind("<Leave>", leave)

    def _bind_focus_effect(
        self,
        widget: tk.Widget,
        field_shell: tk.Frame,
        card: tk.Frame,
    ) -> None:
        def focus_in(_event: tk.Event) -> None:
            field_shell.configure(highlightbackground=THEME["border_glow"])
            card.configure(highlightbackground=THEME["border_glow"])

        def focus_out(_event: tk.Event) -> None:
            field_shell.configure(highlightbackground=THEME["border_soft"])
            card.configure(highlightbackground=THEME["border_soft"])

        widget.bind("<FocusIn>", focus_in)
        widget.bind("<FocusOut>", focus_out)

    def _draw_logo(self, canvas: tk.Canvas) -> None:
        canvas.delete("all")
        canvas.create_oval(6, 5, 60, 55, outline=THEME["border_glow"], width=1)
        canvas.create_oval(18, 17, 48, 43, outline=THEME["accent_dim"], width=1)
        canvas.create_line(33, 4, 33, 56, fill=THEME["border"], width=1)
        canvas.create_line(4, 30, 62, 30, fill=THEME["border"], width=1)
        canvas.create_polygon(
            33,
            12,
            39,
            35,
            33,
            31,
            27,
            35,
            outline=THEME["accent_strong"],
            fill=THEME["accent_dark"],
            width=1,
        )
        canvas.create_text(
            33,
            47,
            text="SB",
            fill=THEME["text"],
            font=self._fonts["brand_small"],
        )

    def _draw_field_icon(self, canvas: tk.Canvas, icon_type: str) -> None:
        canvas.delete("all")
        canvas.create_rectangle(1, 1, 37, 37, outline=THEME["border"], fill=THEME["input"])
        color = THEME["accent"]
        if icon_type == "pax":
            canvas.create_oval(14, 8, 24, 18, outline=color, width=1)
            canvas.create_arc(9, 17, 29, 33, start=0, extent=180, outline=color, width=1)
            canvas.create_oval(5, 13, 13, 21, outline=THEME["subtle"], width=1)
            canvas.create_oval(25, 13, 33, 21, outline=THEME["subtle"], width=1)
        elif icon_type == "distance":
            canvas.create_oval(6, 24, 12, 30, outline=color, width=1)
            canvas.create_oval(26, 8, 32, 14, outline=color, width=1)
            canvas.create_line(11, 25, 19, 19, 26, 12, fill=color, width=1)
            canvas.create_line(17, 26, 27, 26, fill=THEME["subtle"], width=1)
        elif icon_type == "fuel":
            canvas.create_rectangle(10, 10, 25, 31, outline=color, width=1)
            canvas.create_rectangle(13, 7, 22, 10, outline=color, width=1)
            canvas.create_line(25, 13, 31, 17, 31, 27, fill=THEME["subtle"], width=1)
            canvas.create_line(13, 25, 22, 25, fill=color, width=1)
        else:
            canvas.create_arc(7, 15, 24, 29, start=0, extent=180, outline=color, width=1)
            canvas.create_arc(16, 10, 32, 28, start=0, extent=180, outline=color, width=1)
            canvas.create_line(7, 22, 32, 22, fill=color, width=1)
            canvas.create_line(9, 29, 30, 29, fill=THEME["subtle"], width=1)

    def _draw_aircraft_silhouette(self, canvas: tk.Canvas) -> None:
        canvas.delete("all")
        width = max(canvas.winfo_width(), 1)
        height = max(canvas.winfo_height(), 1)
        for x in range(0, width, 42):
            canvas.create_line(x, 0, x, height, fill="#101816")
        for y in range(0, height, 34):
            canvas.create_line(0, y, width, y, fill="#101816")

        cx = width // 2
        cy = height // 2
        color = THEME["accent"]
        dim = THEME["accent_dim"]

        canvas.create_line(24, cy, width - 24, cy, fill=THEME["border"], width=1)
        canvas.create_line(cx, 18, cx, height - 18, fill=THEME["border"], width=1)
        canvas.create_oval(cx - 82, cy - 82, cx + 82, cy + 82, outline=dim, width=1)
        canvas.create_oval(cx - 126, cy - 126, cx + 126, cy + 126, outline="#14251B", width=1)

        body = (
            cx,
            cy - 78,
            cx + 17,
            cy + 42,
            cx,
            cy + 75,
            cx - 17,
            cy + 42,
        )
        canvas.create_polygon(body, outline=color, fill="#10261A", width=2)
        canvas.create_polygon(
            cx - 18,
            cy + 8,
            cx - 164,
            cy + 48,
            cx - 43,
            cy + 62,
            outline=color,
            fill="#0F2018",
            width=1,
        )
        canvas.create_polygon(
            cx + 18,
            cy + 8,
            cx + 164,
            cy + 48,
            cx + 43,
            cy + 62,
            outline=color,
            fill="#0F2018",
            width=1,
        )
        canvas.create_polygon(
            cx - 13,
            cy + 51,
            cx - 74,
            cy + 96,
            cx - 24,
            cy + 91,
            outline=dim,
            fill="#0F2018",
            width=1,
        )
        canvas.create_polygon(
            cx + 13,
            cy + 51,
            cx + 74,
            cy + 96,
            cx + 24,
            cy + 91,
            outline=dim,
            fill="#0F2018",
            width=1,
        )
        canvas.create_rectangle(cx - 8, cy - 58, cx + 8, cy - 28, outline=THEME["blue"])
        canvas.create_text(
            18,
            18,
            text="AIRFRAME LOCK",
            anchor="w",
            fill=THEME["subtle"],
            font=self._fonts["brand_small"],
        )
        canvas.create_text(
            width - 18,
            height - 18,
            text="SB-500 // VECTOR PROFILE",
            anchor="e",
            fill=THEME["accent"],
            font=self._fonts["brand_small"],
        )

    def _draw_scanline(self, canvas: tk.Canvas) -> None:
        canvas.delete("all")
        width = max(canvas.winfo_width(), 1)
        for x in range(0, width, 34):
            canvas.create_line(x, 0, x + 14, 18, fill="#122018", width=1)
        canvas.create_line(0, 17, width, 17, fill=THEME["accent_dim"], width=1)
        canvas.create_text(
            12,
            9,
            text="HUD TELEMETRY BUS // SECURE READOUT",
            anchor="w",
            fill=THEME["subtle"],
            font=self._fonts["brand_small"],
        )

    def _bind_events(self) -> None:
        self.bind("<Return>", lambda _event: self.calculate_mission())
        self.bind("<Escape>", lambda _event: self.clear_form())

    def calculate_mission(self) -> None:
        try:
            result = self.controller.build_result(
                passenger_count_text=self.passenger_var.get(),
                route_distance_text=self.distance_var.get(),
                fuel_loaded_text=self.fuel_var.get(),
                weather_condition=self.weather_var.get(),
            )
        except InputValidationError as exc:
            messagebox.showwarning(exc.title, exc.message, parent=self)
            self._focus_field(exc.field_name)
            return
        except Exception as exc:
            messagebox.showerror(
                "Mission Planner Error",
                (
                    "An unexpected error occurred while calculating the mission. "
                    f"Technical detail: {exc}"
                ),
                parent=self,
            )
            return

        # Successful validation advances every display from standby to mission mode.
        self._render_report(result)
        self._update_dashboard_from_result(result)
        self._show_result_popup(result)

    def clear_form(self) -> None:
        self.passenger_var.set("")
        self.distance_var.set("")
        self.fuel_var.set("")
        self.weather_var.set(DEFAULT_WEATHER)

        # Clearing returns the cockpit to a neutral standby state.
        self._set_report_placeholder()
        self._set_dashboard_placeholder()
        self._focus_field("passengers")

    def exit_application(self) -> None:
        try:
            self.quit()
            self.destroy()
        except tk.TclError:
            pass

    def _focus_field(self, field_name: str) -> None:
        widget = self._entry_widgets.get(field_name)
        if widget is None:
            return

        widget.focus_set()
        if isinstance(widget, tk.Entry):
            widget.selection_range(0, tk.END)

    def _set_dashboard_placeholder(self) -> None:
        self._dashboard_vars["readiness"].set("00")
        self._dashboard_vars["readiness_detail"].set("NO FLIGHT PLAN")
        self._dashboard_vars["efficiency"].set("0.0 KM/T")
        self._dashboard_vars["risk"].set("STANDBY")
        self._dashboard_vars["duration"].set("--:--")
        self._dashboard_vars["payload"].set("0%")
        self._dashboard_vars["weather"].set("LEVEL 0")
        self._dashboard_vars["health"].set("NOMINAL")
        self._dashboard_vars["fuel_margin"].set("0.0%")
        self._dashboard_vars["status"].set("AWAITING MISSION DATA")

        self._telemetry_vars["fuel"].set("--")
        self._telemetry_vars["payload"].set("--")
        self._telemetry_vars["risk"].set("STANDBY")
        self._telemetry_vars["eta"].set("--:--")

        self._status_vars["navigation"].set("WAITING")
        self._status_vars["telemetry"].set("IDLE")
        self._paint_status_light("navigation", THEME["warning"])
        self._paint_status_light("telemetry", THEME["blue"])

        for key, label in self._dashboard_labels.items():
            label.configure(fg=THEME["accent"] if key == "health" else THEME["muted"])

        self._draw_readiness_gauge(0, "STANDBY", THEME["subtle"])
        self._draw_efficiency_gauge(0.0, "0.0 KM/T", THEME["subtle"])

    def _update_dashboard_from_result(self, result: MissionResult) -> None:
        readout = self._derive_dashboard_readout(result)

        self._dashboard_vars["readiness"].set(f"{readout.readiness_score:02d}")
        self._dashboard_vars["readiness_detail"].set(result.status)
        self._dashboard_vars["efficiency"].set(
            f"{readout.fuel_efficiency_km_per_tonne:.1f} KM/T"
        )
        self._dashboard_vars["risk"].set(readout.risk_label)
        self._dashboard_vars["duration"].set(
            self._format_duration(readout.flight_duration_hours)
        )
        self._dashboard_vars["payload"].set(f"{readout.payload_percent:.0f}%")
        self._dashboard_vars["weather"].set(readout.weather_label)
        self._dashboard_vars["health"].set(readout.system_health)
        self._dashboard_vars["fuel_margin"].set(f"{readout.fuel_margin_percent:.1f}%")
        self._dashboard_vars["status"].set(f"{result.status} // REPORT GENERATED")

        self._telemetry_vars["fuel"].set(f"{result.fuel_remaining_tonnes:,.2f} T")
        self._telemetry_vars["payload"].set(f"{readout.payload_percent:.0f}%")
        self._telemetry_vars["risk"].set(readout.risk_label)
        self._telemetry_vars["eta"].set(self._format_duration(readout.flight_duration_hours))

        self._set_dashboard_label_color("risk", readout.risk_color)
        self._set_dashboard_label_color("weather", readout.weather_color)
        self._set_dashboard_label_color("health", readout.system_health_color)
        self._set_dashboard_label_color("duration", THEME["accent"])
        self._set_dashboard_label_color("payload", THEME["accent"])
        self._set_dashboard_label_color("fuel_margin", readout.system_health_color)

        self._status_vars["navigation"].set("LOCKED")
        self._status_vars["telemetry"].set("SYNC")
        self._paint_status_light("navigation", THEME["accent"])
        self._paint_status_light("telemetry", THEME["accent"])

        readiness_color = (
            THEME["accent_strong"]
            if result.is_possible
            else THEME["danger"]
        )
        base_efficiency = 1.0 / self.constants.base_fuel_burn_rate_tonnes_per_km
        efficiency_ratio = readout.fuel_efficiency_km_per_tonne / base_efficiency
        self._draw_readiness_gauge(
            readout.readiness_score,
            result.status,
            readiness_color,
        )
        self._draw_efficiency_gauge(
            max(0.0, min(efficiency_ratio, 1.0)),
            f"{readout.fuel_efficiency_km_per_tonne:.1f} KM/T",
            THEME["accent"],
        )

    def _derive_dashboard_readout(self, result: MissionResult) -> DashboardReadout:
        mission_input = result.mission_input
        if mission_input.fuel_loaded_tonnes > 0:
            fuel_margin_percent = (
                result.fuel_remaining_tonnes / mission_input.fuel_loaded_tonnes * 100.0
            )
        else:
            fuel_margin_percent = 0.0

        if result.is_possible:
            readiness_score = int(
                max(
                    50,
                    min(
                        100,
                        78
                        + min(max(fuel_margin_percent, 0.0), 22.0)
                        - result.weather_penalty * 35.0,
                    ),
                )
            )
        else:
            readiness_score = int(max(0, min(49, 45 + fuel_margin_percent)))

        if not result.is_possible:
            risk_label = "CRITICAL"
            risk_color = THEME["danger"]
        elif result.weather_penalty >= 0.08 or fuel_margin_percent < 10:
            risk_label = "ELEVATED"
            risk_color = THEME["warning"]
        elif result.weather_penalty >= 0.04 or fuel_margin_percent < 20:
            risk_label = "GUARDED"
            risk_color = THEME["amber"]
        else:
            risk_label = "LOW"
            risk_color = THEME["accent"]

        weather_level = int(round(result.weather_penalty * 100 / 2))
        weather_label = f"LEVEL {weather_level}"
        weather_color = (
            THEME["accent"]
            if weather_level <= 1
            else THEME["warning"]
            if weather_level <= 4
            else THEME["danger"]
        )

        system_health = "NOMINAL" if result.is_possible else "REVIEW"
        system_health_color = THEME["accent"] if result.is_possible else THEME["danger"]

        speed_kmh = self.constants.cruise_speed_mach * SPEED_OF_SOUND_KMH
        flight_duration_hours = mission_input.route_distance_km / speed_kmh
        fuel_efficiency = (
            mission_input.route_distance_km / result.fuel_needed_tonnes
            if result.fuel_needed_tonnes > 0
            else 0.0
        )
        payload_percent = (
            mission_input.passenger_count / self.constants.passenger_capacity * 100.0
        )

        return DashboardReadout(
            readiness_score=readiness_score,
            fuel_margin_percent=fuel_margin_percent,
            fuel_efficiency_km_per_tonne=fuel_efficiency,
            flight_duration_hours=flight_duration_hours,
            payload_percent=payload_percent,
            risk_label=risk_label,
            risk_color=risk_color,
            weather_label=weather_label,
            weather_color=weather_color,
            system_health=system_health,
            system_health_color=system_health_color,
        )

    def _set_dashboard_label_color(self, key: str, color: str) -> None:
        label = self._dashboard_labels.get(key)
        if label is not None:
            label.configure(fg=color)

    def _draw_readiness_gauge(self, score: int, label: str, color: str) -> None:
        canvas = getattr(self, "readiness_canvas", None)
        if canvas is None:
            return
        canvas.delete("all")
        width = max(canvas.winfo_width(), 190)
        center_x = width // 2
        canvas.create_arc(
            center_x - 64,
            24,
            center_x + 64,
            152,
            start=210,
            extent=-300,
            outline=THEME["border_soft"],
            width=11,
            style=tk.ARC,
        )
        canvas.create_arc(
            center_x - 64,
            24,
            center_x + 64,
            152,
            start=210,
            extent=-300 * (score / 100.0),
            outline=color,
            width=11,
            style=tk.ARC,
        )
        canvas.create_text(
            center_x,
            82,
            text=f"{score:02d}",
            fill=THEME["text"],
            font=self._fonts["value"],
        )
        canvas.create_text(
            center_x,
            112,
            text=label,
            fill=color,
            font=self._fonts["brand_small"],
        )
        canvas.create_text(
            center_x,
            134,
            text="MISSION READINESS",
            fill=THEME["subtle"],
            font=self._fonts["brand_small"],
        )

    def _draw_efficiency_gauge(
        self,
        ratio: float,
        value_text: str,
        color: str,
    ) -> None:
        canvas = getattr(self, "efficiency_canvas", None)
        if canvas is None:
            return
        canvas.delete("all")
        width = max(canvas.winfo_width(), 190)
        margin = 24
        bar_width = width - margin * 2
        ratio = max(0.0, min(ratio, 1.0))

        for index in range(7):
            x = margin + index * (bar_width / 6)
            canvas.create_line(x, 48, x, 97, fill=THEME["border_soft"])

        canvas.create_rectangle(
            margin,
            64,
            margin + bar_width,
            83,
            outline=THEME["border_soft"],
            fill=THEME["input"],
        )
        canvas.create_rectangle(
            margin,
            64,
            margin + bar_width * ratio,
            83,
            outline="",
            fill=color,
        )
        canvas.create_text(
            width // 2,
            35,
            text=value_text,
            fill=THEME["text"],
            font=self._fonts["value_small"],
        )
        canvas.create_text(
            width // 2,
            114,
            text="BASELINE BURN EFFICIENCY",
            fill=THEME["subtle"],
            font=self._fonts["brand_small"],
        )

    def _format_duration(self, hours: float) -> str:
        total_minutes = max(0, int(round(hours * 60)))
        return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"

    def _set_report_placeholder(self) -> None:
        divider = "=" * REPORT_WIDTH
        lines: Tuple[Tuple[str, Optional[str]], ...] = (
            (f"{divider}\n", "muted"),
            ("SB-500 MISSION PLANNER v1.0 :: SYSTEM STANDBY\n", "accent"),
            (f"{divider}\n\n", "muted"),
            ("[SYSTEM AWAITING DATA]\n", "warning"),
            (self._metric_line("System State", "STANDBY"), "muted"),
            (self._metric_line("Data Link", "IDLE"), "muted"),
            (self._metric_line("Command Mode", "MANUAL INPUT"), "muted"),
        )
        self._write_report(lines)

    def _render_report(self, result: MissionResult) -> None:
        mission_input = result.mission_input
        status_tag = "success" if result.is_possible else "danger"
        divider = "=" * REPORT_WIDTH
        thin_divider = "-" * REPORT_WIDTH

        lines: Tuple[Tuple[str, Optional[str]], ...] = (
            (f"{divider}\n", "muted"),
            ("SB-500 MISSION PLANNER v1.0 :: FINAL MISSION REPORT\n", "accent"),
            (f"{divider}\n\n", "muted"),
            (self._metric_line("Aircraft Model", self.constants.aircraft_model), None),
            (
                self._metric_line(
                    "Cruise Speed",
                    f"Mach {self.constants.cruise_speed_mach:.1f}",
                ),
                None,
            ),
            (
                self._metric_line(
                    "Passenger Load",
                    (
                        f"{mission_input.passenger_count:,d} / "
                        f"{self.constants.passenger_capacity:,d}"
                    ),
                ),
                None,
            ),
            (
                self._metric_line(
                    "Passenger Weight",
                    f"{result.total_passenger_weight_kg:,d} kg",
                ),
                None,
            ),
            (f"{thin_divider}\n", "muted"),
            (
                self._metric_line(
                    "Route Distance",
                    f"{mission_input.route_distance_km:,.2f} km",
                ),
                None,
            ),
            (self._metric_line("Weather", mission_input.weather_condition), None),
            (
                self._metric_line(
                    "Weather Penalty",
                    f"{result.weather_penalty * 100:.0f}%",
                ),
                None,
            ),
            (
                self._metric_line(
                    "Base Burn Rate",
                    (
                        f"{self.constants.base_fuel_burn_rate_tonnes_per_km:.3f} "
                        "tonnes/km"
                    ),
                ),
                None,
            ),
            (
                self._metric_line(
                    "Adjusted Burn Rate",
                    f"{result.adjusted_burn_rate:.5f} tonnes/km",
                ),
                None,
            ),
            (f"{thin_divider}\n", "muted"),
            (
                self._metric_line(
                    "Fuel Loaded",
                    f"{mission_input.fuel_loaded_tonnes:,.2f} tonnes",
                ),
                None,
            ),
            (
                self._metric_line(
                    "Fuel Needed",
                    f"{result.fuel_needed_tonnes:,.2f} tonnes",
                ),
                None,
            ),
            (
                self._metric_line(
                    "Fuel Remaining",
                    f"{result.fuel_remaining_tonnes:,.2f} tonnes",
                ),
                status_tag,
            ),
            (f"{thin_divider}\n", "muted"),
            (f"{'Mission Status':<{LABEL_WIDTH}} : ", "bold"),
            (f"{result.status}\n", status_tag),
            (f"{divider}\n", "muted"),
        )
        self._write_report(lines)

    def _show_result_popup(self, result: MissionResult) -> None:
        report_text_value = self._build_plain_report(result)
        status_color = THEME["accent_strong"] if result.is_possible else THEME["danger"]
        popup = tk.Toplevel(self)
        popup.title(f"SB-500 Result - {result.status}")
        popup.configure(bg=THEME["background"])
        popup.transient(self)
        popup.grab_set()
        popup.resizable(True, True)
        popup.minsize(720, 540)

        wrapper, container = self._create_card(
            popup,
            bg=THEME["panel"],
            border=THEME["border_glow"],
            padx=18,
            pady=16,
        )
        wrapper.pack(fill=tk.BOTH, expand=True, padx=18, pady=18)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(2, weight=1)

        tk.Label(
            container,
            text="MISSION RESULT",
            bg=THEME["panel"],
            fg=THEME["muted"],
            font=self._fonts["section_small"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew")

        tk.Label(
            container,
            text=result.status,
            bg=THEME["panel"],
            fg=status_color,
            font=self._fonts["popup_status"],
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(2, 14))

        metrics = tk.Frame(container, bg=THEME["panel"])
        metrics.grid(row=2, column=0, sticky="nsew")
        metrics.columnconfigure(0, weight=1)
        metrics.rowconfigure(1, weight=1)

        metric_row = tk.Frame(metrics, bg=THEME["panel"])
        metric_row.grid(row=0, column=0, sticky="ew", pady=( 12))
        metric_row.columnconfigure((0, 1, 2), weight=1, uniform="popup_metrics")
        self._create_popup_metric(
            metric_row,
            column=0,
            label="FUEL NEEDED",
            value=f"{result.fuel_needed_tonnes:,.2f} T",
        )
        self._create_popup_metric(
            metric_row,
            column=1,
            label="FUEL REMAINING",
            value=f"{result.fuel_remaining_tonnes:,.2f} T",
            value_color=status_color,
        )
        self._create_popup_metric(
            metric_row,
            column=2,
            label="WEATHER",
            value=result.mission_input.weather_condition.upper(),
        )

        report_box = tk.Text(
            metrics,
            bg=THEME["input"],
            fg=THEME["text"],
            insertbackground=THEME["accent"],
            selectbackground=THEME["accent_dark"],
            selectforeground=THEME["white"],
            relief=tk.FLAT,
            padx=16,
            pady=14,
            wrap=tk.NONE,
            state=tk.NORMAL,
            font=self._fonts["mono"],
            height=14,
        )
        report_box.grid(row=1, column=0, sticky="nsew")
        report_box.insert(tk.END, report_text_value)
        report_box.configure(state=tk.DISABLED)

        button_row = tk.Frame(container, bg=THEME["panel"])
        button_row.grid(row=3, column=0, sticky="e", pady=(16, 0))

        copy_button = CockpitButton(
            button_row,
            text="COPY REPORT",
            command=lambda: self._copy_report_to_clipboard(
                popup,
                copy_button,
                report_text_value,
            ),
            font=self._fonts["control"],
            variant="primary",
            width=14,
        )
        copy_button.pack(side=tk.LEFT, padx=( 10))
        CockpitButton(
            button_row,
            text="CLOSE",
            command=popup.destroy,
            font=self._fonts["control"],
            variant="secondary",
            width=10,
        ).pack(side=tk.LEFT)

        popup.bind("<Escape>", lambda _event: popup.destroy())
        self._center_popup(popup)
        popup.focus_set()

    def _create_popup_metric(
        self,
        parent: tk.Frame,
        column: int,
        label: str,
        value: str,
        value_color: Optional[str] = None,
    ) -> None:
        wrapper, metric = self._create_card(
            parent,
            bg=THEME["glass"],
            border=THEME["border_soft"],
            padx=11,
            pady=9,
        )
        wrapper.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 8, 0))
        tk.Label(
            metric,
            text=label,
            bg=THEME["glass"],
            fg=THEME["muted"],
            font=self._fonts["label"],
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            metric,
            text=value,
            bg=THEME["glass"],
            fg=value_color or THEME["accent"],
            font=self._fonts["value_small"],
            anchor="w",
        ).pack(anchor="w", pady=(4, 0))

    def _copy_report_to_clipboard(
        self,
        popup: tk.Toplevel,
        button: CockpitButton,
        report_text_value: str,
    ) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(report_text_value)
            button.set_text("COPIED")
            popup.after(
                1200,
                lambda: button.set_text("COPY REPORT")
                if button.winfo_exists()
                else None,
            )
        except tk.TclError:
            messagebox.showerror(
                "Copy Failed",
                "The report could not be copied to the clipboard.",
                parent=popup,
            )

    def _center_popup(self, popup: tk.Toplevel) -> None:
        self.update_idletasks()
        popup.update_idletasks()
        parent_x = self.winfo_x()
        parent_y = self.winfo_y()
        parent_width = self.winfo_width()
        parent_height = self.winfo_height()
        popup_width = popup.winfo_width()
        popup_height = popup.winfo_height()
        x = parent_x + max((parent_width - popup_width) // 2, 0)
        y = parent_y + max((parent_height - popup_height) // 2, 0)
        popup.geometry(f"+{x}+{y}")

    def _build_plain_report(self, result: MissionResult) -> str:
        mission_input = result.mission_input
        divider = "=" * REPORT_WIDTH
        thin_divider = "-" * REPORT_WIDTH
        return "".join(
            (
                f"{divider}\n",
                "SB-500 MISSION PLANNER v1.0 :: FINAL MISSION REPORT\n",
                f"{divider}\n\n",
                self._metric_line("Aircraft Model", self.constants.aircraft_model),
                self._metric_line(
                    "Cruise Speed",
                    f"Mach {self.constants.cruise_speed_mach:.1f}",
                ),
                self._metric_line(
                    "Passenger Load",
                    (
                        f"{mission_input.passenger_count:,d} / "
                        f"{self.constants.passenger_capacity:,d}"
                    ),
                ),
                self._metric_line(
                    "Passenger Weight",
                    f"{result.total_passenger_weight_kg:,d} kg",
                ),
                f"{thin_divider}\n",
                self._metric_line(
                    "Route Distance",
                    f"{mission_input.route_distance_km:,.2f} km",
                ),
                self._metric_line("Weather", mission_input.weather_condition),
                self._metric_line(
                    "Weather Penalty",
                    f"{result.weather_penalty * 100:.0f}%",
                ),
                self._metric_line(
                    "Base Burn Rate",
                    (
                        f"{self.constants.base_fuel_burn_rate_tonnes_per_km:.3f} "
                        "tonnes/km"
                    ),
                ),
                self._metric_line(
                    "Adjusted Burn Rate",
                    f"{result.adjusted_burn_rate:.5f} tonnes/km",
                ),
                f"{thin_divider}\n",
                self._metric_line(
                    "Fuel Loaded",
                    f"{mission_input.fuel_loaded_tonnes:,.2f} tonnes",
                ),
                self._metric_line(
                    "Fuel Needed",
                    f"{result.fuel_needed_tonnes:,.2f} tonnes",
                ),
                self._metric_line(
                    "Fuel Remaining",
                    f"{result.fuel_remaining_tonnes:,.2f} tonnes",
                ),
                f"{thin_divider}\n",
                self._metric_line("Mission Status", result.status),
                f"{divider}\n",
            )
        )

    def _metric_line(self, label: str, value: str) -> str:
        return f"{label:<{LABEL_WIDTH}} : {value}\n"

    def _write_report(self, segments: Sequence[Tuple[str, Optional[str]]]) -> None:
        self.report_text.configure(state=tk.NORMAL)
        self.report_text.delete("1.0", tk.END)
        for text, tag in segments:
            if tag is None:
                self.report_text.insert(tk.END, text)
            else:
                self.report_text.insert(tk.END, text, tag)
        self.report_text.configure(state=tk.DISABLED)


def main() -> None:
    app = MissionPlannerApp()
    app.mainloop()


if __name__ == "__main__":
    main()

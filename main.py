"""
Smart Home Water Assistant - Kivy Mobile Edition
==================================================
GUI rewrite of the original console tool, for packaging into an
Android APK with Buildozer. Core logic (thresholds, grading, leak
detection, tips) is unchanged from the original script.
"""

import json
import os
import statistics
from datetime import date

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.metrics import dp

DATA_FILE_NAME = "water_assistant_data.json"

# ---------------------------------------------------------
# Thresholds (identical to original script)
# ---------------------------------------------------------
TURBIDITY_SAFE_MAX = 5.0
TURBIDITY_MODERATE_MAX = 25.0
PH_SAFE_RANGE = (6.5, 8.5)
PH_MODERATE_RANGE = (5.5, 9.5)
TDS_SAFE_MAX = 500.0
TDS_MODERATE_MAX = 1000.0

RECOMMENDED_PER_PERSON = {
    "shower": 45,
    "laundry": 20,
    "dishwashing": 15,
    "drinking_cooking": 10,
    "gardening_outdoor": 25,
    "other": 20,
}
RECOMMENDED_TOTAL_PER_PERSON = sum(RECOMMENDED_PER_PERSON.values())

ACTIVITY_LABELS = {
    "shower": "Shower / Bathing",
    "laundry": "Laundry",
    "dishwashing": "Dishwashing",
    "drinking_cooking": "Drinking & Cooking",
    "gardening_outdoor": "Gardening / Outdoor",
    "other": "Other",
}

TIP_BANK = {
    "shower": "Try slightly shorter showers or a low-flow showerhead.",
    "laundry": "Run the washing machine only with full loads.",
    "dishwashing": "Turn off the tap while scrubbing dishes.",
    "drinking_cooking": "This is essential use - not much to change here.",
    "gardening_outdoor": "Water plants early morning or evening to reduce loss.",
    "other": "Check for dripping taps or leaks you may have missed.",
}


# ===========================================================
# Data storage helpers
# ===========================================================
def data_file_path():
    app = App.get_running_app()
    base = app.user_data_dir if app else "."
    return os.path.join(base, DATA_FILE_NAME)


def load_data():
    path = data_file_path()
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return {}


def save_data(data):
    with open(data_file_path(), "w") as f:
        json.dump(data, f, indent=2)


def get_home_record(data, home_name):
    return data.setdefault(home_name, {"usage_history": [], "quality_history": []})


# ===========================================================
# Core logic (unchanged from original script)
# ===========================================================
def evaluate_quality(turbidity, ph, tds):
    issues = []
    severe = False

    if turbidity > TURBIDITY_MODERATE_MAX:
        issues.append("high turbidity (very cloudy water)")
        severe = True
    elif turbidity > TURBIDITY_SAFE_MAX:
        issues.append("slightly cloudy water (elevated turbidity)")

    if not (PH_MODERATE_RANGE[0] <= ph <= PH_MODERATE_RANGE[1]):
        issues.append("unsafe pH level")
        severe = True
    elif not (PH_SAFE_RANGE[0] <= ph <= PH_SAFE_RANGE[1]):
        issues.append("borderline pH level")

    if tds > TDS_MODERATE_MAX:
        issues.append("high dissolved solids (TDS)")
        severe = True
    elif tds > TDS_SAFE_MAX:
        issues.append("elevated dissolved solids (TDS)")

    if severe:
        status = "CONTAMINATED"
    elif issues:
        status = "MODERATE"
    else:
        status = "SAFE"

    suggestions = []
    if status != "SAFE":
        if turbidity > TURBIDITY_SAFE_MAX:
            suggestions.append("Let water settle, then filter through a cloth or sediment filter.")
        if not (PH_SAFE_RANGE[0] <= ph <= PH_SAFE_RANGE[1]):
            suggestions.append("Use a pH-correction filter or consult a water treatment professional.")
        if tds > TDS_SAFE_MAX:
            suggestions.append("Consider a Reverse Osmosis (RO) filter to reduce dissolved solids.")
        suggestions.append("As a precaution, boil water for at least 1 minute.")
        if status == "CONTAMINATED":
            suggestions.append("Avoid drinking this water untreated. Seek medical advice if symptoms appear.")

    return status, issues, suggestions


def compute_grade(total_used, recommended_total):
    ratio = total_used / recommended_total if recommended_total else 1
    if ratio <= 0.85:
        return "A", "Excellent! Well below the recommended amount."
    elif ratio <= 1.0:
        return "B", "Good - right within the recommended range."
    elif ratio <= 1.15:
        return "C", "Fair - a little above the recommended amount."
    elif ratio <= 1.35:
        return "D", "Poor - noticeably high usage today."
    else:
        return "F", "Very high - a lot more than needed."


def detect_leak(past_totals, today_total):
    if len(past_totals) < 3:
        return None
    mean = statistics.mean(past_totals)
    stdev = statistics.pstdev(past_totals)
    if stdev == 0:
        return None
    z = (today_total - mean) / stdev
    if z > 2:
        return (f"Today's usage ({today_total:.1f} L) is much higher than "
                f"your usual average ({mean:.1f} L). This could mean a "
                f"leak or a running tap somewhere - worth checking!")
    return None


def generate_tips(usage, people):
    tips = []
    for key, used in usage.items():
        recommended = RECOMMENDED_PER_PERSON[key] * people
        if recommended and used > recommended * 1.15:
            tips.append(f"{ACTIVITY_LABELS[key]}: {TIP_BANK[key]}")
    return tips


# ===========================================================
# Reusable UI helpers
# ===========================================================
def make_labeled_input(parent, label_text, hint=""):
    row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(8))
    row.add_widget(Label(text=label_text, size_hint_x=0.55, halign="left", valign="middle"))
    ti = TextInput(hint_text=hint, multiline=False, input_filter="float", size_hint_x=0.45)
    row.add_widget(ti)
    parent.add_widget(row)
    return ti


def show_popup(title, message):
    content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(12))
    scroll = ScrollView()
    lbl = Label(text=message, size_hint_y=None, halign="left", valign="top")
    lbl.bind(width=lambda *x: lbl.setter("text_size")(lbl, (lbl.width, None)))
    lbl.bind(texture_size=lambda *x: setattr(lbl, "height", lbl.texture_size[1]))
    scroll.add_widget(lbl)
    content.add_widget(scroll)
    close_btn = Button(text="OK", size_hint_y=None, height=dp(44))
    content.add_widget(close_btn)
    popup = Popup(title=title, content=content, size_hint=(0.9, 0.8))
    close_btn.bind(on_release=popup.dismiss)
    popup.open()


def safe_float(text_input, default=0.0):
    try:
        return float(text_input.text)
    except (ValueError, TypeError):
        return default


# ===========================================================
# Screens
# ===========================================================
class HomeScreen(Screen):
    """Enter/switch home name, choose an action."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.data = load_data()
        self.home_name = "My Home"

        root = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(14))
        root.add_widget(Label(text="Smart Home Water Assistant", font_size="22sp",
                               size_hint_y=None, height=dp(40), bold=True))
        root.add_widget(Label(text="Track usage & check water quality",
                               size_hint_y=None, height=dp(24)))

        self.name_input = TextInput(hint_text="Enter your home/family name",
                                     text=self.home_name, multiline=False,
                                     size_hint_y=None, height=dp(48))
        root.add_widget(self.name_input)

        btn_quality = Button(text="Check Water Quality", size_hint_y=None, height=dp(56))
        btn_quality.bind(on_release=self.go_quality)
        root.add_widget(btn_quality)

        btn_usage = Button(text="Track Today's Water Usage", size_hint_y=None, height=dp(56))
        btn_usage.bind(on_release=self.go_usage)
        root.add_widget(btn_usage)

        btn_history = Button(text="View History", size_hint_y=None, height=dp(56))
        btn_history.bind(on_release=self.go_history)
        root.add_widget(btn_history)

        root.add_widget(BoxLayout())  # spacer
        self.add_widget(root)

    def current_home(self):
        self.home_name = self.name_input.text.strip() or "My Home"
        return self.home_name

    def go_quality(self, *_):
        self.manager.get_screen("quality").set_home(self.current_home(), self.data)
        self.manager.current = "quality"

    def go_usage(self, *_):
        self.manager.get_screen("usage").set_home(self.current_home(), self.data)
        self.manager.current = "usage"

    def go_history(self, *_):
        self.manager.get_screen("history").set_home(self.current_home(), self.data)
        self.manager.current = "history"


class QualityScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.data = {}
        self.home_name = "My Home"

        root = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(10))
        root.add_widget(Label(text="Water Quality Check", font_size="20sp",
                               size_hint_y=None, height=dp(36), bold=True))

        form = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        form.bind(minimum_height=form.setter("height"))
        self.turbidity_in = make_labeled_input(form, "Turbidity (NTU):", "e.g. 3.0")
        self.ph_in = make_labeled_input(form, "pH (0-14):", "e.g. 7.0")
        self.tds_in = make_labeled_input(form, "TDS (ppm):", "e.g. 250")
        root.add_widget(form)

        check_btn = Button(text="Check Water Quality", size_hint_y=None, height=dp(52))
        check_btn.bind(on_release=self.check_quality)
        root.add_widget(check_btn)

        back_btn = Button(text="Back", size_hint_y=None, height=dp(44))
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        root.add_widget(BoxLayout())
        self.add_widget(root)

    def set_home(self, home_name, data):
        self.home_name = home_name
        self.data = data

    def check_quality(self, *_):
        turbidity = safe_float(self.turbidity_in)
        ph = safe_float(self.ph_in)
        tds = safe_float(self.tds_in)

        status, issues, suggestions = evaluate_quality(turbidity, ph, tds)

        lines = [f"RESULT: {status}", ""]
        lines.append(f"Turbidity: {turbidity} NTU")
        lines.append(f"pH: {ph}")
        lines.append(f"TDS: {tds} ppm")
        lines.append("")
        if status == "SAFE":
            lines.append("Your water looks safe based on these readings.")
        else:
            lines.append("Issues found:")
            for i in issues:
                lines.append(f"  - {i}")
            lines.append("")
            lines.append("Suggested steps:")
            for s in suggestions:
                lines.append(f"  - {s}")

        show_popup("Water Quality Result", "\n".join(lines))

        record = get_home_record(self.data, self.home_name)
        record["quality_history"].append({
            "date": date.today().isoformat(),
            "turbidity": turbidity,
            "ph": ph,
            "tds": tds,
            "status": status,
        })
        save_data(self.data)

    def go_back(self, *_):
        self.manager.current = "home"


class UsageScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.data = {}
        self.home_name = "My Home"
        self.activity_inputs = {}

        root = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(10))
        root.add_widget(Label(text="Daily Water Usage Tracker", font_size="20sp",
                               size_hint_y=None, height=dp(36), bold=True))

        people_row = BoxLayout(orientation="horizontal", size_hint_y=None,
                                height=dp(48), spacing=dp(8))
        people_row.add_widget(Label(text="People in home:", size_hint_x=0.55))
        self.people_in = TextInput(hint_text="e.g. 4", multiline=False,
                                    input_filter="int", size_hint_x=0.45)
        people_row.add_widget(self.people_in)

        scroll = ScrollView(size_hint=(1, 1))
        form = GridLayout(cols=1, size_hint_y=None, spacing=dp(4))
        form.bind(minimum_height=form.setter("height"))
        for key, label in ACTIVITY_LABELS.items():
            ti = make_labeled_input(form, f"{label} (L):", "0")
            self.activity_inputs[key] = ti
        scroll.add_widget(form)

        root.add_widget(people_row)
        root.add_widget(scroll)

        submit_btn = Button(text="Calculate Today's Result", size_hint_y=None, height=dp(52))
        submit_btn.bind(on_release=self.calculate)
        root.add_widget(submit_btn)

        back_btn = Button(text="Back", size_hint_y=None, height=dp(44))
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    def set_home(self, home_name, data):
        self.home_name = home_name
        self.data = data

    def calculate(self, *_):
        try:
            people = max(1, int(float(self.people_in.text)))
        except (ValueError, TypeError):
            people = 1

        usage = {key: safe_float(ti) for key, ti in self.activity_inputs.items()}
        total = sum(usage.values())
        recommended_total = RECOMMENDED_TOTAL_PER_PERSON * people
        grade, grade_msg = compute_grade(total, recommended_total)

        record = get_home_record(self.data, self.home_name)
        past_totals = [e["total_liters"] for e in record["usage_history"]]
        leak_warning = detect_leak(past_totals, total)
        tips = generate_tips(usage, people)

        lines = [
            f"People in home: {people}",
            f"Total water used: {total:.0f} L",
            f"Recommended (approx.): {recommended_total:.0f} L",
            f"Efficiency Grade: {grade} ({grade_msg})",
            "",
        ]
        lines.append("Breakdown:")
        for key, used in usage.items():
            pct = (used / total * 100) if total else 0
            lines.append(f"  {ACTIVITY_LABELS[key]}: {used:.0f} L ({pct:.0f}%)")
        lines.append("")
        if leak_warning:
            lines.append(f"ALERT: {leak_warning}")
        else:
            lines.append("No unusual spike vs. your past usage.")
        if tips:
            lines.append("")
            lines.append("Tips:")
            for t in tips:
                lines.append(f"  - {t}")

        show_popup("Today's Result", "\n".join(lines))

        record["usage_history"].append({
            "date": date.today().isoformat(),
            "people": people,
            "usage": usage,
            "total_liters": total,
        })
        save_data(self.data)

    def go_back(self, *_):
        self.manager.current = "home"


class HistoryScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.data = {}
        self.home_name = "My Home"

        root = BoxLayout(orientation="vertical", padding=dp(20), spacing=dp(10))
        root.add_widget(Label(text="History", font_size="20sp",
                               size_hint_y=None, height=dp(36), bold=True))

        self.scroll = ScrollView()
        self.content_label = Label(text="", size_hint_y=None, halign="left", valign="top")
        self.content_label.bind(
            width=lambda *x: self.content_label.setter("text_size")(self.content_label, (self.content_label.width, None)))
        self.content_label.bind(
            texture_size=lambda *x: setattr(self.content_label, "height", self.content_label.texture_size[1]))
        self.scroll.add_widget(self.content_label)
        root.add_widget(self.scroll)

        back_btn = Button(text="Back", size_hint_y=None, height=dp(44))
        back_btn.bind(on_release=self.go_back)
        root.add_widget(back_btn)

        self.add_widget(root)

    def set_home(self, home_name, data):
        self.home_name = home_name
        self.data = data
        record = get_home_record(self.data, self.home_name)
        lines = [f"History for: {self.home_name}", ""]

        lines.append("Usage (last 7 entries):")
        entries = record["usage_history"][-7:]
        if not entries:
            lines.append("  (none yet)")
        for e in entries:
            lines.append(f"  {e['date']}: {e['total_liters']:.0f} L")

        lines.append("")
        lines.append("Quality checks (last 7 entries):")
        qentries = record["quality_history"][-7:]
        if not qentries:
            lines.append("  (none yet)")
        for e in qentries:
            lines.append(f"  {e['date']}: {e['status']} "
                         f"(Turb {e['turbidity']}, pH {e['ph']}, TDS {e['tds']})")

        self.content_label.text = "\n".join(lines)

    def go_back(self, *_):
        self.manager.current = "home"


# ===========================================================
# App
# ===========================================================
class WaterAssistantApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        sm.add_widget(QualityScreen(name="quality"))
        sm.add_widget(UsageScreen(name="usage"))
        sm.add_widget(HistoryScreen(name="history"))
        return sm


if __name__ == "__main__":
    WaterAssistantApp().run()

from aqt import mw
from aqt.qt import (
    QSystemTrayIcon,
    QIcon,
    QTimer,
    QApplication,
    Qt,
)
from aqt.sound import play
from aqt.gui_hooks import profile_did_open
import time
import os
from datetime import datetime


ADDON_PATH = os.path.dirname(__file__)

DEFAULT_CONFIG = {
    "change_anki_icon": True,
    "play_sound_notification": True,
    "give_window_notification": True,
    "notification_delay": 60,
    "timed_reminders": [
        {
            "enabled": True,
            "time": "12:46",
            "include_new": True,
            "include_learn": True,
            "include_review": True,
            "min_count": 1,
            "once_per_day": False,
        }
    ],
}

def load_config():
    cfg = mw.addonManager.getConfig(__name__)
    if not cfg:
        mw.addonManager.writeConfig(__name__, DEFAULT_CONFIG)
        cfg = DEFAULT_CONFIG
    return cfg

def on_config_action():
    mw.addonManager.openConfig(__name__)

mw.addonManager.setConfigAction(__name__, on_config_action)

def get_reviewable_counts():
    col = mw.col
    if not col:
        return {"new": 0, "learn": 0, "review": 0}

    tree = col.sched.deck_due_tree()
    return {
        "new": tree.new_count,
        "learn": tree.learn_count,
        "review": tree.review_count,
    }


class ReviewAlert:
    def __init__(self):
        self.last_total = sum(get_reviewable_counts().values())
        self.delay_started_at = None
        self.reminder_fired_today = {}

        self.tray = QSystemTrayIcon(mw)
        self.icon_normal = QIcon(os.path.join(ADDON_PATH, "anki.png"))
        self.icon_alert = QIcon(os.path.join(ADDON_PATH, "alert.png"))
        self.tray.setIcon(self.icon_normal)
        self.tray.setVisible(True)

        self.flashing = False
        self.flash_state = False

        self.flash_timer = QTimer(mw)
        self.flash_timer.setInterval(500)
        self.flash_timer.timeout.connect(self._flash)

        self.poll_timer = QTimer(mw)
        self.poll_timer.setInterval(10000)
        self.poll_timer.timeout.connect(self.check_new_reviews)
        self.poll_timer.start()

        self.reminder_timer = QTimer(mw)
        self.reminder_timer.setInterval(30000)
        self.reminder_timer.timeout.connect(self.check_timed_reminders)
        self.reminder_timer.start()

    def anki_unfocused(self):
        return QApplication.applicationState() != Qt.ApplicationState.ApplicationActive

    def _flash(self):
        self.flash_state = not self.flash_state
        self.tray.setIcon(self.icon_alert if self.flash_state else self.icon_normal)

    def start_flashing(self):
        if not self.flashing:
            self.flashing = True
            self.flash_timer.start()

    def stop_flashing(self):
        self.flashing = False
        self.flash_timer.stop()
        self.tray.setIcon(self.icon_normal)

    def fire_alert(self, count, title):
        cfg = load_config()

        if cfg.get("change_anki_icon"):
            self.start_flashing()
            self.tray.setToolTip(f"{count} reviews available")

        if cfg.get("play_sound_notification"):
            play(os.path.join(ADDON_PATH, "alert.mp3"))

        if cfg.get("give_window_notification"):
            self.tray.showMessage(
                title,
                f"{count} reviews are ready.",
                QSystemTrayIcon.MessageIcon.Information,
                3000,
            )

    def check_new_reviews(self):
        cfg = load_config()

        counts = get_reviewable_counts()
        total = sum(counts.values())

        if total > self.last_total and self.anki_unfocused():
            if self.delay_started_at is None:
                self.delay_started_at = time.monotonic()
                return

            if time.monotonic() - self.delay_started_at >= cfg.get("notification_delay", 0):
                self.fire_alert(total - self.last_total, "Anki Reviews Available")
                self.delay_started_at = None

        if not self.anki_unfocused():
            self.last_total = total
            self.delay_started_at = None
            self.stop_flashing()

    def check_timed_reminders(self):
        cfg = load_config()

        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        current_time = now.strftime("%H:%M")
        counts = get_reviewable_counts()

        for idx, r in enumerate(cfg.get("timed_reminders", [])):
            if not r.get("enabled"):
                continue

            if r.get("once_per_day") and self.reminder_fired_today.get(idx) == today:
                continue

            if r.get("time") != current_time:
                continue

            total = 0
            if r.get("include_new"):
                total += counts["new"]
            if r.get("include_learn"):
                total += counts["learn"]
            if r.get("include_review"):
                total += counts["review"]

            if total >= r.get("min_count", 1):
                self.fire_alert(total, "Scheduled Anki Reminder")
                self.reminder_fired_today[idx] = today

def on_profile_open():
    global _review_alert
    _review_alert = ReviewAlert()

profile_did_open.append(on_profile_open)

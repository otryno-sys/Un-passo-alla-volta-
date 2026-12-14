#!/usr/bin/env python3
"""
Un Passo Alla Volta — Weekly Morning Alarm & Edge-to-Edge/Responsive Playwright E2E Suite
Tests:
1. Legacy <= 2.34 migration (missing alarm_days_v1 defaults to [1..7], preserving time & enabled).
2. ALM-04 bridge separation: startup/edit/backup -> syncAlarmScheduleWithDays; explicit toggle ON -> scheduleAlarmWithDays.
3. Presets (Giorni feriali, Weekend, Tutti i giorni) + manual day customization without altering time.
4. Functional invariants:
   - While ON: cannot deselect the last remaining active day (toast warning).
   - Turning OFF allows clearing all days (0 selected).
   - Turning ON with 0 days is refused (toast warning) and never invokes scheduleAlarmWithDays.
   - Turning ON with >=1 day works and invokes scheduleAlarmWithDays.
5. Backup export/import:
   - Export includes alarmDays.
   - Restore preserves alarmDays + silent syncAlarmScheduleWithDays.
   - Legacy <= 2.34 backup (without alarmDays) defaults to [1..7].
   - Inconsistent backup (alarmEnabled=true, alarmDays=[]) enforces safe OFF invariant.
6. 5-language UI labels (IT, EN, ES, FR, DE).
7. Responsive layout & no horizontal overflow across 320, 360, 390, 412, 436 px (light/dark, Radice/Faro/Stagioni).
"""
import json
import os
import sys
from playwright.sync_api import sync_playwright

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HTML_PATH = os.path.join(REPO_ROOT, "app/src/main/assets/index.html")
CHROME_BIN = "/usr/bin/google-chrome"

MOCK_BRIDGE_INIT_SCRIPT = """
(() => {
  window.__bridgeCalls = [];
  window.AndroidBridge = {
    getDeviceLanguage: () => 'it',
    setLanguagePreference: () => {},
    getMorningAlarmPermissionStatus: () => JSON.stringify({
      sdkInt: 35,
      alarmNotificationUsable: true,
      postNotificationsGranted: true,
      appNotificationsEnabled: true,
      alarmChannelEnabled: true,
      fullScreenGranted: true
    }),
    scheduleAlarmWithDays: (h, m, name, daysJson) => {
      window.__bridgeCalls.push({ fn: 'scheduleAlarmWithDays', h, m, name, daysJson });
      return true;
    },
    syncAlarmScheduleWithDays: (h, m, name, daysJson) => {
      window.__bridgeCalls.push({ fn: 'syncAlarmScheduleWithDays', h, m, name, daysJson });
      return true;
    },
    scheduleAlarm: (h, m, name) => {
      window.__bridgeCalls.push({ fn: 'scheduleAlarm', h, m, name });
    },
    syncAlarmSchedule: (h, m, name) => {
      window.__bridgeCalls.push({ fn: 'syncAlarmSchedule', h, m, name });
    },
    cancelAlarm: () => {
      window.__bridgeCalls.push({ fn: 'cancelAlarm' });
    },
    setMoodNotificationsWithTimes: () => {},
    setMorningPhrasesMeta: () => {},
    setAppAppearance: () => {},
    syncDailyReminders: () => {}
  };
})();
"""


def reset_bridge_calls(page):
    page.evaluate("() => { window.__bridgeCalls = []; }")


def get_bridge_calls(page):
    return page.evaluate("() => window.__bridgeCalls.slice()")


def get_toast(page):
    return page.evaluate("() => (document.getElementById('toast') ? document.getElementById('toast').textContent : '')")


def main() -> int:
    page_errors = []
    launch_kwargs = {"headless": True}
    if os.path.exists(CHROME_BIN):
        launch_kwargs["executable_path"] = CHROME_BIN

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(viewport={"width": 412, "height": 915}, locale="it-IT")
        context.add_init_script(MOCK_BRIDGE_INIT_SCRIPT)
        page = context.new_page()
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # Seed legacy v2.34 state BEFORE load (alarm_enabled=true, alarm_time=07:30, NO alarm_days_v1)
        page.goto("file://" + HTML_PATH, wait_until="load")
        page.evaluate("""() => {
            localStorage.clear();
            localStorage.setItem('onboarding_done_v1', '1');
            localStorage.setItem('coach_tour_seen_v1', 'true');
            localStorage.setItem('app_pin_configured_v1', 'skipped');
            localStorage.setItem('user_profile_v1', JSON.stringify({ name: 'Marco', bdayDay: '10', bdayMonth: '05', gender: 'm' }));
            localStorage.setItem('app_lang_v1', 'it');
            localStorage.setItem('alarm_enabled', 'true');
            localStorage.setItem('alarm_time', '07:30');
            localStorage.removeItem('alarm_days_v1');
        }""")
        page.reload(wait_until="load")

        # 1. Verify legacy v2.34 migration + ALM-04 silent startup sync
        startup_calls = get_bridge_calls(page)
        sync_calls = [c for c in startup_calls if c["fn"] == "syncAlarmScheduleWithDays"]
        sched_calls = [c for c in startup_calls if c["fn"] == "scheduleAlarmWithDays"]
        assert len(sync_calls) >= 1, f"Expected syncAlarmScheduleWithDays on startup, got {startup_calls}"
        assert len(sched_calls) == 0, f"ALM-04 violation: startup must NOT call scheduleAlarmWithDays, got {startup_calls}"
        assert sync_calls[-1]["h"] == 7 and sync_calls[-1]["m"] == 30
        assert sync_calls[-1]["daysJson"] == "[1,2,3,4,5,6,7]"

        # Switch to 'Cura' tab (index 2) so the alarm card is visible
        page.evaluate("() => { showView('view-home'); switchHomeTab(2, false); }")
        state = page.evaluate("""() => ({
            time: document.getElementById('alarm-time').value,
            enabled: localStorage.getItem('alarm_enabled'),
            days: getAlarmDays(),
            summary: document.getElementById('alarm-schedule-summary').textContent,
            activePresets: Array.from(document.querySelectorAll('#alarm-presets-row .alarm-preset-btn.active')).map(el => el.dataset.alarmPreset),
            activePills: Array.from(document.querySelectorAll('#alarm-weekdays-grid .rem-weekday-pill.active')).map(el => Number(el.dataset.alarmDow)),
            totalPills: document.querySelectorAll('#alarm-weekdays-grid .rem-weekday-pill').length
        })""")
        assert state["time"] == "07:30", state
        assert state["enabled"] == "true", state
        assert state["days"] == [1, 2, 3, 4, 5, 6, 7], state
        assert state["totalPills"] == 7, state
        assert state["activePresets"] == ["everyday"], state
        assert state["activePills"] == [1, 2, 3, 4, 5, 6, 7], state
        assert "Tutti i giorni" in state["summary"] and "07:30" in state["summary"], state
        print("PASS  W1: Legacy v2.34 migration defaults to [1..7], preserves 07:30/ON, and uses silent syncAlarmScheduleWithDays (ALM-04)")

        # 2. Presets (Giorni feriali, Weekend, Tutti i giorni) preserve time and sync silently
        reset_bridge_calls(page)
        page.click('#alarm-presets-row button[data-alarm-preset="weekdays"]')
        calls = get_bridge_calls(page)
        assert [c["fn"] for c in calls] == ["syncAlarmScheduleWithDays"], calls
        assert calls[0]["daysJson"] == "[1,2,3,4,5]" and calls[0]["h"] == 7 and calls[0]["m"] == 30
        assert page.evaluate("() => document.getElementById('alarm-time').value") == "07:30"
        assert page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent") == "Giorni feriali · 07:30"

        reset_bridge_calls(page)
        page.click('#alarm-presets-row button[data-alarm-preset="weekend"]')
        calls = get_bridge_calls(page)
        assert [c["fn"] for c in calls] == ["syncAlarmScheduleWithDays"], calls
        assert calls[0]["daysJson"] == "[6,7]" and calls[0]["h"] == 7 and calls[0]["m"] == 30
        assert page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent") == "Weekend · 07:30"

        reset_bridge_calls(page)
        page.click('#alarm-presets-row button[data-alarm-preset="everyday"]')
        calls = get_bridge_calls(page)
        assert [c["fn"] for c in calls] == ["syncAlarmScheduleWithDays"], calls
        assert calls[0]["daysJson"] == "[1,2,3,4,5,6,7]"
        print("PASS  W2: Presets (Giorni feriali, Weekend, Tutti i giorni) sync silently and preserve alarm time")

        # 3. Custom selection + last-day deselection guard while ON
        page.click('#alarm-presets-row button[data-alarm-preset="weekend"]')  # [6, 7]
        reset_bridge_calls(page)
        page.click('#alarm-weekdays-grid button[data-alarm-dow="7"]')  # deselect Sun -> [6]
        assert page.evaluate("() => getAlarmDays()") == [6]
        assert page.evaluate("() => document.querySelectorAll('#alarm-presets-row .alarm-preset-btn.active').length") == 0
        assert page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent") == "Sab · 07:30"
        calls = get_bridge_calls(page)
        assert [c["fn"] for c in calls] == ["syncAlarmScheduleWithDays"] and calls[0]["daysJson"] == "[6]"

        # Try deselecting Saturday (last remaining day) while ON -> MUST BE BLOCKED
        reset_bridge_calls(page)
        page.click('#alarm-weekdays-grid button[data-alarm-dow="6"]')
        assert page.evaluate("() => getAlarmDays()") == [6], "Last active day must NOT be deselected while alarm is ON"
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "true"
        assert get_bridge_calls(page) == []
        toast_txt = get_toast(page)
        assert "spegni prima la sveglia" in toast_txt, f"Unexpected last-day toast: {toast_txt}"
        print("PASS  W3: Custom selection works and last-day deselection is blocked while alarm is ON")

        # 4. Turn OFF -> clear all days (0 selected allowed) -> refuse ON with 0 days -> select days -> explicit ON calls scheduleAlarmWithDays
        reset_bridge_calls(page)
        page.click('#btn-alarm-toggle')  # turn OFF
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "false"
        assert [c["fn"] for c in get_bridge_calls(page)] == ["cancelAlarm"]
        assert page.evaluate("() => document.getElementById('alarm-time').value") == "07:30"

        # Now deselect Saturday while OFF -> 0 days MUST BE ALLOWED
        reset_bridge_calls(page)
        page.click('#alarm-weekdays-grid button[data-alarm-dow="6"]')
        assert page.evaluate("() => getAlarmDays()") == []
        assert page.evaluate("() => document.querySelectorAll('#alarm-weekdays-grid .rem-weekday-pill.active').length") == 0
        assert page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent") == "Nessun giorno selezionato"
        assert get_bridge_calls(page) == []

        # Attempt to turn ON with 0 days -> MUST BE BLOCKED
        reset_bridge_calls(page)
        page.click('#btn-alarm-toggle')
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "false"
        assert get_bridge_calls(page) == [], "Must not invoke bridge when turning ON with 0 days"
        toast_txt = get_toast(page)
        assert "almeno un giorno" in toast_txt, f"Unexpected 0-day activation toast: {toast_txt}"

        # Select Tue + Thu while OFF, then explicitly turn ON -> MUST invoke scheduleAlarmWithDays (ALM-04)
        page.click('#alarm-weekdays-grid button[data-alarm-dow="2"]')
        page.click('#alarm-weekdays-grid button[data-alarm-dow="4"]')
        assert page.evaluate("() => getAlarmDays()") == [2, 4]
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "false"

        reset_bridge_calls(page)
        page.click('#btn-alarm-toggle')  # explicit ON
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "true"
        calls = get_bridge_calls(page)
        assert [c["fn"] for c in calls] == ["scheduleAlarmWithDays"], f"ALM-04: explicit ON must call scheduleAlarmWithDays, got {calls}"
        assert calls[0]["h"] == 7 and calls[0]["m"] == 30 and calls[0]["daysJson"] == "[2,4]"
        assert page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent") == "Mar, Gio · 07:30"
        print("PASS  W4: OFF allows 0 days, ON with 0 days is blocked, explicit ON invokes scheduleAlarmWithDays (ALM-04)")

        # 5. Backup export & import (v2.35, legacy v2.34, and malformed enabled+emptyDays)
        exported = page.evaluate("() => buildSelectedExportPayload()")
        assert exported["categories"]["profile"]["alarmDays"] == [2, 4], exported["categories"]["profile"]
        assert exported["categories"]["profile"]["alarmTime"] == "07:30"
        assert exported["categories"]["profile"]["alarmEnabled"] is True

        # 5a. Restore v2.35 backup with custom days [1,3,5] and 06:15 -> silent syncAlarmScheduleWithDays
        reset_bridge_calls(page)
        page.evaluate("""async () => {
            pendingImportPayload = {
              appName: 'Un Passo Alla Volta',
              schemaVersion: 2,
              categories: {
                profile: {
                  userProfile: { name: 'Marco', bdayDay: '10', bdayMonth: '05', gender: 'm' },
                  alarmTime: '06:15',
                  alarmEnabled: true,
                  alarmDays: [1, 3, 5]
                }
              }
            };
            await confirmPendingImport();
        }""")
        calls = get_bridge_calls(page)
        sync_after_restore = [c for c in calls if c["fn"] == "syncAlarmScheduleWithDays"]
        sched_after_restore = [c for c in calls if c["fn"] == "scheduleAlarmWithDays"]
        assert len(sync_after_restore) == 1 and len(sched_after_restore) == 0, calls
        assert sync_after_restore[0]["h"] == 6 and sync_after_restore[0]["m"] == 15 and sync_after_restore[0]["daysJson"] == "[1,3,5]"
        assert page.evaluate("() => getAlarmDays()") == [1, 3, 5]

        # 5b. Restore legacy v2.34 backup (no alarmDays) even when current app has alarm_days_v1 = "[]"
        page.evaluate("""() => {
            localStorage.setItem('alarm_enabled', 'false');
            localStorage.setItem('alarm_days_v1', '[]');
        }""")
        reset_bridge_calls(page)
        page.evaluate("""async () => {
            pendingImportPayload = {
              appName: 'Un Passo Alla Volta',
              schemaVersion: 2,
              categories: {
                profile: {
                  userProfile: { name: 'Marco', bdayDay: '10', bdayMonth: '05', gender: 'm' },
                  alarmTime: '06:45',
                  alarmEnabled: true
                }
              }
            };
            await confirmPendingImport();
        }""")
        assert page.evaluate("() => getAlarmDays()") == [1, 2, 3, 4, 5, 6, 7]
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "true"
        assert page.evaluate("() => localStorage.getItem('alarm_time')") == "06:45"
        calls = get_bridge_calls(page)
        assert any(c["fn"] == "syncAlarmScheduleWithDays" and c["daysJson"] == "[1,2,3,4,5,6,7]" for c in calls), calls

        # 5c. Restore inconsistent backup (alarmEnabled: true, alarmDays: []) -> must force alarm_enabled=false
        reset_bridge_calls(page)
        page.evaluate("""async () => {
            pendingImportPayload = {
              appName: 'Un Passo Alla Volta',
              schemaVersion: 2,
              categories: {
                profile: {
                  userProfile: { name: 'Marco', bdayDay: '10', bdayMonth: '05', gender: 'm' },
                  alarmTime: '08:00',
                  alarmEnabled: true,
                  alarmDays: []
                }
              }
            };
            await confirmPendingImport();
        }""")
        assert page.evaluate("() => getAlarmDays()") == []
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "false"
        calls = get_bridge_calls(page)
        assert any(c["fn"] == "cancelAlarm" for c in calls), calls
        print("PASS  W5: Backup export, v2.35 restore, legacy v2.34 backup migration, and empty-days safety invariant verified")

        # 6. Verify 5-language translations for presets and summaries
        expected_weekdays = {
            "it": "Giorni feriali",
            "en": "Weekdays",
            "es": "Días laborables",
            "fr": "Jours ouvrés",
            "de": "Werktags"
        }
        expected_empty = {
            "it": "Nessun giorno selezionato",
            "en": "No days selected",
            "es": "Ningún día seleccionado",
            "fr": "Aucun jour sélectionné",
            "de": "Keine Tage ausgewählt"
        }
        for lang in ["it", "en", "es", "fr", "de"]:
            page.evaluate(f"async () => {{ await setLanguage('{lang}'); switchHomeTab(2); }}")
            btn_txt = page.evaluate("() => document.querySelector('#alarm-presets-row button[data-alarm-preset=\"weekdays\"]').textContent.trim()")
            sum_txt = page.evaluate("() => document.getElementById('alarm-schedule-summary').textContent.trim()")
            assert btn_txt == expected_weekdays[lang], f"{lang}: expected {expected_weekdays[lang]}, got {btn_txt}"
            assert sum_txt == expected_empty[lang], f"{lang}: expected {expected_empty[lang]}, got {sum_txt}"
        page.evaluate("async () => { await setLanguage('it'); }")
        print("PASS  W6: Weekly alarm presets, pills, and empty-state summary verified across all 5 languages")

        # 7. Responsive layout & no horizontal overflow across 320..436 px in light/dark + Radice/Faro/Stagioni
        page.evaluate("""() => {
            saveAlarmDays([1, 2, 3, 4, 5]);
            localStorage.setItem('alarm_enabled', 'true');
            renderAlarmUI();
        }""")
        viewports = [(320, 713), (360, 802), (390, 844), (412, 915), (436, 972)]
        for vw, vh in viewports:
            page.set_viewport_size({"width": vw, "height": vh})
            for mode in ["light", "dark"]:
                page.evaluate(f"() => {{ applyAppearanceMode('{mode}'); switchHomeTab(2); }}")
                metrics = page.evaluate("""() => {
                    const docOverflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
                    const presets = Array.from(document.querySelectorAll('#alarm-presets-row .alarm-preset-btn')).map(el => el.getBoundingClientRect());
                    const pills = Array.from(document.querySelectorAll('#alarm-weekdays-grid .rem-weekday-pill')).map(el => el.getBoundingClientRect());
                    const vw = window.innerWidth;
                    const clippedPresets = presets.filter(r => r.width <= 0 || r.right > vw + 1 || r.left < -1).length;
                    const clippedPills = pills.filter(r => r.width <= 0 || r.right > vw + 1 || r.left < -1).length;
                    return { docOverflow, clippedPresets, clippedPills, presetCount: presets.length, pillCount: pills.length };
                }""")
                assert metrics["docOverflow"] <= 1, f"{vw}x{vh} {mode}: horizontal overflow {metrics}"
                assert metrics["presetCount"] == 3 and metrics["clippedPresets"] == 0, f"{vw}x{vh} {mode}: clipped presets {metrics}"
                assert metrics["pillCount"] == 7 and metrics["clippedPills"] == 0, f"{vw}x{vh} {mode}: clipped pills {metrics}"

        # Also check themes (Radice, Faro, Stagioni) remain clean on Cura tab at 360x802
        page.set_viewport_size({"width": 360, "height": 802})
        for theme_id in ["radice", "faro", "stagioni"]:
            page.evaluate(f"""() => {{
                if (window.FaroTheme && typeof window.FaroTheme.applyVisualTheme === 'function') {{
                    window.FaroTheme.applyVisualTheme('{theme_id}');
                }}
                switchHomeTab(2);
            }}""")
            ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert ov <= 1, f"Theme {theme_id} caused horizontal overflow: {ov}"
        print("PASS  W7: Responsive layout (320..436 px, light/dark, Radice/Faro/Stagioni) verified with 0 clipping and 0 overflow")

        # 8. v2.36 hardening: empty/invalid alarm time, 112 timer lifecycle, StagioniTheme.onHostLocked idempotency, 10 fixed translations
        # 8a. Empty/invalid alarm time never overwrites valid saved time or schedules alarm
        page.evaluate("""() => {
            showView('view-home');
            switchHomeTab(2, false);
            localStorage.setItem('alarm_time', '07:45');
            localStorage.setItem('alarm_enabled', 'false');
            saveAlarmDays([1, 2, 3]);
            renderAlarmUI();
        }""")
        reset_bridge_calls(page)
        page.evaluate("""() => {
            const inp = document.getElementById('alarm-time');
            inp.value = '';
            updateAlarmSettings();
        }""")
        assert page.evaluate("() => localStorage.getItem('alarm_time')") == "07:45", "Empty alarm time must not overwrite valid saved time"
        assert page.evaluate("() => document.getElementById('alarm-time').value") == "07:45"
        assert get_bridge_calls(page) == []

        page.evaluate("""() => {
            document.getElementById('alarm-time').value = '';
            toggleAlarm();
        }""")
        assert page.evaluate("() => localStorage.getItem('alarm_enabled')") == "false", "Empty alarm time must block activation"
        assert get_bridge_calls(page) == [], "Empty alarm time must never call scheduleAlarmWithDays"

        # 8b. 112 countdown timer must stop cleanly on lockAppNow() and showView()
        page.evaluate("() => start112Countdown()")
        assert page.evaluate("() => document.getElementById('sos112-overlay').classList.contains('show') && sos112Timer !== null")
        page.evaluate("() => showView('view-settings')")
        assert page.evaluate("() => !document.getElementById('sos112-overlay').classList.contains('show') && sos112Timer === null && sos112Left === 15")

        page.evaluate("() => { showView('view-home'); start112Countdown(); }")
        assert page.evaluate("() => document.getElementById('sos112-overlay').classList.contains('show') && sos112Timer !== null")
        page.evaluate("() => lockAppNow()")
        assert page.evaluate("() => !document.getElementById('sos112-overlay').classList.contains('show') && sos112Timer === null && sos112Left === 15")

        # 8c. StagioniTheme.onHostLocked() idempotency (safe double call + clean unlock)
        stagioni_ok = page.evaluate("""() => {
            if (!window.StagioniTheme || typeof window.StagioniTheme.onHostLocked !== 'function') return false;
            window.StagioniTheme.onHostLocked();
            window.StagioniTheme.onHostLocked();
            window.StagioniTheme.onHostUnlocked();
            return true;
        }""")
        assert stagioni_ok is True

        # 8d. Verify fixed ES/FR/DE strings no longer fall back to Italian
        expected_phases = {
            "es": ["Amanecer", "Día", "Atardecer", "Noche"],
            "fr": ["Aube", "Jour", "Crépuscule", "Nuit"],
            "de": ["Morgendämmerung", "Tag", "Abenddämmerung", "Nacht"]
        }
        for lang, exp in expected_phases.items():
            got = page.evaluate(f"""async () => {{
                await setLanguage('{lang}');
                return ['Alba', 'Giorno', 'Tramonto', 'Notte'].map(k => window.AppI18n.t(k, k));
            }}""")
            assert got == exp, f"{lang}: expected {exp}, got {got}"
        page.evaluate("async () => { await setLanguage('it'); }")
        print("PASS  W8: v2.36 hardening (empty alarm time guard, 112 timer lifecycle, StagioniTheme.onHostLocked idempotency, ES/FR/DE translations) verified")

        assert len(page_errors) == 0, f"Unexpected JS pageerrors: {page_errors}"
        browser.close()

    print("\nWeekly Alarm Playwright E2E suite: ALL CHECKS PASSED (0 JS pageerrors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

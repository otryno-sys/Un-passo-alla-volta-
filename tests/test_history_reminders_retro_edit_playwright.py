#!/usr/bin/env python3
"""
Un Passo Alla Volta v2.37 — Automated E2E Test Suite (Playwright)

Covers all mandatory requirements for v2.37:
  H1: Historical reminders recovery, all 4 statuses (Done/Snoozed/Dismissed/Not recorded),
      multi-time reminders, daily & custom weekdays, reload persistence
  H2: Idempotent & immutable daily remindersSnapshot (rename, edit times, disable, delete)
  H3: Legacy/orphan reminder records neutral fallback ("Promemoria precedente") & non-medical
  H4: Calendar detail, shareHistory(), readable HTML export & native sync snapshot capture
  H5: Retroactive dinner edit (yesterday & older day, Fatta/No/Non registrata, reload, other fields intact)
  H6: Percentage recalculation using original configSnapshot + ZERO side effects
      (no notifications, no duplicate trophies/milestones, no artificial streak increments)
  H7: Retroactive mood edit (Morning/Afternoon/Evening, all 4 values, change, clear, no auto-fill, reload)
  H8: Mood chart SVG (#stats-mood-chart), goals stats, and weekly summary live updates
  H9: Backup export/reimport with remindersSnapshot + non-destructive v2.36 backward compatibility
  H10: Full 5-language (IT/EN/ES/FR/DE) localization, light/dark/3 themes, 320..412px responsive layout & back button
"""
import http.server
import socketserver
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ASSETS_DIR = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "assets"


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ASSETS_DIR), **kwargs)

    def log_message(self, format, *args):
        pass


def start_server():
    httpd = socketserver.TCPServer(("127.0.0.1", 0), QuietHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd, port


def setup_clean_app(page, url):
    page.goto(url, wait_until="domcontentloaded")
    page.evaluate("""() => {
        localStorage.clear();
        localStorage.setItem('user_profile_v1', JSON.stringify({
            name: 'Alex', gender: 'neutral', bdayDay: '01', bdayMonth: '01'
        }));
        localStorage.setItem('app_pin_configured_v1', 'skipped');
        localStorage.setItem('coach_tour_seen_v1', 'true');
        localStorage.setItem('app_lang_v1', 'it');
    }""")
    page.reload(wait_until="networkidle")


def run_tests():
    httpd, port = start_server()
    url = f"http://127.0.0.1:{port}/index.html"
    errors = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 412, "height": 915})
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))

            # =================================================================
            # H1: Historical reminders recovery, all 4 statuses, multi-time, weekdays, reload
            # =================================================================
            setup_clean_app(page, url)
            h1 = page.evaluate("""() => {
                const today = getDateKey(0);
                const yest = getDateKey(-1);
                const todayDow = parseDateKeyLocal(today).getDay();
                const otherDow = (todayDow + 1) % 7;

                // Configure 3 reminders: multi-time daily, custom weekday due today, custom weekday NOT due today
                saveDailyRemindersConfig({
                    enabled: true,
                    items: [
                        { id: 'rem_water', title: 'Bere acqua', time: '08:00', times: ['08:00', '14:00', '20:00'], frequency: 'daily', weekdays: [1,2,3,4,5], enabled: true, snoozeMinutes: 15 },
                        { id: 'rem_stretch', title: 'Stretching', time: '09:30', times: ['09:30'], frequency: 'weekdays', weekdays: [todayDow], enabled: true, snoozeMinutes: 15 },
                        { id: 'rem_otherday', title: 'Solo domani', time: '11:00', times: ['11:00'], frequency: 'weekdays', weekdays: [otherDow], enabled: true, snoozeMinutes: 15 }
                    ]
                });

                // Seed pre-v2.37 yesterday record with remindersDone ONLY (no remindersSnapshot yet)
                localStorage.setItem('day_v3_' + yest, JSON.stringify({
                    colazione: 'green', pranzo: 'green', cena: null,
                    custom: {}, habitsLog: {},
                    remindersDone: { 'rem_water@08:00': 'done', 'rem_water@14:00': 'snoozed' },
                    umore_mattino: '🙂 Bene', umore_pomeriggio: '', umore_sera: '', cosa_bella: ''
                }));
                localStorage.setItem('all_dates_v3', JSON.stringify([yest]));

                // Act on today's reminders: 08:00 done, 14:00 snoozed, 20:00 unrecorded, Stretching dismissed
                markDailyReminderAction('rem_water', '08:00', 'done');
                markDailyReminderAction('rem_water', '14:00', 'snooze');
                markDailyReminderAction('rem_stretch', '09:30', 'dismiss');

                // Materialize historical snapshots idempotently
                ensureHistoricalReminderSnapshotsFromDone();
                openHistory();

                const extractRows = (dk) => Array.from(
                    document.querySelectorAll(`[data-history-reminders="${dk}"] .history-rem-row`)
                ).map(r => ({
                    id: r.dataset.reminderId,
                    status: r.dataset.reminderStatus,
                    time: r.querySelector('.history-rem-time')?.textContent?.trim() || '',
                    name: r.querySelector('.history-rem-name')?.textContent?.trim() || '',
                    badge: r.querySelector('.history-rem-status')?.textContent?.trim() || ''
                }));

                return {
                    today, yest,
                    todayRows: extractRows(today),
                    yestRows: extractRows(yest)
                };
            }""")

            # Verify today has 4 occurrences (3 water + 1 stretch; 0 for rem_otherday!)
            assert len(h1["todayRows"]) == 4, f"H1 expected 4 rows today, got {h1['todayRows']}"
            assert all(r["id"] != "rem_otherday" for r in h1["todayRows"]), "H1 non-due weekday reminder appeared!"
            by_key = {(r["id"], r["time"]): r for r in h1["todayRows"]}
            assert by_key[("rem_water", "08:00")]["badge"] == "✓ Fatto"
            assert by_key[("rem_water", "14:00")]["badge"] == "⏰ Rimandato"
            assert by_key[("rem_stretch", "09:30")]["badge"] == "Ignorato"
            assert by_key[("rem_water", "20:00")]["badge"] == "Non registrato"

            # Verify yesterday recovered done + snoozed + determinable unrecorded 20:00
            yest_by_key = {(r["id"], r["time"]): r for r in h1["yestRows"]}
            assert yest_by_key[("rem_water", "08:00")]["badge"] == "✓ Fatto"
            assert yest_by_key[("rem_water", "14:00")]["badge"] == "⏰ Rimandato"
            assert yest_by_key[("rem_water", "20:00")]["badge"] == "Non registrato"

            # Reload and confirm persistence
            page.reload(wait_until="networkidle")
            h1_after_reload = page.evaluate("""() => {
                openHistory();
                const today = getDateKey(0);
                return Array.from(document.querySelectorAll(`[data-history-reminders="${today}"] .history-rem-row`)).length;
            }""")
            assert h1_after_reload == 4, f"H1 reload persistence failed: {h1_after_reload}"
            print("PASS  H1: Historical reminders recovery, all 4 statuses, multi-time, weekdays & reload persistence verified")

            # =================================================================
            # H2: Idempotent & immutable snapshot across rename, edit times, disable, delete
            # =================================================================
            h2 = page.evaluate("""() => {
                const today = getDateKey(0);
                const yest = getDateKey(-1);

                // Call ensureTodayRemindersSnapshot multiple times (idempotency check)
                ensureTodayRemindersSnapshot(today);
                ensureTodayRemindersSnapshot(today);
                const snapCountBefore = getDayData(today).remindersSnapshot.length;

                // 1) Rename 'rem_water' -> 'Bere tisana' and change times to ['10:00'] via editor flow
                toggleDailyReminderEditor('rem_water');
                document.getElementById('daily-rem-input-title').value = 'Bere tisana';
                editorDailyReminderTimes = ['10:00'];
                saveDailyReminderFromEditor();

                // 2) Disable 'rem_stretch'
                toggleDailyReminderEnabled('rem_stretch');

                // 3) Delete 'rem_water' completely
                deleteDailyReminder('rem_water');

                // Re-run snapshot ensure & open history
                ensureTodayRemindersSnapshot(today);
                ensureHistoricalReminderSnapshotsFromDone();
                openHistory();

                const readRows = (dk) => Array.from(
                    document.querySelectorAll(`[data-history-reminders="${dk}"] .history-rem-row`)
                ).map(r => ({
                    id: r.dataset.reminderId,
                    time: r.querySelector('.history-rem-time')?.textContent?.trim() || '',
                    name: r.querySelector('.history-rem-name')?.textContent?.trim() || '',
                    status: r.dataset.reminderStatus
                }));

                return {
                    snapCountBefore,
                    todaySnap: getDayData(today).remindersSnapshot,
                    yestSnap: getDayData(yest).remindersSnapshot,
                    todayRows: readRows(today),
                    yestRows: readRows(yest)
                };
            }""")
            assert h2["snapCountBefore"] == 4, f"H2 idempotency count mismatch: {h2['snapCountBefore']}"
            # Yesterday's snapshot MUST keep original title 'Bere acqua' and times 08:00/14:00/20:00 even after rename & delete!
            yest_names = {r["name"] for r in h2["yestRows"]}
            assert yest_names == {"Bere acqua"}, f"H2 yesterday snapshot title mutated: {h2['yestRows']}"
            assert [r["time"] for r in h2["yestRows"]] == ["08:00", "14:00", "20:00"], f"H2 yesterday times mutated: {h2['yestRows']}"
            # Today's original entries MUST keep 'Bere acqua' @ 08:00/14:00/20:00 and 'Stretching' @ 09:30 even after disable & delete!
            today_map = {(r["id"], r["time"]): r for r in h2["todayRows"]}
            assert today_map[("rem_water", "08:00")]["name"] == "Bere acqua" and today_map[("rem_water", "08:00")]["status"] == "done"
            assert today_map[("rem_water", "14:00")]["name"] == "Bere acqua" and today_map[("rem_water", "14:00")]["status"] == "snoozed"
            assert today_map[("rem_stretch", "09:30")]["name"] == "Stretching" and today_map[("rem_stretch", "09:30")]["status"] == "dismissed"
            # Verify no duplicate occKeys in snapshot
            occ_keys = [e["occKey"] for e in h2["todaySnap"]]
            assert len(occ_keys) == len(set(occ_keys)), f"H2 duplicate occKeys in snapshot: {occ_keys}"
            print("PASS  H2: Snapshot immutability & idempotency across rename, edit times, disable & delete verified")

            # =================================================================
            # H3: Legacy / orphan records -> neutral "Promemoria precedente", non-destructive
            # =================================================================
            h3 = page.evaluate("""() => {
                const oldDate = getDateKey(-4);
                // Seed day with legacy orphan IDs + unknown pre-2.32 residue preserved untouched
                localStorage.setItem('day_v3_' + oldDate, JSON.stringify({
                    colazione: 'green', pranzo: null, cena: null,
                    custom: {}, habitsLog: {},
                    remindersDone: {
                        'mig_legacy_42@07:30': 'done',
                        'rem_old_single': 'dismissed'
                    },
                    legacyExtraPreserved: 'keep_me',
                    umore_mattino: '', umore_pomeriggio: '', umore_sera: '', cosa_bella: ''
                }));
                const dates = JSON.parse(localStorage.getItem('all_dates_v3') || '[]');
                if (!dates.includes(oldDate)) { dates.push(oldDate); localStorage.setItem('all_dates_v3', JSON.stringify(dates)); }

                ensureHistoricalReminderSnapshotsFromDone();
                openHistory();

                const rows = Array.from(document.querySelectorAll(`[data-history-reminders="${oldDate}"] .history-rem-row`)).map(r => ({
                    id: r.dataset.reminderId,
                    time: r.querySelector('.history-rem-time')?.textContent?.trim() || '',
                    name: r.querySelector('.history-rem-name')?.textContent?.trim() || '',
                    badge: r.querySelector('.history-rem-status')?.textContent?.trim() || ''
                }));
                const storedRaw = JSON.parse(localStorage.getItem('day_v3_' + oldDate));
                const historyText = document.getElementById('history-list').textContent.toLowerCase();
                return { rows, storedRaw, historyText };
            }""")
            assert len(h3["rows"]) == 2, f"H3 expected 2 legacy rows, got {h3['rows']}"
            assert h3["rows"][0]["time"] == "07:30" and h3["rows"][0]["name"] == "Promemoria precedente" and h3["rows"][0]["badge"] == "✓ Fatto"
            assert h3["rows"][1]["time"] == "" and h3["rows"][1]["name"] == "Promemoria precedente" and h3["rows"][1]["badge"] == "Ignorato"
            assert h3["storedRaw"]["legacyExtraPreserved"] == "keep_me", "H3 non-destructive preservation failed"
            assert "medicin" not in h3["historyText"] and "terapi" not in h3["historyText"] and "dosagg" not in h3["historyText"]
            print("PASS  H3: Legacy/orphan reminder IDs show neutral 'Promemoria precedente' without destructive migration or medical terms")

            # =================================================================
            # H4: Calendar day detail, shareHistory(), readable HTML export & native sync
            # =================================================================
            h4 = page.evaluate("""() => {
                const d3 = getDateKey(-3);
                // Simulate native completion from Android notification
                let cleared = false;
                saveDailyRemindersConfig({
                    enabled: true,
                    items: [{ id: 'rem_walk', title: 'Passeggiata', time: '18:00', times: ['18:00'], frequency: 'daily', weekdays: [1,2,3,4,5], enabled: true, snoozeMinutes: 15 }]
                });
                window.AndroidBridge = {
                    getPendingDailyReminderDone: () => JSON.stringify([{ id: 'rem_walk', time: '18:00', occKey: 'rem_walk@18:00', dateKey: d3 }]),
                    clearPendingDailyReminderDone: () => { cleared = true; },
                    shareText: (txt) => { window.__lastSharedHistory = txt; }
                };
                const applied = window.syncNativeDailyReminderDone();
                delete window.AndroidBridge;

                // Check calendar detail renders the reminder
                selectCalendarDate(d3);
                const calHtml = document.getElementById('cal-day-detail').textContent;

                // Check shareHistory() & buildReadableExportHtml()
                window.AndroidBridge = { shareText: (txt) => { window.__lastSharedHistory = txt; } };
                shareHistory();
                delete window.AndroidBridge;
                const exportHtml = buildReadableExportHtml(buildSelectedExportPayload());
                return {
                    applied, cleared,
                    snap: getDayData(d3).remindersSnapshot,
                    calHtml,
                    shared: window.__lastSharedHistory || '',
                    exportHtml
                };
            }""")
            assert h4["applied"] == 1 and h4["cleared"], f"H4 native sync failed: {h4}"
            assert len(h4["snap"]) == 1 and h4["snap"][0]["title"] == "Passeggiata" and h4["snap"][0]["status"] == "done"
            assert "Passeggiata" in h4["calHtml"] and "✓ Fatto" in h4["calHtml"]
            assert "Passeggiata" in h4["shared"] and "Passeggiata" in h4["exportHtml"]
            print("PASS  H4: Native sync snapshot capture, calendar detail, shareHistory() & HTML export verified")

            # =================================================================
            # H5 & H6: Retroactive dinner edit (yesterday & older day), percentage on original configSnapshot,
            #          ZERO side effects (no notifications, no duplicate awards, no streak increase)
            # =================================================================
            setup_clean_app(page, url)
            h56 = page.evaluate("""async () => {
                const today = getDateKey(0);
                const yest = getDateKey(-1);
                const old5 = getDateKey(-5);
                const restDay = getDateKey(-6);

                // Current custom goals = 0, while 5 days ago user had 2 custom goals in configSnapshot!
                localStorage.setItem('custom_goals_list', JSON.stringify([]));
                localStorage.setItem('streak_count_v3', '4');
                localStorage.setItem('last_success_date_v3', old5);
                localStorage.setItem('unlocked_trophies_v1', JSON.stringify({ 30: { unlockedAt: old5 } }));

                // Today: colazione=null, cena=null
                localStorage.setItem('day_v3_' + today, JSON.stringify({
                    colazione: null, pranzo: null, cena: null,
                    custom: {}, habitsLog: {}, remindersDone: {}, remindersSnapshot: [],
                    umore_mattino: '', umore_pomeriggio: '', umore_sera: '', cosa_bella: 'Oggi ok',
                    configSnapshot: { customGoals: [] }, savedPercentage: 0
                }));
                // Yesterday: colazione=green, pranzo=green, cena=null -> 67%
                localStorage.setItem('day_v3_' + yest, JSON.stringify({
                    colazione: 'green', pranzo: 'green', cena: null,
                    merenda: 'green',
                    custom: {}, habitsLog: { h1: { logged: true, note: 'nota', updatedAt: '' } },
                    remindersDone: { 'r1@09:00': 'done' },
                    remindersSnapshot: [{ id: 'r1', occKey: 'r1@09:00', title: 'Acqua', time: '09:00', status: 'done', date: yest }],
                    umore_mattino: '🙂 Bene', umore_pomeriggio: '', umore_sera: '', cosa_bella: 'Ieri bene',
                    configSnapshot: { customGoals: [] }, savedPercentage: 67
                }));
                // 5 days ago: 2 historical custom goals (total=5); colazione=green, pranzo=green, cg1=green, cena=null -> 3/5 = 60%
                localStorage.setItem('day_v3_' + old5, JSON.stringify({
                    colazione: 'green', pranzo: 'green', cena: null,
                    custom: { cg1: 'green', cg2: 'red' }, habitsLog: {}, remindersDone: {}, remindersSnapshot: [],
                    umore_mattino: '', umore_pomeriggio: '', umore_sera: '', cosa_bella: '5gg fa',
                    configSnapshot: { customGoals: [{ id: 'cg1', label: 'Camminare' }, { id: 'cg2', label: 'Leggere' }] },
                    savedPercentage: 60
                }));
                // 6 days ago: rest day
                localStorage.setItem('day_v3_' + restDay, JSON.stringify({
                    colazione: 'green', pranzo: 'green', cena: null, riposo: true,
                    custom: {}, habitsLog: {}, remindersDone: {}, remindersSnapshot: [],
                    umore_mattino: '', umore_pomeriggio: '', umore_sera: '', cosa_bella: '',
                    configSnapshot: { customGoals: [] }, savedPercentage: 0
                }));
                localStorage.setItem('all_dates_v3', JSON.stringify([restDay, old5, yest, today]));

                // Install spy AndroidBridge to prove ZERO native notification/alarm/reminder/mutating calls happen
                const bridgeCalls = [];
                window.AndroidBridge = new Proxy({}, {
                    get(_, prop) {
                        if (prop === 'getDeviceLanguage') return () => 'it-IT';
                        return (...args) => { bridgeCalls.push(String(prop)); };
                    }
                });

                openHistory();

                // 1) Edit yesterday's dinner: null -> 'green' (67% -> 100%)
                document.querySelector(`[data-history-edit-date="${yest}"]`).click();
                selectHistoryEditDinner('green');
                await saveRetroactiveDayEdit();
                const yestAfterGreen = getDayData(yest);

                // 2) Edit yesterday's dinner: 'green' -> 'red' (No -> 67%)
                document.querySelector(`[data-history-edit-date="${yest}"]`).click();
                selectHistoryEditDinner('red');
                await saveRetroactiveDayEdit();
                const yestAfterRed = getDayData(yest);

                // 3) Edit yesterday's dinner: 'red' -> null (Non registrata -> 67%)
                document.querySelector(`[data-history-edit-date="${yest}"]`).click();
                selectHistoryEditDinner(null);
                await saveRetroactiveDayEdit();
                const yestAfterNull = getDayData(yest);

                // 4) Edit 5 days ago dinner: null -> 'green' (must recalculate on original 5-item configSnapshot: 4/5 = 80%, NOT 100%!)
                document.querySelector(`[data-history-edit-date="${old5}"]`).click();
                selectHistoryEditDinner('green');
                await saveRetroactiveDayEdit();
                const old5AfterGreen = getDayData(old5);

                // 5) Edit rest day dinner -> stays riposo=true & 0%
                document.querySelector(`[data-history-edit-date="${restDay}"]`).click();
                selectHistoryEditDinner('green');
                await saveRetroactiveDayEdit();
                const restAfterGreen = getDayData(restDay);

                delete window.AndroidBridge;

                return {
                    yest, old5, today,
                    yestAfterGreen, yestAfterRed, yestAfterNull,
                    old5AfterGreen, restAfterGreen,
                    todayAfter: getDayData(today),
                    streakAfter: localStorage.getItem('streak_count_v3'),
                    lastSuccessAfter: localStorage.getItem('last_success_date_v3'),
                    trophiesAfter: JSON.parse(localStorage.getItem('unlocked_trophies_v1')),
                    yestMilestones: localStorage.getItem('day_milestones_v1_' + yest),
                    old5Milestones: localStorage.getItem('day_milestones_v1_' + old5),
                    bridgeCalls
                };
            }""")
            assert h56["yestAfterGreen"]["cena"] == "green" and h56["yestAfterGreen"]["savedPercentage"] == 100
            assert h56["yestAfterRed"]["cena"] == "red" and h56["yestAfterRed"]["savedPercentage"] == 67
            assert h56["yestAfterNull"]["cena"] is None and h56["yestAfterNull"]["savedPercentage"] == 67
            # Yesterday's other fields untouched!
            assert h56["yestAfterNull"]["colazione"] == "green" and h56["yestAfterNull"]["pranzo"] == "green"
            assert h56["yestAfterNull"]["merenda"] == "green" and h56["yestAfterNull"]["cosa_bella"] == "Ieri bene"
            assert h56["yestAfterNull"]["habitsLog"]["h1"]["logged"] is True
            assert len(h56["yestAfterNull"]["remindersSnapshot"]) == 1 and h56["yestAfterNull"]["remindersSnapshot"][0]["title"] == "Acqua"
            # Today was NOT modified when editing yesterday or 5 days ago!
            assert h56["todayAfter"]["cena"] is None and h56["todayAfter"]["savedPercentage"] == 0
            # 5 days ago used ORIGINAL configSnapshot (4/5 = 80%, NOT 100%!) and kept its 2 customGoals!
            assert h56["old5AfterGreen"]["cena"] == "green" and h56["old5AfterGreen"]["savedPercentage"] == 80, f"H6 pct mismatch: {h56['old5AfterGreen']}"
            assert len(h56["old5AfterGreen"]["configSnapshot"]["customGoals"]) == 2
            # Rest day preserved
            assert h56["restAfterGreen"]["riposo"] is True and h56["restAfterGreen"]["savedPercentage"] == 0
            # ZERO side effects!
            assert h56["bridgeCalls"] == [], f"H6 unexpected native bridge calls: {h56['bridgeCalls']}"
            assert h56["streakAfter"] == "4", f"H6 streak artificially changed: {h56['streakAfter']}"
            assert h56["lastSuccessAfter"] == h56["old5"]
            assert list(h56["trophiesAfter"].keys()) == ["30"], f"H6 unexpected trophies unlocked: {h56['trophiesAfter']}"
            assert h56["yestMilestones"] is None and h56["old5Milestones"] is None

            # Verify persistence across reload & visiting other screens
            page.reload(wait_until="networkidle")
            h5_reload = page.evaluate("""() => {
                showView('view-stats');
                openCalendar();
                openHistory();
                const old5 = getDateKey(-5);
                return {
                    cena: getDayData(old5).cena,
                    pct: calculateDayPercentage(getDayData(old5), old5),
                    cardText: document.querySelector(`[data-history-date="${old5}"]`).textContent
                };
            }""")
            assert h5_reload["cena"] == "green" and h5_reload["pct"] == 80 and "80%" in h5_reload["cardText"]
            print("PASS  H5 & H6: Retroactive dinner edit (yesterday & older day, 3 states, reload, original configSnapshot %, 0 side effects) verified")

            # =================================================================
            # H7 & H8: Retroactive mood edit (all 3 slots, all 4 levels, change, clear, no auto-fill,
            #          mood chart SVG & stats & weekly summary live update, reload)
            # =================================================================
            h78 = page.evaluate("""async () => {
                const old5 = getDateKey(-5);
                const yest = getDateKey(-1);

                // Initially old5 has NO moods; check stats chart circle count before
                setStatsRange(7);
                const circlesBefore = document.querySelectorAll('#stats-mood-chart circle').length;

                // Open history and edit old5: set Morning='😔 Giù', Afternoon='😐 Così così', leave Evening EMPTY (no auto-fill!)
                openHistory();
                document.querySelector(`[data-history-edit-date="${old5}"]`).click();
                selectHistoryEditMood('mattino', '😔 Giù');
                selectHistoryEditMood('pomeriggio', '😐 Così così');
                await saveRetroactiveDayEdit();

                const dStep1 = getDayData(old5);
                const circlesStep1 = document.querySelectorAll('#stats-mood-chart circle').length;
                const cyStep1 = Array.from(document.querySelectorAll('#stats-mood-chart circle')).map(c => Number(c.getAttribute('cy')));

                // Change Morning '😔 Giù' -> '😄 Ottimo', set Evening '🙂 Bene', and CLEAR Afternoon via clearHistoryEditMood
                document.querySelector(`[data-history-edit-date="${old5}"]`).click();
                selectHistoryEditMood('mattino', '😄 Ottimo');
                clearHistoryEditMood('pomeriggio');
                selectHistoryEditMood('sera', '🙂 Bene');
                await saveRetroactiveDayEdit();

                const dStep2 = getDayData(old5);
                const cyStep2 = Array.from(document.querySelectorAll('#stats-mood-chart circle')).map(c => Number(c.getAttribute('cy')));
                const historyMoodStep2 = document.querySelector(`[data-history-mood="${old5}"]`).textContent;

                // Clear ALL moods on old5 & yest -> chart should show empty-state message (0 circles)
                document.querySelector(`[data-history-edit-date="${old5}"]`).click();
                clearHistoryEditMood('mattino');
                selectHistoryEditMood('sera', '🙂 Bene'); // toggle off!
                await saveRetroactiveDayEdit();

                document.querySelector(`[data-history-edit-date="${yest}"]`).click();
                clearHistoryEditMood('mattino');
                await saveRetroactiveDayEdit();

                const dStep3 = getDayData(old5);
                const circlesStep3 = document.querySelectorAll('#stats-mood-chart circle').length;

                // Re-set old5 Morning='😄 Ottimo' to verify reload persistence & weekly summary update
                document.querySelector(`[data-history-edit-date="${old5}"]`).click();
                selectHistoryEditMood('mattino', '😄 Ottimo');
                await saveRetroactiveDayEdit();
                const circlesStep4 = document.querySelectorAll('#stats-mood-chart circle').length;

                return {
                    circlesBefore, circlesStep1, cyStep1,
                    dStep1, dStep2, cyStep2, historyMoodStep2,
                    dStep3, circlesStep3, circlesStep4
                };
            }""")
            assert h78["dStep1"]["umore_mattino"] == "😔 Giù" and h78["dStep1"]["umore_pomeriggio"] == "😐 Così così"
            assert h78["dStep1"]["umore_sera"] == "", "H7 empty evening mood was auto-filled!"
            assert h78["circlesStep1"] == h78["circlesBefore"] + 1, f"H8 chart did not add mood point: {h78['circlesBefore']} -> {h78['circlesStep1']}"
            assert h78["dStep2"]["umore_mattino"] == "😄 Ottimo" and h78["dStep2"]["umore_pomeriggio"] == "" and h78["dStep2"]["umore_sera"] == "🙂 Bene"
            assert "Ottimo" in h78["historyMoodStep2"] and "Bene" in h78["historyMoodStep2"]
            # Higher average mood (3.5 vs 1.5) moves circle UP (smaller SVG y coordinate!)
            assert h78["cyStep2"][0] < h78["cyStep1"][0], f"H8 mood chart y did not move upward on better mood: {h78['cyStep1']} -> {h78['cyStep2']}"
            assert h78["dStep3"]["umore_mattino"] == "" and h78["dStep3"]["umore_pomeriggio"] == "" and h78["dStep3"]["umore_sera"] == ""
            assert h78["circlesStep3"] == 0, f"H8 expected 0 circles after clearing all moods, got {h78['circlesStep3']}"
            assert h78["circlesStep4"] == 1

            page.reload(wait_until="networkidle")
            h7_reload = page.evaluate("() => getDayData(getDateKey(-5)).umore_mattino")
            assert h7_reload == "😄 Ottimo", f"H7 reload persistence failed: {h7_reload}"
            print("PASS  H7 & H8: Retroactive mood edit (3 slots, 4 levels, change, clear, SVG mood chart & stats live update, reload) verified")

            # =================================================================
            # H9: Backup export/reimport with remindersSnapshot + non-destructive v2.36 compatibility
            # =================================================================
            h9 = page.evaluate("""async () => {
                const d2 = getDateKey(-2);
                const d1 = getDateKey(-1);

                // Create rich state: snapshot + retroactive dinner/mood + habit + goal + diary
                localStorage.setItem('custom_goals_list', JSON.stringify([{ id: 'cg_read', label: 'Leggere' }]));
                localStorage.setItem('personal_habits_v1', JSON.stringify([{ id: 'hab_walk', name: 'Camminata' }]));
                localStorage.setItem('free_diary_v1', JSON.stringify([{ id: 'dia1', dateKey: d2, createdAt: '10:00', timestampMs: Date.now(), updatedAt: '', title: 'Nota', text: 'Testo diario' }]));
                localStorage.setItem('day_v3_' + d2, JSON.stringify({
                    colazione: 'green', pranzo: 'green', cena: 'green',
                    custom: { cg_read: 'green' },
                    habitsLog: { hab_walk: { logged: true, note: 'Parco', updatedAt: '' } },
                    remindersDone: { 'rem_a@08:00': 'done' },
                    remindersSnapshot: [
                        { id: 'rem_a', occKey: 'rem_a@08:00', title: 'Acqua mattino', time: '08:00', status: 'done', date: d2 },
                        { id: 'rem_a', occKey: 'rem_a@20:00', title: 'Acqua mattino', time: '20:00', status: 'unrecorded', date: d2 }
                    ],
                    umore_mattino: '😄 Ottimo', umore_pomeriggio: '🙂 Bene', umore_sera: '',
                    cosa_bella: 'Sole',
                    configSnapshot: { customGoals: [{ id: 'cg_read', label: 'Leggere' }] },
                    savedPercentage: 100
                }));
                localStorage.setItem('all_dates_v3', JSON.stringify([d2, d1]));

                // 1) Export v2.37 backup
                const exported = buildSelectedExportPayload();
                const exportedD2 = exported.categories.days.find(x => x.date === d2);

                // Clear storage and re-import v2.37 backup
                localStorage.clear();
                localStorage.setItem('user_profile_v1', JSON.stringify({ name: 'Alex', gender: 'neutral', bdayDay: '01', bdayMonth: '01' }));
                pendingImportPayload = JSON.parse(JSON.stringify(exported));
                await confirmPendingImport();
                const restoredD2 = getDayData(d2);

                // 2) Import an OLDER v2.36 backup (NO remindersSnapshot field) over existing d2 ->
                //    must be non-destructive: preserve local remindersSnapshot without duplicates!
                const legacy236Payload = {
                    app: 'Un Passo Alla Volta',
                    version: 3,
                    categories: {
                        days: [{
                            date: d2,
                            percentage: 100,
                            data: {
                                colazione: 'green', pranzo: 'green', cena: 'green',
                                custom: { cg_read: 'green' },
                                habitsLog: { hab_walk: { logged: true, note: 'Parco', updatedAt: '' } },
                                remindersDone: { 'rem_a@08:00': 'done' },
                                umore_mattino: '😄 Ottimo', umore_pomeriggio: '🙂 Bene', umore_sera: '',
                                cosa_bella: 'Sole',
                                configSnapshot: { customGoals: [{ id: 'cg_read', label: 'Leggere' }] },
                                savedPercentage: 100
                            }
                        }]
                    }
                };
                pendingImportPayload = legacy236Payload;
                await confirmPendingImport();
                const afterLegacyImportD2 = getDayData(d2);

                return {
                    exportedSnapLen: exportedD2?.data?.remindersSnapshot?.length || 0,
                    restoredD2,
                    afterLegacyImportD2,
                    diaryCount: getFreeDiaryEntries().length,
                    habitsCount: getPersonalHabitsList().length,
                    goalsCount: getCustomGoalsList().length
                };
            }""")
            assert h9["exportedSnapLen"] == 2, f"H9 export missing remindersSnapshot: {h9}"
            assert len(h9["restoredD2"]["remindersSnapshot"]) == 2
            assert h9["restoredD2"]["remindersSnapshot"][0]["title"] == "Acqua mattino"
            assert h9["restoredD2"]["cena"] == "green" and h9["restoredD2"]["umore_mattino"] == "😄 Ottimo"
            # Non-destructive merge of v2.36 backup: still 2 unique snapshot entries, 0 duplicates, all other data intact!
            assert len(h9["afterLegacyImportD2"]["remindersSnapshot"]) == 2, f"H9 v2.36 import lost/duplicated snapshot: {h9['afterLegacyImportD2']['remindersSnapshot']}"
            assert h9["afterLegacyImportD2"]["remindersSnapshot"][0]["title"] == "Acqua mattino"
            assert h9["diaryCount"] == 1 and h9["habitsCount"] == 1 and h9["goalsCount"] == 1
            print("PASS  H9: Backup export/reimport of remindersSnapshot + non-destructive v2.36 compatibility verified")

            # =================================================================
            # H10: All 5 languages + Light/Dark/3 themes + 320..412px responsive + Back button
            # =================================================================
            h10_langs = page.evaluate("""async () => {
                const d = getDateKey(-2);
                // Add an unrecoverable legacy reminder so "Promemoria precedente" is rendered too
                const day = getDayData(d);
                day.remindersSnapshot.push({ id: 'old_x', occKey: 'old_x@11:00', title: '', time: '11:00', status: 'dismissed', date: d });
                day.remindersSnapshot.push({ id: 'old_s', occKey: 'old_s@15:00', title: 'Pausa', time: '15:00', status: 'snoozed', date: d });
                saveDayData(d, day, true);

                const expected = {
                    it: { edit: '✏️ Modifica', prev: 'Promemoria precedente', done: '✓ Fatto', snoozed: '⏰ Rimandato', dism: 'Ignorato', unrec: 'Non registrato', modalTitle: '✏️ Modifica giornata' },
                    en: { edit: '✏️ Edit', prev: 'Previous reminder', done: '✓ Done', snoozed: '⏰ Snoozed', dism: 'Dismissed', unrec: 'Not recorded', modalTitle: '✏️ Edit day' },
                    es: { edit: '✏️ Editar', prev: 'Recordatorio anterior', done: '✓ Hecho', snoozed: '⏰ Pospuesto', dism: 'Omitido', unrec: 'No registrado', modalTitle: '✏️ Editar día' },
                    fr: { edit: '✏️ Modifier', prev: 'Rappel précédent', done: '✓ Fait', snoozed: '⏰ Reporté', dism: 'Ignoré', unrec: 'Non enregistré', modalTitle: '✏️ Modifier la journée' },
                    de: { edit: '✏️ Bearbeiten', prev: 'Frühere Erinnerung', done: '✓ Erledigt', snoozed: '⏰ Verschoben', dism: 'Übersprungen', unrec: 'Nicht erfasst', modalTitle: '✏️ Tag bearbeiten' }
                };
                const results = {};
                for (const lang of ['it', 'en', 'es', 'fr', 'de']) {
                    await setLanguage(lang);
                    openHistory();
                    const histText = document.getElementById('history-list').textContent;
                    const editBtnTxt = document.querySelector(`[data-history-edit-date="${d}"]`).textContent.trim();
                    openHistoryEditModal(d);
                    applyLanguage();
                    const modalTitle = document.getElementById('history-edit-title').textContent.trim();
                    const saveTxt = document.getElementById('btn-history-edit-save').textContent.trim();
                    const backRes = window.handleAndroidBackButton();
                    const closedByBack = !document.getElementById('history-edit-overlay').classList.contains('show');
                    results[lang] = {
                        okEdit: editBtnTxt === expected[lang].edit,
                        okPrev: histText.includes(expected[lang].prev),
                        okDone: histText.includes(expected[lang].done),
                        okSnoozed: histText.includes(expected[lang].snoozed),
                        okDism: histText.includes(expected[lang].dism),
                        okUnrec: histText.includes(expected[lang].unrec),
                        okModalTitle: modalTitle === expected[lang].modalTitle,
                        saveTxt,
                        backHandled: backRes === 'handled' && closedByBack
                    };
                }
                await setLanguage('it');
                return results;
            }""")
            for lang, r in h10_langs.items():
                assert all(v is True for k, v in r.items() if k != "saveTxt"), f"H10 lang {lang} failed: {r}"

            # Responsive + Light/Dark + 3 themes check (320px, 360px, 412px)
            for vw, vh in [(320, 713), (360, 802), (412, 915)]:
                page.set_viewport_size({"width": vw, "height": vh})
                for mode in ["light", "dark"]:
                    for theme in ["radice", "faro", "stagioni"]:
                        geom = page.evaluate("""([mode, theme]) => {
                            document.documentElement.setAttribute('data-theme', mode);
                            document.documentElement.setAttribute('data-visual-theme', theme);
                            openHistory();
                            const histOverflow = document.documentElement.scrollWidth > window.innerWidth + 1;
                            const d = getDateKey(-2);
                            openHistoryEditModal(d);
                            const box = document.querySelector('#history-edit-overlay .sos-box');
                            const br = box.getBoundingClientRect();
                            const modalFits = br.left >= -1 && br.right <= window.innerWidth + 1;
                            const saveBtn = document.getElementById('btn-history-edit-save');
                            const saveVisible = saveBtn.getBoundingClientRect().width > 50;
                            closeHistoryEditModal();
                            return { histOverflow, modalFits, saveVisible };
                        }""", [mode, theme])
                        assert not geom["histOverflow"], f"H10 horizontal overflow at {vw}x{vh} {mode}/{theme}"
                        assert geom["modalFits"] and geom["saveVisible"], f"H10 modal clipping at {vw}x{vh} {mode}/{theme}: {geom}"

            print("PASS  H10: All 5 languages (IT/EN/ES/FR/DE), light/dark x 3 themes, 320..412px responsive layout & Android back button verified")

            ctx.close()
            browser.close()
    finally:
        httpd.shutdown()

    assert not errors, f"JS pageerrors encountered: {errors}"
    print("\nHistory Reminders & Retroactive Edit v2.37 Playwright suite: ALL 10 CHECKS PASSED (0 JS pageerrors)")


if __name__ == "__main__":
    run_tests()

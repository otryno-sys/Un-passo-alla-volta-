#!/usr/bin/env python3
"""
Un Passo Alla Volta v2.38 — Progressive Mood Care & Diary Integration E2E Test Suite (Playwright)

Covers all mandatory scenarios MC1-MC14 plus edge cases:
  MC1:  7 consecutive mornings low mood -> morning prompt only, afternoon/evening 0, placed in #home-tab-1
  MC2:  7 consecutive afternoons low mood -> afternoon prompt only
  MC3:  7 consecutive evenings low mood + intra-day grace on yesterday + month/year/leap-year/DST boundaries
  MC4:  6 low mood days + 7th non-low mood -> no prompt
  MC5:  Missing day gap interrupts streak & missing yesterday breaks intra-day grace
  MC6:  Alternating low moods across morning/afternoon/evening -> count <= 1 each, no prompt
  MC7:  2 & 3 simultaneous active slots -> single general prompt, active-only episode key stability,
        inactive 3rd slot mutation safety, and no re-trigger when 1 of 3 covered slots improves
  MC8:  Retroactive edit in History breaks an active 7-day streak & completes a 7-day streak immediately
  MC9:  Clearing a mood (Home toggle-off & History clear) immediately recalculates and interrupts streak
  MC10: Reload persistence & zero re-prompt / duplication after dismissed or opened_diary
  MC11: Anti-repetition on days 8/9/10 + new proposal after real interruption + 7 new days +
        corrupted/incomplete/undefined storage resilience
  MC12: Diary integration (suggested editable title, reflection hint, empty body, 0 auto-save on exit,
        existing entries preserved, voluntary save works, openDiary() without args unchanged)
  MC13: 5 languages (IT/EN/ES/FR/DE), zero residual IT, zero clinical terms, real visual themes
        (radice/faro/stagioni via visual_theme_id_v1) x light/dark/day/night, #home-tab-0 untouched,
        responsive 320/360/412px zero overflow
  MC14: Backup export/restore of moodCarePrompts, legacy backup without moodCarePrompts,
        and corrupted moodCarePrompts backup resilience
  MC15: P-01 Double-tap & synchronous re-entry idempotency of acceptMoodCarePrompt()
  MC16: P-02 Retroactive start-boundary deduplication (Cases A-F: single slot, 2-slot & 3-slot general,
        true subsequent break, missing day, independent slots, intra-day grace)
  MC17: P-03 Legacy v2.36/v2.37 & null/primitive/array/malformed moodCarePrompts import over existing 2.38 state
  MC18: P-04 Strict sanitization (calendar round-trip, leap years, canonical general slot order, strict outcomes)
"""
import http.server
import re
import socketserver
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ASSETS_DIR = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "assets"

CLINICAL_BANNED_REGEX = re.compile(
    r"\b("
    r"diagnos\w*|depress\w*|ansia|anxiet\w*|ansiedad|anxi[eé]t[eé]|angstst[oö]rung|"
    r"disturb\w*|disorder\w*|trastorn\w*|trouble\w*|st[oö]rung\w*|"
    r"sintom\w*|symptom\w*|s[ií]ntom\w*|"
    r"terapi\w*|therap\w*|trattament\w*|treatment\w*|tratamient\w*|traitement\w*|behandlung\w*|"
    r"clinic\w*|cl[ií]nic\w*|klinisch\w*|"
    r"psicolog\w*|psycholog\w*|psichiatr\w*|psychiatr\w*|"
    r"medic\w*|m[eé]dic\w*|medizin\w*|farmac\w*|f[aá]rmac\w*|medikament\w*|"
    r"patologi\w*|patholog\w*|malatti\w*|krankheit\w*|rischio clinico|clinical risk"
    r")\b",
    re.IGNORECASE,
)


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


def setup_clean_app(page, url, lang="it", visual_theme="radice", appearance="light", sky_mode=None):
    page.goto(url, wait_until="domcontentloaded")
    page.evaluate(
        """({ lang, visual_theme, appearance, sky_mode }) => {
            localStorage.clear();
            localStorage.setItem('user_profile_v1', JSON.stringify({
                name: 'Alex', gender: 'neutral', bdayDay: '01', bdayMonth: '01'
            }));
            localStorage.setItem('app_pin_configured_v1', 'skipped');
            localStorage.setItem('coach_tour_seen_v1', 'true');
            localStorage.setItem('app_lang_v1', lang);
            localStorage.setItem('visual_theme_id_v1', visual_theme);
            localStorage.setItem('appearance_mode_v1', appearance);
            if (visual_theme === 'faro' && sky_mode) {
                localStorage.setItem('faro_sky_mode_v1', sky_mode);
            }
            if (visual_theme === 'stagioni' && sky_mode) {
                localStorage.setItem('stagioni_sky_mode_v1', sky_mode);
            }
        }""",
        {"lang": lang, "visual_theme": visual_theme, "appearance": appearance, "sky_mode": sky_mode},
    )
    page.reload(wait_until="networkidle")


def seed_days_relative(page, day_specs):
    """
    day_specs: list of dicts { offset: int (0=today, -1=yesterday...), m/p/s: mood strings (optional) }
    Seeds localStorage day_v3_<key> and all_dates_v3, then calls renderHome().
    """
    return page.evaluate(
        """async (specs) => {
            const dates = [];
            for (const sp of specs) {
                const dk = getDateKey(sp.offset);
                dates.push(dk);
                const rec = {
                    colazione: null, pranzo: null, cena: null,
                    custom: {}, habitsLog: {}, remindersDone: {},
                    umore_mattino: sp.m !== undefined ? sp.m : '',
                    umore_pomeriggio: sp.p !== undefined ? sp.p : '',
                    umore_sera: sp.s !== undefined ? sp.s : '',
                    cosa_bella: ''
                };
                if (sp.omitMoodFields) {
                    delete rec.umore_mattino;
                    delete rec.umore_pomeriggio;
                    delete rec.umore_sera;
                }
                localStorage.setItem('day_v3_' + dk, JSON.stringify(rec));
            }
            const unique = Array.from(new Set(dates)).sort();
            localStorage.setItem('all_dates_v3', JSON.stringify(unique));
            await renderHome();
            switchHomeTab(1);
            return unique;
        }""",
        day_specs,
    )


def get_card_state(page):
    return page.evaluate(
        """() => {
            const card = document.getElementById('mood-care-card');
            const tab0 = document.getElementById('home-tab-0');
            const tab1 = document.getElementById('home-tab-1');
            return {
                exists: Boolean(card),
                hidden: card ? card.hidden : true,
                visible: card ? (!card.hidden && getComputedStyle(card).display !== 'none') : false,
                inTab1: Boolean(card && tab1 && tab1.contains(card)),
                inTab0: Boolean(card && tab0 && tab0.contains(card)),
                scope: card ? (card.dataset.moodCareScope || '') : '',
                episodeKey: card ? (card.dataset.moodCareEpisodeKey || '') : '',
                ariaLabel: card ? (card.getAttribute('aria-label') || '') : '',
                title: document.getElementById('mood-care-title')?.textContent?.trim() || '',
                body: document.getElementById('mood-care-body')?.textContent?.trim() || '',
                diaryBtn: document.getElementById('btn-mood-care-diary')?.textContent?.trim() || '',
                dismissBtn: document.getElementById('btn-mood-care-dismiss')?.textContent?.trim() || ''
            };
        }"""
    )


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
            # MC1: 7 consecutive mornings low mood -> morning prompt only
            # =================================================================
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            ev1 = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card1 = get_card_state(page)
            assert ev1["streaks"]["mattino"]["count"] == 7 and ev1["streaks"]["mattino"]["active"] is True, ev1
            assert ev1["streaks"]["pomeriggio"]["count"] == 0 and ev1["streaks"]["sera"]["count"] == 0, ev1
            assert card1["visible"] is True and card1["scope"] == "mattino", card1
            assert card1["inTab1"] is True and card1["inTab0"] is False, card1
            assert "mattine" in card1["body"] and "diario" in card1["body"], card1
            assert card1["diaryBtn"] == "📔 Scrivi nel diario", card1
            assert card1["dismissBtn"] == "Magari un'altra volta", card1
            print("PASS  MC1: 7 consecutive mornings low mood -> morning prompt shown in #home-tab-1 only")

            # =================================================================
            # MC2: 7 consecutive afternoons low mood -> afternoon prompt only
            # =================================================================
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "p": "😔 Giù"} for i in range(7)])
            ev2 = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card2 = get_card_state(page)
            assert ev2["streaks"]["pomeriggio"]["count"] == 7 and ev2["streaks"]["pomeriggio"]["active"] is True, ev2
            assert ev2["streaks"]["mattino"]["count"] == 0 and ev2["streaks"]["sera"]["count"] == 0, ev2
            assert card2["visible"] is True and card2["scope"] == "pomeriggio", card2
            assert "pomeriggi" in card2["body"], card2
            print("PASS  MC2: 7 consecutive afternoons low mood -> afternoon prompt shown")

            # =================================================================
            # MC3: 7 consecutive evenings + intra-day grace + month/year/leap-year/DST boundaries
            # =================================================================
            setup_clean_app(page, url)
            # 7 consecutive evenings ending YESTERDAY (-1..-7), today evening NOT recorded yet
            seed_days_relative(
                page,
                [{"offset": 0, "m": "🙂 Bene", "s": ""}] + [{"offset": -i, "s": "😔 Giù"} for i in range(1, 8)],
            )
            ev3 = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card3 = get_card_state(page)
            assert ev3["streaks"]["sera"]["count"] == 7, f"Grace must not add artificial 8th day: {ev3}"
            assert ev3["streaks"]["sera"]["active"] is True, ev3
            assert ev3["streaks"]["sera"]["endDate"] == page.evaluate("() => getDateKey(-1)"), ev3
            assert card3["visible"] is True and card3["scope"] == "sera", card3
            assert "sere" in card3["body"], card3

            # Verify calendar transitions: month change, year change, leap year, DST spring/fall
            cal_checks = page.evaluate(
                """() => {
                    const testRange = (endDate, expectedStart) => {
                        localStorage.clear();
                        const dates = [];
                        let cur = endDate;
                        for (let i = 0; i < 7; i++) {
                            dates.push(cur);
                            localStorage.setItem('day_v3_' + cur, JSON.stringify({
                                umore_mattino: '', umore_pomeriggio: '', umore_sera: '😔 Giù'
                            }));
                            cur = shiftDateKeyLocal(cur, -1);
                        }
                        localStorage.setItem('all_dates_v3', JSON.stringify(dates.sort()));
                        const res = evaluateLowMoodPatterns(endDate);
                        const graceNext = shiftDateKeyLocal(endDate, 1);
                        const resGrace = evaluateLowMoodPatterns(graceNext);
                        return {
                            count: res.streaks.sera.count,
                            startDate: res.streaks.sera.startDate,
                            endDate: res.streaks.sera.endDate,
                            expectedStart,
                            graceCount: resGrace.streaks.sera.count,
                            graceStart: resGrace.streaks.sera.startDate,
                            graceEnd: resGrace.streaks.sera.endDate
                        };
                    };
                    return {
                        monthChange: testRange('2026-05-03', '2026-04-27'),
                        yearChange:  testRange('2027-01-03', '2026-12-28'),
                        leapYear:    testRange('2024-03-02', '2024-02-25'),
                        dstSpring:   testRange('2026-03-31', '2026-03-25'),
                        dstFall:     testRange('2026-10-28', '2026-10-22')
                    };
                }"""
            )
            for label, r in cal_checks.items():
                assert r["count"] == 7 and r["startDate"] == r["expectedStart"], (label, r)
                assert r["graceCount"] == 7 and r["graceStart"] == r["expectedStart"], (label, r)
            print("PASS  MC3: 7 consecutive evenings + yesterday intra-day grace + month/year/leap-year/DST boundaries")

            # =================================================================
            # MC4: 6 low mood days + 7th non-low mood -> no card
            # =================================================================
            for seventh_val in ("🙂 Bene", "😐 Così così", "😄 Ottimo"):
                setup_clean_app(page, url)
                seed_days_relative(
                    page,
                    [{"offset": 0, "m": seventh_val}] + [{"offset": -i, "m": "😔 Giù"} for i in range(1, 7)],
                )
                ev4 = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
                card4 = get_card_state(page)
                assert ev4["streaks"]["mattino"]["count"] == 0, (seventh_val, ev4)
                assert card4["visible"] is False, (seventh_val, card4)
            print("PASS  MC4: 6 low mood days + 7th non-low mood (Bene/Così così/Ottimo) -> streak 0, card hidden")

            # =================================================================
            # MC5: Missing day gap breaks sequence & missing yesterday breaks grace
            # =================================================================
            setup_clean_app(page, url)
            # 6 days at -2..-7, day -1 MISSING, today (0) low -> streak must be 1, NOT 7!
            seed_days_relative(
                page,
                [{"offset": 0, "m": "😔 Giù"}] + [{"offset": -i, "m": "😔 Giù"} for i in range(2, 8)],
            )
            ev5a = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card5a = get_card_state(page)
            assert ev5a["streaks"]["mattino"]["count"] == 1 and ev5a["streaks"]["mattino"]["active"] is False, ev5a
            assert card5a["visible"] is False, card5a

            # 7 consecutive days ending at -2 (-2..-8), yesterday (-1) MISSING, today empty -> grace must NOT reach -2!
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "s": "😔 Giù"} for i in range(2, 9)])
            ev5b = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card5b = get_card_state(page)
            assert ev5b["streaks"]["sera"]["count"] == 0 and ev5b["streaks"]["sera"]["active"] is False, ev5b
            assert card5b["visible"] is False, card5b

            # Day exists in all_dates_v3 with empty/missing umore_mattino -> still breaks sequence!
            setup_clean_app(page, url)
            seed_days_relative(
                page,
                [{"offset": -i, "m": "😔 Giù"} for i in range(0, 3)]
                + [{"offset": -3, "omitMoodFields": True}]
                + [{"offset": -i, "m": "😔 Giù"} for i in range(4, 9)],
            )
            ev5c = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev5c["streaks"]["mattino"]["count"] == 3 and ev5c["streaks"]["mattino"]["active"] is False, ev5c
            print("PASS  MC5: Missing day gap, missing yesterday grace break, and empty/omitted mood break streak")

            # =================================================================
            # MC6: Alternating low moods across slots -> count <= 1 each, no card
            # =================================================================
            setup_clean_app(page, url)
            alt_specs = []
            for i in range(9):
                if i % 3 == 0:
                    alt_specs.append({"offset": -i, "m": "😔 Giù", "p": "🙂 Bene", "s": "🙂 Bene"})
                elif i % 3 == 1:
                    alt_specs.append({"offset": -i, "m": "🙂 Bene", "p": "😔 Giù", "s": "🙂 Bene"})
                else:
                    alt_specs.append({"offset": -i, "m": "🙂 Bene", "p": "🙂 Bene", "s": "😔 Giù"})
            seed_days_relative(page, alt_specs)
            ev6 = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card6 = get_card_state(page)
            assert ev6["streaks"]["mattino"]["count"] <= 1, ev6
            assert ev6["streaks"]["pomeriggio"]["count"] <= 1, ev6
            assert ev6["streaks"]["sera"]["count"] <= 1, ev6
            assert card6["visible"] is False, card6
            print("PASS  MC6: Alternating low moods across slots stay <= 1 per slot with no prompt")

            # =================================================================
            # MC7: 2 & 3 simultaneous active slots -> single general prompt + active-only key stability
            # =================================================================
            setup_clean_app(page, url)
            # 2 active slots: mattino (7 days) + sera (8 days), pomeriggio inactive (2 days)
            specs7_two = []
            for i in range(8):
                specs7_two.append({
                    "offset": -i,
                    "m": "😔 Giù" if i < 7 else "",
                    "p": "😔 Giù" if i < 2 else "🙂 Bene",
                    "s": "😔 Giù",
                })
            seed_days_relative(page, specs7_two)
            ev7_two = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            card7_two = get_card_state(page)
            assert card7_two["visible"] is True and card7_two["scope"] == "general", card7_two
            # General key MUST contain ONLY mattino and sera, NOT pomeriggio!
            assert "mattino:" in card7_two["episodeKey"] and "sera:" in card7_two["episodeKey"], card7_two
            assert "pomeriggio:" not in card7_two["episodeKey"], f"Inactive slot leaked into general key! {card7_two}"
            assert page.locator("#mood-care-card").count() == 1

            # Dismiss general proposal, then mutate inactive 3rd slot (pomeriggio) -> MUST NOT re-trigger!
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False
            page.evaluate(
                """async () => {
                    // Add 3 more low-mood afternoons (still < 7, inactive) and change today's afternoon
                    for (let i = 0; i < 4; i++) {
                        const dk = getDateKey(-i);
                        const d = getDayData(dk);
                        d.umore_pomeriggio = '😔 Giù';
                        saveDayData(dk, d, true);
                    }
                    await renderHome();
                }"""
            )
            ev7_after_mut = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev7_after_mut["candidate"]["episodeKey"] == card7_two["episodeKey"], (
                "General episodeKey mutated when inactive 3rd slot changed!",
                ev7_after_mut,
                card7_two,
            )
            assert get_card_state(page)["visible"] is False, "General prompt re-triggered after inactive slot change!"

            # Now test 3 simultaneous active slots -> single general prompt, then 1 slot improves -> no duplicate!
            setup_clean_app(page, url)
            seed_days_relative(
                page,
                [{"offset": -i, "m": "😔 Giù", "p": "😔 Giù", "s": "😔 Giù"} for i in range(7)],
            )
            card7_three = get_card_state(page)
            assert card7_three["visible"] is True and card7_three["scope"] == "general", card7_three
            assert all(s + ":" in card7_three["episodeKey"] for s in ("mattino", "pomeriggio", "sera")), card7_three
            assert "diversi momenti della giornata" in card7_three["body"], card7_three
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False

            # Improve 1 of the 3 covered slots (sera -> Bene), leaving 2 covered slots with same startDate
            page.evaluate(
                """async () => {
                    const dk = getDateKey(0);
                    const d = getDayData(dk);
                    d.umore_sera = '🙂 Bene';
                    saveDayData(dk, d, true);
                    await renderHome();
                }"""
            )
            assert get_card_state(page)["visible"] is False, "Should NOT re-trigger when 1 of 3 covered slots improves!"

            # Improve a 2nd slot (pomeriggio -> Bene), leaving 1 covered slot (mattino) with same startDate
            page.evaluate(
                """async () => {
                    const dk = getDateKey(0);
                    const d = getDayData(dk);
                    d.umore_pomeriggio = '🙂 Bene';
                    saveDayData(dk, d, true);
                    await renderHome();
                }"""
            )
            assert get_card_state(page)["visible"] is False, "Should NOT re-trigger for single slot already covered_by_general!"
            print("PASS  MC7: 2 & 3 active slots -> single general prompt, active-only key stability, covered-slot guard")

            # =================================================================
            # MC8: Retroactive edit in History breaks & completes a 7-day streak immediately
            # =================================================================
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            assert get_card_state(page)["visible"] is True and get_card_state(page)["scope"] == "mattino"

            # Open History and retroactively change day -3 morning from Giù to Bene
            page.evaluate(
                """async () => {
                    openHistory();
                    showView('view-history');
                    openHistoryEditModal(getDateKey(-3));
                    selectHistoryEditMood('mattino', '🙂 Bene');
                    await saveRetroactiveDayEdit();
                }"""
            )
            ev8_broken = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev8_broken["streaks"]["mattino"]["count"] == 3 and ev8_broken["streaks"]["mattino"]["active"] is False, ev8_broken
            assert get_card_state(page)["visible"] is False, "Card must hide immediately after breaking streak retroactively!"

            # Now retroactively restore day -3 morning back to Giù -> card must appear immediately!
            page.evaluate(
                """async () => {
                    openHistoryEditModal(getDateKey(-3));
                    selectHistoryEditMood('mattino', '😔 Giù');
                    await saveRetroactiveDayEdit();
                }"""
            )
            ev8_restored = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev8_restored["streaks"]["mattino"]["count"] == 7 and ev8_restored["streaks"]["mattino"]["active"] is True, ev8_restored
            assert get_card_state(page)["visible"] is True and get_card_state(page)["scope"] == "mattino"
            print("PASS  MC8: Retroactive edit in History immediately breaks and restores 7-day streak & card")

            # =================================================================
            # MC9: Clearing a mood (Home toggle-off & History clear) recalculates immediately
            # =================================================================
            setup_clean_app(page, url)
            # Days 0..-6 = Giù (7 days), day -7 = Bene -> toggling today off leaves 6 days ending yesterday -> hidden!
            seed_days_relative(
                page,
                [{"offset": -i, "m": "😔 Giù"} for i in range(7)] + [{"offset": -7, "m": "🙂 Bene"}],
            )
            assert get_card_state(page)["visible"] is True
            # Toggle today's morning mood off on Home
            page.evaluate("async () => { await setMood('mattino', '😔 Giù'); }")
            ev9a = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev9a["streaks"]["mattino"]["count"] == 6 and ev9a["streaks"]["mattino"]["active"] is False, ev9a
            assert get_card_state(page)["visible"] is False

            # Restore today, then clear day -2 in History via clearHistoryEditMood
            page.evaluate("async () => { await setMood('mattino', '😔 Giù'); }")
            assert get_card_state(page)["visible"] is True
            page.evaluate(
                """async () => {
                    openHistory();
                    openHistoryEditModal(getDateKey(-2));
                    clearHistoryEditMood('mattino');
                    await saveRetroactiveDayEdit();
                }"""
            )
            ev9b = page.evaluate("() => evaluateLowMoodPatterns(getDateKey(0))")
            assert ev9b["streaks"]["mattino"]["count"] == 2 and ev9b["streaks"]["mattino"]["active"] is False, ev9b
            assert get_card_state(page)["visible"] is False
            print("PASS  MC9: Clearing mood on Home (toggle-off) and in History immediately interrupts streak")

            # =================================================================
            # MC10: Reload persistence & zero re-prompt / zero duplication
            # =================================================================
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            assert get_card_state(page)["visible"] is True
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False
            stored_dismiss = page.evaluate("() => JSON.parse(localStorage.getItem('mood_care_prompts_v1'))")
            assert stored_dismiss["episodes"]["mattino"]["outcome"] == "dismissed", stored_dismiss
            assert stored_dismiss["episodes"]["mattino"]["episodeKey"] == page.evaluate("() => getDateKey(-6)"), stored_dismiss

            # Reload app -> card MUST remain hidden, zero duplication
            page.reload(wait_until="networkidle")
            page.evaluate("() => switchHomeTab(1)")
            assert get_card_state(page)["visible"] is False
            assert page.locator("#mood-care-card").count() == 1

            # Also verify opened_diary persists across reload
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "p": "😔 Giù"} for i in range(7)])
            assert get_card_state(page)["visible"] is True
            page.click("#btn-mood-care-diary")
            stored_open = page.evaluate("() => JSON.parse(localStorage.getItem('mood_care_prompts_v1'))")
            assert stored_open["episodes"]["pomeriggio"]["outcome"] == "opened_diary", stored_open
            page.reload(wait_until="networkidle")
            page.evaluate("() => switchHomeTab(1)")
            assert get_card_state(page)["visible"] is False
            print("PASS  MC10: Dismissed & opened_diary outcomes persist across reload with zero re-prompt/duplication")

            # =================================================================
            # MC11: Anti-repetition days 8/9/10 + new episode after interruption + corrupted data resilience
            # =================================================================
            setup_clean_app(page, url)
            res11 = page.evaluate(
                """() => {
                    // Build 10 consecutive mornings ending 2026-11-10 (2026-11-01..2026-11-10)
                    const dates = [];
                    let cur = '2026-11-01';
                    for (let i = 0; i < 10; i++) {
                        dates.push(cur);
                        localStorage.setItem('day_v3_' + cur, JSON.stringify({
                            umore_mattino: '😔 Giù', umore_pomeriggio: '', umore_sera: ''
                        }));
                        cur = shiftDateKeyLocal(cur, 1);
                    }
                    localStorage.setItem('all_dates_v3', JSON.stringify(dates));

                    // Day 7 (2026-11-07): proposal shows -> dismiss it
                    const day7Prop = resolvePendingMoodCareProposal('2026-11-07');
                    dismissMoodCarePrompt('2026-11-07');

                    // Days 8, 9, 10 of SAME sequence -> must stay null (no repetition)
                    const day8Prop = resolvePendingMoodCareProposal('2026-11-08').proposal;
                    const day9Prop = resolvePendingMoodCareProposal('2026-11-09').proposal;
                    const day10Prop = resolvePendingMoodCareProposal('2026-11-10').proposal;

                    // Day 11 (2026-11-11): real interruption ('🙂 Bene')
                    dates.push('2026-11-11');
                    localStorage.setItem('day_v3_2026-11-11', JSON.stringify({
                        umore_mattino: '🙂 Bene', umore_pomeriggio: '', umore_sera: ''
                    }));

                    // Days 12..18 (2026-11-12..2026-11-18): 7 NEW consecutive mornings '😔 Giù'
                    cur = '2026-11-12';
                    for (let i = 0; i < 7; i++) {
                        dates.push(cur);
                        localStorage.setItem('day_v3_' + cur, JSON.stringify({
                            umore_mattino: '😔 Giù', umore_pomeriggio: '', umore_sera: ''
                        }));
                        cur = shiftDateKeyLocal(cur, 1);
                    }
                    localStorage.setItem('all_dates_v3', JSON.stringify(dates));

                    const day17Prop = resolvePendingMoodCareProposal('2026-11-17').proposal; // only 6 new days -> null
                    const day18Prop = resolvePendingMoodCareProposal('2026-11-18').proposal; // 7 new days -> NEW episode!

                    return {
                        day7Scope: day7Prop.proposal?.scope || null,
                        day7Key: day7Prop.proposal?.episodeKey || null,
                        day8Prop, day9Prop, day10Prop, day17Prop,
                        day18Scope: day18Prop?.scope || null,
                        day18Key: day18Prop?.episodeKey || null
                    };
                }"""
            )
            assert res11["day7Scope"] == "mattino" and res11["day7Key"] == "2026-11-01", res11
            assert res11["day8Prop"] is None and res11["day9Prop"] is None and res11["day10Prop"] is None, res11
            assert res11["day17Prop"] is None, res11
            assert res11["day18Scope"] == "mattino" and res11["day18Key"] == "2026-11-12", res11

            # Corrupted/incomplete/undefined storage resilience
            corrupt_res = page.evaluate(
                """async () => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_keep', dateKey: getDateKey(0), createdAt: '19/12/2026 09:00', timestampMs: 1000, updatedAt: '', title: 'Keep', text: 'Existing diary text' }
                    ]));
                    const corruptPayloads = [
                        '{not valid json',
                        '[1,2,3]',
                        '"just a string"',
                        JSON.stringify({ version: 999, episodes: { mattino: { episodeKey: 'bad-date', outcome: 'hack' }, general: { episodeKey: 'only_one:2026-01-01' } } })
                    ];
                    const states = [];
                    for (const cp of corruptPayloads) {
                        localStorage.setItem('mood_care_prompts_v1', cp);
                        states.push(getMoodCarePromptsState());
                        renderMoodCarePrompt();
                    }
                    // Also seed a corrupted/undefined day record
                    const dk = getDateKey(0);
                    localStorage.setItem('day_v3_' + dk, JSON.stringify({ umore_mattino: undefined, umore_pomeriggio: 123, umore_sera: null }));
                    localStorage.setItem('all_dates_v3', JSON.stringify([dk, 'not-a-date', null]));
                    const ev = evaluateLowMoodPatterns(dk);
                    await renderHome();
                    return {
                        states,
                        evCounts: [ev.streaks.mattino.count, ev.streaks.pomeriggio.count, ev.streaks.sera.count],
                        diaryCount: getFreeDiaryEntries().length
                    };
                }"""
            )
            for st in corrupt_res["states"]:
                assert st == {"version": 1, "episodes": {"mattino": None, "pomeriggio": None, "sera": None, "general": None}}, st
            assert corrupt_res["evCounts"] == [0, 0, 0], corrupt_res
            assert corrupt_res["diaryCount"] == 1, corrupt_res
            print("PASS  MC11: Anti-repetition days 8-10, restart after interruption+7 new days, corrupted/undefined data resilience")

            # =================================================================
            # MC12: Diary integration (suggested title, reflection hint, empty body, 0 auto-save, voluntary save)
            # =================================================================
            setup_clean_app(page, url)
            page.evaluate(
                """() => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_1', dateKey: getDateKey(-2), createdAt: '17/12/2026 09:00', timestampMs: 2000, updatedAt: '', title: 'Vecchia pagina 1', text: 'Contenuto 1' },
                        { id: 'd_2', dateKey: getDateKey(-1), createdAt: '18/12/2026 21:00', timestampMs: 3000, updatedAt: '', title: 'Vecchia pagina 2', text: 'Contenuto 2' }
                    ]));
                }"""
            )
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            assert get_card_state(page)["visible"] is True

            # Click "Scrivi nel diario"
            page.click("#btn-mood-care-diary")
            diary_open = page.evaluate(
                """() => {
                    const hintEl = document.getElementById('diary-reflection-hint');
                    return {
                        diaryViewActive: document.getElementById('view-diary').classList.contains('active'),
                        cardHidden: document.getElementById('mood-care-card').hidden,
                        titleVal: document.getElementById('input-diary-title').value,
                        textVal: document.getElementById('input-diary-text').value,
                        hintHidden: hintEl.hidden,
                        hintText: hintEl.textContent.trim(),
                        entriesCount: getFreeDiaryEntries().length
                    };
                }"""
            )
            assert diary_open["diaryViewActive"] is True, diary_open
            assert diary_open["cardHidden"] is True, diary_open
            assert diary_open["titleVal"] == "Come mi sento al mattino", diary_open
            assert diary_open["textVal"] == "", "Diary text body MUST be completely empty!"
            assert diary_open["hintHidden"] is False and len(diary_open["hintText"]) > 15, diary_open
            assert diary_open["entriesCount"] == 2, "Opening diary MUST NOT auto-save any entry!"

            # Exit diary WITHOUT writing anything -> 0 new entries, hint cleared & hidden
            page.evaluate("() => showView('view-home')")
            after_exit = page.evaluate(
                """() => ({
                    entriesCount: getFreeDiaryEntries().length,
                    hintHidden: document.getElementById('diary-reflection-hint').hidden,
                    hintText: document.getElementById('diary-reflection-hint').textContent
                })"""
            )
            assert after_exit["entriesCount"] == 2, "Exiting diary without writing MUST NOT save anything!"
            assert after_exit["hintHidden"] is True and after_exit["hintText"] == "", after_exit

            # Trigger afternoon prompt, edit suggested title, voluntarily save -> 3 entries, existing 2 untouched
            seed_days_relative(page, [{"offset": -i, "p": "😔 Giù"} for i in range(7)])
            page.click("#btn-mood-care-diary")
            page.fill("#input-diary-title", "Il mio pomeriggio libero")
            page.fill("#input-diary-text", "Oggi ho voluto scrivere due righe con calma.")
            page.click("#btn-diary-save")
            after_save = page.evaluate(
                """() => {
                    const entries = getFreeDiaryEntries();
                    return {
                        count: entries.length,
                        firstTitle: entries[0]?.title,
                        firstText: entries[0]?.text,
                        keptIds: entries.map(e => e.id),
                        hintHidden: document.getElementById('diary-reflection-hint').hidden
                    };
                }"""
            )
            assert after_save["count"] == 3, after_save
            assert after_save["firstTitle"] == "Il mio pomeriggio libero", after_save
            assert after_save["firstText"] == "Oggi ho voluto scrivere due righe con calma.", after_save
            assert "d_1" in after_save["keptIds"] and "d_2" in after_save["keptIds"], after_save
            assert after_save["hintHidden"] is True, after_save

            # Calling openDiary() with NO options preserves original empty behavior
            page.evaluate("() => openDiary()")
            plain_diary = page.evaluate(
                """() => ({
                    titleVal: document.getElementById('input-diary-title').value,
                    textVal: document.getElementById('input-diary-text').value,
                    hintHidden: document.getElementById('diary-reflection-hint').hidden
                })"""
            )
            assert plain_diary == {"titleVal": "", "textVal": "", "hintHidden": True}, plain_diary
            print("PASS  MC12: Diary integration (suggested editable title, hint, empty body, 0 auto-save, voluntary save, plain openDiary)")

            # =================================================================
            # MC13: 5 languages (IT/EN/ES/FR/DE), zero clinical terms, 3 themes x light/dark, 320/360/412px
            # =================================================================
            it_baseline = {}
            for lang in ("it", "en", "es", "fr", "de"):
                setup_clean_app(page, url, lang=lang)
                # Test all 4 scopes (mattino, pomeriggio, sera, general)
                lang_check = page.evaluate(
                    """async () => {
                        const scopes = ['mattino', 'pomeriggio', 'sera', 'general'];
                        const out = {};
                        for (const sc of scopes) {
                            const cp = getMoodCareCopy(sc);
                            out[sc] = cp;
                        }
                        // Also render actual morning card in DOM using canonical '😔 Giù' storage
                        const dates = [];
                        for (let i = 0; i < 7; i++) {
                            const dk = getDateKey(-i);
                            dates.push(dk);
                            localStorage.setItem('day_v3_' + dk, JSON.stringify({
                                umore_mattino: '😔 Giù', umore_pomeriggio: '', umore_sera: ''
                            }));
                        }
                        localStorage.setItem('all_dates_v3', JSON.stringify(dates.sort()));
                        await renderHome();
                        applyLanguage();
                        const card = document.getElementById('mood-care-card');
                        out._dom = {
                            visible: !card.hidden,
                            ariaLabel: card.getAttribute('aria-label') || '',
                            title: document.getElementById('mood-care-title').textContent.trim(),
                            body: document.getElementById('mood-care-body').textContent.trim(),
                            diaryBtn: document.getElementById('btn-mood-care-diary').textContent.trim(),
                            dismissBtn: document.getElementById('btn-mood-care-dismiss').textContent.trim()
                        };
                        return out;
                    }"""
                )
                assert lang_check["_dom"]["visible"] is True, (lang, lang_check["_dom"])
                if lang == "it":
                    it_baseline = lang_check
                else:
                    assert lang_check["_dom"]["ariaLabel"] != it_baseline["_dom"]["ariaLabel"], (lang, lang_check["_dom"])
                    assert lang_check["_dom"]["title"] != it_baseline["_dom"]["title"], (lang, lang_check["_dom"])
                    assert lang_check["_dom"]["body"] != it_baseline["_dom"]["body"], (lang, lang_check["_dom"])
                    assert lang_check["_dom"]["diaryBtn"] != it_baseline["_dom"]["diaryBtn"], (lang, lang_check["_dom"])
                    assert lang_check["_dom"]["dismissBtn"] != it_baseline["_dom"]["dismissBtn"], (lang, lang_check["_dom"])
                    for sc in ("mattino", "pomeriggio", "sera", "general"):
                        for field in ("title", "body", "diaryBtn", "dismissBtn", "suggestedTitle", "reflectionHint"):
                            val = lang_check[sc][field]
                            assert val and val != it_baseline[sc][field], f"Untranslated IT residual in {lang}.{sc}.{field}: {val}"

                # Clinical/medical term guard across all 4 scopes + aria-label
                all_texts = [lang_check["_dom"]["ariaLabel"]]
                for sc in ("mattino", "pomeriggio", "sera", "general"):
                    all_texts.extend(lang_check[sc].values())
                joined = "\n".join(all_texts)
                m = CLINICAL_BANNED_REGEX.search(joined)
                assert m is None, f"Banned clinical/medical term '{m.group(0)}' found in {lang} copy!"

            # P-05: Real visual themes (radice, faro, stagioni via visual_theme_id_v1) x light/dark/day/night
            # Verify actual theme rendering APIs + #home-tab-0 completely untouched + #home-tab-1 visible
            theme_matrix = [
                ("radice", "light", None, False, False, None),
                ("radice", "dark", None, False, False, None),
                ("faro", "light", "always_day", True, False, "day"),
                ("faro", "dark", "always_night", True, False, "night"),
                ("stagioni", "light", "always_day", False, True, "day"),
                ("stagioni", "dark", "always_night", False, True, "night"),
            ]
            for vtheme, appearance, sky_mode, exp_faro, exp_stag, exp_sky in theme_matrix:
                setup_clean_app(page, url, lang="it", visual_theme=vtheme, appearance=appearance, sky_mode=sky_mode)
                page.evaluate(
                    """async ({ vtheme, sky_mode }) => {
                        const dates = [];
                        for (let i = 0; i < 7; i++) {
                            const dk = getDateKey(-i);
                            dates.push(dk);
                            localStorage.setItem('day_v3_' + dk, JSON.stringify({
                                colazione: null, pranzo: null, cena: null,
                                custom: {}, habitsLog: {}, remindersDone: {},
                                umore_mattino: '😔 Giù', umore_pomeriggio: '', umore_sera: '', cosa_bella: ''
                            }));
                        }
                        localStorage.setItem('all_dates_v3', JSON.stringify(dates.sort()));
                        if (vtheme === 'faro' && window.FaroTheme && typeof window.FaroTheme.setSkyMode === 'function' && sky_mode) {
                            window.FaroTheme.setSkyMode(sky_mode);
                        }
                        if (vtheme === 'stagioni' && window.StagioniTheme && typeof window.StagioniTheme.setSkyMode === 'function' && sky_mode) {
                            window.StagioniTheme.setSkyMode(sky_mode);
                        }
                        await renderHome();
                    }""",
                    {"vtheme": vtheme, "sky_mode": sky_mode},
                )
                # For Faro and Stagioni, verify on #home-tab-0 first that card is NOT rendered on the ambient screen
                if exp_faro or exp_stag:
                    tab0_check = page.evaluate(
                        """() => {
                            switchHomeTab(0);
                            const card = document.getElementById('mood-care-card');
                            const tab0 = document.getElementById('home-tab-0');
                            return {
                                tab0Active: tab0.classList.contains('active'),
                                cardInTab0: tab0.contains(card),
                                cardHeightOnTab0: card.getBoundingClientRect().height
                            };
                        }"""
                    )
                    assert tab0_check["tab0Active"] is True, (vtheme, sky_mode, tab0_check)
                    assert tab0_check["cardInTab0"] is False, (vtheme, sky_mode, tab0_check)
                    assert tab0_check["cardHeightOnTab0"] == 0, (vtheme, sky_mode, tab0_check)

                page.evaluate("() => switchHomeTab(1)")
                theme_state = page.evaluate(
                    """() => ({
                        visualThemeAttr: document.documentElement.getAttribute('data-visual-theme'),
                        themeAttr: document.documentElement.getAttribute('data-theme'),
                        skyPhaseAttr: document.documentElement.getAttribute('data-sky-phase'),
                        faroRendered: Boolean(window.FaroTheme && typeof window.FaroTheme.isFaroRendered === 'function' && window.FaroTheme.isFaroRendered()),
                        stagRendered: Boolean(window.StagioniTheme && typeof window.StagioniTheme.isStagioniRendered === 'function' && window.StagioniTheme.isStagioniRendered()),
                        cardHeightOnTab1: document.getElementById('mood-care-card').getBoundingClientRect().height
                    })"""
                )
                st = get_card_state(page)
                assert theme_state["visualThemeAttr"] == vtheme, (vtheme, sky_mode, theme_state)
                assert theme_state["faroRendered"] is exp_faro, (vtheme, sky_mode, theme_state)
                assert theme_state["stagRendered"] is exp_stag, (vtheme, sky_mode, theme_state)
                if exp_sky is not None:
                    assert theme_state["skyPhaseAttr"] == exp_sky, (vtheme, sky_mode, theme_state)
                assert theme_state["cardHeightOnTab1"] > 0, (vtheme, sky_mode, theme_state)
                assert st["visible"] is True and st["inTab1"] is True and st["inTab0"] is False, (vtheme, sky_mode, st)

            # Responsive check across 320, 360, 412 px
            for vw, vh in ((320, 713), (360, 802), (412, 915)):
                page.set_viewport_size({"width": vw, "height": vh})
                setup_clean_app(page, url, lang="de", visual_theme="radice", appearance="dark")
                seed_days_relative(page, [{"offset": -i, "m": "😔 Giù", "s": "😔 Giù"} for i in range(7)])
                geom = page.evaluate(
                    """() => {
                        const card = document.getElementById('mood-care-card');
                        const b1 = document.getElementById('btn-mood-care-diary');
                        const b2 = document.getElementById('btn-mood-care-dismiss');
                        const rCard = card.getBoundingClientRect();
                        const r1 = b1.getBoundingClientRect();
                        const r2 = b2.getBoundingClientRect();
                        return {
                            scrollWidth: document.documentElement.scrollWidth,
                            clientWidth: document.documentElement.clientWidth,
                            cardRight: rCard.right,
                            b1Left: r1.left, b1Right: r1.right, b1Height: r1.height,
                            b2Left: r2.left, b2Right: r2.right, b2Height: r2.height
                        };
                    }"""
                )
                assert geom["scrollWidth"] <= geom["clientWidth"] + 1, (vw, geom)
                assert geom["b1Left"] >= 0 and geom["b1Right"] <= vw + 1 and geom["b1Height"] >= 36, (vw, geom)
                assert geom["b2Left"] >= 0 and geom["b2Right"] <= vw + 1 and geom["b2Height"] >= 36, (vw, geom)
            page.set_viewport_size({"width": 412, "height": 915})
            print("PASS  MC13: 5 languages (0 IT residual, 0 clinical terms), real Radice/Faro/Stagioni x day/night, #home-tab-0 untouched, 320/360/412px 0 overflow")

            # =================================================================
            # MC14: Backup export/restore + legacy v2.36/v2.37 compatibility + corrupted backup resilience
            # =================================================================
            setup_clean_app(page, url)
            page.evaluate(
                """() => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_bk', dateKey: getDateKey(0), createdAt: '19/12/2026 10:00', timestampMs: 5000, updatedAt: '', title: 'Backup diary', text: 'Safe text' }
                    ]));
                }"""
            )
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            assert get_card_state(page)["visible"] is True
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False

            # Export payload and verify moodCarePrompts included
            exported = page.evaluate("() => buildSelectedExportPayload()")
            assert "moodCarePrompts" in exported["categories"]["profile"], exported["categories"]["profile"].keys()
            assert exported["categories"]["profile"]["moodCarePrompts"]["episodes"]["mattino"]["outcome"] == "dismissed"

            # Wipe storage & re-import full backup -> handled state restored, card stays hidden, diary & days intact
            reimport = page.evaluate(
                """async (payload) => {
                    localStorage.clear();
                    localStorage.setItem('app_pin_configured_v1', 'skipped');
                    localStorage.setItem('coach_tour_seen_v1', 'true');
                    pendingImportPayload = payload;
                    await confirmPendingImport();
                    switchHomeTab(1);
                    return {
                        cardHidden: document.getElementById('mood-care-card').hidden,
                        promptsState: getMoodCarePromptsState(),
                        diaryCount: getFreeDiaryEntries().length,
                        daysCount: safeReadStorageJSON('all_dates_v3', [], Array.isArray).length
                    };
                }""",
                exported,
            )
            assert reimport["cardHidden"] is True, reimport
            assert reimport["promptsState"]["episodes"]["mattino"]["outcome"] == "dismissed", reimport
            assert reimport["diaryCount"] == 1 and reimport["daysCount"] == 7, reimport

            # Legacy v2.36/v2.37 backup WITHOUT moodCarePrompts -> imports cleanly and evaluates streak
            legacy_payload = page.evaluate(
                """(payload) => {
                    const clone = JSON.parse(JSON.stringify(payload));
                    delete clone.categories.profile.moodCarePrompts;
                    return clone;
                }""",
                exported,
            )
            legacy_res = page.evaluate(
                """async (payload) => {
                    localStorage.clear();
                    localStorage.setItem('app_pin_configured_v1', 'skipped');
                    localStorage.setItem('coach_tour_seen_v1', 'true');
                    pendingImportPayload = payload;
                    await confirmPendingImport();
                    switchHomeTab(1);
                    return {
                        cardVisible: !document.getElementById('mood-care-card').hidden,
                        cardScope: document.getElementById('mood-care-card').dataset.moodCareScope || '',
                        diaryCount: getFreeDiaryEntries().length,
                        daysCount: safeReadStorageJSON('all_dates_v3', [], Array.isArray).length
                    };
                }""",
                legacy_payload,
            )
            assert legacy_res["cardVisible"] is True and legacy_res["cardScope"] == "mattino", legacy_res
            assert legacy_res["diaryCount"] == 1 and legacy_res["daysCount"] == 7, legacy_res

            # Backup with CORRUPTED moodCarePrompts (primitive string AND invalid nested object)
            corrupt_import = page.evaluate(
                """async (payload) => {
                    const results = [];
                    for (const badVal of ["corrupted-string", [1, 2, 3], { version: 99, episodes: { mattino: { episodeKey: "invalid", outcome: "bad" } } }]) {
                        const clone = JSON.parse(JSON.stringify(payload));
                        clone.categories.profile.moodCarePrompts = badVal;
                        localStorage.clear();
                        localStorage.setItem('app_pin_configured_v1', 'skipped');
                        localStorage.setItem('coach_tour_seen_v1', 'true');
                        pendingImportPayload = clone;
                        await confirmPendingImport();
                        results.push({
                            diaryCount: getFreeDiaryEntries().length,
                            daysCount: safeReadStorageJSON('all_dates_v3', [], Array.isArray).length,
                            promptsState: getMoodCarePromptsState()
                        });
                    }
                    return results;
                }""",
                exported,
            )
            for cr in corrupt_import:
                assert cr["diaryCount"] == 1 and cr["daysCount"] == 7, cr
                assert cr["promptsState"]["episodes"]["mattino"] is None, cr
            print("PASS  MC14: Backup export/restore, legacy backup compatibility, and corrupted moodCarePrompts resilience")

            # =================================================================
            # MC15 (P-01): Double-tap & synchronous re-entry idempotency of acceptMoodCarePrompt()
            # =================================================================
            setup_clean_app(page, url)
            page.evaluate(
                """() => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_orig', dateKey: getDateKey(-1), createdAt: '18/12/2026 20:00', timestampMs: 1000, updatedAt: '', title: 'Orig', text: 'Existing entry' }
                    ]));
                }"""
            )
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            # 1. Two synchronous consecutive calls
            sync_double = page.evaluate(
                """() => {
                    const r1 = acceptMoodCarePrompt();
                    const r2 = acceptMoodCarePrompt();
                    return {
                        r1, r2,
                        diaryActive: document.getElementById('view-diary').classList.contains('active'),
                        cardHidden: document.getElementById('mood-care-card').hidden,
                        titleVal: document.getElementById('input-diary-title').value,
                        textVal: document.getElementById('input-diary-text').value,
                        hintHidden: document.getElementById('diary-reflection-hint').hidden,
                        hintText: document.getElementById('diary-reflection-hint').textContent.trim(),
                        entries: getFreeDiaryEntries()
                    };
                }"""
            )
            assert sync_double["r1"] is True and sync_double["r2"] is False, sync_double
            assert sync_double["diaryActive"] is True and sync_double["cardHidden"] is True, sync_double
            assert sync_double["titleVal"] == "Come mi sento al mattino", sync_double
            assert sync_double["textVal"] == "", sync_double
            assert sync_double["hintHidden"] is False and len(sync_double["hintText"]) > 15, sync_double
            assert len(sync_double["entries"]) == 1 and sync_double["entries"][0]["id"] == "d_orig", sync_double

            # 2. Reload after acceptance -> card stays hidden, 0 pages created
            page.reload(wait_until="networkidle")
            page.evaluate("() => switchHomeTab(1)")
            assert get_card_state(page)["visible"] is False
            assert page.evaluate("() => getFreeDiaryEntries().length") == 1

            # 3. Rapid double-tap on the actual button (#btn-mood-care-diary)
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "p": "😔 Giù"} for i in range(7)])
            page.evaluate(
                """() => {
                    const btn = document.getElementById('btn-mood-care-diary');
                    btn.click();
                    btn.click();
                }"""
            )
            rapid_tap = page.evaluate(
                """() => ({
                    diaryActive: document.getElementById('view-diary').classList.contains('active'),
                    titleVal: document.getElementById('input-diary-title').value,
                    textVal: document.getElementById('input-diary-text').value,
                    hintHidden: document.getElementById('diary-reflection-hint').hidden,
                    entriesCount: getFreeDiaryEntries().length
                })"""
            )
            assert rapid_tap["diaryActive"] is True, rapid_tap
            assert rapid_tap["titleVal"] == "Come mi sento nel pomeriggio", rapid_tap
            assert rapid_tap["textVal"] == "", rapid_tap
            assert rapid_tap["hintHidden"] is False, rapid_tap
            assert rapid_tap["entriesCount"] == 0, rapid_tap

            # 4. Idempotent even under QuotaExceededError
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "s": "😔 Giù"} for i in range(7)])
            quota_double = page.evaluate(
                """() => {
                    const origSet = Storage.prototype.setItem;
                    Storage.prototype.setItem = function() { throw new DOMException('QuotaExceededError'); };
                    try {
                        acceptMoodCarePrompt();
                        acceptMoodCarePrompt();
                        return {
                            titleVal: document.getElementById('input-diary-title').value,
                            textVal: document.getElementById('input-diary-text').value,
                            hintHidden: document.getElementById('diary-reflection-hint').hidden
                        };
                    } finally {
                        Storage.prototype.setItem = origSet;
                    }
                }"""
            )
            assert quota_double["titleVal"] == "Come mi sento la sera", quota_double
            assert quota_double["textVal"] == "" and quota_double["hintHidden"] is False, quota_double
            print("PASS  MC15 (P-01): Double-tap, synchronous re-entry, reload, and quota-error idempotency of acceptMoodCarePrompt()")

            # =================================================================
            # MC16 (P-02): Retroactivity & handled proposals — Cases A, B, C, D, E (2 & 3 slots), F + grace
            # =================================================================
            # Case A — Retroactive extension before startDate on single slot -> MUST NOT reappear
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)] + [{"offset": -7, "m": ""}])
            assert get_card_state(page)["visible"] is True
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False
            case_a = page.evaluate(
                """async () => {
                    openHistory();
                    openHistoryEditModal(getDateKey(-7));
                    selectHistoryEditMood('mattino', '😔 Giù');
                    await saveRetroactiveDayEdit();
                    return {
                        count: evaluateLowMoodPatterns(getDateKey(0)).streaks.mattino.count,
                        cardVisible: !document.getElementById('mood-care-card').hidden
                    };
                }"""
            )
            assert case_a["count"] == 8 and case_a["cardVisible"] is False, case_a

            # Case B — Retroactive positive correction of oldest day in 8-day dismissed streak -> MUST NOT reappear
            setup_clean_app(page, url)
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(8)])
            assert get_card_state(page)["visible"] is True
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False
            case_b = page.evaluate(
                """async () => {
                    openHistory();
                    openHistoryEditModal(getDateKey(-7));
                    selectHistoryEditMood('mattino', '🙂 Bene');
                    await saveRetroactiveDayEdit();
                    return {
                        count: evaluateLowMoodPatterns(getDateKey(0)).streaks.mattino.count,
                        cardVisible: !document.getElementById('mood-care-card').hidden
                    };
                }"""
            )
            assert case_b["count"] == 7 and case_b["cardVisible"] is False, case_b

            # Cases C, D, E (2-slot & 3-slot), F & intra-day grace retroactive boundary
            p2_matrix = page.evaluate(
                """() => {
                    const seedCalendar = (entries) => {
                        localStorage.clear();
                        const dates = [];
                        for (const [dk, obj] of Object.entries(entries)) {
                            dates.push(dk);
                            localStorage.setItem('day_v3_' + dk, JSON.stringify({
                                umore_mattino: obj.m || '',
                                umore_pomeriggio: obj.p || '',
                                umore_sera: obj.s || ''
                            }));
                        }
                        localStorage.setItem('all_dates_v3', JSON.stringify(dates.sort()));
                    };
                    const rangeKeys = (start, len) => {
                        const out = [];
                        let cur = start;
                        for (let i = 0; i < len; i++) {
                            out.push(cur);
                            cur = shiftDateKeyLocal(cur, 1);
                        }
                        return out;
                    };

                    // Case C: Handled on 2026-10-07, Bene on 2026-10-08, 7 new days 2026-10-09..15 -> NEW proposal!
                    const cEntries = {};
                    rangeKeys('2026-10-01', 7).forEach(dk => { cEntries[dk] = { m: '😔 Giù' }; });
                    cEntries['2026-10-08'] = { m: '🙂 Bene' };
                    rangeKeys('2026-10-09', 7).forEach(dk => { cEntries[dk] = { m: '😔 Giù' }; });
                    seedCalendar(cEntries);
                    dismissMoodCarePrompt('2026-10-07');
                    const cDay14 = resolvePendingMoodCareProposal('2026-10-14').proposal; // 6 new days -> null
                    const cDay15 = resolvePendingMoodCareProposal('2026-10-15').proposal; // 7 new days -> mattino!

                    // Case D: Missing day breaks streak & missing day after handling restarts episode after 7 new days
                    const dEntries = {};
                    rangeKeys('2026-10-01', 7).forEach(dk => { dEntries[dk] = { m: '😔 Giù' }; });
                    // 2026-10-08 intentionally MISSING!
                    rangeKeys('2026-10-09', 7).forEach(dk => { dEntries[dk] = { m: '😔 Giù' }; });
                    seedCalendar(dEntries);
                    dismissMoodCarePrompt('2026-10-07');
                    const dDay10Count = evaluateLowMoodPatterns('2026-10-10').streaks.mattino.count; // must be 2, not 9!
                    const dDay14 = resolvePendingMoodCareProposal('2026-10-14').proposal; // 6 days -> null
                    const dDay15 = resolvePendingMoodCareProposal('2026-10-15').proposal; // 7 new days -> mattino!

                    // Case E (2 slots: mattino + sera) -> repeat A (extend), B (trim), C (true break + 7 new)
                    const runGeneralCase = (slotKeys) => {
                        const mk = (val) => {
                            const o = {};
                            slotKeys.forEach(k => { o[k] = val; });
                            return o;
                        };
                        // E-A: 7 days 10-02..10-08 -> dismiss on 10-08 -> retroactively add 10-01 -> must stay null
                        const ea = {};
                        rangeKeys('2026-10-02', 7).forEach(dk => { ea[dk] = mk('😔 Giù'); });
                        seedCalendar(ea);
                        const eaInit = resolvePendingMoodCareProposal('2026-10-08').proposal;
                        dismissMoodCarePrompt('2026-10-08');
                        ea['2026-10-01'] = mk('😔 Giù');
                        localStorage.setItem('day_v3_2026-10-01', JSON.stringify({
                            umore_mattino: ea['2026-10-01'].m || '',
                            umore_pomeriggio: ea['2026-10-01'].p || '',
                            umore_sera: ea['2026-10-01'].s || ''
                        }));
                        localStorage.setItem('all_dates_v3', JSON.stringify(Object.keys(ea).sort()));
                        const eaAfter = resolvePendingMoodCareProposal('2026-10-08').proposal;

                        // E-B: 8 days 10-01..10-08 -> dismiss on 10-08 -> retroactively set 10-01 to Bene -> must stay null
                        const eb = {};
                        rangeKeys('2026-10-01', 8).forEach(dk => { eb[dk] = mk('😔 Giù'); });
                        seedCalendar(eb);
                        dismissMoodCarePrompt('2026-10-08');
                        localStorage.setItem('day_v3_2026-10-01', JSON.stringify({
                            umore_mattino: slotKeys.includes('m') ? '🙂 Bene' : '',
                            umore_pomeriggio: slotKeys.includes('p') ? '🙂 Bene' : '',
                            umore_sera: slotKeys.includes('s') ? '🙂 Bene' : ''
                        }));
                        const ebAfter = resolvePendingMoodCareProposal('2026-10-08').proposal;

                        // E-C: 7 days 10-01..10-07 -> dismiss on 10-07 -> 10-08 Bene -> 10-09..10-15 Giù -> NEW general!
                        const ec = {};
                        rangeKeys('2026-10-01', 7).forEach(dk => { ec[dk] = mk('😔 Giù'); });
                        ec['2026-10-08'] = mk('🙂 Bene');
                        rangeKeys('2026-10-09', 7).forEach(dk => { ec[dk] = mk('😔 Giù'); });
                        seedCalendar(ec);
                        dismissMoodCarePrompt('2026-10-07');
                        const ecDay14 = resolvePendingMoodCareProposal('2026-10-14').proposal;
                        const ecDay15 = resolvePendingMoodCareProposal('2026-10-15').proposal;
                        return { eaInitScope: eaInit?.scope, eaAfter, ebAfter, ecDay14, ecDay15Scope: ecDay15?.scope, ecDay15Key: ecDay15?.episodeKey };
                    };
                    const e2 = runGeneralCase(['m', 's']);
                    const e3 = runGeneralCase(['m', 'p', 's']);

                    // Case F: Independent slots — handling mattino does NOT prevent distinct pomeriggio episode
                    const fEntries = {};
                    rangeKeys('2026-10-01', 7).forEach(dk => { fEntries[dk] = { m: '😔 Giù' }; });
                    fEntries['2026-10-08'] = { m: '🙂 Bene', p: '😔 Giù' };
                    rangeKeys('2026-10-09', 6).forEach(dk => { fEntries[dk] = { p: '😔 Giù' }; });
                    seedCalendar(fEntries);
                    dismissMoodCarePrompt('2026-10-07');
                    const fPom = resolvePendingMoodCareProposal('2026-10-14').proposal;

                    // Bonus: Intra-day grace dismissed on day 8 morning, then retroactively extending day 0 -> must stay null!
                    const gEntries = {};
                    rangeKeys('2026-10-02', 7).forEach(dk => { gEntries[dk] = { s: '😔 Giù' }; });
                    seedCalendar(gEntries);
                    const gInit = resolvePendingMoodCareProposal('2026-10-09').proposal; // grace ending 10-08
                    dismissMoodCarePrompt('2026-10-09');
                    localStorage.setItem('day_v3_2026-10-01', JSON.stringify({ umore_mattino: '', umore_pomeriggio: '', umore_sera: '😔 Giù' }));
                    localStorage.setItem('all_dates_v3', JSON.stringify(['2026-10-01'].concat(Object.keys(gEntries)).sort()));
                    const gAfterExtend = resolvePendingMoodCareProposal('2026-10-09').proposal;

                    return { cDay14, cDay15, dDay10Count, dDay14, dDay15, e2, e3, fPom, gInitScope: gInit?.scope, gAfterExtend };
                }"""
            )
            assert p2_matrix["cDay14"] is None and p2_matrix["cDay15"]["scope"] == "mattino" and p2_matrix["cDay15"]["episodeKey"] == "2026-10-09", p2_matrix
            assert p2_matrix["dDay10Count"] == 2 and p2_matrix["dDay14"] is None and p2_matrix["dDay15"]["scope"] == "mattino", p2_matrix
            for label, er in (("2-slot", p2_matrix["e2"]), ("3-slot", p2_matrix["e3"])):
                assert er["eaInitScope"] == "general" and er["eaAfter"] is None, (label, er)
                assert er["ebAfter"] is None, (label, er)
                assert er["ecDay14"] is None and er["ecDay15Scope"] == "general", (label, er)
            assert p2_matrix["fPom"]["scope"] == "pomeriggio" and p2_matrix["fPom"]["episodeKey"] == "2026-10-08", p2_matrix
            assert p2_matrix["gInitScope"] == "sera" and p2_matrix["gAfterExtend"] is None, p2_matrix
            print("PASS  MC16 (P-02): Retroactive start-boundary deduplication verified for Cases A, B, C, D, E (2 & 3 slots), F, and intra-day grace")

            # =================================================================
            # MC17 (P-03): Legacy v2.36/v2.37 & null/primitive/array/malformed import over existing 2.38 handled state
            # =================================================================
            setup_clean_app(page, url)
            page.evaluate(
                """() => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_keep_p3', dateKey: getDateKey(0), createdAt: '19/12/2026 10:00', timestampMs: 9000, updatedAt: '', title: 'Diario P3', text: 'Testo intatto' }
                    ]));
                }"""
            )
            seed_days_relative(page, [{"offset": -i, "m": "😔 Giù"} for i in range(7)])
            page.click("#btn-mood-care-dismiss")
            assert get_card_state(page)["visible"] is False

            p3_results = page.evaluate(
                """async () => {
                    const baseExport = buildSelectedExportPayload();
                    const variants = [
                        { label: 'v2.36_legacy', mutate: (c) => { c.appVersion = '2.36'; delete c.categories.profile.moodCarePrompts; } },
                        { label: 'v2.37_legacy', mutate: (c) => { c.appVersion = '2.37'; delete c.categories.profile.moodCarePrompts; } },
                        { label: 'null_val',     mutate: (c) => { c.categories.profile.moodCarePrompts = null; } },
                        { label: 'string_val',   mutate: (c) => { c.categories.profile.moodCarePrompts = 'corrupted'; } },
                        { label: 'number_val',   mutate: (c) => { c.categories.profile.moodCarePrompts = 42; } },
                        { label: 'array_val',    mutate: (c) => { c.categories.profile.moodCarePrompts = ['bad']; } },
                        { label: 'malformed_obj',mutate: (c) => { c.categories.profile.moodCarePrompts = { version: 99, episodes: { mattino: { episodeKey: '2026-02-31', outcome: 'unknown' } } }; } }
                    ];
                    const out = [];
                    for (const v of variants) {
                        // First ensure local 2.38 device HAS an active dismissed prompt in localStorage BEFORE import!
                        saveMoodCarePromptsState({
                            version: 1,
                            episodes: {
                                mattino: { episodeKey: getDateKey(-6), outcome: 'dismissed', handledAtDate: getDateKey(0) },
                                pomeriggio: null, sera: null, general: null
                            }
                        });
                        const clone = JSON.parse(JSON.stringify(baseExport));
                        v.mutate(clone);
                        pendingImportPayload = clone;
                        await confirmPendingImport();
                        switchHomeTab(1);
                        out.push({
                            label: v.label,
                            promptsState: getMoodCarePromptsState(),
                            cardVisible: !document.getElementById('mood-care-card').hidden,
                            diaryCount: getFreeDiaryEntries().length,
                            diaryText: getFreeDiaryEntries()[0]?.text || '',
                            daysCount: safeReadStorageJSON('all_dates_v3', [], Array.isArray).length
                        });
                    }
                    return out;
                }"""
            )
            for item in p3_results:
                assert item["promptsState"] == {"version": 1, "episodes": {"mattino": None, "pomeriggio": None, "sera": None, "general": None}}, item
                assert item["cardVisible"] is True, f"Stale pre-restore prompt state leaked into {item['label']}!"
                assert item["diaryCount"] == 1 and item["diaryText"] == "Testo intatto", item
                assert item["daysCount"] == 7, item
            print("PASS  MC17 (P-03): Legacy v2.36/v2.37, null, string, number, array & malformed moodCarePrompts imports cleanly reset stale local state while preserving history & diary")

            # =================================================================
            # MC18 (P-04): Strict sanitization (calendar round-trip, leap years, canonical general order, strict outcomes)
            # =================================================================
            setup_clean_app(page, url)
            page.evaluate(
                """() => {
                    localStorage.setItem('free_diary_v1', JSON.stringify([
                        { id: 'd_p4', dateKey: getDateKey(0), createdAt: '19/12/2026 11:00', timestampMs: 12000, updatedAt: '', title: 'P4', text: 'Untouched' }
                    ]));
                }"""
            )
            seed_days_relative(page, [{"offset": -i, "m": "🙂 Bene"} for i in range(3)])
            p4_checks = page.evaluate(
                """() => {
                    const checks = {
                        validDate: isValidCalendarDateKey('2026-12-19'),
                        leapValid: isValidCalendarDateKey('2024-02-29'),
                        leapInvalid: isValidCalendarDateKey('2025-02-29'),
                        feb31Invalid: isValidCalendarDateKey('2026-02-31'),
                        month13Invalid: isValidCalendarDateKey('2026-13-45'),
                        apr31Invalid: isValidCalendarDateKey('2026-04-31'),
                        sanLeapSlot: sanitizeMoodCareEpisodeRecord({ episodeKey: '2024-02-29', outcome: 'dismissed', handledAtDate: '2024-03-06' }, 'mattino'),
                        sanImpossibleDate: sanitizeMoodCareEpisodeRecord({ episodeKey: '2026-02-31', outcome: 'dismissed', handledAtDate: '2026-03-01' }, 'mattino'),
                        sanBadHandledDate: sanitizeMoodCareEpisodeRecord({ episodeKey: '2026-12-01', outcome: 'dismissed', handledAtDate: '2026-13-45' }, 'mattino'),
                        sanUnknownOutcome: sanitizeMoodCareEpisodeRecord({ episodeKey: '2026-12-01', outcome: 'invented_status', handledAtDate: '2026-12-07' }, 'mattino'),
                        sanMissingOutcome: sanitizeMoodCareEpisodeRecord({ episodeKey: '2026-12-01', handledAtDate: '2026-12-07' }, 'mattino'),
                        sanCoveredOnSlot: sanitizeMoodCareEpisodeRecord({ episodeKey: '2026-12-01', outcome: 'covered_by_general', handledAtDate: '2026-12-07' }, 'sera'),
                        sanCoveredOnGeneral: sanitizeMoodCareEpisodeRecord({ episodeKey: 'mattino:2026-12-01|sera:2026-12-01', outcome: 'covered_by_general', handledAtDate: '2026-12-07' }, 'general'),
                        sanReorderedGeneral2: sanitizeMoodCareEpisodeRecord({ episodeKey: 'sera:2026-12-02|mattino:2026-12-01', outcome: 'dismissed', handledAtDate: '2026-12-08' }, 'general'),
                        sanReorderedGeneral3: sanitizeMoodCareEpisodeRecord({ episodeKey: 'sera:2026-12-03|pomeriggio:2026-12-02|mattino:2026-12-01', outcome: 'opened_diary', handledAtDate: '2026-12-09' }, 'general'),
                        sanDupGeneralSlot: sanitizeMoodCareEpisodeRecord({ episodeKey: 'mattino:2026-12-01|mattino:2026-12-02', outcome: 'dismissed', handledAtDate: '2026-12-08' }, 'general'),
                        sanImpossibleGeneralDate: sanitizeMoodCareEpisodeRecord({ episodeKey: 'mattino:2026-02-31|sera:2026-12-01', outcome: 'dismissed', handledAtDate: '2026-12-08' }, 'general'),
                        sanPartialCorruptState: sanitizeMoodCarePromptsState({
                            version: 1,
                            episodes: {
                                mattino: { episodeKey: '2026-12-01', outcome: 'dismissed', handledAtDate: '2026-12-07' },
                                pomeriggio: { episodeKey: '2026-02-31', outcome: 'dismissed', handledAtDate: '2026-12-07' },
                                sera: { episodeKey: '2026-12-01', outcome: 'unknown', handledAtDate: '2026-12-07' },
                                general: { episodeKey: 'sera:2026-12-02|mattino:2026-12-01', outcome: 'opened_diary', handledAtDate: '2026-12-08' }
                            }
                        }),
                        diaryIntact: getFreeDiaryEntries().length === 1 && getFreeDiaryEntries()[0].text === 'Untouched',
                        daysIntact: safeReadStorageJSON('all_dates_v3', [], Array.isArray).length === 3
                    };
                    return checks;
                }"""
            )
            assert p4_checks["validDate"] is True and p4_checks["leapValid"] is True, p4_checks
            assert p4_checks["leapInvalid"] is False and p4_checks["feb31Invalid"] is False, p4_checks
            assert p4_checks["month13Invalid"] is False and p4_checks["apr31Invalid"] is False, p4_checks
            assert p4_checks["sanLeapSlot"] == {"episodeKey": "2024-02-29", "outcome": "dismissed", "handledAtDate": "2024-03-06"}, p4_checks
            assert p4_checks["sanImpossibleDate"] is None, p4_checks
            assert p4_checks["sanBadHandledDate"] == {"episodeKey": "2026-12-01", "outcome": "dismissed", "handledAtDate": ""}, p4_checks
            assert p4_checks["sanUnknownOutcome"] is None and p4_checks["sanMissingOutcome"] is None, p4_checks
            assert p4_checks["sanCoveredOnSlot"] == {"episodeKey": "2026-12-01", "outcome": "covered_by_general", "handledAtDate": "2026-12-07"}, p4_checks
            assert p4_checks["sanCoveredOnGeneral"] is None, p4_checks
            assert p4_checks["sanReorderedGeneral2"] == {"episodeKey": "mattino:2026-12-01|sera:2026-12-02", "outcome": "dismissed", "handledAtDate": "2026-12-08"}, p4_checks
            assert p4_checks["sanReorderedGeneral3"] == {"episodeKey": "mattino:2026-12-01|pomeriggio:2026-12-02|sera:2026-12-03", "outcome": "opened_diary", "handledAtDate": "2026-12-09"}, p4_checks
            assert p4_checks["sanDupGeneralSlot"] is None and p4_checks["sanImpossibleGeneralDate"] is None, p4_checks
            assert p4_checks["sanPartialCorruptState"] == {
                "version": 1,
                "episodes": {
                    "mattino": {"episodeKey": "2026-12-01", "outcome": "dismissed", "handledAtDate": "2026-12-07"},
                    "pomeriggio": None,
                    "sera": None,
                    "general": {"episodeKey": "mattino:2026-12-01|sera:2026-12-02", "outcome": "opened_diary", "handledAtDate": "2026-12-08"},
                },
            }, p4_checks
            assert p4_checks["diaryIntact"] is True and p4_checks["daysIntact"] is True, p4_checks
            print("PASS  MC18 (P-04): Strict calendar-date, leap-year, canonical general-key, and strict outcome sanitization verified")

            browser.close()
    finally:
        httpd.shutdown()

    assert not errors, f"Uncaught page errors during Playwright run: {errors}"
    print("\nALL 18 PROGRESSIVE MOOD CARE E2E CHECKS PASSED (MC1-MC18, 0 JS pageerrors)")


if __name__ == "__main__":
    run_tests()

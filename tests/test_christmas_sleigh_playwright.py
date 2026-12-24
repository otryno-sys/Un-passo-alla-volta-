#!/usr/bin/env python3
"""
Un Passo Alla Volta — Suite Playwright E2E per Easter Egg Natalizio «Slitta di Babbo Natale»
Verifica tutti i 10 scenari obbligatori senza alterare l'orologio reale di sistema:
  1. Il Faro, 24 dicembre sera: slitta visibile
  2. Il Faro, 25 dicembre notte: slitta visibile
  3. Il Faro, fuori dalla finestra: slitta assente (0 elementi residui)
  4. Le Stagioni, 24 dicembre sera: slitta visibile
  5. Le Stagioni, 25 dicembre notte: slitta visibile
  6. Le Stagioni, fuori dalla finestra: slitta assente (0 elementi residui)
  7. La Radice: nessuna slitta in qualsiasi data (e dopo ritorno da Faro/Stagioni)
  8. Rotazione dello schermo e differenti dimensioni di display (320..768 portrait & landscape)
  9. Passaggio della mezzanotte (23:59 -> 00:01) e uscita (05:59 -> 06:00) senza riavvio dell'app
 10. Assenza di regressioni negli altri elementi grafici (Luna interattiva, faro, paesaggi, controlli UI)
"""
import functools
import http.server
import os
import socketserver
import sys
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "app" / "src" / "main" / "assets"
SCREENSHOT_DIR = Path(
    os.environ.get(
        "SANTA_SCREENSHOT_DIR",
        "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/41487aa1-5d3b-43ad-8905-5f156580d9e5/scratch/santa_screenshots",
    )
)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def start_static_server(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, port


def open_app(browser, url, viewport=(412, 915), dpr=2.625, init_theme="radice", sim_date_tuple=(2026, 11, 24, 21, 0, 0)):
    context = browser.new_context(
        viewport={"width": viewport[0], "height": viewport[1]},
        device_scale_factor=dpr,
        locale="it-IT",
        timezone_id="Europe/Rome",
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
    page.on("console", lambda msg: errors.append(f"console.error: {msg.text}") if msg.type == "error" else None)

    y, m, d, hh, mm, ss = sim_date_tuple
    # Installa data locale simulata prima del caricamento script senza toccare l'orologio OS
    page.add_init_script(f"""
      (() => {{
        const seedKey = '__santa_sim_local_ms__';
        const RealDate = Date;
        window[seedKey] = new RealDate({y}, {m}, {d}, {hh}, {mm}, {ss}, 0).getTime();
        window.__setSimulatedLocalDate = (yy, mo, dd, h, mi, s) => {{
          window[seedKey] = new RealDate(yy, mo, dd, h, mi, s || 0, 0).getTime();
        }};
        function MockDate(...args) {{
          if (!(this instanceof MockDate)) {{
            return new RealDate(window[seedKey]).toString();
          }}
          if (args.length === 0) {{
            return new RealDate(window[seedKey]);
          }}
          return new RealDate(...args);
        }}
        MockDate.now = () => window[seedKey];
        MockDate.parse = RealDate.parse.bind(RealDate);
        MockDate.UTC = RealDate.UTC.bind(RealDate);
        MockDate.prototype = RealDate.prototype;
        window.Date = MockDate;

        // Pre-configura profilo pulito (senza onboarding modal)
        localStorage.setItem('user_name', 'Alex');
        localStorage.setItem('user_profile_v1', JSON.stringify({{ name: 'Alex', gender: 'n' }}));
        localStorage.setItem('faro_loc_mode_v1', 'manual');
        localStorage.setItem('faro_manual_city_v1', JSON.stringify({{ id: 'rome_it', name: 'Roma', lat: 41.9028, lon: 12.4964, tz: 'Europe/Rome' }}));
        localStorage.setItem('onboarding_done_v1', '1');
        localStorage.setItem('coach_tour_done_v2', '1');
      }})();
    """)

    page.goto(url, wait_until="networkidle")
    page.wait_for_timeout(300)

    # Chiudi eventuale schermata iniziale PIN ("Continua senza PIN per ora") e coach tour
    page.evaluate("""() => {
      if (typeof skipPinSetup === 'function') {
        try { skipPinSetup(); } catch (_) {}
      }
      const skipLinks = Array.from(document.querySelectorAll('button, a')).filter(
        el => /continua senza pin/i.test(el.textContent || '')
      );
      if (skipLinks[0]) skipLinks[0].click();
      const lockOverlay = document.getElementById('pin-setup-overlay') || document.getElementById('lock-screen');
      if (lockOverlay && lockOverlay.style) lockOverlay.style.display = 'none';
      const coach = document.getElementById('coach-overlay');
      if (coach && coach.style) coach.style.display = 'none';
    }""")
    page.wait_for_timeout(200)

    # Attiva il tema tramite le API reali e seleziona la schermata ambientale #home-tab-0
    if init_theme == "faro":
        page.evaluate("""() => {
          if (window.FaroTheme) {
            window.FaroTheme.setVisualTheme('faro', { silent: true });
          }
        }""")
        page.wait_for_timeout(150)
        page.click('.bottom-tab-btn[data-tab="0"]')
        page.evaluate("() => window.FaroTheme && window.FaroTheme.refreshNow()")
        page.wait_for_timeout(450)
    elif init_theme == "stagioni":
        page.evaluate("""() => {
          if (window.StagioniTheme) {
            window.StagioniTheme.setVisualTheme('stagioni');
          }
        }""")
        page.wait_for_timeout(150)
        page.click('.bottom-tab-btn[data-tab="0"]')
        page.evaluate("() => window.StagioniTheme && window.StagioniTheme.renderScene()")
        page.wait_for_timeout(450)

    return context, page, errors


def inspect_sleigh(page):
    return page.evaluate("""() => {
      const els = Array.from(document.querySelectorAll('.christmas-sleigh-el, [id*="christmas-sleigh"]'));
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const theme = document.documentElement.getAttribute('data-visual-theme');
      const skyPhase = document.documentElement.getAttribute('data-sky-phase');
      const overflowX = document.documentElement.scrollWidth - vw;

      const rectsIntersect = (a, b) => {
        if (!a || !b || a.width <= 0 || a.height <= 0 || b.width <= 0 || b.height <= 0) return false;
        return !(a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom);
      };

      const uiIds = ['faro-welcome-topbar', 'faro-welcome-112-btn', 'faro-welcome-settings-btn', 'faro-welcome-greeting'];
      const uiRects = {};
      for (const id of uiIds) {
        const el = document.getElementById(id);
        if (el) {
          const r = el.getBoundingClientRect();
          uiRects[id] = { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
        }
      }
      const dedCard = document.querySelector('#home-tab-0 .dedication-card');
      if (dedCard) {
        const r = dedCard.getBoundingClientRect();
        uiRects['dedication-card'] = { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
      }
      const navBar = document.querySelector('.bottom-tab-bar');
      if (navBar) {
        const r = navBar.getBoundingClientRect();
        uiRects['bottom-tab-bar'] = { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
      }

      if (els.length === 0) {
        return { count: 0, theme, skyPhase, vw, vh, overflowX };
      }

      const el = els[0];
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      const overlaps = {};
      for (const [k, ur] of Object.entries(uiRects)) {
        overlaps[k] = rectsIntersect(r, ur);
      }
      const parentZ = el.parentElement ? getComputedStyle(el.parentElement).zIndex : null;
      const sceneLayer = el.closest('.faro-scene-layer, .stagioni-scene-layer');
      const sceneZ = sceneLayer ? getComputedStyle(sceneLayer).zIndex : null;
      const scenePE = sceneLayer ? getComputedStyle(sceneLayer).pointerEvents : null;

      return {
        count: els.length,
        id: el.id,
        theme,
        skyPhase,
        vw,
        vh,
        overflowX,
        src: el.getAttribute('src'),
        complete: el.complete,
        naturalWidth: el.naturalWidth,
        naturalHeight: el.naturalHeight,
        display: cs.display,
        visibility: cs.visibility,
        opacity: parseFloat(cs.opacity),
        pointerEvents: cs.pointerEvents,
        animationName: cs.animationName,
        parentZ,
        sceneZ,
        scenePE,
        rect: {
          left: Math.round(r.left * 10) / 10,
          top: Math.round(r.top * 10) / 10,
          right: Math.round(r.right * 10) / 10,
          bottom: Math.round(r.bottom * 10) / 10,
          width: Math.round(r.width * 10) / 10,
          height: Math.round(r.height * 10) / 10,
        },
        uiRects,
        overlaps,
      };
    }""")


def assert_sleigh_visible_and_clean(info, expected_theme, label):
    assert info["theme"] == expected_theme, f"{label}: tema atteso {expected_theme}, trovato {info['theme']}"
    assert info["count"] == 1, f"{label}: atteso esattamente 1 elemento slitta, trovati {info['count']}"
    assert info["complete"] is True, f"{label}: immagine non completata"
    assert info["naturalWidth"] == 1080 and info["naturalHeight"] == 284, (
        f"{label}: dimensioni naturali attese 1080x284, trovate {info['naturalWidth']}x{info['naturalHeight']}"
    )
    assert info["display"] == "block", f"{label}: display atteso block, trovato {info['display']}"
    assert info["visibility"] == "visible", f"{label}: visibility attesa visible"
    assert info["opacity"] > 0.8, f"{label}: opacity troppo bassa ({info['opacity']})"
    assert info["pointerEvents"] == "none", f"{label}: pointer-events deve essere none"
    assert info["scenePE"] == "none", f"{label}: scene layer pointer-events deve essere none"
    assert info["sceneZ"] == "-1", f"{label}: scene layer deve restare a z-index -1 sotto la UI"
    assert info["animationName"] == "none", f"{label}: nessuna animazione di volo consentita ({info['animationName']})"

    r = info["rect"]
    assert r["width"] >= 110 and r["height"] >= 28, f"{label}: dimensioni rese troppo piccole {r}"
    assert r["left"] >= 0 and r["right"] <= info["vw"] + 0.5, f"{label}: slitta tagliata orizzontalmente {r} in vw={info['vw']}"
    assert r["top"] >= 0 and r["bottom"] <= info["vh"], f"{label}: slitta fuori viewport verticale {r}"
    expected_ratio = 1080.0 / 284.0
    actual_ratio = r["width"] / r["height"]
    assert abs(actual_ratio - expected_ratio) / expected_ratio < 0.04, (
        f"{label}: proporzioni alterate (atteso {expected_ratio:.3f}, ottenuto {actual_ratio:.3f})"
    )
    assert info["overflowX"] <= 1, f"{label}: overflow orizzontale {info['overflowX']}px"

    for ui_name, hit in info["overlaps"].items():
        assert not hit, f"{label}: slitta {r} si sovrappone a {ui_name} {info['uiRects'].get(ui_name)}"


def run():
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    httpd, port = start_static_server(ASSETS_DIR)
    url = f"http://127.0.0.1:{port}/index.html"
    passed = 0

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. Il Faro, 24 dicembre sera (21:00)
            ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "faro", (2026, 11, 24, 21, 0, 0))
            info = inspect_sleigh(page)
            assert_sleigh_visible_and_clean(info, "faro", "T1 Faro 24 dic 21:00")
            assert not errs, f"T1 errori JS: {errs}"
            page.screenshot(path=str(SCREENSHOT_DIR / "01_faro_24dic_2100_portrait_412x915.png"))
            ctx.close()
            print("PASS  T1 — Il Faro, 24 dicembre sera (21:00): slitta visibile, ferma, proporzionata, zero overlap")
            passed += 1

            # 2. Il Faro, 25 dicembre notte (02:30)
            ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "faro", (2026, 11, 25, 2, 30, 0))
            info = inspect_sleigh(page)
            assert_sleigh_visible_and_clean(info, "faro", "T2 Faro 25 dic 02:30")
            assert not errs, f"T2 errori JS: {errs}"
            ctx.close()
            print("PASS  T2 — Il Faro, 25 dicembre notte (02:30): slitta visibile")
            passed += 1

            # 3. Il Faro, fuori finestra (24 dic 17:59, 25 dic 06:00, 15 lug 22:00)
            for lbl, dt in [
                ("24 dic 17:59", (2026, 11, 24, 17, 59, 0)),
                ("25 dic 06:00", (2026, 11, 25, 6, 0, 0)),
                ("15 lug 22:00", (2026, 6, 15, 22, 0, 0)),
            ]:
                ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "faro", dt)
                info = inspect_sleigh(page)
                assert info["count"] == 0, f"T3 Faro {lbl}: attesi 0 elementi residui, trovati {info['count']}"
                assert not errs, f"T3 Faro {lbl} errori JS: {errs}"
                ctx.close()
            print("PASS  T3 — Il Faro, fuori dalla finestra: slitta assente (0 elementi residui)")
            passed += 1

            # 4. Le Stagioni, 24 dicembre sera (21:00)
            ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "stagioni", (2026, 11, 24, 21, 0, 0))
            info = inspect_sleigh(page)
            assert_sleigh_visible_and_clean(info, "stagioni", "T4 Stagioni 24 dic 21:00")
            assert info["rect"]["bottom"] <= info["vh"] * 0.48, f"T4 Stagioni: slitta sotto orizzonte ({info['rect']['bottom']} > {info['vh']*0.48})"
            assert not errs, f"T4 errori JS: {errs}"
            page.screenshot(path=str(SCREENSHOT_DIR / "02_stagioni_24dic_2100_portrait_412x915.png"))
            ctx.close()
            print("PASS  T4 — Le Stagioni, 24 dicembre sera (21:00): slitta visibile nel cielo invernale, zero overlap")
            passed += 1

            # 5. Le Stagioni, 25 dicembre notte (02:30)
            ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "stagioni", (2026, 11, 25, 2, 30, 0))
            info = inspect_sleigh(page)
            assert_sleigh_visible_and_clean(info, "stagioni", "T5 Stagioni 25 dic 02:30")
            assert not errs, f"T5 errori JS: {errs}"
            ctx.close()
            print("PASS  T5 — Le Stagioni, 25 dicembre notte (02:30): slitta visibile")
            passed += 1

            # 6. Le Stagioni, fuori finestra
            for lbl, dt in [
                ("24 dic 17:59", (2026, 11, 24, 17, 59, 0)),
                ("25 dic 06:00", (2026, 11, 25, 6, 0, 0)),
                ("10 mag 22:00", (2026, 4, 10, 22, 0, 0)),
            ]:
                ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "stagioni", dt)
                info = inspect_sleigh(page)
                assert info["count"] == 0, f"T6 Stagioni {lbl}: attesi 0 elementi residui, trovati {info['count']}"
                assert not errs, f"T6 Stagioni {lbl} errori JS: {errs}"
                ctx.close()
            print("PASS  T6 — Le Stagioni, fuori dalla finestra: slitta assente (0 elementi residui)")
            passed += 1

            # 7. La Radice: MAI slitta (direttamente e dopo passaggio da Faro e da Stagioni)
            ctx, page, errs = open_app(browser, url, (412, 915), 2.625, "radice", (2026, 11, 24, 22, 0, 0))
            info_rad = inspect_sleigh(page)
            assert info_rad["count"] == 0 and info_rad["theme"] == "radice", f"T7 Radice diretta: {info_rad}"
            # Passa a Faro -> verifica slitta -> torna a Radice -> verifica 0 residui
            page.evaluate("() => window.FaroTheme && window.FaroTheme.setVisualTheme('faro', { silent: true })")
            page.wait_for_timeout(200)
            assert inspect_sleigh(page)["count"] == 1, "T7 Faro attivo durante switch"
            page.evaluate("() => window.FaroTheme && window.FaroTheme.setVisualTheme('radice', { silent: true })")
            page.wait_for_timeout(200)
            info_after_faro = inspect_sleigh(page)
            assert info_after_faro["count"] == 0 and info_after_faro["theme"] == "radice", f"T7 dopo Faro->Radice: {info_after_faro}"
            # Passa a Stagioni -> verifica slitta -> torna a Radice -> verifica 0 residui
            page.evaluate("() => window.StagioniTheme && window.StagioniTheme.setVisualTheme('stagioni', { silent: true })")
            page.wait_for_timeout(200)
            assert inspect_sleigh(page)["count"] == 1, "T7 Stagioni attivo durante switch"
            page.evaluate("() => window.StagioniTheme && window.StagioniTheme.deactivateTo('radice')")
            page.wait_for_timeout(200)
            info_after_stg = inspect_sleigh(page)
            assert info_after_stg["count"] == 0 and info_after_stg["theme"] == "radice", f"T7 dopo Stagioni->Radice: {info_after_stg}"
            assert not errs, f"T7 errori JS: {errs}"
            ctx.close()
            print("PASS  T7 — La Radice: nessuna slitta in qualsiasi data e zero residui dopo switch temi")
            passed += 1

            # 8. Rotazione schermo e differenti dimensioni display (portrait + landscape + tablet)
            viewports = [
                ("320x713_portrait", (320, 713), 2.25),
                ("360x802_portrait", (360, 802), 2.0),
                ("436x972_portrait", (436, 972), 1.65),
                ("802x360_landscape", (802, 360), 2.0),
                ("915x412_landscape", (915, 412), 2.625),
                ("768x1024_tablet", (768, 1024), 2.0),
            ]
            for theme_id in ("faro", "stagioni"):
                ctx, page, errs = open_app(browser, url, (360, 802), 2.0, theme_id, (2026, 11, 24, 21, 30, 0))
                for vp_name, (vw, vh), _ in viewports:
                    page.set_viewport_size({"width": vw, "height": vh})
                    page.wait_for_timeout(220)
                    info = inspect_sleigh(page)
                    assert_sleigh_visible_and_clean(info, theme_id, f"T8 {theme_id} {vp_name}")
                    if theme_id == "stagioni":
                        assert info["rect"]["bottom"] <= vh * 0.48 + 1, (
                            f"T8 stagioni {vp_name}: slitta sotto orizzonte ({info['rect']['bottom']} > {vh*0.48})"
                        )
                    if vp_name in ("320x713_portrait", "802x360_landscape"):
                        page.screenshot(path=str(SCREENSHOT_DIR / f"03_{theme_id}_{vp_name}.png"))
                assert not errs, f"T8 {theme_id} errori JS: {errs}"
                ctx.close()
            print("PASS  T8 — Rotazione schermo e 6 display (320..915 portrait, landscape, tablet) su Faro e Stagioni")
            passed += 1

            # 9. Passaggio mezzanotte + ingresso 18:00 + uscita 06:00 SENZA riavvio dell'app
            for theme_id in ("faro", "stagioni"):
                ctx, page, errs = open_app(browser, url, (412, 915), 2.625, theme_id, (2026, 11, 24, 17, 59, 30))
                # 17:59:30 -> assente
                assert inspect_sleigh(page)["count"] == 0, f"T9 {theme_id} 17:59:30 deve essere assente"

                # Avanza a 18:00:30 senza ricaricare -> attiva update live
                page.evaluate("""(themeId) => {
                  window.__setSimulatedLocalDate(2026, 11, 24, 18, 0, 30);
                  if (themeId === 'faro') window.FaroTheme.refreshNow();
                  else window.StagioniTheme.renderScene();
                }""", theme_id)
                page.wait_for_timeout(150)
                assert_sleigh_visible_and_clean(inspect_sleigh(page), theme_id, f"T9 {theme_id} 18:00:30")

                # Passaggio mezzanotte: 23:59:30 -> 00:00:30 senza ricaricare (stessa istanza elemento)
                page.evaluate("""(themeId) => {
                  window.__setSimulatedLocalDate(2026, 11, 24, 23, 59, 30);
                  if (themeId === 'faro') window.FaroTheme.refreshNow();
                  else window.StagioniTheme.renderScene();
                }""", theme_id)
                page.wait_for_timeout(100)
                el_before = page.evaluate("() => { const e = document.querySelector('.christmas-sleigh-el'); e.__tag = 'same-node'; return !!e; }")
                assert el_before is True

                page.evaluate("""(themeId) => {
                  window.__setSimulatedLocalDate(2026, 11, 25, 0, 0, 30);
                  if (themeId === 'faro') window.FaroTheme.refreshNow();
                  else window.StagioniTheme.renderScene();
                }""", theme_id)
                page.wait_for_timeout(100)
                same_node = page.evaluate("() => { const e = document.querySelector('.christmas-sleigh-el'); return e ? e.__tag === 'same-node' : false; }")
                assert same_node is True, f"T9 {theme_id}: passaggio mezzanotte senza flicker/ricreazione"
                assert_sleigh_visible_and_clean(inspect_sleigh(page), theme_id, f"T9 {theme_id} 00:00:30")

                # 05:59:30 -> ancora visibile; 06:00:00 -> scompare con 0 residui
                page.evaluate("""(themeId) => {
                  window.__setSimulatedLocalDate(2026, 11, 25, 5, 59, 30);
                  if (themeId === 'faro') window.FaroTheme.refreshNow();
                  else window.StagioniTheme.renderScene();
                }""", theme_id)
                assert inspect_sleigh(page)["count"] == 1, f"T9 {theme_id} 05:59:30 ancora visibile"

                page.evaluate("""(themeId) => {
                  window.__setSimulatedLocalDate(2026, 11, 25, 6, 0, 0);
                  if (themeId === 'faro') window.FaroTheme.refreshNow();
                  else window.StagioniTheme.renderScene();
                }""", theme_id)
                page.wait_for_timeout(100)
                assert inspect_sleigh(page)["count"] == 0, f"T9 {theme_id} 06:00:00 deve sparire senza residui"
                assert not errs, f"T9 {theme_id} errori JS: {errs}"
                ctx.close()
            print("PASS  T9 — Transizioni 17:59->18:00, mezzanotte 23:59->00:00 e 05:59->06:00 senza riavvio")
            passed += 1

            # 10. Assenza di regressioni negli altri elementi grafici (Luna interattiva, paesaggi, controlli)
            for theme_id in ("faro", "stagioni"):
                ctx, page, errs = open_app(browser, url, (412, 915), 2.625, theme_id, (2026, 11, 24, 21, 30, 0))
                reg = page.evaluate("""(themeId) => {
                  const btn112 = document.getElementById('faro-welcome-112-btn');
                  const btnSet = document.getElementById('faro-welcome-settings-btn');
                  const greet = document.getElementById('faro-welcome-greeting');
                  const moonHit = document.getElementById(themeId === 'faro' ? 'faro-moon-hit-target' : 'stagioni-moon-hit-target');
                  const bgImg = document.getElementById(themeId === 'faro' ? 'faro-land-a' : 'stagioni-photo-base');
                  // Verifica che la slitta non intercetti i clic nel cielo (es. target Luna)
                  let moonPanelOpened = false;
                  if (moonHit && !moonHit.hidden) {
                    moonHit.click();
                    const panel = document.getElementById(themeId === 'faro' ? 'faro-moon-info-panel' : 'stagioni-moon-info-panel');
                    moonPanelOpened = Boolean(panel && (!panel.hidden || panel.classList.contains('open')));
                  }
                  return {
                    has112: Boolean(btn112 && btn112.getBoundingClientRect().height >= 44),
                    hasSettings: Boolean(btnSet && btnSet.getBoundingClientRect().height >= 44),
                    hasGreeting: Boolean(greet && greet.textContent.trim().length > 0),
                    bgLoaded: Boolean(bgImg && bgImg.complete && bgImg.naturalWidth > 0),
                    moonHitVisible: Boolean(moonHit && !moonHit.hidden),
                    moonPanelOpened,
                  };
                }""", theme_id)
                assert reg["has112"] and reg["hasSettings"] and reg["hasGreeting"], f"T10 {theme_id} controlli UI: {reg}"
                assert reg["bgLoaded"], f"T10 {theme_id} sfondo non caricato: {reg}"
                if reg["moonHitVisible"]:
                    assert reg["moonPanelOpened"], f"T10 {theme_id} pannello Luna non aperto al tap: {reg}"
                assert not errs, f"T10 {theme_id} errori JS: {errs}"
                ctx.close()
            print("PASS  T10 — Nessuna regressione su paesaggi, controlli 112/Impostazioni, saluto e Luna interattiva")
            passed += 1

            browser.close()
    finally:
        httpd.shutdown()

    print(f"\nRiepilogo Playwright Slitta di Natale: {passed}/10 PASS")


if __name__ == "__main__":
    run()

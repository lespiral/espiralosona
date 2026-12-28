#!/usr/bin/env python3
"""Prova el bloc del butlletí dels articles amb Brevo simulat (no envia res). Ús: python3 tools/prova-butlleti.py [carpeta-de-captures]
Cal haver fet abans python3 build.py."""
import asyncio, glob, json, os, subprocess, sys, time
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
BREVO = json.loads((ROOT / "data/site.json").read_text(encoding="utf-8"))["form"]["butlleti_url"]
SLUGS = sorted(p.stem for p in (ROOT / "data/articles").glob("*.json") if (ROOT / "docs" / p.stem / "index.html").exists())
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
BASE, bad = "http://localhost:8766/", []


def check(ok, what):
    print("  bé   " if ok else "  MALAMENT", what)
    if not ok:
        bad.append(what)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome")
        for name, size in (("ordinador", {"width": 1280, "height": 900}), ("mobil", {"width": 375, "height": 812})):
            print(name)
            outside, brevo, mode = [], [], {"fail": False}

            async def route(r):
                u = r.request.url
                if urlparse(u).hostname == "localhost":
                    return await r.continue_()
                if "sibforms" in u or "brevo" in u:
                    brevo.append((r.request.method, u, r.request.post_data or ""))
                    return await (r.abort() if mode["fail"] else r.fulfill(status=200, body=""))
                outside.append(u)
                await r.abort()

            ctx = await b.new_context(viewport=size)
            await ctx.route("**/*", route)
            pg = await ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))

            async def open_(slug):
                await pg.goto(BASE + slug + "/", wait_until="load")

            async def shot(n):
                if SHOTS:
                    SHOTS.mkdir(parents=True, exist_ok=True)
                    await pg.locator(".nl__card").screenshot(path=str(SHOTS / f"{n}-{name}.png"))

            every = []
            for s in SLUGS:
                await open_(s)
                if await pg.locator("[data-butlleti]").count() != 1 or await pg.evaluate("document.documentElement.scrollWidth > innerWidth"):
                    every.append(s)
            check(not every and SLUGS, f"{len(SLUGS)} articles amb un bloc i sense scroll lateral {every}")
            check(not brevo, "cap petició a Brevo en carregar")

            await open_(SLUGS[0])
            check(await pg.evaluate("(()=>{const a=document.querySelector('.article'),n=document.querySelector('.nl'),o=document.querySelector('#h-altres');return !!(a.compareDocumentPosition(n)&4)&&(!o||!!(n.compareDocumentPosition(o)&4))})()"), "després del text i abans d'«Altres articles»")
            check(not await pg.is_checked("#nl-consent"), "casella sense marcar")
            check(await pg.locator("h1").count() == 1, "un sol H1")
            check(await pg.locator('.nl__legal a[href="../politica-de-privacitat/"]').count() == 1, "enllaç a la política")
            await shot("1-bloc")
            await pg.click(".nl__send")
            check(await pg.evaluate("document.activeElement.id") == "nl-email" and not brevo, "en blanc: focus al correu i res enviat")
            await shot("2-errors")
            await pg.fill("#nl-email", "prova@exemple.cat")
            await pg.click(".nl__send")
            check(await pg.evaluate("document.activeElement.id") == "nl-consent" and not brevo, "sense casella: no s'envia")
            mode["fail"] = True
            await pg.check("#nl-consent")
            await pg.click(".nl__send")
            await pg.wait_for_selector(".nl__status span:not([hidden])", timeout=8000)
            check(await pg.is_visible(".nl__form"), "error de xarxa: avís i el formulari continua")
            await shot("3-error-enviament")
            mode["fail"] = False
            brevo.clear()
            await open_(SLUGS[0])   # sense l'avís d'error, que afegeix un enllaç abans del botó
            await pg.fill("#nl-email", "prova@exemple.cat")
            await pg.check("#nl-consent")
            await pg.focus("#nl-consent")
            await pg.keyboard.press("Tab")
            await pg.keyboard.press("Enter")
            await pg.wait_for_selector(".nl__done:not([hidden])", timeout=8000)
            d = parse_qs(brevo[0][2], keep_blank_values=True) if brevo else {}
            check(len(brevo) == 1 and brevo[0][1] == BREVO and d.get("EMAIL") == ["prova@exemple.cat"] and sorted(d) == ["EMAIL", "OPT_IN", "email_address_check", "locale"], "amb teclat: un sol enviament, només el correu")
            check("prova@exemple.cat" in await pg.inner_text(".nl__done") and await pg.evaluate("document.activeElement.matches('.nl__done h2')"), "confirmació amb el correu i focus al títol")
            await shot("4-enviat")

            brevo.clear()
            await open_(SLUGS[0])
            await pg.fill("#nl-email", "prova@exemple.cat")
            await pg.check("#nl-consent")
            await pg.evaluate("document.querySelector('#nl-web').value='robot'")
            await pg.click(".nl__send")
            await pg.wait_for_selector(".nl__done:not([hidden])", timeout=8000)
            check(not brevo, "camp trampa ple: res va a Brevo")
            check(await pg.evaluate("localStorage.length + sessionStorage.length") == 0, "no es desa res al navegador")
            check(not errors, f"errors de JavaScript: {errors}")
            await ctx.close()
        ctx = await b.new_context(java_script_enabled=False)
        pg = await ctx.new_page()
        await pg.route("**/*", lambda r: r.continue_() if urlparse(r.request.url).hostname == "localhost" else r.abort())
        await pg.goto(BASE + SLUGS[0] + "/")
        check(await pg.is_visible(".nl__nojs a") and not await pg.is_visible(".nl__form"), "sense JavaScript: només l'enllaç")
        await b.close()


srv = subprocess.Popen([sys.executable, "-m", "http.server", "8766", "-d", str(ROOT / "docs")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
try:
    asyncio.run(main())
finally:
    srv.terminate()
print("Tot bé" if not bad else f"{len(bad)} errors")
sys.exit(1 if bad else 0)

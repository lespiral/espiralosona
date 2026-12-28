#!/usr/bin/env python3
"""Prova el formulari de contacte amb un servei simulat: no surt res d'aquest ordinador.

Ús:  python3 tools/prova-formulari.py [carpeta-de-captures]

Fa una còpia temporal del repositori, hi posa una adreça de servei falsa, genera la web i prova
/contacte-2/ en mòbil i en ordinador.
"""
import asyncio, functools, json, shutil, subprocess, sys, tempfile, threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent.parent
PORT = 8766
ENDPOINT = "https://servei-simulat.invalid/exec"
BREVO = "https://brevo-simulat.invalid/serve"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def prepara(tmp):
    repo = Path(tmp) / "repo"
    shutil.copytree(ROOT, repo, ignore=shutil.ignore_patterns(".git", "docs", "captures"))
    f = repo / "data" / "site.json"
    site = json.loads(f.read_text(encoding="utf-8"))
    site["form"].update(endpoint=ENDPOINT, butlleti_url=BREVO, visible=True)
    f.write_text(json.dumps(site, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, "build.py"], cwd=repo, check=True, stdout=subprocess.DEVNULL)
    return repo


async def main(shots, repo):
    from playwright.async_api import async_playwright
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(repo / "docs")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    fails = []

    def check(ok, what):
        print(("  bé    " if ok else "  MALAMENT ") + what)
        if not ok:
            fails.append(what)

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, w, h, mobile in [("ordinador", 1440, 900, False), ("mobil", 390, 844, True)]:
            print(name)
            sent, answer = [], {"body": {"ok": True}}
            brevo = []

            async def route(r):
                url = r.request.url
                if url == ENDPOINT:
                    sent.append(parse_qs(r.request.post_data or "", keep_blank_values=True))
                    if answer["body"] is None:
                        return await r.abort()
                    return await r.fulfill(status=200, content_type="application/json",
                                           headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(answer["body"]))
                if url == BREVO:
                    brevo.append(parse_qs(r.request.post_data or "", keep_blank_values=True))
                    return await r.fulfill(status=200, body="")
                if urlparse(url).hostname in ("localhost", "127.0.0.1"):
                    return await r.continue_()
                return await r.abort()

            ctx = await b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile)
            await ctx.route("**/*", route)
            errs = []

            async def obre():
                pg = await ctx.new_page()
                pg.on("pageerror", lambda e: errs.append(str(e)))
                await pg.goto(f"http://localhost:{PORT}/contacte-2/")
                await pg.locator("#formulari").scroll_into_view_if_needed()
                await pg.wait_for_timeout(1100)
                return pg

            async def omple(pg):
                await pg.fill("#cf-nom", "Prova")
                await pg.fill("#cf-email", "prova@exemple.cat")
                await pg.fill("#cf-telefon", "600 000 000")
                await pg.fill("#cf-missatge", "Missatge de prova")
                await pg.check("#cf-privacitat")

            async def foto(pg, fn):
                shots.mkdir(parents=True, exist_ok=True)
                await pg.locator("#formulari").screenshot(path=str(shots / f"{fn}-{name}.png"),
                                                        style=".topbar,.wa-float{display:none}")

            pg = await obre()
            await foto(pg, "1-buit")
            check(not any([await pg.is_checked(i) for i in ("#cf-privacitat", "#cf-butlleti", "#cf-novetats")]), "les tres caselles surten sense marcar")
            check(await pg.get_attribute("#cf-novetats", "required") is None, "la casella d'ofertes no és obligatòria")
            check(await pg.get_attribute("#cf-butlleti", "required") is None, "la casella del butlletí no és obligatòria")
            check(await pg.locator('label[for=cf-butlleti] a[href="../politica-de-privacitat/"]').count() == 1 and await pg.locator('label[for=cf-novetats] a[href="../politica-de-privacitat/"]').count() == 1, "les caselles opcionals enllacen la política")
            check(await pg.locator('.cform__legal a[href="../politica-de-privacitat/"]').count() == 1 and await pg.locator('label[for=cf-privacitat] a[href="../politica-de-privacitat/"]').count() == 1, "enllaços a la política de privacitat")
            await pg.screenshot(path=str(shots / f"0-pagina-{name}.png"), full_page=True,
                                style=".topbar{position:absolute}.wa-float{display:none}.js .reveal{opacity:1;transform:none;transition:none}")
            await pg.click(".cform__send")
            check(await pg.locator("[aria-invalid=true]").count() == 5, "en blanc: 5 camps marcats")
            check(await pg.evaluate("document.activeElement.id") == "cf-nom", "el focus va al primer camp erroni")
            check(not sent and not brevo, "en blanc no s'envia res")
            await foto(pg, "2-errors")
            await omple(pg)
            await pg.fill("#cf-email", "prova@exemple")
            await pg.click(".cform__send")
            check(not sent and await pg.get_attribute("#cf-email", "aria-invalid") == "true", "correu mal escrit: no s'envia")
            await pg.fill("#cf-email", "prova@exemple.cat")
            check(await pg.get_attribute("#cf-telefon", "required") is not None and "(opcional)" not in await pg.inner_text("label[for=cf-telefon]") and "Per si cal trucar-te" in await pg.inner_text("#cf-telefon-help"), "telèfon obligatori, sense «(opcional)» i amb l'ajuda")
            for tel, msg in [("", "Escriu el teu telèfon."), ("12345678", "Escriu un telèfon vàlid"), ("1234567890123456", "Escriu un telèfon vàlid"), ("600000000 tarda", "Escriu un telèfon vàlid")]:
                await pg.fill("#cf-telefon", tel)
                await pg.click(".cform__send")
                check(not sent and (await pg.inner_text("#cf-telefon-error")).startswith(msg), f"telèfon «{tel}»: no s'envia, «{msg}»")
            for tel in ["600000000", "+34 600-000-000", "(+34) 93.000.00.00", "123456789012345"]:
                await pg.fill("#cf-telefon", tel)
                check(await pg.locator("#cf-telefon-error").is_hidden(), f"telèfon «{tel}»: vàlid")
                await pg.fill("#cf-telefon", "1")
                await pg.click(".cform__send")
            await pg.fill("#cf-telefon", "600 000 000")
            await pg.uncheck("#cf-privacitat")
            await pg.click(".cform__send")
            check(not sent and "casella de privacitat" in await pg.inner_text(".cform__status"), "sense la casella: no s'envia")

            for code, start in [("limit", "Hem rebut massa"), ("quota", "Ara mateix no"), ("servidor", "Ara mateix no"), (None, "Ara mateix no")]:
                answer["body"] = {"ok": False, "error": code} if code else None
                await pg.check("#cf-privacitat")
                await pg.click(".cform__send")
                await pg.wait_for_function("document.querySelector('.cform__status').textContent && !document.querySelector('.cform__send').disabled", timeout=8000)
                ok = (await pg.inner_text(".cform__status")).startswith(start) and await pg.input_value("#cf-missatge") == "Missatge de prova"
                check(ok and await pg.locator(".cform__done").is_hidden(), f"error {code or 'sense connexió'}: avís i el text es conserva")
            await foto(pg, "3-error-servei")
            await pg.close()

            # Enviament ràpid (abans de 3 s) que va bé
            sent.clear()
            answer["body"] = {"ok": True}
            pg = await obre()
            await omple(pg)
            await pg.click(".cform__send")
            await pg.wait_for_timeout(200)
            check(await pg.inner_text(".cform__send") == "Enviant…" and await pg.is_disabled(".cform__send"), "mentre envia: botó desactivat")
            await pg.wait_for_selector(".cform__done:not([hidden])", timeout=8000)
            d = sent[0]
            check(len(sent) == 1 and d.get("web") == ["espiralosona.com"] and d.get("lang") == ["ca"] and d.get("pagina") == ["/contacte-2/"], "camps ocults web, lang i pagina")
            check(int(d["t"][0]) >= 3 and d.get("empresa") == [""], f"t={d['t'][0]} (mínim 3) i trampa buida")
            print("        camps enviats:", ", ".join(sorted(d)))
            check(await pg.locator(".cform").is_hidden() and await pg.evaluate("document.activeElement.classList.contains('cform__done')"), "èxit: substitueix el formulari i rep el focus")
            check(await pg.evaluate("localStorage.length + sessionStorage.length + document.cookie.length") == 0, "no es desa res al navegador")
            check("novetats" not in d, "sense marcar la casella d'ofertes, no s'envia")
            check(not brevo, "sense marcar el butlletí, res va a Brevo (tampoc amb errors)")
            await foto(pg, "4-enviat")
            await pg.close()

            sent.clear()
            pg = await obre()
            await omple(pg)
            await pg.check("#cf-novetats")
            await pg.click(".cform__send")
            await pg.wait_for_selector(".cform__done:not([hidden])", timeout=8000)
            check(sent[0].get("novetats") == ["1"], "amb la casella marcada s'envia novetats=1")
            check(not brevo, "només ofertes: res va a Brevo")
            await pg.close()

            sent.clear()
            pg = await obre()
            await omple(pg)
            await pg.check("#cf-butlleti")
            answer["body"] = {"ok": False, "error": "servidor"}
            await pg.click(".cform__send")
            await pg.wait_for_function("document.querySelector('.cform__status').textContent", timeout=8000)
            await pg.wait_for_timeout(300)
            check(not brevo, "butlletí marcat però el missatge falla: res va a Brevo")
            answer["body"] = {"ok": True}
            await pg.click(".cform__send")
            await pg.wait_for_selector(".cform__done:not([hidden])", timeout=8000)
            await pg.wait_for_timeout(300)
            check(len(brevo) == 1 and brevo[0].get("EMAIL") == ["prova@exemple.cat"] and sorted(brevo[0]) == ["EMAIL", "OPT_IN", "email_address_check", "locale"], f"a Brevo només hi va el correu: {brevo}")
            check("cf-butlleti" not in sent[-1] and "novetats" not in sent[-1], "el butlletí no va a l'Apps Script")
            check("confirmar l'alta" in await pg.inner_text(".cform__done"), "avís del correu de confirmació del butlletí")
            await foto(pg, "5-enviat-amb-butlleti")
            await pg.close()

            pg = await obre()
            m = await pg.evaluate("""() => ({
              lletra: Math.min(...[...document.querySelectorAll('.cform input:not([type=checkbox]):not([tabindex]), .cform textarea')].map(e => parseFloat(getComputedStyle(e).fontSize))),
              boto: document.querySelector('.cform__send').getBoundingClientRect().height,
              lateral: document.documentElement.scrollWidth > document.documentElement.clientWidth,
              h1: document.querySelectorAll('h1').length})""")
            check(m["lletra"] >= 16 and m["boto"] >= 44, f"lletra {m['lletra']} px, botó {round(m['boto'])} px")
            check(not m["lateral"], "sense scroll lateral")
            check(m["h1"] == 1, "un sol H1")
            await pg.focus("#cf-nom")
            order = []
            for _ in range(6):
                order.append(await pg.evaluate("document.activeElement.id || document.activeElement.className"))
                await pg.keyboard.press("Tab")
            check("cf-empresa" not in order and order[:5] == ["cf-nom", "cf-email", "cf-telefon", "cf-missatge", "cf-privacitat"], "amb teclat, en ordre i sense la trampa")
            check(not errs, f"errors de JavaScript: {errs}")
            await pg.close()
            await ctx.close()

            ctx = await b.new_context(viewport={"width": w, "height": h}, java_script_enabled=False)
            await ctx.route("**/*", route)
            pg = await ctx.new_page()
            await pg.goto(f"http://localhost:{PORT}/contacte-2/")
            check(await pg.locator(".cform").is_hidden() and await pg.locator(".cform-nojs").is_visible(), "sense JavaScript: correu i telèfon en lloc del formulari")
            await ctx.close()
        await b.close()
    srv.shutdown()
    print("Tot bé" if not fails else f"{len(fails)} problemes")
    return 1 if fails else 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        repo = prepara(tmp)
        out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(tmp) / "captures"
        code = asyncio.run(main(out, repo))
        r = subprocess.run([sys.executable, "tools/proves.py"], cwd=repo, capture_output=True, text=True)
        print("Totes les pàgines (tools/proves.py):", r.stdout[-900:], r.stderr[-900:])
    sys.exit(code)

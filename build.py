#!/usr/bin/env python3
"""Genera la web estàtica de L'Espiral d'Osona a la carpeta docs/.

Ús:  python3 build.py

El mateix sistema que elarasocial.com (lespiral/elarasocial): dades en JSON, plantilles Jinja i un sol full d'estils.

- data/site.json: el nom, l'adreça pública, el menú, el contacte, els centres (mapes), el peu i la pàgina d'inici.
- data/pages/<adreça>.json: una pàgina per fitxer (vegeu el README).
- data/articles/<adreça>.json: un article per fitxer → /<adreça>/ ("title", "date", "author", "image", "body").
  Un article amb una data futura no surt fins aquell dia (quan es torni a generar la web).
- Les imatges: a les dades s'escriu el camí de la imatge a la web de WordPress (p. ex. "2026/08/foto.jpg").
  Si el fitxer és a src/img/fotos/ (amb el mateix nom, foto.jpg), surt la imatge; si no, surt un requadre
  marcat «Imatge pendent» i el fitxer s'apunta a IMATGES-PENDENTS.md.

L'adreça pública i si la web ha de sortir als cercadors es configuren a data/site.json,
a "publish": {"url": ..., "index": true/false}.
"""
import json, re, shutil, sys, time, unicodedata
from pathlib import Path
from urllib.parse import urlparse
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

ROOT = Path(__file__).resolve().parent
DATA, SRC, OUT = ROOT / "data", ROOT / "src", ROOT / "docs"
IMG, FOTOS = SRC / "img", SRC / "img" / "fotos"
WP_UPLOADS = "https://gestaltmindfulness.lespiral.cat/wp-content/uploads/"

ICONS = json.loads((SRC / "icons.json").read_text(encoding="utf-8"))

# Tipus de secció que saben pintar les plantilles (src/templates/parts.html, macro «section»)
SECTION_TYPES = {"text", "cards", "list", "faq", "note", "cta", "actions", "contact", "maps", "help",
                 "quote", "steps", "video", "team", "articles", "carousel", "app", "form"}

errors = []
pending_imgs = {}     # fitxer → {"orig": ..., "pages": set()}
current_page = [""]


def icon(name, cls=None):
    if name not in ICONS:
        errors.append(f"{current_page[0]}: la icona {name!r} no és a src/icons.json")
        return ""
    vb = ICONS.get(name + "__vb", "0 0 256 256")
    c = "i" + (" " + cls if cls else "")
    return Markup(f'<svg class="{c}" viewBox="{vb}" fill="currentColor" aria-hidden="true" focusable="false">{ICONS[name]}</svg>')


def slugify(s):
    s = s.replace("l·l", "ll").replace("L·L", "LL")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def pic(path):
    """Una imatge de les dades: "2026/08/foto.jpg" (camí a WordPress) → la foto de src/img/fotos/foto.jpg si hi és,
    o un requadre «Imatge pendent» si encara no."""
    if not path:
        return None
    if isinstance(path, dict):
        path = path.get("src")
    name = path.split("/")[-1]
    local = FOTOS / name
    if local.exists():
        return {"ok": True, "src": "fotos/" + name, "name": name}
    p = pending_imgs.setdefault(name, {"orig": WP_UPLOADS + path if "/" in path else "", "pages": set()})
    p["pages"].add(current_page[0])
    return {"ok": False, "name": name, "orig": p["orig"]}


BOLD = re.compile(r"\*\*(.+?)\*\*")
KEEP = ("id", "href", "icon", "type", "band", "image", "photo", "youtube", "map", "style", "align", "layout", "list_icon", "cols")


def bold(v):
    """**text** en qualsevol text d'una secció → negreta. Recorre llistes, targetes i preguntes."""
    if isinstance(v, Markup):
        return Markup(BOLD.sub(r"<strong>\1</strong>", str(v))) if "**" in v else v
    if isinstance(v, str):
        return Markup(BOLD.sub(r"<strong>\1</strong>", str(escape(v)))) if "**" in v else v
    if isinstance(v, list):
        return [bold(x) for x in v]
    if isinstance(v, tuple):
        return tuple(bold(x) for x in v)
    if isinstance(v, dict):
        return {k: (bold(x) if k not in KEEP else x) for k, x in v.items()}
    return v


def htmlify(v):
    """Amb "html": true a la secció, els textos poden portar HTML (enllaços, negretes)."""
    if isinstance(v, str):
        return Markup(v)
    if isinstance(v, list):
        return [htmlify(x) for x in v]
    if isinstance(v, dict):
        return {k: (htmlify(x) if k not in KEEP and k not in ("button", "title") else x) for k, x in v.items()}
    return v


def prepare_sections(sections, where):
    ids = []
    # El formulari de contacte només surt si a data/site.json ("form") hi ha l'adreça del servei i el text de privacitat,
    # i "visible" no és false (serveix per amagar-lo sense esborrar res)
    form = site.get("form") or {}
    if form.get("visible") is False or not (form.get("endpoint") and form.get("privacy") and form.get("note")):
        sections = [s for s in sections or [] if s.get("type") != "form"]
    for i, s in enumerate(sections or []):
        t = s.get("type")
        if t not in SECTION_TYPES:
            errors.append(f"{where}: la secció {i + 1} té un tipus desconegut ({t!r}). Tipus possibles: {', '.join(sorted(SECTION_TYPES))}")
            continue
        s["id"] = s.get("id") or (slugify(s["title"]) if s.get("title") else f"seccio-{i + 1}")
        ids.append(s["id"])
        if s.get("html"):
            for k in ("paragraphs", "list", "after", "items", "intro", "before", "blocks"):
                if k in s:
                    s[k] = htmlify(s[k])
        if t == "faq":
            s["items"] = [(q, Markup(a), slugify(q)) for q, a in s.get("items", [])]
        for it in s.get("items", []) if t in ("cards", "team", "steps") else []:
            if isinstance(it, dict) and it.get("icon") and it["icon"] not in ICONS:
                errors.append(f"{where}: la icona {it['icon']!r} no és a src/icons.json")
        for k in list(s):
            if k not in KEEP:
                s[k] = bold(s[k])
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"{where}: seccions amb el mateix id {sorted(dup)}: posa'ls un \"id\" diferent")
    return sections or []


site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
SITE_URL = site["publish"]["url"].rstrip("/") + "/"
NOINDEX = not site["publish"].get("index", False)
BASE = urlparse(SITE_URL).path or "/"   # /espiralosona/ a GitHub Pages, / amb domini propi

home = site["home"]
home["sections"] = prepare_sections(home.get("sections"), "data/site.json (home)")
pages = []
for f in sorted((DATA / "pages").glob("*.json")):
    try:
        p = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{f.relative_to(ROOT)}: el JSON no és correcte ({e})")
        continue
    p.setdefault("slug", f.stem)
    if p["slug"] != f.stem:
        errors.append(f"{f.relative_to(ROOT)}: el camp slug ({p['slug']}) ha de ser igual que el nom del fitxer")
    p["sections"] = prepare_sections(p.get("sections"), str(f.relative_to(ROOT)))
    for k in ("kicker", "lead", "sub"):
        if p.get(k):
            p[k] = bold(p[k])
    pages.append(p)
slugs = {p["slug"] for p in pages}

# Articles: data/articles/<adreça>.json → /<adreça>/. "body": paràgrafs (text) i {"h2": ...}, {"h3": ...}, {"list": [...]},
# {"video": "<id de YouTube>", "title": "..."} o {"note": ...}. "seo_title" (opcional): el títol de la pestanya i dels cercadors (si no, "title").
# Amb "html": true, els paràgrafs poden portar enllaços. Els que tenen una data futura encara no es publiquen.
MESOS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"]


def data_llarga(iso):
    y, m, d = (int(x) for x in iso.split("-"))
    mes = MESOS[m - 1]
    return f"{d} {'d’' if mes[0] in 'ao' else 'de '}{mes} de {y}"


TODAY = time.strftime("%Y-%m-%d")
articles, n_future = [], 0
for f in sorted((DATA / "articles").glob("*.json")) if (DATA / "articles").exists() else []:
    try:
        a = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{f.relative_to(ROOT)}: el JSON no és correcte ({e})")
        continue
    a["slug"] = f.stem
    if a["slug"] in slugs:
        errors.append(f"{f.relative_to(ROOT)}: ja hi ha una pàgina amb l'adreça /{a['slug']}/")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.get("date", "")):
        errors.append(f"{f.relative_to(ROOT)}: \"date\" ha de ser AAAA-MM-DD")
        continue
    if a["date"] > TODAY:
        n_future += 1
        continue
    a["date_text"] = data_llarga(a["date"])
    texts = [b for b in a["body"] if isinstance(b, str)]
    plain = re.sub(r"<[^>]+>|\*\*", "", texts[0])
    texts += [li for b in a["body"] if isinstance(b, dict) and "list" in b for li in b["list"]]
    a["summary"] = a.get("summary") or (plain if len(plain) <= 230 else plain[:230].rsplit(" ", 1)[0] + "…")
    a["words"] = sum(len(re.sub(r"<[^>]+>", "", b).split()) for b in texts)
    conv = (lambda x: Markup(x)) if a.get("html") else bold
    conv_any = lambda v: [conv(x) for x in v] if isinstance(v, list) else conv(v)
    a["body"] = [conv(b) if isinstance(b, str) else {k: conv_any(v) for k, v in b.items()} for b in a["body"]]
    articles.append(a)
articles.sort(key=lambda a: a["date"], reverse=True)

# El menú només pot portar a pàgines que existeixen (o a l'inici, "")
for n in site.get("nav", []):
    for item in [n] + n.get("children", []):
        if item.get("slug") not in slugs | {"", json.loads((DATA / "curs-40-dies.json").read_text(encoding="utf-8"))["stories_path"]} and not item.get("href"):
            errors.append(f"data/site.json (nav): «{item.get('title')}» porta a /{item.get('slug')}/, però no hi ha la pàgina")

if errors:
    print("No s'ha generat la web. Cal arreglar:", *("- " + e for e in errors), sep="\n")
    sys.exit(1)


def cap(s):
    """La primera lletra en majúscula."""
    if not s:
        return s
    out = re.sub(r"^([¿¡«“\"'(]*)(\w)", lambda m: m.group(1) + m.group(2).upper(), str(s), count=1)
    return Markup(out) if isinstance(s, Markup) else out


def youtube_id(u):
    m = re.search(r"(?:youtu\.be/|v=|embed/|shorts/)([\w-]{11})", u or "")
    return m.group(1) if m else ""


env = Environment(loader=FileSystemLoader(SRC / "templates"), autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)
env.filters["cap"] = cap
env.filters["bold"] = bold
env.filters["ytid"] = youtube_id
env.globals.update(icon=icon, pic=pic, site=site, noindex=NOINDEX, version=str(int(time.time())), articles=articles,
                   logo=(IMG / "logo-espiral.png").exists(), favicon=(IMG / "favicon-48.png").exists())

# ── Curs gratuït de 40 dies d'Atenció Plena (sessions) i contes de Hara ─────────────────────────────
# data/curs-40-dies.json: dades comunes. data/sessions/<adreça>.json → /curs-atencio-plena-40-dies/<adreça>/
# data/contes/conte-N-….json → /contes-de-hara/<adreça>/ i data/contes/index.json → /contes-de-hara/
CURS = json.loads((DATA / "curs-40-dies.json").read_text(encoding="utf-8"))
SESS_DIR, CONTE_DIR = CURS["sessions_path"], CURS["stories_path"]


def _rl(v, root=""):
    """Els enllaços interns que comencen per «/» passen a relatius al lloc (com la resta de la web)."""
    return Markup(re.sub(r'href="/(?!/)', lambda m: f'href="{root}', str(v)))


def _svgi(v):
    """Les icones SVG en línia: sense lector de pantalla si són decoratives, i amb la classe «i»."""
    v = str(v)
    if "role=\"img\"" not in v[:200]:
        v = re.sub(r"^<svg\b", '<svg class="i" aria-hidden="true" focusable="false"', v, count=1)
    return Markup(v)


env.filters["rl"] = _rl
env.filters["svgi"] = _svgi


def _load_dir(folder, prefix):
    out = []
    for f in sorted((DATA / folder).glob(prefix + "*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            errors.append(f"{f.relative_to(ROOT)}: el JSON no és correcte ({e})")
            continue
        if d.get("slug") != f.stem:
            errors.append(f"{f.relative_to(ROOT)}: el camp slug ({d.get('slug')}) ha de ser igual que el nom del fitxer")
        out.append(d)
    out.sort(key=lambda d: d["n"])
    if [d["n"] for d in out] != list(range(1, len(out) + 1)):
        errors.append(f"data/{folder}: els números de les peces no són consecutius des de 1")
    return out


sessions = _load_dir("sessions", "sessio-")
contes = _load_dir("contes", "conte-")
contes_index = json.loads((DATA / "contes" / "index.json").read_text(encoding="utf-8"))
for _d in sessions:
    _d["path"] = f"{SESS_DIR}/{_d['slug']}"
for _d in contes:
    _d["path"] = f"{CONTE_DIR}/{_d['slug']}"
    _d["name"] = _d["player"]["title"]
for _p in (SESS_DIR, CONTE_DIR):
    if _p in slugs or _p in {a["slug"] for a in articles}:
        errors.append(f"L'adreça /{_p}/ ja és una altra pàgina de la web")
# Enllaços creuats: cada sessió porta al seu conte i cada conte a la seva sessió
for _s, _c in zip(sessions, contes):
    if f'href="/{_c["path"]}/"' not in " ".join(_s["hara"]["paragraphs"]):
        errors.append(f"{_s['slug']}: la secció de Hara no enllaça amb /{_c['path']}/")
    if _c["pair"]["href"] != f"/{_s['path']}/":
        errors.append(f"{_c['slug']}: enllaça amb {_c['pair']['href']} i hauria de ser /{_s['path']}/")
if len(sessions) != len(contes):
    errors.append(f"hi ha {len(sessions)} sessions i {len(contes)} contes")
if errors:
    print("No s'ha generat la web. Cal arreglar:", *("- " + e for e in errors), sep="\n")
    sys.exit(1)


def _ld(d):
    return Markup(json.dumps(d, ensure_ascii=False).replace("</", "<\\/"))


def _ld_pair(title, headline_name, url, desc, image, extra=None):
    art = {"@context": "https://schema.org", "@type": "Article", "headline": headline_name, "description": desc, "inLanguage": "ca",
           "mainEntityOfPage": url, "image": image, "author": {"@type": "Person", "name": CURS["author"]["name"]},
           "publisher": {"@type": "Organization", "name": site["name"], "url": SITE_URL}}
    if extra:
        art.update(extra)
    return art

PAGES = []
EXTRA_SITEMAPS = {}   # nom del fitxer → (urls, amb hreflang)
NEW_PAGES = []         # (camí, html) de les pàgines de sessions i contes, per comprovar-ne els enllaços
LANDING_SLUGS = []     # pàgines de data/landing/


# Imatges de compartir (WhatsApp i xarxes): data/compartir.json, {adreça: {"file", "alt", …}} ("" és l'inici)
COMPARTIR = json.loads((DATA / "compartir.json").read_text(encoding="utf-8"))
for _k, _v in COMPARTIR.items():
    if not (IMG / _v["file"]).exists():
        errors.append(f"data/compartir.json: /{_k}: falta la imatge src/img/{_v['file']}")


def render(template, path, slug=None, **ctx):
    ctx["compartir"] = COMPARTIR.get(path)
    current_page[0] = "/" + (path + "/" if path and not path.endswith(".html") else path)
    depth = len([p for p in path.split("/") if p])
    root = ctx.pop("root", "../" * depth)
    canonical_to = ctx.pop("canonical_to", None)   # pàgina que és còpia d'una altra: canonical a l'altra i fora del sitemap
    canonical = None if path.endswith(".html") else SITE_URL + (path + "/" if path else "")
    if canonical_to:
        canonical = SITE_URL + canonical_to
    elif canonical:
        PAGES.append(canonical)
    out = env.get_template(template).render(root=root, aroot=root, canonical=canonical, **ctx)
    dest = OUT / path / "index.html" if not path.endswith(".html") else OUT / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out, encoding="utf-8")
    return out


if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()

pending = render("home.html", "", "", section="", h=home, page_title=home.get("seo_title"), page_description=home.get("description")).count("[PENDENT]")
for p in pages:
    pending += render("page.html", p["slug"], p["slug"], section=p.get("menu") or p["slug"], page_title=p.get("seo_title") or p["title"],
                      page_description=p.get("description") or p.get("lead"), page=p).count("[PENDENT]")
art_section = next((p["slug"] for p in pages if any(s.get("type") == "articles" for s in p["sections"])), "")
for a in articles:
    pending += render("article.html", a["slug"], a["slug"], section=art_section, page_title=a.get("seo_title") or a["title"],
                      page_description=a.get("description") or a["summary"], article=a, articles_slug=art_section).count("[PENDENT]")

# Sessions del curs
_course_title = CURS["course"]["title"]
for i, s in enumerate(sessions):
    prev, nxt = (sessions[i - 1] if i else None), (sessions[i + 1] if i + 1 < len(sessions) else None)
    url = SITE_URL + s["path"] + "/"
    img = SITE_URL + "assets/img/" + s["og_image"].split("/")[-1]
    if not (IMG / s["og_image"].split("/")[-1]).exists():
        errors.append(f"{s['slug']}: falta la imatge src/img/{s['og_image']}")
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Inici", "item": SITE_URL},
        {"@type": "ListItem", "position": 2, "name": _course_title, "item": SITE_URL + CURS["course"]["slug"] + "/"},
        {"@type": "ListItem", "position": 3, "name": f"Sessió {s['n']}: {s['name']}", "item": url}]}
    html = render("sessio.html", s["path"], s["slug"], section=CURS["course"]["slug"], page_title=s["page_title"], page_description=s["description"],
                  og_title=s["og_title"], og_description=s["og_description"], s=s, curs=CURS, prev=prev, next=nxt, og_image_url=img,
                  jsonld_article=_ld(_ld_pair(None, f"Sessió {s['n']}: {s['name']}", url, s["description"], img)), jsonld_breadcrumbs=_ld(bc))
    NEW_PAGES.append((s["path"], html))
    pending += html.count("[PENDENT]")

# Contes de Hara
n_audio = n_header = 0
for i, c in enumerate(contes):
    prev, nxt = (contes[i - 1] if i else None), (contes[i + 1] if i + 1 < len(contes) else None)
    url = SITE_URL + c["path"] + "/"
    img = SITE_URL + "assets/img/" + c["og_image"]
    if not (IMG / c["og_image"]).exists():
        errors.append(f"{c['slug']}: falta la imatge src/img/{c['og_image']}")
    has_audio = (SRC / "audio" / c["player"]["audio"]).exists()
    has_header = (IMG / c["head"]["image"]).exists()
    n_audio += has_audio
    n_header += has_header
    art = _ld_pair(None, f"{c['h1']} {c['h1_em']}", url, c["description"], img)
    if has_audio:
        art["audio"] = {"@type": "AudioObject", "name": f"{c['h1']} {c['h1_em']}", "contentUrl": SITE_URL + "assets/audio/" + c["player"]["audio"], "encodingFormat": "audio/mpeg", "inLanguage": "ca"}
    bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Inici", "item": SITE_URL},
        {"@type": "ListItem", "position": 2, "name": "Els contes de Hara", "item": SITE_URL + CONTE_DIR + "/"},
        {"@type": "ListItem", "position": 3, "name": c["name"], "item": url}]}
    c["player"]["sub"], c["player"]["tip"], c["ctx"], c["chip"] = CURS["tale"]["player_sub"], CURS["tale"]["player_tip"], CURS["tale"]["ctx"], CURS["tale"]["chip"]
    html = render("conte.html", c["path"], c["slug"], section=CONTE_DIR, page_title=c["page_title"], page_description=c["description"],
                  og_title=c["og_title"], og_description=c["og_description"], c=c, curs=CURS, prev=prev, next=nxt, og_image_url=img,
                  has_audio=has_audio, has_header=has_header, session_path=sessions[i]["path"],
                  jsonld_article=_ld(art), jsonld_breadcrumbs=_ld(bc))
    NEW_PAGES.append((c["path"], html))
    pending += html.count("[PENDENT]")
_ix = contes_index
_ix_img = SITE_URL + "assets/img/" + _ix["og_image"]
if not (IMG / _ix["og_image"]).exists():
    errors.append(f"falta la imatge src/img/{_ix['og_image']}")
_coll = {"@context": "https://schema.org", "@type": "CollectionPage", "name": _ix["h1"], "description": _ix["description"], "inLanguage": "ca", "url": SITE_URL + CONTE_DIR + "/",
         "publisher": {"@type": "Organization", "name": site["name"], "url": SITE_URL},
         "hasPart": [{"@type": "Article", "name": c["h1"] + " " + c["h1_em"], "url": SITE_URL + c["path"] + "/"} for c in contes]}
html = render("contes-index.html", CONTE_DIR, CONTE_DIR, section=CONTE_DIR, page_title=_ix["page_title"], page_description=_ix["description"],
              og_title=_ix["og_title"], og_description=_ix["og_description"], ix=_ix, curs=CURS, og_image_url=_ix_img, jsonld_collection=_ld(_coll))
NEW_PAGES.append((CONTE_DIR, html))
EXTRA_SITEMAPS["sitemap-sessions.xml"] = ([(SITE_URL + s["path"] + "/", s["es_url"]) for s in sessions], True)
EXTRA_SITEMAPS["sitemap-contes.xml"] = ([(SITE_URL + CONTE_DIR + "/", None)] + [(SITE_URL + c["path"] + "/", None) for c in contes], False)
SPECIAL_URLS = {u for urls, _ in EXTRA_SITEMAPS.values() for u, _x in urls}

# Les 5 pràctiques enllaçades entre elles (dies 1 a 5): textos del bloc de navegació i adreça de cada dia
PAUSA_DIES = json.loads((DATA / "pausa-dies.json").read_text(encoding="utf-8"))
_dies_paths = {d["n"]: d["path"] for d in PAUSA_DIES["days"]}

# Pàgines «Fer una pausa» (data/landing/<adreça>.json → /<adreça>/): meditació guiada amb reproductor, infografia, conte de Hara i curs gratuït
for _f in sorted((DATA / "landing").glob("*.json")) if (DATA / "landing").exists() else []:
    try:
        _d = json.loads(_f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        errors.append(f"{_f.relative_to(ROOT)}: el JSON no és correcte ({e})")
        continue
    if _d.get("slug") != _f.stem:
        errors.append(f"{_f.relative_to(ROOT)}: el camp slug ({_d.get('slug')}) ha de ser igual que el nom del fitxer")
        continue
    _path = _d.get("path", _d["slug"])   # adreça real (pot ser dins d'una altra carpeta); el slug és només el nom del fitxer
    if _path in slugs or _path in {a["slug"] for a in articles} or _path in (SESS_DIR, CONTE_DIR):
        errors.append(f"{_f.relative_to(ROOT)}: ja hi ha una pàgina amb l'adreça /{_path}/")
        continue
    if _d.get("day") and _dies_paths.get(_d["day"]) != _path:
        errors.append(f"{_f.relative_to(ROOT)}: l'adreça ({_path}) no coincideix amb la del dia {_d['day']} a data/pausa-dies.json ({_dies_paths.get(_d['day'])})")
        continue
    _url = SITE_URL + _path + "/"
    _med, _hp = _d["meditacio"], _d["hara"]["player"]
    _has_med, _has_con = (SRC / "audio" / _med["audio"]).exists(), (SRC / "audio" / _hp["audio"]).exists()
    if not _has_med or not _has_con:
        errors.append(f"{_f.relative_to(ROOT)}: falta algun àudio a src/audio/ ({_med['audio']}, {_hp['audio']})")
    if _d.get("canonical_to") and not (_d["canonical_to"].strip("/") in {p for p, _h in NEW_PAGES}):
        errors.append(f"{_f.relative_to(ROOT)}: canonical_to ({_d['canonical_to']}) no és una pàgina existent")
    if not (IMG / _d["hara"]["image"]).exists():
        errors.append(f"{_f.relative_to(ROOT)}: falta la imatge src/img/{_d['hara']['image']}")
    _parts = [{"@type": "AudioObject", "name": f"{p['title']} ({lbl})", "contentUrl": SITE_URL + "assets/audio/" + p["audio"], "encodingFormat": "audio/mpeg",
               "duration": p["dur_iso"], "inLanguage": "ca"} for p, lbl in ((_med, "pràctica guiada"), (_hp, "conte de Hara"))]
    _page_ld = {"@context": "https://schema.org", "@type": "WebPage", "name": f"{_d['h1']} {_d['h1_em']}", "description": _d["description"], "url": _url, "inLanguage": "ca",
                "isPartOf": {"@type": "WebSite", "name": site["name"], "url": SITE_URL}, "hasPart": _parts}
    _bc = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Inici", "item": SITE_URL},
        {"@type": "ListItem", "position": 2, "name": _d["page_title"], "item": _url}]}
    if not (IMG / _d["og_image"]).exists():
        errors.append(f"{_f.relative_to(ROOT)}: falta la imatge src/img/{_d['og_image']}")
    html = render("pausa.html", _path, _path, section=_path, page_title=_d["page_title"], page_description=_d["description"],
                  og_title=_d["og_title"], og_description=_d["og_description"], og_url=_url, og_image_url=SITE_URL + "assets/img/" + _d["og_image"], share_url=_url, d=_d, dies=PAUSA_DIES, canonical_to=_d.get("canonical_to"), curs=CURS, has_meditacio=_has_med, has_conte=_has_con,
                  jsonld_page=_ld(_page_ld), jsonld_breadcrumbs=_ld(_bc))
    NEW_PAGES.append((_path, html))
    pending += html.count("[PENDENT]")
    LANDING_SLUGS.append(_path)

# Textos legals (data/legal.json): avís legal, política de privacitat i política de galetes
_legal = json.loads((DATA / "legal.json").read_text(encoding="utf-8"))
legal_pending = 0
for _slug, _p in _legal["pages"].items():
    _body = _p["html"].replace("{{root}}", "../").replace("{{updated}}", _legal["updated"]).replace("{{school}}", _legal.get("school_privacy_url", ""))
    legal_pending += _body.count("[Per confirmar")
    _body = re.sub(r"\[Per confirmar[^\]]*\]", lambda m: f'<span class="legal__pending">{m.group(0)}</span>', _body)
    render("legal.html", _slug, section="legal", page_title=_p["title"], page_description=_p["desc"], lp={"title": _p["title"], "body": Markup(_body)})
render("404.html", "404.html", page_title="Pàgina no trobada", root=BASE)

# Adreces antigues de WordPress que ja no són una pàgina: porten a la nova.
# A data/site.json, "redirects": {"adreça-antiga": "pagina/#seccio" o "https://..."} ("" és l'inici)
REDIRECT = """<!doctype html>
<html lang="ca"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<title>{title}</title><link rel="canonical" href="{to}"><meta http-equiv="refresh" content="0; url={to}">
</head><body><p>Aquesta pàgina ha canviat d'adreça: <a href="{to}">{to}</a></p></body></html>
"""
n_redirects = 0
for old, to in (site.get("redirects") or {}).items():
    old = old.strip("/")
    if old in slugs or old in {a["slug"] for a in articles}:
        errors.append(f"data/site.json (redirects): /{old}/ és una pàgina de la web; no pot portar a una altra")
        continue
    if not to.startswith("http"):
        page = to.split("#")[0].strip("/")
        if page and page not in slugs:
            errors.append(f"data/site.json (redirects): /{old}/ porta a /{page}/, que no existeix")
            continue
        to = SITE_URL + to.lstrip("/")
    dest = OUT / old / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(REDIRECT.format(title=site["name"], to=to), encoding="utf-8")
    n_redirects += 1

# Els enllaços interns de les pàgines noves han de portar a una pàgina o fitxer que existeixi
_known = {p["slug"] for p in pages} | {a["slug"] for a in articles} | {p for p, _h in NEW_PAGES} | set(LANDING_SLUGS) | set(_legal["pages"]) | {""}
_known |= set((site.get("redirects") or {}).keys())
for _path, _html in NEW_PAGES:
    _depth = len([x for x in _path.split("/") if x])
    for _h in {x.split("?")[0] for x in re.findall(r'(?:href|src)="([^"#]+)', _html)}:
        if re.match(r"(https?:|mailto:|tel:|//)", _h):
            continue
        parts = [x for x in _h.split("/") if x]
        up = 0
        while parts and parts[0] == "..":
            parts.pop(0)
            up += 1
        if up != _depth and _h.startswith("../"):
            errors.append(f"/{_path}/: enllaç amb una ruta relativa estranya: {_h}")
            continue
        target = "/".join(parts)
        if target.startswith("assets/"):
            if not (SRC / target[len("assets/"):]).exists():
                errors.append(f"/{_path}/: falta el fitxer {_h}")
        elif target.strip("/") not in _known and not target.endswith((".css", ".js")):
            errors.append(f"/{_path}/: enllaç trencat: {_h}")
if errors:
    print("No s'ha generat la web. Cal arreglar:", *("- " + e for e in errors), sep="\n")
    shutil.rmtree(OUT)
    sys.exit(1)

(OUT / "assets").mkdir(exist_ok=True)
shutil.copy(SRC / "site.css", OUT / "assets" / "site.css")
shutil.copy(SRC / "site.js", OUT / "assets" / "site.js")
if IMG.exists():
    shutil.copytree(IMG, OUT / "assets" / "img")
if (SRC / "audio").exists():
    shutil.copytree(SRC / "audio", OUT / "assets" / "audio")
if (SRC / "fonts").exists():
    shutil.copytree(SRC / "fonts", OUT / "assets" / "fonts")
(OUT / ".nojekyll").write_text("")
if NOINDEX:
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
else:
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n")
    today = time.strftime("%Y-%m-%d")
    # sitemap.xml és un índex: pàgines de la web, sessions del curs (amb hreflang ca/es) i contes de Hara
    own = [u for u in PAGES if u not in SPECIAL_URLS]
    urls = "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod></url>\n" for u in own)
    (OUT / "sitemap-pagines.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n', encoding="utf-8")
    names = ["sitemap-pagines.xml"]
    for name, (items, alt) in EXTRA_SITEMAPS.items():
        ns = ' xmlns:xhtml="http://www.w3.org/1999/xhtml"' if alt else ""
        body = ""
        for u, es in items:
            links = f'    <xhtml:link rel="alternate" hreflang="ca" href="{u}"/>\n    <xhtml:link rel="alternate" hreflang="es" href="{es}"/>\n' if es else ""
            body += f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{today}</lastmod>\n{links}  </url>\n"
        (OUT / name).write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"{ns}>\n{body}</urlset>\n', encoding="utf-8")
        names.append(name)
    idx = "".join(f"  <sitemap><loc>{SITE_URL}{n}</loc><lastmod>{today}</lastmod></sitemap>\n" for n in names)
    (OUT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{idx}</sitemapindex>\n', encoding="utf-8")
if (ROOT / "CNAME").exists():
    shutil.copy(ROOT / "CNAME", OUT / "CNAME")

# La llista d'imatges que falten, per pujar-les (amb el mateix nom) a src/img/fotos/
lines = ["# Imatges pendents", "",
         "Aquestes imatges surten com a requadre «Imatge pendent» a la web. Per posar-les, desa cada fitxer",
         "a `src/img/fotos/` amb el nom de la primera columna i torna a generar la web (`python3 build.py`).", "",
         "| Fitxer | On surt | A la web antiga |", "|---|---|---|"]
for name, p in sorted(pending_imgs.items()):
    lines.append(f"| `{name}` | {', '.join(sorted(p['pages']))} | {p['orig']} |")
(ROOT / "IMATGES-PENDENTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(f"Fet: {len(pages) + 1} pàgines; {len(sessions)} sessions i {len(contes)} contes (+ índex; {n_audio} àudios, {n_header} capçaleres); {len(articles)} articles publicats ({n_future} programats); {n_redirects} adreces antigues redirigides; {len(pending_imgs)} imatges pendents; "
      f"{pending} marques [PENDENT]; {legal_pending} «Per confirmar» als textos legals. adreça={SITE_URL} cercadors={'no' if NOINDEX else 'sí'}")

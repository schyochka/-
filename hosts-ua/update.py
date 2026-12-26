#!/usr/bin/env python3
"""Збирає hosts.txt: ліцензовані сайти, рішення PlayCity про блокування, дзеркала зі списку HaGeZi."""
import concurrent.futures as cf, datetime, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITEMAP = "https://playcity.gov.ua/sitemap-kitsoft-npa-models-act-1.xml"
HAGEZI = "https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/gambling-onlydomains.txt"
BRANDS = re.compile(
    r"parik-?24|24-?parik|favbet|fav365|gg-?bet|pari-?match|betking|cosmolot|kosmolot|cosmobet|"
    r"slotoking|sloto-king|slotor777|slots?-?city|supergra|catbet|kazik24|vbet-|beton-?casino|casino-?beton|"
    r"(1x-?bet|mel-?bet|most-?bet|pin-?up).*\.ua$|vulkan-?casino|casino-?vulkan|all-?win-?ua|topmatch|"
    r"stawki-?bet|casino-?gorilla|gorilla-?casino|championcasino|champion-?club")
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]")
SAFE = re.compile(r"(^|\.)(gov\.ua|playcity\.gov\.ua|google\.com|youtube\.com|facebook\.com|instagram\.com|"
                  r"telegram\.org|t\.me|github\.com|githubusercontent\.com|apple\.com|whatsapp\.com|viber\.com|"
                  r"cloudflare\.com|wikipedia\.org|gstatic\.com|googleapis\.com)$")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (hosts-updater)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except OSError:
            if attempt == 2:
                raise


def norm(raw):
    d = re.sub(r"^\w+://", "", raw.strip().lower()).split("/")[0].split(":")[0].strip(".,;")
    try:
        d = d.encode("idna").decode()
    except UnicodeError:
        return None
    return d if DOMAIN.fullmatch(d) and not SAFE.search(d) else None


def read(name):
    p = ROOT / name
    lines = p.read_text().splitlines() if p.exists() else []
    return {d for l in lines if l.strip() and not l.startswith("#") and (d := norm(l))}


def pdf_domains(data):
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data); f.flush()
        text = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, check=True).stdout.decode()
    # адреса — окремий пункт списку: "12. https://example.com"
    return {d for m in re.finditer(r"^\s*\d+[.)]?\s+(\S+\.\S+)\s*$", text, re.M) if (d := norm(m[1]))}


def decision(url):
    html = get(url).decode("utf-8", "replace")
    out, pdfs = set(), {p for p in re.findall(r'https://playcity\.gov\.ua/static-objects/[^"\s<>]+\.pdf', html)}
    for p in pdfs:
        out |= pdf_domains(get(p))
    return out


def main():
    seen = set((ROOT / "decisions.txt").read_text().split()) if (ROOT / "decisions.txt").exists() else set()
    mirrors, errors = read("mirrors.txt"), []
    try:
        urls = {u for u in re.findall(r"<loc>([^<]+)</loc>", get(SITEMAP).decode())
                if "/npas/" in u and re.search(r"obmezh?ennia-dostupu", u)}
    except OSError as e:
        urls = set(); errors.append(f"PlayCity: {e}")
    before = len(mirrors)
    with cf.ThreadPoolExecutor(4) as ex:
        jobs = {ex.submit(decision, u): u for u in sorted(urls - seen)}
        for j in cf.as_completed(jobs):
            try:
                got = j.result()
                print(len(got), jobs[j])
                if got:
                    mirrors |= got; seen.add(jobs[j])
                else:
                    seen.add(jobs[j])  # скан або рішення без переліку: повторно не читаємо
                    print("без тексту переліку:", jobs[j])
            except Exception as e:
                errors.append(f"{jobs[j]}: {e}")
    try:
        brand = {d for l in get(HAGEZI).decode().splitlines() if l and l[0] != "#" and BRANDS.search(l) and (d := norm(l))}
        (ROOT / "brands.txt").write_text("\n".join(sorted(brand)) + "\n")
    except OSError as e:
        brand = read("brands.txt"); errors.append(f"HaGeZi: {e}")

    (ROOT / "mirrors.txt").write_text("\n".join(sorted(mirrors)) + "\n")
    (ROOT / "decisions.txt").write_text("\n".join(sorted(seen)) + "\n")
    base = (read("base.txt") | read("extra.txt") | mirrors | brand) - read("exclude.txt")
    full = base | {"www." + d for d in base if not d.startswith("www.")}
    body = "".join(f"0.0.0.0 {d}\n" for d in sorted(full))
    out = ROOT / "hosts.txt"
    old = out.read_text().split("\n\n", 1)[-1] if out.exists() else ""
    if body != old:
        out.write_text(f"# Azartni sajty: hosts\n# Onovleno: {datetime.date.today()}\n# Domeniv: {len(full)}\n\n" + body)
    print(f"сайтів {len(base)}, рядків {len(full)}, нових дзеркал {len(mirrors) - before}, бренди {len(brand)}")
    for e in errors:
        print("ПОМИЛКА", e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

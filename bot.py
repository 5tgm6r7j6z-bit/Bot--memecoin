"""TEST SOLO SIMULATO: compra per finta 1 € di ogni nuovo token e misura come va a finire."""
import json, os, subprocess, time, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

API = "https://api.dexscreener.com"
FONTI = ("/token-profiles/latest/v1", "/token-boosts/latest/v1")
MIN_LIQUIDITA, MAX_ETA_ORE, DURATA_ORE = 8_000, 24, 48
MAX_APERTE, CROLLO, COSTO = 90, 0.5, 0.02

def get(percorso):
    req = urllib.request.Request(API + percorso, headers={"User-Agent": "bot-simulato"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def liquidita(p):
    return (p.get("liquidity") or {}).get("usd", 0)

def coppie(indirizzi):
    migliori = {}
    for i in range(0, len(indirizzi), 30):
        for p in get("/tokens/v1/solana/" + ",".join(indirizzi[i:i + 30])):
            a = p["baseToken"]["address"]
            if p.get("priceUsd") and (a not in migliori or liquidita(p) > liquidita(migliori[a])):
                migliori[a] = p
    return migliori

def punteggio(p):
    """Da 0 a 4. È un'ipotesi da verificare, non una previsione."""
    info = p.get("info") or {}
    tx = (p.get("txns") or {}).get("h1", {})
    return sum([bool(info.get("websites")) and bool(info.get("socials")),
                (p.get("volume") or {}).get("h1", 0) >= liquidita(p),
                tx.get("buys", 0) > tx.get("sells", 0) * 1.2,
                liquidita(p) >= 20_000])

def valore(multiplo):
    return multiplo * (1 - COSTO) ** 2

def aggiorna(s, ora):
    aperte = [a for a, t in s["token"].items() if not t["chiuso"]]
    prezzi = coppie(aperte)
    for a in aperte:
        t = s["token"][a]
        p = prezzi.get(a)
        if p:
            t["mancanti"] = 0
            t["ultimo"] = float(p["priceUsd"]) / t["prezzo"]
            t["massimo"] = max(t["massimo"], t["ultimo"])
        else:
            t["mancanti"] += 1
            if t["mancanti"] < 3:
                continue
            t["ultimo"] = 0
        finito = t["ultimo"] <= CROLLO or t["ultimo"] >= 20 or ora - t["inizio"] >= DURATA_ORE * 3600
        # la strategia vende la prima volta che vede x2, altrimenti quando il token si chiude
        if t["esito"] is None and (t["ultimo"] >= 2 or finito):
            t["esito"] = valore(t["ultimo"])
        t["chiuso"] = finito

def cerca(s, ora):
    liberi = MAX_APERTE - sum(not t["chiuso"] for t in s["token"].values())
    nuovi = []
    for fonte in FONTI:
        for x in get(fonte):
            a = x["tokenAddress"]
            if x.get("chainId") == "solana" and a not in s["token"] and a not in nuovi:
                nuovi.append(a)
    for a, p in coppie(nuovi).items():
        eta = (ora - p.get("pairCreatedAt", 0) / 1000) / 3600
        if liberi > 0 and a in nuovi and liquidita(p) >= MIN_LIQUIDITA and eta <= MAX_ETA_ORE:
            s["token"][a] = {"nome": p["baseToken"]["symbol"], "punti": punteggio(p), "inizio": ora,
                             "prezzo": float(p["priceUsd"]), "ultimo": 1.0, "massimo": 1.0,
                             "mancanti": 0, "esito": None, "chiuso": False}
            liberi -= 1

def riga(nome, gruppo):
    n = len(gruppo)
    if not n:
        return f"| {nome} | 0 | - | - | - | - | - |"
    x = [sum(t["massimo"] >= m for t in gruppo) for m in (2, 10, 20)]
    giu = sum(t["ultimo"] <= CROLLO for t in gruppo)
    netto = sum((t["esito"] if t["esito"] is not None else valore(t["ultimo"])) - 1 for t in gruppo)
    return f"| {nome} | {n} | {x[0]} | {x[1]} | {x[2]} | {giu} | {netto:+.2f} € |"

def riepilogo(s):
    tutti = list(s["token"].values())
    ora = datetime.now(ZoneInfo("Europe/Rome")).strftime("%d/%m alle %H:%M")
    righe = ["# Test memecoin (SOLDI FINTI)", "", f"Ultimo controllo: **{ora}**", "",
             f"1 € finto per token. Ancora aperti: {sum(not t['chiuso'] for t in tutti)}", "",
             "| Gruppo | Token | x2 | x10 | x20 | A -50% o peggio | Risultato |",
             "|---|---|---|---|---|---|---|",
             riga("Tutti", tutti),
             riga("Punti 3-4", [t for t in tutti if t["punti"] >= 3]),
             riga("Punti 0-2", [t for t in tutti if t["punti"] < 3]),
             "", "Risultato = guadagno o perdita vendendo a x2, a -50% o dopo 48 ore."]
    with open("README.md", "w") as f:
        f.write("\n".join(righe) + "\n")

def main():
    s = {}
    if os.path.exists("stato.json"):
        with open("stato.json") as f:
            s = json.load(f)
    if "token" not in s:          # lo stato della vecchia prova viene sostituito
        s = {"token": {}}
    ora = time.time()
    aggiorna(s, ora)
    cerca(s, ora)
    with open("stato.json", "w") as f:
        json.dump(s, f, indent=1)
    riepilogo(s)
    if os.getenv("GITHUB_ACTIONS"):
        subprocess.run(["git", "add", "README.md"], check=True)

if __name__ == "__main__":
    main()

"""Bot memecoin SOLO SIMULAZIONE: nessun wallet, nessuna chiave, nessun ordine reale."""
import csv, json, os, time, urllib.request
from datetime import datetime, timezone

API = "https://api.dexscreener.com"
CAPITALE, OBIETTIVO, STOP_TOTALE = 20.0, 60.0, 5.0
TAKE_PROFIT, STOP_LOSS = 3.0, 0.60          # x3 oppure -40%
COSTO_PERC, COSTO_FISSO = 0.02, 0.10        # stima per ogni acquisto o vendita
MIN_LIQUIDITA, MIN_VOLUME_1H, MIN_ETA_ORE = 30_000, 20_000, 6

def get(percorso):
    req = urllib.request.Request(API + percorso, headers={"User-Agent": "bot-simulato"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def coppie(indirizzi):
    """Per ogni token, la coppia con più liquidità."""
    migliori = {}
    for p in get("/tokens/v1/solana/" + ",".join(indirizzi[:30])):
        a = p["baseToken"]["address"]
        liq = (p.get("liquidity") or {}).get("usd", 0)
        if p.get("priceUsd") and (a not in migliori or liq > (migliori[a].get("liquidity") or {}).get("usd", 0)):
            migliori[a] = p
    return migliori

def adatto(p):
    eta = (time.time() * 1000 - p.get("pairCreatedAt", time.time() * 1000)) / 3_600_000
    vendite = p.get("txns", {}).get("h1", {}).get("sells", 0)
    return ((p.get("liquidity") or {}).get("usd", 0) >= MIN_LIQUIDITA
            and p.get("volume", {}).get("h1", 0) >= MIN_VOLUME_1H
            and eta >= MIN_ETA_ORE and vendite >= 20
            and 0 < p.get("priceChange", {}).get("h1", 0) < 100)

def registra(azione, simbolo, indirizzo, prezzo, euro):
    nuovo = not os.path.exists("operazioni.csv")
    with open("operazioni.csv", "a", newline="") as f:
        w = csv.writer(f)
        if nuovo:
            w.writerow(["data_utc", "azione", "token", "indirizzo", "prezzo_usd", "euro"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    azione, simbolo, indirizzo, prezzo, round(euro, 2)])

def vendi(s, prezzo, motivo):
    pos = s["posizione"]
    incasso = max(pos["investito"] * prezzo / pos["prezzo"] * (1 - COSTO_PERC) - COSTO_FISSO, 0)
    s["cassa"] += incasso
    s["posizione"] = None
    registra(motivo, pos["simbolo"], pos["indirizzo"], prezzo, incasso)

def ciclo(s):
    if s["fermo"]:
        return
    pos = s["posizione"]
    if pos:
        p = coppie([pos["indirizzo"]]).get(pos["indirizzo"])
        if not p:
            pos["mancanti"] += 1
            if pos["mancanti"] >= 3:
                vendi(s, 0, "PERSO_token_sparito")
        else:
            pos["mancanti"] = 0
            prezzo = float(p["priceUsd"])
            if prezzo >= pos["prezzo"] * TAKE_PROFIT:
                vendi(s, prezzo, "VENDITA_x3")
                s["fermo"] = True
            elif prezzo <= pos["prezzo"] * STOP_LOSS:
                vendi(s, prezzo, "VENDITA_stop_loss")
    if not s["posizione"] and not s["fermo"]:
        if s["cassa"] >= OBIETTIVO or s["cassa"] < STOP_TOTALE:
            s["fermo"] = True
            return
        tendenza = [t["tokenAddress"] for t in get("/token-boosts/top/v1")
                    if t.get("chainId") == "solana" and t["tokenAddress"] not in s["visti"]]
        if not tendenza:
            return
        candidati = [(a, p) for a, p in coppie(tendenza).items() if a in tendenza and adatto(p)]
        if candidati:
            a, p = max(candidati, key=lambda c: c[1]["volume"]["h1"])
            investito, prezzo = s["cassa"], float(p["priceUsd"])
            s["posizione"] = {"indirizzo": a, "simbolo": p["baseToken"]["symbol"], "mancanti": 0,
                              "prezzo": prezzo, "investito": investito * (1 - COSTO_PERC) - COSTO_FISSO}
            s["cassa"] = 0.0
            s["visti"].append(a)
            registra("ACQUISTO", p["baseToken"]["symbol"], a, prezzo, investito)

def main():
    s = {"cassa": CAPITALE, "posizione": None, "visti": [], "fermo": False}
    if os.path.exists("stato.json"):
        with open("stato.json") as f:
            s = json.load(f)
    ciclo(s)
    with open("stato.json", "w") as f:
        json.dump(s, f, indent=2)
    print(s)

if __name__ == "__main__":
    main()

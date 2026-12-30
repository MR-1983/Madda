#!/usr/bin/env python3
"""Trading simulato (soldi finti): nessun ordine parte mai da qui.

Usa la regola giornaliera momentum_long di github.com/BijectiveLabs/bitra (MIT) su BTC, ETH e SOL,
con i prezzi giornalieri di Yahoo Finance. Ogni giornata UTC chiusa viene elaborata una volta sola;
i giorni saltati vengono recuperati. Lo stato sta in stato.json.

    python3 bot.py             aggiorna e stampa la situazione
    python3 bot.py --test 2022 replay storico dall'anno indicato, senza toccare lo stato
"""
import datetime as dt
import json
import math
import os
import sys
import urllib.request

COINS = ("BTC-USD", "ETH-USD", "SOL-USD")
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stato.json")
START = 1000.0          # euro finti
RISK = 0.005            # quota del capitale persa se scatta lo stop
MAX_SHARE = 1 / 3       # tetto per moneta: niente leva
SIDE_COST = 0.00075     # commissioni, spread e slippage per lato
FUNDING = 0.0003        # costo giornaliero di mantenimento
MAX_STOP = 0.12         # uno stop piu' lontano annulla l'operazione
HOLD = 6                # giorni massimi
MAX_DRAWDOWN = 0.10     # oltre questa perdita dal massimo, niente nuovi acquisti
HORIZON, VOL_BARS, ATR_BARS = 24, 96, 14


def fetch(symbol, start):
    url = "https://query2.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d" % (
        symbol, dt.datetime.combine(start, dt.time(), dt.timezone.utc).timestamp(),
        dt.datetime.now().timestamp())
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q, today, out = res["indicators"]["quote"][0], dt.datetime.now(dt.timezone.utc).date(), {}
    for i, t in enumerate(res["timestamp"]):
        day = dt.datetime.fromtimestamp(t, dt.timezone.utc).date()
        bar = [q[k][i] for k in ("open", "high", "low", "close")]
        if day < today and None not in bar:
            out[day.isoformat()] = bar
    return out


def signal(bars):
    """(stop, target) come frazioni del prezzo, oppure None. bars: [open, high, low, close]."""
    if len(bars) < VOL_BARS + 1:
        return None
    closes = [b[3] for b in bars[-(VOL_BARS + 1):]]
    steps = [math.log(b / a) for a, b in zip(closes, closes[1:])]
    mean = sum(steps) / len(steps)
    sd = math.sqrt(sum((s - mean) ** 2 for s in steps) / (len(steps) - 1))
    if sd <= 0 or sum(steps[-HORIZON:]) / (sd * math.sqrt(HORIZON)) < 1:
        return None
    w = bars[-VOL_BARS:]
    tr = [max(b[1], a[3]) - min(b[2], a[3]) for a, b in zip(w, w[1:])]
    atr = sum(tr[:ATR_BARS]) / ATR_BARS     # media di Wilder, come nell'originale
    for x in tr[ATR_BARS:]:
        atr = (atr * (ATR_BARS - 1) + x) / ATR_BARS
    atr /= closes[-1]
    return 1.5 * atr, 3 * atr


def new_state():
    return {"cassa": START, "massimo": START, "ultimo_giorno": None, "posizioni": {}, "operazioni": []}


def equity(st, prices):
    return st["cassa"] + sum(p["quantita"] * prices.get(c, p["ingresso"]) for c, p in st["posizioni"].items())


def step(st, day, data, dates):
    """Una giornata chiusa: prima le uscite, poi gli ingressi al prezzo di chiusura."""
    prices, closed = {}, set()
    for c in COINS:
        if day not in data[c]:
            continue
        o, h, l, close = data[c][day]
        prices[c] = close
        p = st["posizioni"].get(c)
        if not p:
            continue
        p["giorni"] += 1
        st["cassa"] -= p["quantita"] * p["ingresso"] * FUNDING
        if l <= p["stop"]:
            out, why = min(o, p["stop"]), "stop"
        elif h >= p["obiettivo"]:
            out, why = max(o, p["obiettivo"]), "obiettivo"
        elif p["giorni"] >= HOLD:
            out, why = close, "tempo scaduto"
        else:
            continue
        st["cassa"] += p["quantita"] * out * (1 - SIDE_COST)
        costs = p["quantita"] * (SIDE_COST * (p["ingresso"] + out) + FUNDING * p["giorni"] * p["ingresso"])
        st["operazioni"].append({"moneta": c, "dal": p["dal"], "al": day, "ingresso": p["ingresso"],
                                 "uscita": out, "motivo": why,
                                 "risultato": round(p["quantita"] * (out - p["ingresso"]) - costs, 2)})
        del st["posizioni"][c]
        closed.add(c)
    eq = equity(st, prices)
    st["massimo"] = max(st["massimo"], eq)
    for c in COINS:
        if c not in prices or c in st["posizioni"] or eq < st["massimo"] * (1 - MAX_DRAWDOWN):
            continue
        i = dates[c][day]
        s = signal(list(data[c].values())[max(0, i - 199):i + 1])
        if not s or s[0] > MAX_STOP:
            continue
        value = min(eq * RISK / s[0], eq * MAX_SHARE, st["cassa"] / (1 + SIDE_COST))
        if value < 5:
            continue
        price = prices[c]
        st["cassa"] -= value * (1 + SIDE_COST)
        st["posizioni"][c] = {"dal": day, "ingresso": price, "quantita": value / price, "giorni": 0,
                              "stop": price * (1 - s[0]), "obiettivo": price * (1 + s[1])}
    st["ultimo_giorno"] = day
    return equity(st, prices)


def main():
    test = int(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--test" else None
    today = dt.datetime.now(dt.timezone.utc).date()
    if test:
        st, start = new_state(), dt.date(test - 1, 6, 1)
    elif os.path.exists(STATE):
        with open(STATE) as f:
            st = json.load(f)
        start = dt.date.fromisoformat(st["ultimo_giorno"]) - dt.timedelta(days=230)
    else:
        st, start = new_state(), today - dt.timedelta(days=230)
    data = {c: fetch(c, start) for c in COINS}
    # Si elabora una giornata solo quando tutte le monete la hanno.
    days = sorted(set.intersection(*(set(d) for d in data.values())))
    dates = {c: {d: i for i, d in enumerate(data[c])} for c in COINS}
    if test:
        todo = [d for d in days if d >= "%d-01-01" % test]
    elif st["ultimo_giorno"]:
        todo = [d for d in days if d > st["ultimo_giorno"]]
    else:
        todo = days[-1:]
    low, before, held = 0.0, len(st["operazioni"]), set(st["posizioni"])
    for d in todo:
        eq = step(st, d, data, dates)
        low = max(low, 1 - eq / max(st["massimo"], eq))
    last = {c: data[c][days[-1]][3] for c in COINS}
    eq = equity(st, last)
    if not test:
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=2)
        os.replace(tmp, STATE)
    print("Giornate elaborate: %d (ultima %s)" % (len(todo), st["ultimo_giorno"]))
    print("Capitale finto: %.2f EUR (%+.2f%%), operazioni chiuse: %d" % (eq, (eq / START - 1) * 100, len(st["operazioni"])))
    if test:
        print("Calo massimo: %.1f%%" % (low * 100))
        return
    for t in st["operazioni"][before:]:
        print("CHIUSA %s: %+.2f EUR (%s)" % (t["moneta"], t["risultato"], t["motivo"]))
    for c, p in st["posizioni"].items():
        print("%s %s: ingresso %.2f, ora %.2f, stop %.2f, obiettivo %.2f" % (
            "APERTA" if c not in held else "in corso", c, p["ingresso"], last[c], p["stop"], p["obiettivo"]))
    if not st["posizioni"]:
        print("Nessuna posizione: nessun segnale di acquisto.")


if __name__ == "__main__":
    main()

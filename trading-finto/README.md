# Trading finto

1000 € simulati su BTC, ETH e SOL. Nessun conto, nessuna chiave, nessun ordine reale.

- `python3 bot.py`: elabora le giornate chiuse e mostra la situazione (`stato.json`).
- `python3 bot.py --test 2022`: replay storico, senza toccare lo stato.

La regola è l'esempio `momentum_long` di [bitra](https://github.com/BijectiveLabs/bitra) (MIT, vedi
`LICENSE-bitra`), non il suo motore completo né i suoi agenti AI. Compra se il rialzo degli ultimi
24 giorni è forte; esce a stop, obiettivo o dopo 6 giorni. Rischia lo 0,5% per operazione.
I rendimenti sono calcolati sui prezzi in dollari, senza effetto del cambio.

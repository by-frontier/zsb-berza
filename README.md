# ZSB — Zlato & Srebro Berza (GitHub Pages + Automatsko ažuriranje)

## Brzo podešavanje (4 koraka)

1. Napravi novi **javni (Public)** repozitorijum na GitHub-u (npr. `zsb-berza`).
2. Raspakuj ovu ZIP arhivu i otpremi **sve fajlove** (uključujući skriveni folder `.github/`) u taj repozitorijum.
3. U repozitorijumu otvori **Settings → Pages**:
   - Source: **Deploy from a branch**
   - Branch: **main** / **(root)** → **Save**.
4. Otvori tab **Actions** u repozitorijumu i dozvoli workflow **ZSB Automatsko azuriranje cena** (možeš kliknuti **Run workflow** za prvu proveru odmah).

Nakon toga tvoja aplikacija ima trajni **HTTPS** link (za instalaciju na telefon sa push alarmima) i sama svakog dana ujutru učitava svež `podaci.json`!

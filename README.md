# SoloQ

Hudobná appka pre Windows: vyhľadáš skladbu na YouTube Music a hneď si ju pustíš, alebo ju uložíš ako MP3 aj s metadátami a coverom a počúvaš bez internetu. Každý playlist má vlastné odporúčania a dá sa poslať kamarátovi. Klikni na skladbu v prehrávači a uvidíš jej text, ktorý sa slovo po slove rozsvecuje s hudbou. Farby rozhrania sa menia podľa coveru skladby, ktorá práve hrá, a celý vzhľad si upravíš v Settings.

Bez účtu, bez reklám, bez telemetrie. Namiesto pribaleného prehliadača (Electron) používa WebView2, ktorý je súčasťou Windows 11.

> Sťahuj len hudbu, na ktorú máš oprávnenie: vlastné nahrávky, skladby so slobodnou licenciou alebo so súhlasom vlastníka práv. SoloQ používa iba bežné funkcie `yt-dlp` a neobchádza DRM, prihlásenie ani kontroly YouTube.

## Inštalácia

1. V časti **Releases** na GitHube stiahni `SoloQ-Setup.exe`.
2. Spusti ho. Inštalátor nie je digitálne podpísaný, takže Windows môže ukázať modré varovanie SmartScreen. Pokračuješ cez **Ďalšie informácie** a **Spustiť aj tak**.
3. SoloQ nájdeš v ponuke Štart a odinštaluješ ho v Nastaveniach Windows ako každý iný program. Práva správcu netreba.

Bez inštalácie: stiahni `SoloQ-…-win64.zip`, rozbaľ ho napríklad do Dokumentov a spusti `SoloQ.exe`.

Prehrávanie z YouTube funguje hneď. Na sťahovanie do MP3 treba FFmpeg; ak ho nemáš, SoloQ ho na požiadanie stiahne (39 MB).

Nové verzie si SoloQ stiahne sám a nainštaluje pri ďalšom spustení alebo po kliknutí na **Update**. Vypneš to v Settings, About.

## iPhone

SoloQ má aj samostatnú appku pre iPhone (iOS 17 a novší). Počítač na používanie nepotrebuje: sama hľadá na YouTube Music, prehráva bez sťahovania, sťahuje skladby, albumy a playlisty aj z vložených odkazov, odporúča podľa toho, čo počúvaš, a ukazuje texty v rytme skladby. Stiahnutá hudba hrá bez internetu a so zamknutou obrazovkou. Beží v nej to isté jadro ako vo Windowse.

Dlhšie sťahovanie beží, kým je appka otvorená alebo kým hrá hudba. Tiché appky na pozadí iOS po chvíli zastaví, SoloQ potom pokračuje po otvorení.

**Inštalácia z Windowsu.** V App Store nie je, preto ju do telefónu nahráš cez [Sideloadly](https://sideloadly.io):

1. V časti **Releases** stiahni `SoloQ.ipa`.
2. Nainštaluj Sideloadly, pripoj iPhone káblom a v telefóne potvrď, že počítaču dôveruješ.
3. Do Sideloadly pretiahni `SoloQ.ipa`, prihlás sa svojím Apple ID a klikni na **Start**. Pokojne si na to vytvor druhé Apple ID.
4. V iPhone povoľ **Nastavenia, Súkromie a bezpečnosť, Režim vývojára** a po reštarte v časti **Všeobecné, VPN a správa zariadenia** potvrď dôveru svojmu Apple ID.

S bezplatným Apple ID appka funguje 7 dní, potom ju treba tým istým postupom nahrať znova. Hudba v nej pri tom zostane, ak ju neodinštaluješ. Naraz môžeš mať tri takto nahrané appky.

**Hudba z počítača (nepovinné).** Ak máš SoloQ aj vo Windowse, vie si z neho appka skopírovať skladby, playlisty, covery a texty cez domácu Wi-Fi. Na počítači otvor Settings, iPhone, zapni **Copy music to an iPhone** a kód naskenuj v appke v časti Settings, **Copy music from a computer**. Keď sa Windows opýta na prístup k sieti, povoľ ho. iPhone sa zas opýta na lokálnu sieť. Čo si v telefóne zmazal alebo upravil, to kopírovanie neprepíše. Srdiečka a počty prehratí sa prenášajú oboma smermi.

## Android

Samostatná appka pre Android 8 a novší (telefóny s 64-bitovým procesorom ARM, teda takmer všetky). Vie to isté čo appka pre iPhone a počítač nepotrebuje.

**Je to testovacia verzia.** Nájdeš ju v časti **Releases** pod názvom „SoloQ for Android“:

1. V telefóne stiahni `SoloQ.apk` a otvor ho.
2. Keď sa Android opýta, povoľ prehliadaču inštaláciu neznámych aplikácií. Play Protect môže upozorniť, že vývojára nepozná.

Testovacie verzie ešte nemajú stály podpis, preto sa novšia nedá nainštalovať cez staršiu. Starú treba najprv odinštalovať, čím sa zmaže aj hudba stiahnutá v nej.

## Spustenie zo zdrojového kódu

Zo zdrojového kódu (Python 3.11 alebo novší, overené s 3.14):

```powershell
.\setup.ps1
```

```powershell
.\.venv\Scripts\pythonw.exe -m soloq
```

## Kde sú dáta

| Čo | Kde |
|---|---|
| Hudba | `Hudba\SoloQ\<interpret>\<skladba>.mp3`, zmeníš v Settings |
| Knižnica, covery, nastavenia | `%LOCALAPPDATA%\SoloQ` |

## Skratky

| Kláves | Akcia |
|---|---|
| Medzerník | Prehrať alebo pozastaviť |
| Ctrl + ← / → | Predchádzajúca alebo ďalšia skladba |
| Ctrl + ↑ / ↓ | Hlasitosť |
| M, S, R, L | Stlmiť, náhodne, opakovať, obľúbiť |
| Q, T, F | Front skladieb, text skladby, celá obrazovka |
| Ctrl + K | Vyhľadávanie |
| Ctrl + V | Otvorí skopírovaný odkaz z YouTube alebo kód playlistu od kamaráta |
| Alt + ← / → | Späť alebo dopredu |
| Ctrl + Alt + 0 | Vráti pôvodný vzhľad |

Multimediálne klávesy fungujú, aj keď je okno skryté.

## Keď sťahovanie prestane fungovať

YouTube sa často mení a `yt-dlp` treba občas aktualizovať. V SoloQ otvor Settings, Download engine, Check for updates. Appku netreba preinštalovať, stačí ju reštartovať.

## Vývoj

```
soloq/      Python: databáza, služby, HTTP API, okno
web/        Svelte: rozhranie a prehrávač
tests/      testy backendu
web/tests/  testy frontendu
ios/        Swift: appka pre iPhone, zostavuje ju GitHub (.github/workflows/ios.yml)
android/    Kotlin: appka pre Android, zostavuje ju GitHub (.github/workflows/android.yml)
docs/ARCHITECTURE.md  rozhrania medzi časťami
```

Testy:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```powershell
npm --prefix web test
```

Nové `.exe` v `dist\SoloQ` (skompiluje aj rozhranie, treba Node.js):

```powershell
.\tools\build.ps1
```

Inštalátor `dist\SoloQ-Setup.exe` (treba Inno Setup 6):

```powershell
.\tools\build.ps1 -Setup
```

## Vydanie novej verzie

```powershell
.\tools\release.ps1 1.2.0
```

Skript nastaví verziu, vytvorí commit a tag a pošle ich na GitHub. Tam sa appka otestuje, zostaví a zverejní v Releases a všetky spustené kópie si ju stiahnu. Repozitár musí byť verejný, inak ju appky kamarátov neuvidia.

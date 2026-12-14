# CykloFaktury

Offline desktopová aplikace v Pythonu pro vystavování faktur v cykloservisu.

## Funkce

- Nastavení dodavatele a firemního loga
- Rozpracované a vystavené faktury uložené jako čitelný JSON
- Položky, DPH, české formátování a automatické součty
- Číslování `YYYY-NNNN` a samostatná historie pro každou složku vystavených faktur
- PDF A4 s českou diakritikou a QR platbou SPD
- Úprava vystavených faktur s volitelným převzetím všech aktuálních údajů dodavatele z nastavení
- Tmavý vzhled aplikace inspirovaný VS Code (PDF zůstává světlé)
- Historie faktur s výběrem řádku myší nebo klávesnicí
- Otevření umístění vybraného PDF v Průzkumníku pro snadné přiložení k e-mailu
- Volba složek pro rozpracované a vystavené faktury v nastavení

## Technologie

Python 3.12+, CustomTkinter, ReportLab, qrcode, Pillow, PyInstaller a pytest.

## Verze aplikace

Verze aplikace je definována v `app/version.py` ve formátu MAJOR.MINOR.PATCH podle
Semantic Versioning. Aktuální verzi a vydavatele zobrazuje tlačítko „O aplikaci“.
Při vydání opravy zvyšujte PATCH, při zpětně kompatibilní funkci MINOR a při
nekompatibilní změně MAJOR.

## Instalace a spuštění ze zdrojového kódu

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

## Klávesové zkratky

- `Ctrl+N` - nová faktura
- `Ctrl+O` - otevřít fakturu
- `Ctrl+S` - uložit rozpracovanou fakturu

## Uživatelská data

- Konfigurace: `%APPDATA%\CykloFaktury\config.json`
- Logo firmy: kopie v `%APPDATA%\CykloFaktury\logos`
- Rozpracované faktury: `Dokumenty\CykloFaktury\Rozpracovane`
- Vystavené faktury a PDF: `Dokumenty\CykloFaktury\Vystavene`
- Registr vystavených faktur: `registry.json` ve vybrané složce vystavených faktur

Poškozená konfigurace se nepřepisuje a poškozená kopie má příponu `.corrupt`.
Při uložení nastavení se vybrané logo zkopíruje do složky aplikace, takže zůstane dostupné i po přesunutí původního obrázku.
Složky faktur lze změnit v Nastavení. Každá složka vystavených faktur má vlastní registr, historii a číselnou řadu. Při výběru složky se načte její registr, případně se vytvoří nový ze stávajících JSON faktur v této složce. Soubory se mezi složkami automaticky nepřesouvají. Pokud registr není dostupný, musí JSON a PDF každé faktury zůstat vedle sebe se stejným názvem, aby bylo možné obnovit historii. Původní složky je proto nutné zachovat a zálohovat.

Při přegenerování vystavené faktury lze zaškrtnout převzetí aktuálních údajů dodavatele. Nahradí se všechny údaje dodavatele včetně bankovního účtu, loga a plátcovství DPH; bez zaškrtnutí zůstanou původní. Změna plátcovství může změnit i výpočet částky.

## Záloha

Zálohujte složku `%APPDATA%\CykloFaktury` a složku `Dokumenty\CykloFaktury`.

## Vytvoření EXE

Spusťte na Windows:

```bat
build.bat
```

Výsledek je `dist\CykloFaktury.exe`. Build nepřepisuje uživatelská data a nevytváří je uvnitř EXE.
Je nutné ověřit spuštění EXE na Windows 10/11.

## Omezení

- Aplikace je určena pro jednoho uživatele a jeden současný proces.
- Zvláštní daňové režimy nejsou implementované.

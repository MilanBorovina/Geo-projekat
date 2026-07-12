# Monitoring recnih tokova i poplavnih zona

## Kompletna projektna dokumentacija

Verzija dokumenta: 2026-07-12

## 1. Uvod

Projekat **Monitoring recnih tokova i poplavnih zona** predstavlja kompletnu
Python GIS aplikaciju za cuvanje, pregled, analizu i kartografski prikaz
podataka povezanih sa rekama i poplavama.

Aplikacija objedinjuje:

- relacionu i prostornu bazu;
- podatke o rekama, naseljima, stanicama i vodostajima;
- podatke o infrastrukturi i poplavnim dogadjajima;
- interaktivne GIS mape;
- vektorske i rasterske podatke;
- prostorne analize;
- Random Forest klasifikaciju poplavljenih piksela;
- pretvaranje raster rezultata u poplavne poligone;
- cuvanje i izmenu rezultata u PostGIS bazi;
- Streamlit korisnicki interfejs.

Osnovna vrednost projekta je integracija. Podatak moze da udje iz baze,
vektorskog fajla, GeoTIFF rastera ili javnog izvora, da bude proveren i
obradjen, a zatim prikazan u tabeli ili na interaktivnoj mapi.

## 2. Ciljevi projekta

Glavni ciljevi su:

1. organizovati podatke o recnim tokovima u povezanu bazu;
2. omoguciti bezbedno dodavanje, citanje, izmenu i brisanje;
3. povezati podatke SQL JOIN i prostornim upitima;
4. prikazati objekte na interaktivnoj mapi;
5. podrzati SHP, GeoJSON, GeoPackage i GeoTIFF;
6. izvrsavati buffer, clip, intersection i druge GIS analize;
7. klasifikovati poplavljene povrsine iz rastera;
8. pretvoriti poplavljene piksele u PostGIS poligone;
9. korisniku ponuditi sve funkcije kroz web interfejs;
10. jasno razdvojiti sinteticke, zvanicne i benchmark podatke.

## 3. Korisnici

Aplikacija je akademski prototip namenjen GIS analiticarima, studentima,
istrazivacima, vodoprivrednim i opstinskim sluzbama i donosiocima odluka.

Dashboard je pogodan za brz pregled, CRUD za operatere, GIS i prostorne
analize za analiticare, a ML stranica za korisnike koji rade sa satelitskim
podacima.

Projekat nije sertifikovan operativni sistem za upozoravanje stanovnistva.

## 4. Arhitektura

```mermaid
flowchart LR
    A[RHMZ / CEMS / Geofabrik / GeoTIFF / korisnik] --> B[Python obrada]
    B --> C[pandas / GeoPandas / Rasterio / Shapely]
    C --> D[PostgreSQL + PostGIS]
    C --> E[Random Forest ML]
    E --> F[Classified i probability raster]
    F --> G[Vektorizacija]
    G --> D
    D --> H[Streamlit + Folium]
    C --> H
```

Sistem je podeljen na:

- podatkovni sloj: PostgreSQL/PostGIS i lokalni GIS fajlovi;
- aplikacioni sloj: Python moduli u `src/`;
- komandni sloj: skripte u `scripts/`;
- prezentacioni sloj: `app.py` i `pages/`;
- sloj kvaliteta: pytest testovi i dokumentacija.

## 5. Tehnologije

### Python

Glavni jezik projekta. Povezuje bazu, GIS obradu, rastere, ML i web interfejs.
Kod je organizovan u manje module sa jasno podeljenim odgovornostima.

### PostgreSQL

Relaciona baza koja cuva strukturirane podatke u povezanim tabelama. Obezbedjuje
tipove, ogranicenja, transakcije, kljuceve, indekse i SQL upite.

### PostGIS

Prosirenje PostgreSQL-a koje dodaje Point, LineString i MultiPolygon tipove,
prostorne funkcije i GIST indekse.

### Docker i Docker Compose

PostGIS se pokrece u izolovanom kontejneru. Compose definise image, port,
volume, `.env` parametre i healthcheck.

### psycopg2

Python drajver za PostgreSQL. Koristi se za konekcije, transakcije,
parametrizovani SQL, CRUD, setup baze i PostGIS uvoz.

### python-dotenv

Ucitava lokalne parametre baze iz `.env` fajla. Tajne se ne upisuju u kod niti
se salju u Git.

### pandas

Koristi DataFrame za SQL rezultate, tabele, filtere, sortiranje, statistiku,
Dashboard i CSV izvoz.

### GeoPandas

Prosiruje pandas geometrijom i CRS-om. Cita vektorske fajlove i PostGIS,
reprojektuje slojeve, izvrsava spatial join i overlay i cuva GeoJSON.

### Shapely

Obradjuje pojedinacne geometrije, validaciju, popravku, buffer, union, WKT i
MultiPolygon konverziju.

### Rasterio

Cita i pise GeoTIFF, metadata, CRS, transform, kanale i NoData. Koristi se za
preview, reprojekciju, clip, prozorsko citanje, predikciju i vektorizaciju.

### scikit-learn

Koristi `RandomForestClassifier` za klasifikaciju piksela na klase 0 i 1.

### joblib

Cuva istrenirani model i njegovu konfiguraciju u `.joblib` fajl.

### Matplotlib

Pravi confusion matrix i feature importance grafikone.

### Streamlit

Pravi visestranicnu web aplikaciju direktno iz Python koda. Session state cuva
medjurezultate, a cache smanjuje nepotrebno ponovno citanje.

### Folium i streamlit-folium

Prave interaktivnu Leaflet mapu sa OSM podlogom, tooltip-ovima, legendama,
klasterima, raster overlay-em i LayerControl-om.

### pytest

Automatski proverava konfiguraciju, bazu, CRUD, SQL, GIS, raster, ML,
vektorizaciju, javne izvore i Streamlit stranice.

## 6. Struktura projekta

```text
flood_monitoring_gis/
|-- app.py
|-- pages/
|   |-- 1_Dashboard.py
|   |-- 2_Database_CRUD.py
|   |-- 3_SQL_Queries.py
|   |-- 4_GIS_Map.py
|   |-- 5_Spatial_Analysis.py
|   `-- 6_ML_Flood_Detection.py
|-- src/
|   |-- config.py, database.py, database_setup.py, seed_data.py
|   |-- crud.py, sql_queries.py
|   |-- geodata.py, postgis_import.py, map_utils.py
|   |-- raster_processing.py, spatial_analysis.py
|   |-- ml_training.py, ml_prediction.py, vectorization.py
|   `-- official_data.py
|-- scripts/
|-- tests/
|-- data/raw/, data/processed/, data/exports/
|-- models/
|-- outputs/rasters/, outputs/vectors/, outputs/metrics/, outputs/figures/
|-- docker-compose.yml
|-- requirements.txt
`-- dokumentacija
```

## 7. Model baze

Kompletan ER dijagram sa kardinalnostima, kolonama i pravilima veza nalazi se u
`ER_SEMA.md`.

### `rivers`

Cuva naziv, tip, duzinu, protok, flood risk, opis i LineString geometriju.

### `settlements`

Cuva naselje, opstinu, populaciju, visinu, reku, rizik i Point geometriju.

### `monitoring_stations`

Cuva sifru, naziv, reku, datum instalacije, status, opis i lokaciju.

### `water_measurements`

Cuva stanicu, vreme, vodostaj, protok, temperaturu, alert status i izvor.
Vodostaj moze biti negativan prema referentnoj koti vodomera.

### `infrastructure_objects`

Cuva mostove, nasipe, pumpe, luke i druge objekte povezane sa naseljem.

### `flood_events`

Cuva reku, datum, severity, maksimalni vodostaj, povrsinu, opis i izvor.

### `flood_zones`

Cuva MultiPolygon, naziv, rizik, confidence, povrsinu, datum, izvor, napomenu i
opcioni poplavni dogadjaj.

Svaka tabela ima primarni kljuc. Baza ima sest stranih kljuceva, pet GIST
prostornih indeksa i obicne indekse nad FK i datumskim kolonama.

## 8. Bezbednost podataka

- SQL vrednosti su parametrizovane.
- Nazivi tabela i kolona dolaze iz whitelist liste.
- `.env` nije u Git-u.
- Transakcija radi commit ili rollback.
- FK sprecava neispravne veze.
- Brisanje zavisnog reda se odbija citljivom porukom.
- Geometrije i CRS se proveravaju.
- Veliki slojevi i rasteri imaju limite i downsampling.
- Streamlit nema polje za proizvoljan DELETE ili DROP SQL.
- UPSERT sprecava nekontrolisane duplikate.

## 9. SQL i CRUD funkcije

CRUD podrzava Create, Read, Update i Delete za svih sedam tabela. Citanje moze
vratiti pandas DataFrame bez geometrije, WKT prikaz ili GeoDataFrame.

Podrzani su filteri, sortiranje, limit, offset i paginacija. Tacke se unose
koordinatama, a linije i poligoni WKT ili GeoJSON formatom.

Postoji deset relacionih/JOIN i tri prostorna imenovana izvestaja. Korisnik
bira upit, unosi filter i dobija tabelu i CSV, bez pisanja SQL-a.

## 10. Streamlit aplikacija

### Pocetna stranica

Proverava bazu, prikazuje status i navigaciju ka sest radnih celina.

### Dashboard

Prikazuje osam KPI pokazatelja i grafikone statusa merenja, vodostaja kroz
vreme, rizika infrastrukture i severity poplavnih dogadjaja.

### Database CRUD

Ima tabove Prikaz, Dodavanje, Izmena i Brisanje. Forme se prilagodjavaju tabeli,
FK se bira citljivim nazivom, a geometrija koordinatama, mapom, WKT ili GeoJSON
unosom.

### SQL Queries

Prikazuje svih 13 imenovanih izvestaja, njihove opise, filtere, broj rezultata,
DataFrame i CSV download.

### GIS Map

Prikazuje reke, naselja, stanice, infrastrukturu, zone, CEMS podatke,
Geofabrik slojeve, rastere i ML rezultate. Podrzava stilove, tooltip, legende,
klastere, filtere, automatski zum i LayerControl.

### Spatial Analysis

Korisnik bira operaciju, slojeve, filtere, CRS i rastojanje. Rezultat dobija u
tabeli, na mapi, kao GeoJSON/CSV i opciono u PostGIS-u.

### ML Flood Detection

Sedam koraka vode korisnika od rastera i maske, preko konfiguracije i treninga,
do predikcije, vektorizacije, PostGIS upisa i izmene atributa.

## 11. Vektorski GIS podaci

Podrzani su SHP, GeoJSON i GeoPackage. Aplikacija proverava broj objekata,
kolone, CRS, prazne i nevalidne geometrije. Omogucava izbor kolona, AOI, limit
i generalizaciju.

Primeri povezivanja obuhvataju naselja i reke po nazivu, najblize naselje i
zgrade u poplavnim zonama. Nespojeni redovi ostaju radi kontrole.

Geofabrik slojevi Srbije daju vodotokove, puteve, naselja, zgrade, landuse i
administrativne granice.

## 12. Raster modul

Raster modul cita CRS, rezoluciju, dimenzije, kanale, NoData, transform i
granice. Podrzava statistiku, reprojekciju, clip i downsampling.

Za Folium se pravi manji EPSG:4326 PNG i dodaje kao ImageOverlay. Time se veliki
GeoTIFF ne salje direktno browseru.

Podrzani su single-band colormap i RGB kombinacija, providnost i vektorski
slojevi preko rastera.

## 13. Prostorne analize

Implementirani su:

- clip;
- buffer oko reka;
- buffer oko stanica;
- intersection zona sa infrastrukturom ili naseljima;
- union;
- difference bezbednog podrucja;
- symmetric difference;
- within, contains, intersects, overlaps, touches i crosses;
- nearest i distance within;
- povrsina preseka.

Rastojanja i povrsine racunaju se u metrickom CRS-u. Rezultat se vraca u
EPSG:4326 i dobija m2, ha i km2 kolone.

Pet sacuvanih rezultata su river buffer, infrastructure intersection,
settlement clip, safe-area difference i infrastruktura blizu reka.

## 14. ML klasifikacija

### Ulaz

Visekanalni raster i jednokanalna maska moraju imati isti CRS, dimenzije i
transform. Maska koristi 0 za nepoplavljeno, 1 za poplavljeno i 255 za NoData.

### Atributi

Model koristi izabrane kanale. Za odgovarajuci opticki raster moze dodati:

```text
NDWI  = (Green - NIR) / (Green + NIR)
MNDWI = (Green - SWIR1) / (Green + SWIR1)
NDVI  = (NIR - Red) / (NIR + Red)
```

Sentinel-1 VV/VH je SAR i ne koristi ove opticke indekse.

### Priprema

Uklanjaju se NoData, NaN i infinite vrednosti. Klase se mogu balansirati,
uzorak ograniciti, a train/test podela radi sa stratify i random state 42.

### Model

Random Forest koristi vise decision tree modela i glasanjem bira klasu. Dobar
je za CPU prototip, daje predict_proba i feature importance.

### Evaluacija

Racunaju se accuracy, precision, recall, F1, IoU, confusion matrix i
classification report. Model, konfiguracija, metrike i grafikoni se cuvaju.

### Predikcija

Raster se obradjuje blokovski. Izlaz su classified raster 0/1/255 i probability
raster. Oni zadrzavaju CRS, transform i dimenzije ulaza.

## 15. Vektorizacija ML rezultata

`rasterio.features.shapes` pretvara povezane piksele klase 1 u poligone.
Geometrije se popravljaju, spajaju po izboru i filtriraju po povrsini i
confidence-u.

Dodaju se ID, datum, izvor, model, povrsina i risk class. Rezultat postaje
EPSG:4326 MultiPolygon, cuva se kao GeoJSON i moze da se UPSERT-uje u
`flood_zones`.

## 16. Javni i demonstracioni izvori

### Sinteticki podaci

Seed podaci i sinteticki ML primer sluze demonstraciji. Savrsene demo metrike
1.0 nisu dokaz performansi u stvarnom svetu.

### RHMZ

Uvezen je zvanicni dnevni snapshot za Novi Sad, Beograd, Sremsku Mitrovicu i
Titel od 2026-07-12 06:00 UTC.

### Copernicus EMSR086

Uvezeno je osam zvanicnih istorijskih flood poligona za Loznicu, ukupne
povrsine oko 113.12 ha.

### Sen1Floods11

Uvezen je stvarni Sentinel-1 VV/VH cip 512x512 i rucno oznacena QC maska iz
Bolivije. To nije pokrivenost Srbije.

Stvarni test je dao accuracy 0.9163, precision 0.9219, recall 0.9095, F1 0.9157
i IoU 0.8445. To je holdout istog cipa, ne nezavisna validacija za Srbiju.

URL-ovi i SHA-256 vrednosti su u `data/official_sources_manifest.json`.

## 17. Faze razvoja

### Faza 0: pocetna struktura

Kreirani su folderi, pocetni Streamlit, zavisnosti, Docker Compose, `.env`
sablon i Git ignore pravila.

### Faza 1: PostgreSQL/PostGIS

Dodati su konekcija, transakcije, PostGIS ekstenzija, sedam tabela, kljucevi,
ogranicenja, indeksi, seed i verifikacija baze.

### Faza 2: CRUD i SQL

Implementirani su DataFrame/GeoDataFrame citanje, whitelist CRUD, filteri,
paginacija, geometrijski unos, 13 upita i CSV izvoz.

### Faza 3: Streamlit baza

Zavrseni su Dashboard, CRUD i SQL izvestaji sa formama, filterima, FK izborima,
geometrijskim unosom i jasnim DB greskama.

### Faza 4: vektorski GIS i mapa

Dodati su SHP/GeoJSON/GPKG, validacija, AOI, join-ovi, PostGIS import, Folium
mapa, stilizovanje, tooltip, legenda i LayerControl.

### Faza 5: raster

Dodati su GeoTIFF metadata, statistika, reprojekcija, clip, preview,
single-band/RGB prikaz i ImageOverlay.

### Faza 6: prostorne analize

Implementirani su overlay, topoloski, nearest i distance upiti, povrsine,
Streamlit prikaz i pet sacuvanih primera.

### Faza 7: ML modul

Implementirani su validacija rastera/maske, atributi, Random Forest, metrike,
model, blokovska predikcija, probability raster, vektorizacija i PostGIS.

### Faza 8: ML interfejs i mapa

ML stranica je podeljena u sedam koraka. Dodati su upload, channel mapping,
hiperparametri, download, vektorska mapa, PostGIS upis, edit i ML map slojevi.

### Faza 9: zavrsna revizija

Prosirena je DB verifikacija, testiran CRUD svih tabela, dodati testovi
konfiguracije i SQL bezbednosti, ispravljeni session state i prostorni primeri,
a dokumentacija je kompletirana.

### Faza 10: stvarni javni izvori

Uvezeni su RHMZ, CEMS EMSR086 i Sen1Floods11. Ispravljeno je ogranicenje
negativnog vodostaja i automatski izbor lokalnog UTM CRS-a.

### Faza 11: vodic za odbranu

Napravljen je tehnicki i teorijski vodic sa pitanjima, odgovorima, govorom i
redosledom demonstracije.

### Faza 12: korisnicki vodic

Dokumentovane su stranice, funkcije, scenariji, vrednost i ogranicenja iz ugla
korisnika.

## 18. Testiranje

Automatski testovi pokrivaju:

- DB konfiguraciju, pool i konekciju;
- whitelist i CRUD svih tabela;
- SQL parametre i svih 13 upita;
- PostGIS import i geometrijske konverzije;
- CRS, join, overlay i topoloske operacije;
- raster metadata, reprojekciju, clip i Folium overlay;
- NDWI i ML atribute;
- trening, predikciju, vektorizaciju i PostGIS;
- RHMZ parser i konverziju Sen1Floods11 maske;
- sve Streamlit stranice.

Zavrsni rezultat je 36 prolaznih testova. Jedan warning namerno testira raster
bez georeferenciranja.

## 19. Instalacija i pokretanje

```bash
cd /home/student/Desktop/semestar_6/geo_projekat/flood_monitoring_gis
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d db
python scripts/setup_database.py all
streamlit run app.py
```

Aplikacija je na `http://localhost:8501`.

Uvoz javnih podataka:

```bash
python scripts/download_official_data.py
python scripts/setup_database.py setup
python scripts/import_official_data.py
```

Provere:

```bash
docker compose ps
python scripts/setup_database.py verify
pytest -q
curl -fsS http://127.0.0.1:8501/_stcore/health
```

## 20. Demonstracija projekta

1. Pokazati Docker health i verifikaciju baze.
2. Otvoriti Dashboard i objasniti KPI.
3. Pokazati veze reka, stanica i merenja.
4. Izvrsiti CRUD nad privremenim zapisom.
5. Pokrenuti JOIN i prostorni SQL upit.
6. Na GIS mapi ukljuciti reke, stanice, infrastrukturu i CEMS zone.
7. Pokazati tooltip, filter i LayerControl.
8. Izvrsiti river buffer i infrastructure intersection.
9. Izabrati Sen1Floods11 raster i masku.
10. Objasniti VV/VH i zasto nema NDWI.
11. Pokazati stvarne metrike i confusion matrix.
12. Pokazati classified i probability raster.
13. Vektorizovati rezultat i prikazati GeoJSON.
14. Pokazati PostGIS cuvanje i izmenu atributa.
15. Zavrsiti rezultatima testova i ogranicenjima.

## 21. Ogranicenja

- RHMZ je dnevni snapshot, ne live feed.
- CEMS je istorijska delineacija.
- Sen1Floods11 cip je iz Bolivije.
- CEMS Srbija i Sen1Floods11 nisu isti dogadjaj i nisu trening par.
- Model nije nezavisno validiran za Srbiju.
- Confidence nije zvanicna procena rizika.
- Seed i ML demo su sinteticki.
- Sistem nema autentikaciju, RBAC, audit log ili operativna upozorenja.
- Veliki rasteri zahtevaju dodatnu infrastrukturu i asinhronu obradu.

## 22. Buduca unapredjenja

- kontinuirani RHMZ/CEMS ingest;
- uskladjeni Sentinel i label parovi za Srbiju;
- nezavisna validacija na vise dogadjaja;
- poredjenje Random Forest, boosting i deep learning modela;
- alarmni pragovi koje potvrde hidrolozi;
- autentikacija i korisnicke uloge;
- audit log i monitoring;
- pozadinski poslovi za velike rastere;
- tile servis, object storage i produkcioni deployment;
- CI pipeline sa privremenim PostGIS servisom.

## 23. Zakljucak

Projekat demonstrira kompletan tok od sirovog podatka do informacije na mapi.
Relacioni podaci, geometrije, vektori, rasteri, prostorne analize i ML nisu
izolovani, vec povezani u jednu aplikaciju.

Sistem je tehnicki funkcionalan, testiran i dokumentovan. Istovremeno su jasno
navedene granice: zvanicni snapshotovi nisu live upozorenje, benchmark iz
Bolivije nije validacija za Srbiju, a sinteticki podaci sluze demonstraciji.

Ovakvo razdvajanje funkcionalnosti, dokaza i ogranicenja predstavlja vazan deo
ispravne akademske i profesionalne prezentacije projekta.

## 24. Prateca dokumentacija

- `README.md`: brzi tehnicki pregled i komande;
- `PROJECT_STATUS.md`: detaljan status svih faza;
- `FINAL_CHECKLIST.md`: tabela uskladjenosti zahteva;
- `PROJECT_REPORT.md`: zavrsni rezultati revizije;
- `VODIC_ZA_ODBRANU.md`: tehnologije, pitanja i odgovori;
- `VODIC_KROZ_APLIKACIJU.md`: funkcije iz ugla korisnika;
- `data/official_sources_manifest.json`: poreklo i checksum javnih izvora.

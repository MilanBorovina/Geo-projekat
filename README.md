# Monitoring recnih tokova i poplavnih zona

Povezana Python GIS aplikacija za evidenciju recnih tokova, pracenje poplavnih
zona, prostorne analize i klasifikaciju satelitskih snimaka. Korisnicki deo je
realizovan u Streamlit-u, dok se prostorni i atributski podaci cuvaju u
PostgreSQL/PostGIS bazi.

> Status: zavrseni su pocetna struktura i PostgreSQL/PostGIS sloj sa sedam
> povezanih tabela, bezbedan CRUD/DataFrame sloj i 13 imenovanih SQL upita.
> Streamlit dashboard, CRUD, SQL izvestaji i interaktivna GIS mapa su
> funkcionalni. Lokalni GeoTIFF rasteri, prostorne analize i ML klasifikacija
> su implementirani. Detalji i rezultati
> provera nalaze se u `PROJECT_STATUS.md`.

## Funkcionalnosti

- upravljanje sa sedam povezanih PostGIS tabela kroz Streamlit;
- parametrizovani CRUD i najmanje osam JOIN upita;
- prikaz i stilizovanje GeoJSON, shapefile i GeoTIFF slojeva;
- prostorni upiti i overlay analize u metrickom CRS-u;
- Random Forest klasifikacija poplavljenih piksela;
- vektorizacija rezultata, cuvanje u PostGIS i izvoz podataka;
- sinteticni demonstracioni podaci kada eksterni podaci nisu dostupni.

## Tehnologije

Python, PostgreSQL/PostGIS, psycopg2, pandas, GeoPandas, Rasterio, Shapely,
scikit-learn, Streamlit, Folium i streamlit-folium.

## Arhitektura i tok podataka

```mermaid
flowchart LR
    A[Podaci: PostGIS / Geofabrik / GeoTIFF] --> B[GeoPandas i Rasterio obrada]
    B --> C[PostgreSQL / PostGIS]
    C --> D[SQL i prostorne analize]
    B --> E[Random Forest ML]
    E --> F[Raster vektorizacija]
    F --> C
    C --> G[Streamlit i Folium mapa]
    D --> G
```

Sazeto: **podaci -> obrada -> baza -> analiza -> ML -> vektorizacija ->
PostGIS -> Streamlit mapa**. `psycopg2` ostaje glavni SQL/CRUD sloj, GeoPandas
obradjuje vektore, Rasterio rastere, a Streamlit samo orkestrira te module.

## Struktura foldera

```text
flood_monitoring_gis/
|-- app.py                    # pocetna Streamlit stranica
|-- pages/                    # sest funkcionalnih stranica
|-- src/                      # DB, CRUD, GIS, raster, analize i ML moduli
|-- scripts/                  # setup, import, demo i trening CLI alati
|-- tests/                    # unit, smoke i PostGIS integracioni testovi
|-- data/raw/                 # lokalni Geofabrik, raster i label podaci
|-- data/processed/           # poravnati i privremeno obradjeni podaci
|-- models/                   # sacuvani joblib modeli i konfiguracije
|-- outputs/                  # vektori, rasteri, metrike i grafikoni
|-- docker-compose.yml        # PostGIS servis i healthcheck
`-- .env.example              # sablon lokalne konfiguracije
```

## Preduslovi

- Python 3.8 ili noviji (zavrsna revizija izvrsena na Pythonu 3.8.10)
- Docker sa Docker Compose dodatkom
- najmanje 2 GB slobodne memorije za razvojno okruzenje

## Prvo pokretanje

Iz direktorijuma `flood_monitoring_gis`:

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
docker compose up -d db
python scripts/setup_database.py all
streamlit run app.py
```

Aplikacija ce biti dostupna na `http://localhost:8501`. PostGIS ce biti
dostupan na `localhost:5432`. Vrednosti u lokalnom `.env` fajlu treba promeniti
pre deljenja ili produkcione upotrebe.

Ako lokalni PostgreSQL vec koristi port `5432`, u `.env` promenite samo host
port, na primer `POSTGRES_PORT=5433`. Port unutar kontejnera ostaje `5432`.

Provera kontejnera:

```bash
docker compose ps
docker compose logs db
```

## Postavljanje baze

Sve komande se pokrecu iz korena projekta, sa aktivnim virtuelnim okruzenjem.

Pokretanje PostGIS kontejnera:

```bash
docker compose up -d db
docker compose ps
```

Kreiranje PostGIS ekstenzije, sedam tabela i indeksa:

```bash
python scripts/setup_database.py setup
```

Unos ili osvezavanje sinteticnih demonstracionih podataka:

```bash
python scripts/setup_database.py seed
```

Seed je idempotentan: koristi jedinstvene prirodne kljuceve i `ON CONFLICT DO
UPDATE`, pa ponovno pokretanje ne dodaje duplikate. Vrednosti su iskljucivo
demonstracione i nisu zvanicna hidroloska merenja.

Kompletno postavljanje i provera u jednom koraku:

```bash
python scripts/setup_database.py all
```

Samostalna provera baze:

```bash
python scripts/setup_database.py verify
```

Provera ispisuje verziju PostGIS-a, sedam tabela, broj redova, primarne i strane
kljuceve, GIST prostorne indekse, validnost i SRID geometrija. Komanda vraca
izlazni status `1` ako neki obavezni uslov nije ispunjen.

## CRUD i DataFrame API

`src.crud` podrzava svih sedam tabela kroz funkcije `read_all`, `read_by_id`,
`create`, `update`, `delete` i `read_geodataframe`. Nazivi tabela i kolona se
proveravaju kroz eksplicitnu whitelist mapu.

Primer citanja, filtriranja, sortiranja i paginacije:

```python
from src.crud import read_all

frame = read_all(
    "settlements",
    geometry_format="wkt",
    filters={"risk_level": "high", "population__gte": 100000},
    sort_by="population",
    ascending=False,
    limit=20,
    offset=0,
)
```

Za Point tabele geometrija se moze uneti kroz `longitude` i `latitude`. Linije
i poligoni prihvataju WKT ili GeoJSON. SQL vrednosti ostaju parametrizovane, a
brisanje se odbija uz citljivu poruku kada postoje zavisni redovi.

## Imenovani SQL upiti

`src.sql_queries.QUERY_REGISTRY` sadrzi deset relacionih/JOIN i tri prostorna
upita. Svaki zapis ima naziv, opis i funkciju koja vraca pandas DataFrame.

Pokretanje svih upita, prikaz prvih redova i CSV izvoz:

```bash
python scripts/demo_queries.py
```

CSV rezultati se upisuju u `data/exports/query_demo/` i namerno su ignorisani u
Git-u. Pojedinacni DataFrame moze se izvesti funkcijama `dataframe_to_csv` ili
`export_dataframe_to_csv`.

## Streamlit korisnicki interfejs

Pokretanje aplikacije:

```bash
source .venv/bin/activate
streamlit run app.py
```

Otvorite `http://localhost:8501`. Aplikacija sadrzi:

- dashboard sa osam pokazatelja i cetiri grafikona;
- CRUD za svih sedam tabela sa pretragom, filterom, sortiranjem i paginacijom;
- automatske forme sa citljivim izborom povezanih FK zapisa;
- unos Point geometrije koordinatama ili klikom na Folium mapu;
- WKT/GeoJSON unos i Folium Draw za LineString i Polygon geometrije;
- unapred popunjenu izmenu i potvrdu pre brisanja;
- svih 13 imenovanih SQL izvestaja sa namenskim filterima i CSV preuzimanjem.

Stranice su: **Dashboard**, **Database CRUD**, **SQL Queries**, **GIS Map**,
**Spatial Analysis** i **ML Flood Detection**. GIS Map objedinjuje PostGIS,
Geofabrik, raster i ML slojeve; Spatial Analysis izvrsava overlay/topoloske
operacije; ML stranica vodi korisnika kroz sedam koraka do PostGIS zone.

SQL stranica ne prihvata proizvoljan SQL tekst. Izvrsava samo unapred definisane
parametrizovane SELECT funkcije iz registra.

## Geofabrik i drugi vektorski podaci

Aplikacija ne preuzima velike fajlove automatski. Za podatke Srbije otvorite
[zvanicnu Geofabrik stranicu](https://download.geofabrik.de/europe/serbia.html)
i rucno izaberite jedan od sledecih arhiva:

- `serbia-latest-free.gpkg.zip` - preporuceni GeoPackage;
- `serbia-latest-free.shp.zip` - skup ESRI Shapefile slojeva.

Geofabrik objavljuje i [opis slojeva i atributa](https://download.geofabrik.de/osm-data-in-gis-formats-free.pdf).
Arhive za celu Srbiju su velike, pa preuzimanje pokrenite tek nakon provere
velicine i raspolozivog prostora.

1. Raspakujte arhivu.
2. Premestite `.gpkg` ili kompletne Shapefile skupove u:
   `data/raw/geofabrik/`.
3. Za SHP obavezno zadrzite pratece `.dbf`, `.shx` i `.prj` fajlove uz `.shp`.
4. Otvorite stranicu **GIS mapa > Vektorski izvori**.
5. Izaberite kolone, broj objekata, AOI i eventualnu generalizaciju pre
   ucitavanja.

Aplikacija rekurzivno prepoznaje SHP, GeoJSON i sve slojeve u GeoPackage
fajlovima. Ocekivani sadrzaji su waterways/water, roads, places, buildings,
landuse i administrative boundaries. Prihvata i jednostavna imena kao
`roads.shp`, kao i Geofabrik imena poput `gis_osm_roads_free_1.shp`.

Kada nema fajlova, GIS stranica prikazuje tacnu ciljnu putanju i listu
ocekivanih imena. Fajl veci od 500 MB zahteva eksplicitnu potvrdu, a prikaz na
mapi ima zaseban limit broja objekata.

CLI priprema i PostGIS import jednog sloja:

```bash
python scripts/import_vector_data.py \
  data/raw/geofabrik/places.geojson \
  gis_external_places \
  --columns name type \
  --bbox 18.8 42.2 23.2 46.2 \
  --limit 10000
```

Ciljne import tabele moraju imati `gis_` prefiks. Za zamenu postojece tabele
potrebni su i `--mode replace` i `--confirm-replace`.

## GIS mapa

Stranica **GIS mapa** prikazuje OpenStreetMap podlogu, reke, naselja,
monitoring stanice, infrastrukturu, poplavne zone i ucitane eksterne slojeve.
Svaki sloj ima kontrolu boje, debljine, providnosti, markera, tooltip kolona i
kolone simbologije. Kategorije dobijaju legendu, a numericke vrednosti intervale.

Podrzani su automatski zum, klasterovanje tacaka, limit objekata i
generalizacija. Tab **Spajanja i PostGIS import** nudi:

- naselja i reke po normalizovanom nazivu;
- najblize naselje svakom objektu;
- zgrade koje presecaju poplavne zone;
- procenat uspesnih spajanja uz zadrzavanje nespojenih redova;
- validirani psycopg2 import pripremljenog sloja u PostGIS.

## GeoTIFF rasteri

Copernicus DEM, Sentinel-2, klasifikovane ili druge georeferencirane GeoTIFF
fajlove postavite u:

```text
data/raw/raster/
```

Podrzane ekstenzije su `.tif` i `.tiff`, a podfolderi se pretrazuju
rekurzivno. Manji fajl do 100 MB moze se uploadovati na stranici **GIS mapa >
Rasteri**.

Raster tab prikazuje:

- CRS, rezoluciju, dimenzije, broj kanala, tipove, NoData i granice;
- jasnu proveru georeferenciranosti;
- osnovne statistike po kanalima iz smanjenog pregleda;
- single-band prikaz sa paletom ili izbor tri RGB kanala;
- reprojekciju u izabrani CRS i isecanje WGS84 pravougaonikom.

Za mapu se originalni raster ne ucitava u browser. Rasterio `WarpedVRT` pravi
smanjeni prikaz u EPSG:4326, kanali se rastezu po 2-98 percentilu, NoData dobija
transparentan alpha kanal, a PNG se cuva u `outputs/rasters/previews/`.
Preview se zatim dodaje kao Folium ImageOverlay, kao podloga ili ukljucivi
overlay. Vektorski slojevi se crtaju preko rastera.

Obrada rastera veceg od 50 miliona piksela zahteva dodatnu potvrdu za punu
reprojekciju. Preview i statistike uvek koriste downsampling umesto citanja
punog velikog niza u memoriju.

## Prostorne analize

Stranica **Prostorne analize** omogucava da korisnik iz Streamlit-a izabere
operaciju, dva sloja, filtere, kolone prikaza i CRS obrade. Podrazumevani
metricki CRS je `EPSG:32634`, a rezultat se uvek vraca u `EPSG:4326`.

Overlay operacije:

- Clip;
- buffer oko reka ili monitoring stanica;
- intersection zona sa zgradama ili naseljima;
- union poplavnih zona;
- difference za bezbedno podrucje;
- symmetric difference dva sloja.

Prostorni upiti podrzavaju `within`, `contains`, `intersects`, `overlaps`,
`touches`, `crosses`, nearest i distance-within. Povrsine se prikazuju u m2,
hektarima i km2.

Rezultat se prikazuje u tabeli i na Folium mapi, a moze se preuzeti kao GeoJSON
ili CSV i sacuvati u validiranu `gis_` PostGIS tabelu.

Pet reproduktivnih primera nalazi se u `outputs/vectors/`:

- `example_1_river_buffer.geojson`;
- `example_2_infrastructure_intersection.geojson`;
- `example_3_settlements_clip.geojson`;
- `example_4_safe_area.geojson`;
- `example_5_infrastructure_near_rivers.geojson`.

`spatial_analysis_manifest.json` za svaki primer belezi CRS, validnost,
broj objekata, povrsinu ili maksimalno rastojanje i potvrdu cuvanja.

Ponovno generisanje primera:

```bash
python scripts/generate_spatial_examples.py
```

## ML klasifikacija poplavljenih povrsina

Random Forest modul ocekuje visekanalni georeferencirani GeoTIFF i
jednokanalnu label masku istih dimenzija, CRS-a i transformacije. Vrednosti
maske su `0` (nepoplavljeno), `1` (poplavljeno) i `255` (NoData). Opcija
`--align-mask` poravnava masku nearest-neighbor metodom kada se mreze razlikuju.

Svi raster kanali koriste se kao atributi. Brojevi kanala su 1-based i mogu se
mapirati na Blue, Green, Red, NIR i SWIR1. Kada postoje potrebni kanali, modul
dodaje NDWI, MNDWI i NDVI. Na primer, za petokanalan raster:

```bash
python scripts/train_model.py full \
  data/raw/raster/satellite.tif \
  data/raw/labels/flood_mask.tif \
  --green 2 --red 3 --nir 4 --swir1 5 \
  --max-training-pixels 200000
```

Odvojeni trening i predikcija:

```bash
python scripts/train_model.py train \
  data/raw/raster/satellite.tif data/raw/labels/flood_mask.tif \
  --green 2 --red 3 --nir 4 --swir1 5

python scripts/train_model.py predict \
  models/flood_rf.joblib data/raw/raster/satellite.tif
```

Kada pravi podaci nisu dostupni, kompletna jasno oznacena demonstracija se
pokrece komandom:

```bash
python scripts/train_model.py demo
```

Komanda pravi georeferencirani sinteticni raster i masku, trenira model,
izvrsava blokovsku predikciju i vektorizuje klasu 1. Opcija `--save-postgis`
upisuje rezultat u `flood_zones`. Sinteticke metrike nisu procena rada modela
na realnim satelitskim ili hidroloskim podacima.

Rezultati se cuvaju u:

- `models/` - `.joblib` model i JSON konfiguracija kanala/atributa;
- `outputs/metrics/` - metrike, classification report i feature importance;
- `outputs/figures/` - confusion matrix i feature importance grafik;
- `outputs/rasters/` - klasifikacija 0/1/255 i verovatnoca poplave;
- `outputs/vectors/` - EPSG:4326 MultiPolygon GeoJSON poplavnih zona.

Isti tok je dostupan kroz Streamlit stranicu **ML detekcija poplava** u sedam
koraka: izbor/upload podataka, konfiguracija kanala i indeksa, trening,
predikcija, vektorizacija, kontrolisani PostGIS upis i izmena atributa.
Korisnik bira kanale modela i posebno ukljucuje NDWI, MNDWI i NDVI. Trening
prikazuje metrike, confusion matrix i feature importance, a predikcija nudi
classified i probability GeoTIFF za pregled i preuzimanje.

Vektorizacija podrzava minimalnu povrsinu, confidence prag i spajanje susednih
poligona. PostGIS upis koristi stabilan naziv detekcije i UPSERT, pa ponovljeni
upis istog rezultata ne pravi duplikate. U tabu **Atributi** mogu se promeniti
`zone_name`, `risk_class`, `confidence`, `notes` i `flood_event_id`, bez izmene
geometrije, ili potvrdom obrisati detektovana zona.

Glavna **GIS mapa** ima posebne ukljucive slojeve za ML zone iz baze, trenutni
GeoJSON, classified raster i probability raster. ML zone se mogu filtrirati po
datumu, riziku, minimalnoj povrsini i confidence vrednosti; tooltip prikazuje
ID, naziv, rizik, confidence, povrsinu, izvor i vreme detekcije.

Zaustavljanje servisa:

```bash
docker compose down
```

Podaci baze ostaju u Docker volumenu `postgis_data`. Brisanje volumena nije deo
uobicajenog zaustavljanja jer bi uklonilo sve podatke.

## Ulazni podaci

Veliki fajlovi se ne cuvaju u Git-u. Kada budu dostupni, smestaju se ovako:

- shapefile i GeoJSON: `data/raw/geofabrik/`
- visekanalni GeoTIFF: `data/raw/raster/`
- label raster sa vrednostima 0, 1 i 255: `data/raw/labels/`

Ako ovi podaci nedostaju, aplikacija prikazuje uputstvo i ML stranica nudi
jasno oznacene sinteticne demonstracione podatke.

## Uvezeni javni stvarni izvori

Projekat sada sadrzi reproduktivan uvoz tri javna izvora:

- [RHMZ Srbije - dnevno stanje voda](https://www.hidmet.gov.rs/eng/osmotreni/stanje_voda.php):
  zvanicni vodostaj, proticaj i temperatura za cetiri stanice koje postoje u
  bazi; snapshot od 2026-07-12 06:00 UTC;
- [Copernicus EMSR086 - poplave u Srbiji](https://mapping.emergency.copernicus.eu/activations/EMSR086/):
  osam zvanicnih flood-delineation poligona za Loznicu, upisanih u
  `flood_zones` i `gis_cems_emsr086_loznica`;
- [Sen1Floods11](https://github.com/cloudtostreet/Sen1Floods11): stvarni
  dvokanalni Sentinel-1 SAR VV/VH GeoTIFF i pripadajuca rucno oznacena QC
  maska. Mali uvezeni uzorak `Bolivia_103757` je iz Bolivije, ne iz Srbije.

Preuzimanje malih javnih fajlova i idempotentni uvoz:

```bash
python scripts/download_official_data.py
python scripts/setup_database.py setup
python scripts/import_official_data.py
```

RHMZ server u ovom razvojnom okruzenju ne isporucuje kompletan proverljiv TLS
lanac. Download skripta zato iskljucuje TLS proveru iskljucivo za javni RHMZ
HTML snapshot, prikazuje upozorenje i belezi SHA-256 u
`data/official_sources_manifest.json`. CEMS i Sen1Floods11 koriste normalnu TLS
proveru. Manifest cuva URL-ove, checksum vrednosti i rezultate uvoza.

Sen1Floods11 originalnu masku `-1/0/1` importer pretvara u ugovor projekta
`255/0/1`, uz ocuvan CRS, transform i dimenzije. Sentinel-1 je SAR, zato nema
Blue/Green/Red/NIR/SWIR1 semantiku niti NDWI/MNDWI/NDVI. ML stranica ovo
automatski prepoznaje i ostavlja opticko mapiranje prazno.

Stvarni test model (`50` stabala, `20.000` balansiranih trening piksela) dao je
F1 `0.9157` i IoU `0.8445` na zadrzanom delu istog rucno oznacenog cipa. To je
validan tehnicki test nad stvarnim podacima, ali nije nezavisna prostorna ili
dogadjajna validacija i nije dokaz performansi za Srbiju.

## Razvoj

```bash
pytest -q
```

Streamlit smoke testovi mogu se pokrenuti zasebno:

```bash
pytest -q tests/test_streamlit_pages.py
```

Poverljivi podaci pripadaju iskljucivo lokalnom `.env` fajlu. SQL vrednosti se
prosledjuju parametrizovano, a dinamicki nazivi tabela u proverama dolaze samo
iz fiksne dozvoljene liste.

## Ogranicenja

- pocetni seed podaci i ML demo su sinteticki i nisu namenjeni stvarnom
  upozoravanju na poplave;
- uvezeni RHMZ/CEMS zapisi su zvanicni, ali predstavljaju dnevni snapshot i
  istorijsku delineaciju, a ne operativni alarmni sistem;
- uvezeni rucno oznaceni Sen1Floods11 ML par je iz Bolivije, ne iz Srbije;
- kvalitet Random Forest rezultata na pravim podacima zavisi od tacnih labela,
  atmosferske korekcije, oblacnosti i pravilnog mapiranja Sentinel kanala;
- GeoTIFF/Geofabrik fajlovi mogu biti veoma veliki i zato nisu deo Git-a;
- aplikacija je razvojni prototip bez autentikacije, korisnickih uloga,
  audit-loga i produkcionog HTTPS deployment-a;
- EPSG:32634 je dobar demonstracioni metricki CRS za Srbiju, ali produkciona
  obrada treba da bira CRS prema stvarnom podrucju interesa.

## Buduca unapredjenja

- kontinuirani, autentifikovani RHMZ/CEMS ingest umesto dnevnog snapshot uvoza;
- dogadjajno uskladjeni Sentinel/CEMS trening parovi koji pokrivaju Srbiju;
- vremenske serije, automatski alarmi i kalibracija pragova;
- validacioni skup iz nezavisnih poplavnih dogadjaja i poredjenje ML modela;
- autentikacija, RBAC, audit-log i asinhroni poslovi za velike rastere;
- cloud/object storage, tile servis i produkcioni deployment;
- automatski CI testovi sa privremenim PostGIS servisom.

Detaljna uskladjenost zahteva nalazi se u `FINAL_CHECKLIST.md`, a izvrsene
provere i rezultati u `PROJECT_REPORT.md`.

Jednostavno, detaljno objasnjenje svih tehnologija, arhitekture, GIS/ML pojmova,
mogucih pitanja i predlozenog toka prezentacije nalazi se u
`VODIC_ZA_ODBRANU.md`.

Opis aplikacije iz ugla korisnika, svih stranica, funkcija i prakticnih
scenarija nalazi se u `VODIC_KROZ_APLIKACIJU.md`.

Objedinjena dokumentacija celog projekta, svih faza, tehnologija, modula,
funkcija, podataka, testova i ogranicenja nalazi se u
`DOKUMENTACIJA_PROJEKTA.md`.

ER dijagram sedam glavnih tabela, kardinalnosti i pravila referencijalnog
integriteta nalazi se u `ER_SEMA.md`.

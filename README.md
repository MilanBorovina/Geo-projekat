# Monitoring recnih tokova i poplavnih zona

Povezana Python GIS aplikacija za evidenciju recnih tokova, pracenje poplavnih
zona, prostorne analize i klasifikaciju satelitskih snimaka. Korisnicki deo ce
biti realizovan u Streamlit-u, dok ce se prostorni i atributski podaci cuvati u
PostgreSQL/PostGIS bazi.

> Status: zavrseni su pocetna struktura i PostgreSQL/PostGIS sloj sa sedam
> povezanih tabela, bezbedan CRUD/DataFrame sloj i 13 imenovanih SQL upita.
> Streamlit dashboard, CRUD, SQL izvestaji i interaktivna GIS mapa su
> funkcionalni. Lokalni GeoTIFF rasteri su podrzani; napredne prostorne
> Prostorne analize i ML klasifikacija su implementirani. Detalji i rezultati
> provera nalaze se u `PROJECT_STATUS.md`.

## Planirane mogucnosti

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

## Preduslovi

- Python 3.11 ili noviji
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

Provera ispisuje verziju PostGIS-a, svih sedam tabela, broj redova, validnost i
SRID geometrija i definisane strane kljuceve. Komanda vraca izlazni status `1`
ako neki obavezni uslov nije ispunjen.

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
- `example_2_station_buffer.geojson`;
- `example_3_flood_zone_union.geojson`;
- `example_4_safe_area.geojson`;
- `example_5_infrastructure_intersection.geojson`.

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

Isti tok je dostupan kroz Streamlit stranicu **ML detekcija poplava**, sa
izborom kanala, hiperparametara, minimalne povrsine poligona, pregledom
metrika i kontrolisanim PostGIS upisom.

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

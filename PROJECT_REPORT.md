# Zavrsni izvestaj projekta

Datum revizije: 2026-07-12

## Obim

Projekat objedinjuje relacionu i prostornu PostGIS bazu, bezbedan psycopg2 CRUD,
pandas/GeoPandas izvestaje, vektorsku i rastersku obradu, prostorne analize,
Random Forest klasifikaciju, vektorizaciju detekcije i sest Streamlit stranica.
Revizija nije bila samo staticka: baza, testovi, skripte, ML pipeline, Folium
renderovanje i Streamlit health endpoint su stvarno pokrenuti.

## Izvrsene provere i rezultati

| Provera | Rezultat |
|---|---|
| Docker/PostGIS | `postgis/postgis:16-3.4`, container `healthy`, host port 5433 |
| PostGIS | 3.4.3, PostgreSQL 16 |
| Tabele | 7/7, svaka najmanje 5 redova |
| Kljucevi | 7 primarnih, 6 stranih |
| Indeksi | 5 GIST prostornih, svih 14 eksplicitno ocekivanih indeksa |
| Geometrije baze | 0 NULL/nevalidnih, 0 pogresnih SRID vrednosti |
| SQL izvestaji | svih 10 JOIN/relacionih i 3 prostorna upita izvrseno |
| CSV | 13/13 ponovo uspesno procitano pandas-om |
| Pytest | 36 passed, 1 namerna NotGeoreferencedWarning provera |
| Streamlit | svih 6 stranica AppTest bez import/runtime greske; health `ok` |
| Prostorni primeri | 5/5 EPSG:4326, validni, neprazni i sacuvani |
| ML | trening, evaluacija, model, oba rastera, GeoJSON i PostGIS uspesni |
| ML raster grid | CRS, transform i dimenzije identicni ulazu |
| Classified raster | vrednosti 0/1/255, NoData 255 |
| Probability raster | float32, NoData -9999 |
| ML vektor | 1 validan MultiPolygon, EPSG:4326, 385.24 ha |
| Folium | raster overlay i `L.control.layers` prisutni u HTML-u |

Sinteticki ML skup je namerno lako razdvojiv i zato je dao accuracy, precision,
recall, F1 i IoU 1.0. To nije rezultat na stvarnom Sentinel-2 validacionom
skupu i ne sme se tumaciti kao operativna tacnost.

## Pet prostornih rezultata

| Rezultat | Objekti | Povrsina/rastojanje | CRS i validnost |
|---|---:|---:|---|
| Buffer oko reka | 5 | 8,812,405,791.65 m2 ukupno | EPSG:4326, validno |
| Zone x infrastruktura | 2 | tackasti presek, 0 m2 | EPSG:4326, validno |
| Clip naselja AOI-em | 5 | tacke, 0 m2 | EPSG:4326, validno |
| Bezbedno podrucje minus zone | 1 | 155,719,055,965.23 m2 | EPSG:4326, validno |
| Infrastruktura do 10 km od reka | 6 parova | maksimum 7,321.57 m | EPSG:4326, validno |

Detalji su u `outputs/vectors/spatial_analysis_manifest.json`.

## Pronadjeni i ispravljeni problemi

1. ML izbor kanala i indeksa ranije nije bio deo model bundle-a. Sada se
   `selected_bands` i NDWI/MNDWI/NDVI opcije cuvaju i identicno koriste pri
   predikciji.
2. Nebalansirani trening nije bio konfigurabilan. Dodat je izbor u API/UI i
   odgovarajuci `class_weight`/sampling tok.
3. Confidence prag vektorizacije nije postojao. Dodat je pre GeoJSON/PostGIS
   izlaza.
4. Poravnata label maska mogla je nestati posle Streamlit rerun-a. Uvedeno je
   trajno session-state cuvanje dok korisnik ne izabere novu masku.
5. Izmena/brisanje ML atributa nije odmah osvezavalo prikaz. Dodat je cache
   clear, kontrolisani rerun i flash potvrda.
6. GIS mapa nije imala zasebne ML vektor/classified/probability slojeve ni sve
   trazene filtere. Slojevi, tooltip i filteri su dodati.
7. Generator prostornih primera nije odgovarao finalnoj listi. Sada pravi bas
   trazenih pet rezultata i JSON manifest provere.
8. DB verifikacija je proveravala imena indeksa, ali ne PK i stvarni GIST metod.
   Katalog provera je prosirena i sada moze da obori verification.
9. Nedostajali su eksplicitni testovi konfiguracije, parametrizacije SQL-a i
   CRUD-a svih tabela. Dodati su; paket je porastao sa 31 na 34 testa.
10. Dva prazna `except: pass` bloka zamenjena su eksplicitnom konverzijom.
11. README je imao zastareo tekst i stare nazive GIS primera. Dokumentacija je
    uskladjena sa stvarnim kodom i rezultatima.
12. Schema je pogresno zabranjivala negativan vodostaj, iako RHMZ objavljuje
    vrednosti ispod kote nule vodomera. Ogranicenje je uklonjeno i migrirano.
13. Vektorizacija je koristila fiksni srpski UTM CRS. Sada automatski bira
    lokalni UTM kada korisnik ne zada CRS.

## Uvezeni javni izvori

| Izvor | Uvezeno | Provera |
|---|---|---|
| RHMZ Srbije | 4 dnevna merenja, 2026-07-12 06:00 UTC | Novi Sad -0.16 m je validno sacuvan |
| Copernicus EMSR086 | 8 Loznica flood poligona, 113.12 ha | sve validno, SRID 4326 |
| Sen1Floods11 | VV/VH raster i hand-label maska 512x512 | isti CRS, transform i dimenzije |
| Stvarni RF test | classified, probability i 35 GeoJSON zona | accuracy 0.9163, F1 0.9157, IoU 0.8445 |

URL-ovi i SHA-256 vrednosti su u `data/official_sources_manifest.json`.

## Demonstraciono i stvarni podaci

Potpuno funkcionalni su baza, CRUD, SQL/GIS alati, raster obrada, ML pipeline,
vektorizacija, PostGIS upis i UI. Seed i sinteticki ML demo ostaju
demonstracioni. Uvezeni su zvanicni RHMZ dnevni snapshot, zvanicna CEMS EMSR086
delineacija za Loznicu i stvarni Sen1Floods11 SAR/rucno oznaceni par iz
Bolivije. Poslednji nije pokrivenost Srbije niti nezavisna validacija modela.
Aplikacija nije sistem za realno upozoravanje na poplave.

## Komande za reprodukciju

```bash
cd /home/student/Desktop/semestar_6/geo_projekat/flood_monitoring_gis
cp .env.example .env                 # samo prvi put
python3 -m venv .venv                # samo prvi put
source .venv/bin/activate
pip install -r requirements.txt      # samo prvi put
docker compose up -d db
python scripts/setup_database.py all
python scripts/download_official_data.py
python scripts/import_official_data.py
python scripts/demo_queries.py
python scripts/generate_spatial_examples.py
python scripts/train_model.py demo --save-postgis
pytest -q
streamlit run app.py
```

Provera aplikacije: `curl -fsS http://127.0.0.1:8501/_stcore/health`.

## Redosled demonstracije pred profesorom

1. Pokazati `docker compose ps` i `python scripts/setup_database.py verify`.
2. Otvoriti Dashboard i objasniti osam pokazatelja.
3. Na Database CRUD strani prikazati WKT/GeoDataFrame, dodati, izmeniti i
   obrisati privremeni zapis.
4. Na SQL Queries izvrsiti jedan JOIN, jedan agregatni i jedan prostorni upit,
   zatim preuzeti CSV.
5. Na GIS Map ukljuciti PostGIS, Geofabrik i raster slojeve i LayerControl.
6. Na Spatial Analysis pokrenuti river buffer i infrastructure intersection,
   prikazati mapu i preuzeti GeoJSON.
7. Na ML strani pokazati Sen1Floods11 stvarni VV/VH raster i rucnu masku,
   zatim trening, metrike, classified/probability raster i vektorizaciju.
8. Upisati ML zonu u PostGIS, izmeniti joj `risk_class`, zatim je prikazati na
   glavnoj mapi sa filterom i tooltip-om.
9. Zavrsiti sa `pytest -q`; jasno razdvojiti seed/demo podatke, zvanicne
   RHMZ/CEMS snapshotove i bolivijski Sen1Floods11 benchmark.

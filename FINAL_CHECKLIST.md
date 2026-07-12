# Finalna tabela uskladjenosti

Revizija je izvrsena 2026-07-12 nad pokrenutim PostGIS kontejnerom i lokalnom
Streamlit aplikacijom. Status `zavrseno` se koristi samo kada postoji izvrsena
demonstracija ili automatski test. Seed i ML demo podaci su sinteticki; dodatni
RHMZ/CEMS zapisi su zvanicni, a Sen1Floods11 je stvarni benchmark uzorak.

## Python SQL

| Zahtev | Status | Fajl u kome je implementiran | Nacin demonstracije | Napomena |
|---|---|---|---|---|
| PostgreSQL/PostGIS i Docker healthcheck | zavrseno | `docker-compose.yml` | `docker compose up -d && docker compose ps` | PostGIS 3.4.3, servis healthy |
| Sedam povezanih tabela | zavrseno | `src/database_setup.py` | `python scripts/setup_database.py verify` | Svaka ima najmanje pet redova |
| Primarni i strani kljucevi | zavrseno | `src/database_setup.py` | Katalog provera vraca 7 PK i 6 FK | FK pravila ukljucuju RESTRICT/CASCADE/SET NULL |
| GIST prostorni i obicni indeksi | zavrseno | `src/database_setup.py` | Katalog provera vraca 5 GIST i 14 ocekivanih indeksa | Metod indeksa se proverava preko `pg_am` |
| Parametrizovani seed/UPSERT | zavrseno | `src/seed_data.py` | Dva uzastopna `setup_database.py all` pokretanja | Brojevi redova ostaju kontrolisani |
| psycopg2 konekcija i transakcije | zavrseno | `src/database.py` | DB integracioni testovi | Commit/rollback i opcioni pool |
| pandas i GeoPandas citanje | zavrseno | `src/crud.py` | `test_all_tables_read_to_dataframe`, `test_spatial_reading_as_wkt_and_geodataframe` | Podrzani bez geom, WKT i GeoDataFrame |
| CRUD svih sedam tabela | zavrseno | `src/crud.py` | `test_crud_roundtrip_for_every_managed_table` | Izolovani FK graf se cisti posle testa |
| Whitelist tabela i kolona | zavrseno | `src/crud.py` | hostile table/column pytest | Dinamicki identifikatori ne dolaze od korisnika |
| Parametrizovani SQL filteri | zavrseno | `src/sql_queries.py` | `test_query_filters_are_passed_as_parameters` | Hostile vrednost ostaje u `params` |
| Deset JOIN/relacionih upita | zavrseno | `src/sql_queries.py` | `python scripts/demo_queries.py` | Svih deset vraca DataFrame |
| Tri prostorna SQL upita | zavrseno | `src/sql_queries.py` | Ista demo skripta | Intersection, DWithin i nearest |
| CSV izvoz SQL rezultata | zavrseno | `src/sql_queries.py` | 13 CSV fajlova ponovo procitano pandas-om | UTF-8 BOM izlaz |
| FK zastita pre brisanja | zavrseno | `src/crud.py` | `test_dependency_message_prevents_delete` | Vraca citljivu poruku |
| Zvanicni RHMZ dnevni uvoz | zavrseno | `src/official_data.py` | 4 zapisa od 2026-07-12 06:00 UTC u bazi | `normal` je aplikacioni default, ne RHMZ alarmna ocena |
| Zvanicna CEMS Srbija delineacija | zavrseno | `src/official_data.py` | 8 EMSR086 zona, validan SRID 4326 | Loznica, istorijski dogadjaj 2014 |

## Python GEO

| Zahtev | Status | Fajl u kome je implementiran | Nacin demonstracije | Napomena |
|---|---|---|---|---|
| SHP, GeoJSON i GeoPackage ulaz | zavrseno | `src/geodata.py` | `test_discovery_load_columns_and_aoi` | Rekurzivno otkrivanje i izbor sloja |
| CRS, prazne i nevalidne geometrije | zavrseno | `src/geodata.py` | GeoPandas unit testovi | Popravka i EPSG:4326 prikaz |
| AOI, limit i generalizacija | zavrseno | `src/geodata.py` | Privremeni GeoJSON test | Stiti UI od velikih slojeva |
| Atributska i prostorna spajanja | zavrseno | `src/geodata.py` | `test_name_joins_keep_unmatched_rows`, `test_spatial_joins_keep_control_rows` | Nespojeni redovi se zadrzavaju |
| Kontrolisani PostGIS import | zavrseno | `src/postgis_import.py` | `test_psycopg2_geodataframe_import` | Samo `gis_` ciljne tabele |
| Raster metadata/statistika | zavrseno | `src/raster_processing.py` | raster pytest skup | Prozorsko/downsampled citanje |
| Reprojekcija i clip rastera | zavrseno | `src/raster_processing.py` | `test_reprojection_and_clipping` | Georeferenciranost se validira |
| Folium raster overlay | zavrseno | `src/raster_processing.py` | PNG preview dodat mapi u finalnoj proveri | EPSG:4326 ImageOverlay |
| Osam overlay operacija | zavrseno | `src/spatial_analysis.py` | `test_eight_overlay_operations_and_area_units` | Metricka obrada EPSG:32634 |
| Topoloski i distance upiti | zavrseno | `src/spatial_analysis.py` | pytest svih predikata, nearest i distance-within | Rezultat se vraca u EPSG:4326 |
| Pet konkretnih GIS rezultata | zavrseno | `scripts/generate_spatial_examples.py` | `outputs/vectors/spatial_analysis_manifest.json` | Svi validni, citljivi i sacuvani |
| GeoJSON/CSV/PostGIS rezultat analize | zavrseno | `pages/5_Spatial_Analysis.py` | Streamlit smoke + import/export testovi | PostGIS cilj mora imati `gis_` prefiks |

## Python ML

| Zahtev | Status | Fajl u kome je implementiran | Nacin demonstracije | Napomena |
|---|---|---|---|---|
| Raster/maska validacija i poravnanje | zavrseno | `src/ml_training.py` | `test_channel_mapping_indices_and_input_validation` | CRS, grid, transform, klase 0/1/255 |
| Izbor kanala i NDWI/MNDWI/NDVI | zavrseno | `src/ml_training.py` | test izabranih Green/NIR/NDWI atributa | Konfiguracija se cuva uz model |
| Ciscenje i balansirano uzorkovanje | zavrseno | `src/ml_training.py` | kompletan sinteticki pipeline | NoData/NaN/Inf se odbacuju |
| RandomForestClassifier trening | zavrseno | `src/ml_training.py` | `python scripts/train_model.py demo` | Demo nije realna validacija |
| Metrike i grafikoni | zavrseno | `src/ml_training.py` | JSON/CSV/PNG artefakti otvoreni tokom testa | Accuracy, precision, recall, F1, IoU |
| Joblib model i konfiguracija | zavrseno | `src/ml_training.py` | Model ponovo ucitan za predikciju | Pamti feature options |
| Blokovska predikcija | zavrseno | `src/ml_prediction.py` | kompletan ML test | Ne zahteva citanje celog velikog rastera |
| Classified/probability GeoTIFF | zavrseno | `src/ml_prediction.py` | Finalna metadata provera | CRS/transform/dimenzije ocuvani |
| Binarna vektorizacija | zavrseno | `src/vectorization.py` | `test_complete_synthetic_pipeline_and_postgis` | Samo klasa 1 |
| Area/confidence filter i MultiPolygon | zavrseno | `src/vectorization.py` | Sinteticki rezultat: 1 validna zona | Izlaz EPSG:4326 |
| GeoJSON i PostGIS UPSERT | zavrseno | `src/vectorization.py` | Dvostruki UPSERT i DB provera | Stabilni `zone_name` sprecava duplikate |
| Izmena atributa bez gubitka geometrije | zavrseno | `pages/6_ML_Flood_Detection.py`, `src/crud.py` | Hash geometrije pre/posle izmene isti | Potvrdjeno u end-to-end proveri |
| Stvarni SAR/rucno oznaceni ML par | zavrseno | `src/official_data.py`, `scripts/import_official_data.py` | Sen1Floods11 512x512 trening: F1 0.9157, IoU 0.8445 | Uzorak je iz Bolivije, nije validacija za Srbiju |

## Streamlit UI

| Zahtev | Status | Fajl u kome je implementiran | Nacin demonstracije | Napomena |
|---|---|---|---|---|
| Dashboard | zavrseno | `pages/1_Dashboard.py` | AppTest: 8 metrika i grafikoni | Jasna DB greska kada servis ne radi |
| Database CRUD | zavrseno | `pages/2_Database_CRUD.py` | AppTest + CRUD integracioni test | Create/update/delete ciste cache i rade rerun |
| SQL Queries | zavrseno | `pages/3_SQL_Queries.py` | AppTest izvrsava registrovani SELECT | Nema proizvoljnog SQL editora |
| GIS Map | zavrseno | `pages/4_GIS_Map.py` | AppTest + Folium HTML test | OSM, vektori, rasteri i LayerControl |
| Spatial Analysis | zavrseno | `pages/5_Spatial_Analysis.py` | AppTest + 5 sacuvanih rezultata | Tabela, mapa, download i PostGIS |
| ML Flood Detection | zavrseno | `pages/6_ML_Flood_Detection.py` | AppTest sedam tabova + kompletan pipeline | Upload, trening, predikcija i edit |
| Session state medjurezultati | zavrseno | `pages/3_SQL_Queries.py`, `pages/4_GIS_Map.py`, `pages/5_Spatial_Analysis.py`, `pages/6_ML_Flood_Detection.py` | Smoke testovi i rerun provera | Poravnata maska ostaje aktivna |
| Mape i layer control | zavrseno | `src/map_utils.py`, `pages/4_GIS_Map.py` | Renderovani Folium HTML sadrzi sloj i control | ML rasteri su nezavisni overlay-i |
| Download dugmad | zavrseno | `pages/2_Database_CRUD.py`, `pages/3_SQL_Queries.py`, `pages/5_Spatial_Analysis.py`, `pages/6_ML_Flood_Detection.py` | CSV ponovo ucitan, GeoJSON otvoren, GeoTIFF otvoren Rasterio-m | Formati su validni |
| Razumljive greske za nedostajuce podatke | zavrseno | sve `pages/` stranice | AppTest i raster bez CRS test | UI ne prikazuje sirovi traceback kao glavni odgovor |
| ML slojevi i filteri na glavnoj mapi | zavrseno | `pages/4_GIS_Map.py` | AppTest + Folium render provera | Datum, risk, area i confidence |

## Zakljucak

Sve obavezne stavke imaju status `zavrseno` i demonstracioni dokaz. Projekat je
funkcionalni akademski prototip sa zvanicnim snapshotovima i jednim stvarnim
benchmark ML parom. Operativno upozoravanje nije uradjeno: zahteva kontinuirane
zvanicne feedove, srpske dogadjajno uskladjene raster/label parove, kalibrisane
pragove, autentikaciju, monitoring i produkcionu infrastrukturu.

# Vodic za odbranu projekta

## 1. Projekat u jednoj recenici

Ovo je GIS aplikacija koja cuva podatke o rekama, naseljima, mernim stanicama,
vodostajima, infrastrukturi i poplavama, omogucava SQL i prostorne analize, a
zatim koristi Random Forest model da iz georeferenciranog satelitskog rastera
izdvoji poplavljene piksele i pretvori ih u poligone na interaktivnoj mapi.

Jednostavnije:

1. Podaci ulaze iz baze, vektorskih fajlova ili rastera.
2. Python ih proverava i obradjuje.
3. PostGIS ih cuva i prostorno pretrazuje.
4. ML model klasifikuje piksele na poplavljeno/nepoplavljeno.
5. Raster rezultat se pretvara u vektorske poligone.
6. Streamlit sve prikazuje korisniku kroz tabele, forme, grafikone i mape.

## 2. Velika slika arhitekture

```text
RHMZ / Copernicus / Geofabrik / GeoTIFF / korisnicki unos
                         |
                         v
              Python validacija i obrada
        pandas / GeoPandas / Rasterio / Shapely
                         |
             +-----------+-----------+
             |                       |
             v                       v
     PostgreSQL + PostGIS      scikit-learn ML
             |                       |
             |                classified raster
             |                probability raster
             |                       |
             |                raster -> poligoni
             |                       |
             +-----------+-----------+
                         |
                         v
               Streamlit + Folium UI
```

Najvaznija ideja je razdvajanje odgovornosti:

- baza cuva podatke i izvrsava SQL;
- Python moduli sadrze poslovnu, GIS i ML logiku;
- Streamlit stranice pozivaju te module i prikazuju rezultat;
- UI ne sadrzi proizvoljan SQL niti direktno menja fajlove bez validacije.

## 3. Python

Python je glavni programski jezik projekta. Izabran je zato sto ima vrlo dobar
ekosistem za baze, GIS, rastere, masinsko ucenje i web prototipe.

U projektu Python:

- cita `.env` konfiguraciju;
- povezuje se sa PostgreSQL bazom;
- pravi tabele i seed podatke;
- izvrsava CRUD i imenovane SQL upite;
- cita i obradjuje vektore i rastere;
- trenira i koristi ML model;
- pokrece Streamlit korisnicki interfejs;
- izvrsava automatske testove.

Kod je podeljen na `src/`, `scripts/`, `pages/` i `tests/`. Time je logika
odvojena od prikaza i komandnih skripti.

## 4. PostgreSQL

PostgreSQL je relaciona baza podataka. Relaciona znaci da podatke cuva u
tabelama koje su povezane kljucevima.

Primer veze:

```text
rivers.id <--- settlements.river_id
rivers.id <--- monitoring_stations.river_id
monitoring_stations.id <--- water_measurements.station_id
```

Zasto nije koriscen samo CSV:

- baza garantuje tipove i ogranicenja;
- vise tabela moze bezbedno da se poveze;
- strani kljucevi sprecavaju neispravne veze;
- upiti, filteri i sortiranje su efikasniji;
- transakcije cuvaju konzistentnost;
- vise korisnika moze raditi nad istim podacima.

Sedam glavnih tabela:

| Tabela | Sta cuva |
|---|---|
| `rivers` | reke, tip, duzinu, protok, rizik i linijsku geometriju |
| `settlements` | naselja, populaciju, nadmorsku visinu, rizik i tacku |
| `monitoring_stations` | merne stanice i njihove lokacije |
| `water_measurements` | vreme merenja, vodostaj, protok i temperaturu |
| `infrastructure_objects` | mostove, nasipe, pumpe, luke i tacke |
| `flood_events` | datum, ozbiljnost i posledice poplavnog dogadjaja |
| `flood_zones` | poligone poplavljenih zona i njihove atribute |

### Primarni i strani kljucevi

Primarni kljuc, na primer `rivers.id`, jedinstveno identifikuje red.

Strani kljuc, na primer `settlements.river_id`, pokazuje na red iz druge
tabele. On garantuje da naselje ne moze da pokazuje na reku koja ne postoji.

### Ogranicenja

`CHECK` ogranicenja dozvoljavaju samo smislene vrednosti, na primer:

- `risk_class`: low, medium, high ili extreme;
- `alert_status`: normal, warning ili critical;
- `confidence`: od 0 do 1.

Vodostaj sme biti negativan. To nije greska: RHMZ vodostaj meri u odnosu na
kotiranu nulu vodomera, pa vrednost moze biti ispod te referentne kote.

### Indeksi

Indeks je slican indeksu u knjizi: ubrzava pronalazenje podataka.

- B-tree indeksi ubrzavaju FK i datumske filtere.
- GIST prostorni indeksi ubrzavaju pitanja kao sto su `intersects`, `within`,
  `nearest` i `distance within`.

## 5. PostGIS

PostGIS je prosirenje PostgreSQL-a koje dodaje GIS tipove i funkcije.

Bez PostGIS-a baza zna brojeve i tekst, ali ne zna sta je tacka, linija,
poligon, rastojanje ili prostorni presek.

Korisceni tipovi:

- `Point` za naselja, stanice i infrastrukturu;
- `LineString` za reke;
- `MultiPolygon` za poplavne zone;
- SRID `4326` za geografske koordinate longitude/latitude.

Vazne funkcije:

| Funkcija | Namena |
|---|---|
| `ST_MakePoint` | pravi tacku od longitude i latitude |
| `ST_SetSRID` | dodeljuje koordinatni sistem geometriji |
| `ST_GeomFromText` | pravi geometriju iz WKT teksta |
| `ST_GeomFromGeoJSON` | pravi geometriju iz GeoJSON-a |
| `ST_Intersects` | proverava da li se geometrije seku |
| `ST_DWithin` | proverava da li su objekti unutar rastojanja |
| `ST_Distance` | racuna rastojanje |
| `ST_IsValid` | proverava ispravnost geometrije |
| `ST_SRID` | vraca koordinatni sistem |

## 6. Docker i Docker Compose

Docker pokrece bazu u izolovanom kontejneru. Time nije potrebno rucno
instalirati i konfigurisati PostgreSQL/PostGIS na svakom racunaru.

`docker-compose.yml` definise:

- image `postgis/postgis:16-3.4`;
- ime baze, korisnika i lozinku iz `.env`;
- mapiranje host porta na port 5432 u kontejneru;
- volume `postgis_data` da podaci prezive restart;
- healthcheck preko `pg_isready`.

Komanda:

```bash
docker compose up -d db
```

`-d` znaci da kontejner radi u pozadini.

## 7. `.env` i python-dotenv

`.env` cuva lokalnu konfiguraciju:

```text
POSTGRES_DB
POSTGRES_USER
POSTGRES_PASSWORD
POSTGRES_HOST
POSTGRES_PORT
```

`python-dotenv` ucitava te vrednosti u Python. Lozinka se zato ne upisuje
direktno u kod. `.env` je u `.gitignore`, a `.env.example` pokazuje strukturu
bez deljenja stvarnih tajni.

`src/config.py` proverava da li vrednosti postoje, da li su port i pool brojevi
pozitivni i da minimalna velicina pool-a nije veca od maksimalne.

## 8. psycopg2

`psycopg2` je Python drajver za PostgreSQL. On salje SQL naredbe bazi i vraca
rezultate Python kodu.

`src/database.py` obezbedjuje:

- pravljenje konekcije;
- context manager za konekciju i cursor;
- `commit` kada operacija uspe;
- `rollback` kada se desi greska;
- opciono ponovno koriscenje konekcija kroz `SimpleConnectionPool`.

### Parametrizovani SQL

Vrednosti se ne ubacuju spajanjem stringova:

```python
cursor.execute("SELECT * FROM rivers WHERE id = %s", (river_id,))
```

Ovo sprecava SQL injection. Naziv tabele ne moze biti `%s` parametar, pa se
zato proverava kroz whitelist i pravi sa `psycopg2.sql.Identifier`.

## 9. CRUD

CRUD je skracenica za:

- Create - dodavanje;
- Read - citanje;
- Update - izmena;
- Delete - brisanje.

`src/crud.py` podrzava svih sedam tabela. `TABLE_SPECS` je whitelist dozvoljenih
tabela i kolona. Pre brisanja proveravaju se zavisni redovi, pa korisnik dobija
razumljivu poruku umesto nejasne FK greske.

UPSERT znaci: ubaci red ako ne postoji, a ako postoji red sa istim jedinstvenim
kljucem, azuriraj ga. Koristi se za seed i zvanicne izvore da ponovno pokretanje
ne pravi duplikate.

## 10. pandas

`pandas` radi sa tabelarnim podacima kroz `DataFrame`.

U projektu se koristi za:

- rezultate SQL upita;
- filtriranje i sortiranje tabela;
- prikaz u Streamlit-u;
- CSV izvoz;
- agregacije za Dashboard;
- tabelarne atribute GIS slojeva.

DataFrame nema posebno znanje o geometriji. Ako geometrija treba da ostane GIS
objekat, koristi se GeoPandas.

## 11. GeoPandas

GeoPandas prosiruje pandas sa kolonom `geometry` i CRS informacijom.

`GeoDataFrame` moze da:

- ucita SHP, GeoJSON i GeoPackage;
- ucita PostGIS geometriju;
- promeni CRS;
- izvrsi spatial join;
- radi clip, buffer, intersection i druge overlay operacije;
- sacuva GeoJSON ili upise sloj u PostGIS.

Primer spatial join-a: infrastruktura se spaja sa poplavnom zonom ako tacka
infrastrukture preseca poligon zone.

## 12. Shapely

Shapely predstavlja i obradjuje pojedinacne geometrije u Pythonu.

Koristi se za:

- Point, LineString, Polygon i MultiPolygon objekte;
- proveru i popravku nevalidne geometrije;
- `buffer(0)`/`make_valid` popravke;
- `unary_union` spajanje susednih poligona;
- WKT i GeoJSON konverziju.

GeoPandas radi sa celim tabelama, a Shapely sa samim geometrijskim objektima.

## 13. CRS i EPSG

CRS opisuje kako brojevi koordinata odgovaraju stvarnoj lokaciji na Zemlji.

### EPSG:4326

- longitude/latitude;
- pogodan za cuvanje i web mapu;
- nije dobar za precizno racunanje metara i povrsine.

### EPSG:32634

- UTM zona 34N;
- koordinate su u metrima;
- pogodna za Srbiju;
- koristi se za buffer, rastojanje i povrsinu.

Za podatke van Srbije kod automatski procenjuje lokalnu UTM zonu. To je vazno
za Sen1Floods11 uzorak iz Bolivije, gde zona 34N ne bi dala ispravnu povrsinu.

Pravilo za odbranu: prikaz i baza su EPSG:4326, a metrike se racunaju u
odgovarajucem projektovanom CRS-u.

## 14. Vektorski podaci

Vektor predstavlja diskretne objekte:

- tacke: stanice i naselja;
- linije: reke i putevi;
- poligoni: poplavne zone i administrativne granice.

Podrzani formati:

- Shapefile: vise povezanih fajlova `.shp`, `.dbf`, `.shx`, `.prj`;
- GeoJSON: citljiv JSON, dobar za web i razmenu;
- GeoPackage: SQLite kontejner sa vise slojeva.

Geofabrik daje OSM slojeve Srbije: puteve, zgrade, vodotokove, naselja,
landuse i administrativne granice.

## 15. Rasterio i rasteri

Raster je mreza piksela. Svaki piksel moze imati jednu ili vise vrednosti.

Primeri:

- DEM: visina;
- Sentinel-2: spektralni kanali;
- Sentinel-1: SAR VV/VH kanali;
- label maska: klasa piksela;
- probability raster: verovatnoca poplave.

`Rasterio` cita GeoTIFF i cuva:

- piksel vrednosti;
- CRS;
- affine transform;
- dimenzije;
- broj kanala;
- NoData vrednost;
- geografske granice.

Affine transform govori gde se svaki red i kolona rastera nalaze u prostoru.
Zato raster i maska moraju imati isti CRS, transform, sirinu i visinu.

Za velike rastere koristi se prozorsko/blokovsko citanje. Time se ne ucitava
ceo fajl u RAM odjednom.

## 16. Folium i streamlit-folium

Folium pravi interaktivne Leaflet web mape iz Python koda.

Podrzava:

- OpenStreetMap podlogu;
- GeoJSON slojeve;
- markere i klastere;
- tooltip;
- legendu;
- `ImageOverlay` za raster preview;
- `LayerControl` za ukljucivanje i iskljucivanje slojeva.

`streamlit-folium` ubacuje Folium mapu u Streamlit i vraca klikove/nacrtane
geometrije nazad Python aplikaciji.

## 17. Prostorne analize

Sve operacije sa metrima i povrsinama rade se u metrickom CRS-u.

| Operacija | Prosto objasnjenje |
|---|---|
| Clip | odseci objekte samo na podrucje interesa |
| Buffer | napravi zonu zadatog rastojanja oko objekta |
| Intersection | zadrzi zajednicki deo dva sloja |
| Union | spoji geometrije u zajednicku celinu |
| Difference | oduzmi poplavne zone od AOI i dobij bezbedni deo |
| Symmetric difference | delovi koji pripadaju samo jednom sloju |
| Within | objekat je potpuno unutar drugog |
| Contains | objekat sadrzi drugi objekat |
| Intersects | objekti imaju bilo koju zajednicku tacku |
| Touches | dodiruju se granicama, bez unutrasnjeg preseka |
| Overlaps | delimicno se preklapaju |
| Crosses | jedan objekat prolazi kroz drugi |
| Nearest | pronadji najblizi objekat |
| Distance within | pronadji objekte blize od zadatog praga |

## 18. scikit-learn i Random Forest

`scikit-learn` je biblioteka za masinsko ucenje. Koriscen je
`RandomForestClassifier`.

Random Forest je skup velikog broja decision tree modela. Svako stablo donosi
odluku, a konacna klasa se dobija glasanjem stabala.

Zasto Random Forest:

- radi dobro sa numerickim atributima;
- ne zahteva neuronsku mrezu ili GPU;
- moze da nauci nelinearne odnose;
- podrzava `predict_proba`;
- daje feature importance;
- dobar je za akademski i tabularni pixel-classification prototip.

### Atributi jednog piksela

Model dobija vrednosti iz izabranih raster kanala. Za opticki Sentinel-2 moze
dobiti i indekse:

```text
NDWI  = (Green - NIR)   / (Green + NIR)
MNDWI = (Green - SWIR1) / (Green + SWIR1)
NDVI  = (NIR - Red)     / (NIR + Red)
```

- NDWI naglasava vodu pomocu Green i NIR;
- MNDWI cesto bolje razdvaja vodu i izgradjene povrsine;
- NDVI naglasava vegetaciju.

Mali epsilon sprecava deljenje nulom.

Sentinel-1 je radar, ne opticki senzor. Njegovi VV/VH kanali nemaju Green,
NIR ili SWIR znacenje, pa se NDWI/MNDWI/NDVI ne racunaju.

### Trening skup

Label maska koristi:

- 0: nepoplavljeno;
- 1: poplavljeno/voda prema label ugovoru;
- 255: NoData, piksel se ignorise.

Priprema uklanja NoData, NaN i beskonacne vrednosti, ogranicava broj piksela,
balansira klase i deli podatke sa `train_test_split(..., stratify=y)`.

`random_state=42` omogucava ponovljiv rezultat.

### Hiperparametri

- `n_estimators`: broj stabala; vise je stabilnije, ali sporije i vece;
- `max_depth`: maksimalna dubina stabla;
- `min_samples_leaf`: minimalan broj uzoraka u listu, smanjuje overfitting;
- `class_weight`: daje veci znacaj redjoj klasi;
- `test_size`: procenat izdvojen za evaluaciju;
- `max_training_pixels`: kontrolise memoriju i vreme.

## 19. Evaluacione metrike

Za poplavljenu klasu:

- Accuracy: procenat svih tacnih odluka;
- Precision: od svega oznacenog kao poplava, koliko stvarno jeste poplava;
- Recall: od svih stvarno poplavljenih piksela, koliko je model pronasao;
- F1: ravnoteza precision i recall;
- IoU/Jaccard: odnos preseka predikcije i reference prema njihovoj uniji;
- Confusion matrix: broj true/false positive/negative odluka.

Kod poplava accuracy sama nije dovoljna. Ako je 99% slike suvo, model koji sve
proglasi suvim moze imati 99% accuracy, a recall poplave 0. Zato se gledaju F1,
IoU, precision, recall i matrica zajedno.

Stvarni Sen1Floods11 test jednog cipa dao je priblizno:

- accuracy 0.9163;
- precision 0.9219;
- recall 0.9095;
- F1 0.9157;
- IoU 0.8445.

Ovo je holdout iz istog cipa, ne nezavisna validacija na Srbiji.

## 20. joblib

`joblib` serijalizuje istrenirani model u `.joblib` fajl. Uz model se cuvaju:

- mapiranje kanala;
- izabrani kanali;
- ukljuceni indeksi;
- imena atributa;
- broj ocekivanih raster kanala;
- hiperparametri i izvor podataka.

Predikcija zato moze da proveri da li novi raster odgovara modelu.

## 21. Vektorizacija rastera

ML prvo daje raster klase 0/1/255. Za upis u `flood_zones` potreban je poligon.

Tok:

1. `rasterio.features.shapes` pronalazi povezane regione klase 1.
2. Nevalidne geometrije se popravljaju.
3. Susedni poligoni se po izboru spajaju.
4. Racuna se povrsina u lokalnom UTM CRS-u.
5. Mali poligoni se uklanjaju.
6. Iz probability rastera racuna se prosecan confidence.
7. Dodaju se ID, datum, izvor, model i risk class.
8. Rezultat se pretvara u EPSG:4326 MultiPolygon.
9. Cuva se kao GeoJSON ili UPSERT-uje u PostGIS.

## 22. Streamlit

Streamlit pretvara Python skripte u web aplikaciju bez pisanja posebnog React
frontenda i REST API-ja.

Svaka promena widgeta ponovo izvrsava stranicu od vrha. Zato se koristi
`st.session_state` za cuvanje medjurezultata i `st.cache_data` za podatke koje
ne treba stalno ponovo citati.

Sest stranica:

1. Dashboard: KPI i grafikoni.
2. Database CRUD: pregled, dodavanje, izmena i brisanje.
3. SQL Queries: samo unapred definisani bezbedni upiti.
4. GIS Map: PostGIS, Geofabrik, vektorski, raster i ML slojevi.
5. Spatial Analysis: overlay i prostorni upiti.
6. ML Flood Detection: sedam koraka od ulaza do PostGIS-a.

## 23. matplotlib

Matplotlib pravi staticke grafikone:

- confusion matrix PNG;
- feature importance PNG.

Streamlit zatim samo prikazuje sacuvane slike.

## 24. pytest

Pytest automatski proverava da izmene nisu pokvarile projekat.

Testovi pokrivaju:

- `.env` konfiguraciju;
- whitelist i CRUD;
- SQL parametrizaciju;
- PostGIS integraciju;
- geometrije i CRS;
- vektorske join-ove;
- raster metadata, reprojekciju i preview;
- prostorne operacije;
- NDWI i pripremu ML atributa;
- trening, predikciju i vektorizaciju;
- RHMZ parser i Sen1Floods11 label konverziju;
- ucitavanje svih Streamlit stranica.

Trenutni rezultat je 36 prolaznih testova. Jedan warning namerno proverava
ponasanje rastera bez georeferenciranja.

## 25. Stvarni i sinteticki podaci

Ovo moras jasno reci na odbrani.

### Sinteticki

- pocetnih pet seed redova po tabeli;
- demo vodostaji i dogadjaji;
- mali sinteticki visekanalni ML raster i maska;
- savrsene demo metrike 1.0.

### Stvarni i zvanicni

- RHMZ dnevni snapshot za cetiri stanice;
- Copernicus EMSR086 istorijski flood poligoni za Loznicu;
- Geofabrik/OSM slojevi Srbije.

### Stvarni benchmark, ali nije Srbija

- Sen1Floods11 Sentinel-1 VV/VH cip;
- rucno oznacena QC maska;
- stvarni RF rezultat F1 oko 0.916.

Zvanicni CEMS poligoni za Srbiju i Sen1Floods11 raster nisu isti dogadjaj i ne
smeju se predstavljati kao trening par. Izvorni komercijalni SAR snimak na
osnovu kog je napravljen istorijski CEMS proizvod nije otvoren kao nas
ML-ready GeoTIFF.

## 26. Bezbednost i pouzdanost

- SQL vrednosti su parametrizovane.
- Tabele i kolone su whitelist-ovane.
- `.env` je ignorisan u Git-u.
- FK sprecava neispravne veze.
- transakcija radi rollback na gresku;
- GeoJSON/WKT se validiraju;
- CRS i geometrije se proveravaju;
- veliki fajlovi imaju limite i downsampling;
- opasni proizvoljni SQL nije dostupan u UI-u;
- brisanje zahteva potvrdu;
- UPSERT sprecava nekontrolisane duplikate;
- provenance manifest cuva URL i SHA-256 stvarnih izvora.

## 27. Vazne odluke koje treba da umes da objasnis

### Zasto PostGIS, a ne samo GeoPandas?

GeoPandas je odlican za obradu u memoriji, ali PostGIS trajno cuva povezane
podatke, garantuje integritet, omogucava SQL i koristi prostorne indekse.

### Zasto EPSG:4326 u bazi, a UTM za metrike?

4326 je univerzalan za razmenu i web mapu. Longitude/latitude nisu metri, pa
se povrsina i rastojanje racunaju u projektovanom UTM CRS-u.

### Zasto Random Forest?

Jednostavniji je za objasnjenje i pokretanje od deep learning modela, radi na
CPU-u, daje verovatnocu i importance i odgovara ogranicenom akademskom skupu.

### Zasto prozorska predikcija?

Veliki satelitski raster moze imati milione piksela i ne mora stati u RAM.
Blokovska predikcija obradjuje mali deo, zapisuje rezultat i nastavlja.

### Zasto MultiPolygon u `flood_zones`?

Jedna zona moze imati vise odvojenih poplavljenih delova. MultiPolygon moze da
predstavi i jedan i vise poligona u konzistentnom tipu kolone.

### Zasto se ne tvrdi da je aplikacija alarmni sistem?

Operativni alarm zahteva kontinuirani zvanicni feed, vremensku validaciju,
kalibrisane pragove, nezavisno testiran model, redundansu, monitoring,
autentikaciju i odgovornost nad upozorenjima. Projekat je funkcionalni
analiticki prototip, ne sertifikovan sistem civilne zastite.

## 28. Moguca pitanja profesora i kratki odgovori

### Sta je GIS?

Sistem za cuvanje, obradu, analizu i prikaz podataka koji imaju lokaciju.

### Razlika izmedju rastera i vektora?

Raster je mreza piksela. Vektor predstavlja objekte tackama, linijama i
poligonima.

### Sta je SRID?

Numericki identifikator koordinatnog sistema geometrije, na primer 4326.

### Sta je spatial join?

Spajanje redova na osnovu prostornog odnosa umesto jednakosti ID-a ili teksta.

### Sta je GIST indeks?

PostgreSQL indeks pogodan za geometrijske opsege, koji ubrzava prostorne upite.

### Razlika JOIN i spatial JOIN?

Obican JOIN koristi atribute/kljuceve. Spatial JOIN koristi odnos geometrija.

### Sta je NoData?

Vrednost koja znaci da piksel nema validno merenje i ne ulazi u analizu.

### Zasto labela mora biti poravnata sa rasterom?

Model uci atribut i klasu istog piksela. Ako grid nije isti, atribut bi dobio
pogresnu klasu.

### Sta je overfitting?

Model zapamti trening podatke, ali lose radi na novim podacima. Ogranicava se
test skupom, `min_samples_leaf`, dubinom i nezavisnom validacijom.

### Zasto su sinteticke metrike 1.0?

Sinteticki podaci su namerno lako razdvojivi da provere tehnicki pipeline. To
nije dokaz kvaliteta na stvarnom svetu.

### Da li je stvarni model validiran za Srbiju?

Ne. Stvarni test koristi Sen1Floods11 cip iz Bolivije. CEMS Srbija poligoni su
zvanicni, ali nisu uskladjeni sa tim rasterom. To je jasno dokumentovano.

### Kako se sprecavaju duplikati?

Jedinstvena ogranicenja i `ON CONFLICT DO UPDATE` UPSERT.

### Kako se cuva geometrija pri izmeni atributa?

CRUD `update` menja samo prosledjene kolone. Ako geometrija nije prosledjena,
SQL je ne dodiruje.

## 29. Predlozeni redosled odbrane

1. U dve recenice objasni problem i cilj.
2. Pokazi arhitekturu iz ovog dokumenta.
3. Pokazi Docker `healthy` i DB verification.
4. Na Dashboard-u objasni KPI.
5. Pokazi sedam tabela i njihove veze.
6. Uradi jedan CRUD primer.
7. Izvrsi jedan JOIN i jedan prostorni SQL upit.
8. Na GIS mapi ukljuci reke, stanice, CEMS zone i raster.
9. Pokreni buffer ili intersection.
10. Na ML strani izaberi Sen1Floods11 raster i rucnu masku.
11. Objasni VV/VH i zasto nema NDWI.
12. Pokazi metrike, confusion matrix i importance.
13. Pokazi classified i probability raster.
14. Vektorizuj rezultat i objasni area/confidence filter.
15. Pokazi PostGIS zonu i tooltip na mapi.
16. Zavrsno pokazi `pytest -q` i jasno navedi ogranicenja.

## 30. Kratak govor za pocetak odbrane

> Projekat predstavlja kompletnu Python GIS aplikaciju za monitoring recnih
> tokova i poplavnih zona. Podaci se cuvaju u PostgreSQL/PostGIS bazi sa sedam
> povezanih tabela. Python sloj preko psycopg2, pandas, GeoPandas, Rasterio i
> Shapely obezbedjuje CRUD, SQL izvestaje, GIS i raster obradu. Random Forest
> klasifikuje piksele na poplavljeno i nepoplavljeno, a rezultat se zatim
> vektorizuje i cuva u PostGIS. Streamlit i Folium daju korisniku dashboard,
> forme, analize i interaktivnu mapu. Projekat sadrzi sinteticki demo, zvanicne
> RHMZ/Copernicus snapshotove i stvarni Sen1Floods11 benchmark, uz jasno
> dokumentovano ogranicenje da ovo nije operativni alarmni sistem.

## 31. Komande koje treba da znas

```bash
cd /home/student/Desktop/semestar_6/geo_projekat/flood_monitoring_gis
source .venv/bin/activate
docker compose up -d db
docker compose ps
python scripts/setup_database.py verify
python scripts/demo_queries.py
python scripts/generate_spatial_examples.py
python scripts/import_official_data.py
pytest -q
streamlit run app.py
```

Adresa aplikacije je `http://localhost:8501`.

## 32. Sta obavezno ne treba tvrditi

- Nemoj reci da su svi podaci zvanicni: seed i demo su sinteticki.
- Nemoj reci da je Sen1Floods11 uzorak iz Srbije: iz Bolivije je.
- Nemoj reci da je F1 0.9157 validacija za Srbiju: nije.
- Nemoj reci da accuracy 1.0 pokazuje savrsen model: to je sinteticki demo.
- Nemoj reci da je confidence isto sto i naucna sigurnost ili verovatnoca
  stvarne katastrofe: to je izlaz klasifikatora.
- Nemoj reci da aplikacija salje operativna upozorenja: ona analizira i
  prikazuje podatke.

Najbolja odbrana nije da projekat predstavis kao savrsen, vec da jasno pokazes
sta radi, zasto je tehnicki ispravno, kako je testirano i gde su granice.

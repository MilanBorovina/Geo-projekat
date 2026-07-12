# Status projekta

## Faza 0 - pocetna struktura

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- kreirana je trazena struktura direktorijuma;
- dodat je pocetni Streamlit ulaz i kostur svih sest stranica;
- dodat je spisak Python zavisnosti;
- definisan je PostGIS servis kroz Docker Compose;
- dodat je primer konfiguracije bez stvarnih poverljivih podataka;
- podeseno je ignorisanje lokalnih tajni, virtuelnog okruzenja, velikih GIS
  podataka, modela i generisanih rezultata;
- dokumentovane su komande za prvo pokretanje.

### Provera

- proverena je struktura fajlova;
- proverena je Python sintaksa pocetnih `.py` fajlova;
- funkcionalni testovi GIS/CRUD/ML logike nisu primenljivi jer ti moduli jos
  nisu implementirani;
- Docker i instalacija zavisnosti nisu pokretani u ovoj fazi.

## Faza 1 - PostgreSQL/PostGIS sloj

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- validirano ucitavanje `.env` konfiguracije;
- psycopg2 konekcija, context manager-i, commit/rollback i opcioni
  `SimpleConnectionPool`;
- automatsko aktiviranje PostGIS ekstenzije;
- sedam povezanih tabela sa tipovima, CHECK, UNIQUE, primarnim i stranim
  kljucevima;
- pet GIST prostornih indeksa i devet FK/datumskih indeksa;
- 35 smislenih, jasno oznacenih sinteticnih demonstracionih redova;
- idempotentni parametrizovani INSERT/UPSERT tok;
- CLI akcije `setup`, `seed`, `all` i `verify`;
- provera verzije, tabela, redova, geometrija, SRID-a i stranih kljuceva.

### Rezultati provere

- PostgreSQL 16 i PostGIS 3.4.3 dostupni;
- svih sedam tabela postoji;
- svaka tabela ima tacno pet demonstracionih redova;
- ponovljeni seed nije promenio broj redova;
- sve geometrije su validne i imaju SRID 4326;
- pronadjeno je svih sest ocekivanih stranih kljuceva;
- pronadjeno je svih 14 eksplicitno definisanih indeksa;
- Python sintaksa je proverena;
- lokalni PostGIS kontejner je `healthy` na host portu `5433`, jer je `5432`
  vec zauzet lokalnim PostgreSQL servisom.

### Napomena

Vrednosti vodostaja, protoka, dogadjaja i zona su sinteticne i sluze samo za
demonstraciju. Ne predstavljaju zvanicna hidroloska merenja ili procene rizika.

## Faza 2 - CRUD, DataFrame i imenovani upiti

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- whitelist specifikacije svih sedam tabela i njihovih kolona;
- pandas citanje bez binarne geometrije i sa WKT geometrijom;
- GeoPandas `read_postgis` citanje prostornih tabela;
- genericki `read_all`, `read_by_id`, `create`, `update` i `delete`;
- jednakost, poredjenje, `contains` i `in` filteri;
- validirano sortiranje, limit i offset paginacija;
- Point unos preko `ST_SetSRID(ST_MakePoint(...), 4326)`;
- WKT i GeoJSON unos preko `ST_GeomFromText` i `ST_GeomFromGeoJSON`;
- provera zavisnih redova pre brisanja;
- deset imenovanih relacionih/JOIN i tri prostorna upita;
- CSV serijalizacija i izvoz rezultata;
- demonstraciona skripta koja izvrsava svih 13 upita;
- unit i integracioni testovi.

### Rezultati provere

- svih devet testova prolazi;
- CRUD create/read/update/filter/paginate/delete tok prolazi;
- nepoznate tabele, kolone i filteri se odbijaju;
- brisanje Dunava je pravilno odbijeno zbog zavisnih redova;
- WKT LineString, koordinatni Point i GeoJSON Polygon unosi prolaze;
- GeoDataFrame ima EPSG:4326 i validne geometrije;
- svih 13 imenovanih upita je uspesno izvrseno;
- demonstracija je napravila 13 CSV fajlova;
- upit preseka je pronasao dva demo infrastrukturna objekta u zonama;
- najbliza stanica je vracena za svih pet naselja.

## Faza 3 - Streamlit interfejs baze

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- pocetna stranica sa proverom konekcije i navigacijom;
- dashboard sa osam KPI pokazatelja i cetiri grafikona;
- izbor svih sedam tabela kroz `selectbox`;
- Prikaz, Dodavanje, Izmena i Brisanje tabovi;
- pretraga, filter, sortiranje, paginacija i CSV preuzimanje;
- automatske forme prema whitelist specifikaciji kolona;
- citljivi FK izbori bez pamcenja numerickih ID vrednosti;
- Point koordinate i izbor lokacije klikom na Folium mapu;
- WKT/GeoJSON upload/unos i Folium Draw za linije i poligone;
- unapred popunjene forme za izmenu;
- potvrda i citljiva FK poruka pre brisanja;
- UI svih 13 registrovanih SQL upita sa namenskim filterima;
- broj rezultata, DataFrame prikaz i CSV preuzimanje;
- jasna uputstva kada PostGIS baza nije dostupna.

### Rezultati provere

- kompletan test paket: 13 testova prolazi;
- Streamlit smoke testovi: 4 stranice prolaze;
- pocetna stranica se povezuje sa bazom;
- dashboard prikazuje svih osam metrika;
- CRUD stranica ucitava sva cetiri taba;
- SQL stranica prikazuje svih 13 upita;
- smoke test stvarno izvrsava imenovani SELECT i dobija rezultat;
- Folium komponenta podrzava klik i poslednji nacrtani GeoJSON objekat;
- nema polja za proizvoljno izvrsavanje SQL naredbi.

## Faza 4 - vektorski GIS slojevi i mapa

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- rekurzivno otkrivanje SHP, GeoJSON i GeoPackage slojeva;
- laka Fiona inspekcija broja objekata, kolona, geometrije, CRS-a i granica;
- zastita od nenamernog ucitavanja fajlova vecih od 500 MB;
- ogranicenje broja objekata, AOI filter i metricka generalizacija;
- provera/popravljanje praznih i neispravnih geometrija;
- izbor atributskih kolona i transformacija u EPSG:4326;
- pandas atributski DataFrame bez binarne geometrije;
- spajanje naselja i reka po normalizovanom nazivu;
- najblize naselje i zgrade u poplavnim zonama;
- statistika uspesnosti uz zadrzavanje nespojenih redova;
- validirani psycopg2 batch import samo u `gis_` ciljne tabele;
- GIST indeks za svaki importovani GIS sloj;
- CLI za ogranicenu pripremu i import jednog izvora;
- Folium mapa sa OpenStreetMap podlogom i svih pet baznih PostGIS slojeva;
- ukljucivanje slojeva, LayerControl, automatski zum i point clustering;
- fiksna, kategorijska i numericki klasifikovana simbologija;
- izbor boje, linije, providnosti, markera i tooltip atributa;
- jasna uputstva i ocekivana imena kada Geofabrik fajlovi nedostaju.

### Rezultati provere

- kompletan test paket: 20 testova prolazi;
- privremeni GeoJSON je otkriven, AOI filtriran i sveden na izabrane kolone;
- sva cetiri atributska/prostorna join toka prolaze;
- Folium izlaz sadrzi OSM podlogu, sloj, legendu i LayerControl;
- izolovani PostGIS import upisuje dva reda sa SRID 4326 i zatim se cisti;
- GIS Streamlit stranica se ucitava bez eksternih fajlova;
- PostGIS kontejner je `healthy`;
- nijedan veliki fajl nije automatski preuzet.

## Faza 5 - GeoTIFF rasteri

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- rekurzivno otkrivanje lokalnih `.tif` i `.tiff` fajlova;
- metapodaci: CRS, EPSG, rezolucija, dimenzije, kanali, tipovi, NoData,
  transform i granice;
- jasna provera georeferenciranosti;
- smanjene statistike min/max/mean/std po izabranim kanalima;
- puna reprojekcija svih kanala u izabrani CRS;
- clip GeoJSON geometrijama ili pravougaonim granicama uz CRS transformaciju;
- bounded downsampling i Rasterio `WarpedVRT` prikaz u EPSG:4326;
- single-band palete i nezavisni izbor RGB kanala;
- percentilno rastezanje i transparentan NoData alpha kanal;
- kesirani PNG preview i Folium ImageOverlay;
- izbor podloge/overlay-a, providnosti i LayerControl ukljucivanja;
- vektorski slojevi preko rastera;
- Streamlit upload GeoTIFF-a do 100 MB;
- potvrda pre pune obrade rastera veceg od 50 miliona piksela.

### Rezultati provere

- sinteticni trokanalni UTM GeoTIFF je uspesno procitan;
- metapodaci, NoData i bounded statistike su tacni;
- single-band i RGB PNG preview-i su generisani u EPSG:4326;
- Folium ImageOverlay i LayerControl su renderovani;
- reprojekcija u EPSG:4326 i clip u izvornom CRS-u prolaze;
- raster bez CRS/transforma daje jasnu poruku;
- GIS Streamlit tab se ucitava i bez lokalnog rastera;
- kompletan test paket: 24 testa prolaze.

## Faza 6 - prostorne analize

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- Clip zgrada/naselja podrucjem interesa;
- metricki buffer oko reka i monitoring stanica;
- intersection poplavnih zona sa zgradama i naseljima;
- union vise poplavnih zona;
- difference bezbednog AOI podrucja i zona;
- symmetric difference dva sloja;
- within, contains, intersects, overlaps, touches i crosses relacije;
- nearest i distance-within u metrima;
- povrsina preseka objekata/naselja i poplavnih zona;
- povrsine u m2, hektarima i km2;
- izabrani metricki CRS obrade i EPSG:4326 rezultat;
- Streamlit izbor operacije, slojeva, filtera, kolona i rastojanja;
- tabela, Folium mapa, metrike i broj ulaznih/izlaznih objekata;
- GeoJSON/CSV download i validirani PostGIS import;
- pet reproduktivnih GeoJSON primera u `outputs/vectors/`.

### Rezultati provere

- svih osam overlay tokova prolazi na sintetickim geometrijama;
- svih sest topoloskih predikata se izvrsava;
- nearest i distance-within vracaju metricka rastojanja;
- area rezultat sadrzi m2, ha i km2;
- Streamlit stranica se ucitava sa deset operacija;
- pet primera postoji, citljivo je i ima EPSG:4326;
- kompletan test paket: 28 testova prolazi.

## Faza 7 - ML klasifikacija poplavljenih povrsina

Status: **zavrseno**

Datum: 2026-07-10

### Napravljeno

- validacija CRS-a, dimenzija, transforma, klasa i sadrzaja rastera/maske;
- opciono poravnanje maske nearest-neighbor reprojekcijom;
- konfigurabilno mapiranje Blue, Green, Red, NIR i SWIR1 kanala;
- svi dostupni kanali plus NDWI, MNDWI i NDVI gde su primenljivi;
- uklanjanje NoData, NaN i beskonacnih piksela;
- balansirano i ograniceno uzorkovanje klasa po rasterio blokovima;
- stratifikovani train/test split i RandomForestClassifier;
- accuracy, precision, recall, F1, IoU, confusion matrix i classification report;
- JSON/CSV metrike, PNG grafikoni, feature importance i joblib model;
- blokovska predikcija klasifikacije i probability GeoTIFF-a;
- vektorizacija samo klase 1, popravka/spajanje geometrija i area filter;
- EPSG:4326 MultiPolygon GeoJSON sa povrsinom, confidence i risk_class;
- parametrizovani UPSERT rezultata u `flood_zones`;
- CLI za demo, trening, predikciju i kompletan pipeline;
- Streamlit stranica sa sintetickim i korisnickim rezimom;
- idempotentna migracija `flood_zones.geom` na MultiPolygon.

### Rezultati provere

- kompletan test paket: 31 test prolazi;
- sinteticki petokanalni raster i label maska uspesno su generisani;
- za trening je upotrebljeno 15.409, a za test 3.853 piksela;
- predikcija je obradila 54.389 validnih piksela i klasifikovala 9.631 kao
  poplavljene;
- vektorizacija je napravila jedan validan MultiPolygon i upisala ga u PostGIS;
- klasifikacioni i probability GeoTIFF, GeoJSON, model, metrike i grafikoni su
  sacuvani u odgovarajuce `outputs/` i `models/` direktorijume;
- accuracy, precision, recall, F1 i IoU su 1,0 na namerno jednostavnom
  sintetickom skupu; ovaj rezultat nije validacija na realnim podacima.

## Faza 8 - Streamlit ML tok i integracija sa mapom

Status: **zavrseno**

Datum: 2026-07-12

### Napravljeno

- sedam odvojenih ML koraka sa cuvanjem medjurezultata u sesiji;
- izbor lokalnog ili uploadovanog rastera i maske sa metadata/preview prikazom;
- stvarni izbor ulaznih kanala i nezavisno ukljucivanje NDWI, MNDWI i NDVI;
- konfigurabilni Random Forest hiperparametri i balansiranje klasa;
- izbor sacuvanog modela, classified/probability pregled i download;
- area/confidence filter i izbor spajanja pri vektorizaciji;
- tabela, metrike, mapa i GeoJSON download detektovanih zona;
- pregled i idempotentni PostGIS UPSERT sa opcionim flood_event_id;
- izmena atributa bez zamene geometrije i potvrdjeno brisanje;
- ML zone, trenutni GeoJSON i oba ML rastera kao zasebni GIS map slojevi;
- filteri datuma, rizika, povrsine i confidence vrednosti i prosireni tooltip.

### Rezultati provere

- kompletan paket: 31 test prolazi;
- namenski tok raster/maska -> trening -> predikcija -> vektorizacija ->
  dvostruki UPSERT -> izmena atributa uspesno je izvrsen;
- model je koristio samo izabrane Green/Red/NIR/SWIR1 kanale, NDWI i MNDWI;
- ponovljeni UPSERT zadrzao je jednu zonu;
- hash geometrije pre i posle izmene atributa ostao je identican;
- privremeni integracioni zapis je ociscen nakon provere.

## Faza 9 - zavrsna revizija

Status: **zavrseno**

Datum: 2026-07-12

### Napravljeno

- prosirena DB verifikacija na svih sedam primarnih kljuceva i stvarni GIST
  metod pet prostornih indeksa;
- dodat integracioni CRUD roundtrip nad svih sedam tabela;
- dodati testovi `.env`/pool konfiguracije i SQL parametrizacije;
- uklonjeni prazni exception handleri;
- ispravljeno trajanje poravnate ML maske kroz Streamlit rerun;
- ispravljeno trenutno osvezavanje ML atributa posle update/delete operacije;
- generator pravi tacno pet trazenih prostornih rezultata i JSON manifest;
- README dopunjen arhitekturom, strukturom, stranicama, ogranicenjima i
  buducim unapredjenjima;
- dodati `FINAL_CHECKLIST.md` i `PROJECT_REPORT.md`.

### Zavrsni rezultati

- PostGIS 3.4.3 / PostgreSQL 16, Docker healthcheck `healthy`;
- sedam tabela, sedam PK, sest FK, pet GIST i 14 eksplicitnih indeksa;
- najmanje pet redova po tabeli; geometrije validne i SRID 4326;
- svih 13 imenovanih upita izvrseno i svih 13 CSV fajlova citljivo;
- pet konkretnih prostornih GeoJSON rezultata validno i EPSG:4326;
- kompletan sinteticki ML tok uspesan, uz ocuvan raster grid i PostGIS zapis;
- svih sest Streamlit stranica prolazi AppTest, health endpoint vraca `ok`;
- kompletan pytest paket: **36 passed**, uz jednu namernu warning proveru
  rastera bez georeferenciranja.

### Ogranicenje

Seed hidroloski podaci i sinteticki ML rezultat su demonstracioni. Dodatni
RHMZ snapshot i CEMS EMSR086 poligoni su zvanicni, a Sen1Floods11 par je stvarni
Sentinel-1/rucno oznaceni uzorak iz Bolivije. Projekat i dalje nije operativni
sistem za upozoravanje.

## Faza 10 - javni stvarni izvori

Status: **zavrseno**

Datum: 2026-07-12

### Rezultati

- uvezena su cetiri zvanicna RHMZ merenja od 2026-07-12 06:00 UTC;
- schema je ispravljena da dozvoli validan negativni vodostaj prema koti nule;
- osam CEMS EMSR086 Loznica poligona je upisano u aplikacionu i audit tabelu;
- preuzet je stvarni Sen1Floods11 VV/VH cip 512x512 sa rucnom QC maskom;
- maska je bez reprojekcije prevedena iz `-1/0/1` u `255/0/1`;
- stvarni RF test: accuracy 0.9163, F1 0.9157 i IoU 0.8445;
- classified/probability rasteri cuvaju EPSG:4326, grid 512x512 i transform;
- 35 validnih poligona, ukupno 423.77 ha, sacuvano je u GeoJSON;
- dodati su download/import skripte, provenance manifest i dva nova testa;
- ukupan test rezultat je 36 passed.

## Faza 11 - dokument za odbranu

Status: **zavrseno**

Datum: 2026-07-12

- dodat je `VODIC_ZA_ODBRANU.md` sa jednostavnim objasnjenjem arhitekture,
  svih tehnologija, baze, GIS/raster/ML toka, bezbednosti i ogranicenja;
- dodata su moguca pitanja profesora, kratki odgovori, govor za uvod i
  preporuceni redosled demonstracije;
- ispravljena je zastarela poruka o poreklu podataka na pocetnoj stranici;
- `requirements.txt` je uskladjen sa Python 3.8 verzijama na kojima projekat
  stvarno prolazi testove.

## Faza 12 - korisnicki vodic kroz aplikaciju

Status: **zavrseno**

Datum: 2026-07-12

- dodat je `VODIC_KROZ_APLIKACIJU.md`;
- objasnjeni su cilj, korisnici, podaci i svih sest stranica;
- detaljno su opisani CRUD, izvestaji, mape, rasteri, analize i sedam ML koraka;
- dodat je praktican korisnicki scenario i redosled demonstracije;
- jasno su razdvojeni zvanicni, benchmark i sinteticki podaci;
- dokument je fokusiran na funkcije i vrednost aplikacije, a ne na kod.

## Faza 13 - objedinjena projektna dokumentacija

Status: **zavrseno**

Datum: 2026-07-12

- dodat je `DOKUMENTACIJA_PROJEKTA.md` kao samostalni zavrsni dokument;
- obuhvaceni su uvod, cilj, arhitektura, tehnologije i struktura projekta;
- dokumentovani su baza, CRUD, SQL, Streamlit, GIS, raster, analize i ML;
- opisane su sve faze razvoja od 0 do 12;
- dodati su javni izvori, testiranje, instalacija, demonstracija, ogranicenja i
  predlozi za dalji razvoj;
- dokument povezuje i upucuje na svu pratecu dokumentaciju.

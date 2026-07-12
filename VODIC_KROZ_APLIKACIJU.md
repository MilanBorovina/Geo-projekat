# Vodic kroz aplikaciju

## 1. Sta je cilj aplikacije?

Aplikacija **Monitoring recnih tokova i poplavnih zona** predstavlja centralno
mesto za pregled podataka o rekama, vodostajima, naseljima, infrastrukturi i
poplavama.

Njena osnovna ideja je da korisnik ne mora da otvara vise nepovezanih tabela,
GIS programa i satelitskih fajlova. Najvazniji podaci i analize objedinjeni su
u jednoj web aplikaciji.

Aplikacija moze da pomogne korisniku da odgovori na pitanja kao sto su:

- Koje reke i naselja pratimo?
- Gde se nalaze monitoring stanice?
- Koji je poslednji izmereni vodostaj?
- Da li postoje warning ili critical merenja?
- Koja naselja i infrastrukturni objekti su blizu poplavnih zona?
- Kako izgleda poplavna zona na karti?
- Koji objekti se nalaze na odredjenom rastojanju od reke?
- Kako se iz satelitskog rastera mogu izdvojiti potencijalno poplavljene
  povrsine?
- Kako se rezultat analize cuva, pregleda i kasnije menja?

Ovo je analiticka i demonstraciona aplikacija. Ona nije zamena za zvanicni
sistem civilne zastite i sama ne salje upozorenja stanovnistvu.

## 2. Kome je aplikacija namenjena?

Potencijalni korisnici su:

- gradske i opstinske sluzbe;
- vodoprivredne organizacije;
- civilna zastita;
- GIS analiticari;
- istrazivaci i studenti;
- osobe koje pripremaju izvestaje o riziku;
- donosioci odluka kojima je potreban pregled, a ne direktan rad sa kodom.

Razliciti korisnici ne moraju koristiti sve delove. Rukovodilac moze gledati
Dashboard, operater moze unositi merenja, GIS analiticar moze raditi prostorne
analize, a strucnjak za daljinsku detekciju moze koristiti ML deo.

## 3. Sta aplikacija prati?

Aplikacija povezuje sedam glavnih grupa podataka.

### Reke

Za svaku reku mogu se cuvati:

- naziv;
- tip reke;
- duzina;
- prosecan protok;
- nivo rizika od poplave;
- opis;
- tok reke na mapi.

Primeri u projektu su Dunav, Sava, Tisa, Drina i Velika Morava.

### Naselja

Za naselje se cuvaju:

- naziv i opstina;
- broj stanovnika;
- nadmorska visina;
- reka kojoj pripada;
- nivo rizika;
- lokacija na mapi.

Ovi podaci omogucavaju da se poplavni rizik poveze sa stanovnistvom.

### Monitoring stanice

Monitoring stanica predstavlja mesto na kome se prati stanje reke. Za nju se
cuvaju sifra, naziv, reka, datum instalacije, status, opis i lokacija.

Stanica moze biti aktivna, neaktivna ili na odrzavanju.

### Merenja vode

Merenje sadrzi:

- datum i vreme;
- vodostaj;
- protok;
- temperaturu vode;
- status upozorenja;
- izvor podatka.

U bazi postoje demonstraciona merenja i dodatni snapshot zvanicnih RHMZ
podataka za cetiri stanice.

### Infrastrukturni objekti

To mogu biti:

- mostovi;
- nasipi;
- pumpne stanice;
- luke;
- drugi objekti vazni za zastitu ili funkcionisanje naselja.

Objekat je povezan sa naseljem i ima lokaciju, tip, kapacitet i nivo rizika.

### Poplavni dogadjaji

Dogadjaj opisuje poplavu vezanu za odredjenu reku. Cuva datum, ozbiljnost,
maksimalni vodostaj, zahvacenu povrsinu, opis i izvor.

### Poplavne zone

Poplavna zona je prostorni poligon koji pokazuje zahvacenu oblast. Pored
geometrije moze imati naziv, klasu rizika, povrsinu, confidence, datum
detekcije, izvor, napomenu i vezu sa poplavnim dogadjajem.

U aplikaciji postoje:

- sinteticke demonstracione zone;
- zvanicni istorijski Copernicus EMSR086 poligoni za podrucje Loznice;
- ML zone dobijene klasifikacijom i vektorizacijom rastera.

## 4. Pocetna stranica

Pocetna stranica je ulaz u aplikaciju.

Na njoj korisnik vidi:

- naziv projekta;
- informaciju da li je baza dostupna;
- sest velikih navigacionih opcija;
- napomenu o poreklu podataka i ogranicenjima.

Ako baza nije pokrenuta, aplikacija prikazuje jasne komande za njeno
pokretanje. To je vazno jer korisnik odmah zna da problem nije u samoj
stranici, vec u nedostupnom servisu baze.

Radne celine su:

1. Dashboard;
2. Baza i CRUD;
3. SQL izvestaji;
4. GIS mapa;
5. Prostorne analize;
6. ML detekcija poplava.

## 5. Dashboard

Dashboard daje brz pregled sistema bez otvaranja pojedinacnih tabela.

### Glavni pokazatelji

Prikazuje:

- broj reka;
- broj naselja;
- broj monitoring stanica;
- broj merenja;
- broj poplavnih dogadjaja;
- broj poplavnih zona;
- broj critical merenja;
- datum poslednjeg merenja.

Ovi pokazatelji odgovaraju na pitanje: **Sta se trenutno nalazi u sistemu i
postoji li podatak koji zahteva paznju?**

### Grafikoni

Dashboard sadrzi cetiri grafikona:

1. broj merenja prema statusu;
2. promena nivoa vode kroz vreme;
3. broj infrastrukturnih objekata prema nivou rizika;
4. broj poplavnih dogadjaja prema ozbiljnosti.

Na odbrani mozes reci da Dashboard nije stranica za detaljnu obradu, vec za
brzo situaciono sagledavanje.

## 6. Baza i CRUD

Ova stranica sluzi za svakodnevno upravljanje podacima.

Korisnik prvo bira jednu od sedam tabela, a zatim koristi cetiri kartice:

- Prikaz;
- Dodavanje;
- Izmena;
- Brisanje.

### Prikaz

Omogucava:

- pregled tabele;
- pretragu;
- filtriranje;
- sortiranje;
- izbor broja redova;
- paginaciju;
- preuzimanje CSV fajla.

Prostorne tabele mogu prikazati geometriju kao WKT tekst. To je korisno za
kontrolu, ali korisnik ne mora rucno da razume sve koordinate da bi koristio
mapu.

### Dodavanje

Forma se prilagodjava izabranoj tabeli.

Na primer:

- tekst se unosi u tekstualno polje;
- broj stanovnika kroz numericko polje;
- datum kroz date picker;
- nivo rizika kroz unapred dozvoljene opcije;
- opis kroz vece tekstualno polje.

Kod stranog kljuca korisnik ne mora da pamti ID. Umesto broja vidi citljiv
naziv, na primer `Dunav`, dok aplikacija u pozadini cuva odgovarajuci ID.

Za tacku moze uneti longitude i latitude ili izabrati lokaciju klikom na mapu.
Za linije i poligone moze koristiti WKT, GeoJSON, upload ili crtanje.

### Izmena

Korisnik bira postojeci red. Forma je unapred popunjena i menja se samo ono sto
je potrebno.

Ako se menjaju samo atributi poplavne zone, njena geometrija ostaje sacuvana.

### Brisanje

Pre brisanja prikazuju se podaci reda i trazi se potvrda.

Ako postoje povezani redovi, aplikacija objasnjava zasto brisanje nije moguce.
Na primer, reka ne treba da se obrise ako na nju jos pokazuju naselja, stanice
ili poplavni dogadjaji.

## 7. SQL izvestaji

SQL izvestaji su namenjeni povezivanju podataka iz vise tabela i dobijanju
odgovora na konkretna pitanja.

Korisnik ne pise SQL naredbu. Bira unapred pripremljen i bezbedan izvestaj,
unosi njegove filtere i dobija tabelu.

### Relacioni izvestaji

Aplikacija moze prikazati:

1. reke i pripadajuca naselja;
2. reke i monitoring stanice;
3. stanice i sva merenja;
4. poslednje merenje svake stanice;
5. infrastrukturu, naselje i pripadajucu reku;
6. poplavne dogadjaje i reke;
7. poplavne zone, dogadjaje i reke;
8. visokorizicna naselja iznad broja stanovnika;
9. warning i critical merenja iznad vodostaja;
10. prosecan i maksimalan vodostaj po reci i periodu.

### Prostorni SQL izvestaji

Postoje i tri izvestaja koji koriste lokaciju:

11. infrastrukturni objekti koji seku poplavnu zonu;
12. naselja unutar zadatog rastojanja od reke;
13. najbliza monitoring stanica svakom naselju.

Rezultat sadrzi broj pronadjenih redova, tabelu i CSV download.

## 8. GIS mapa

GIS mapa je centralni vizuelni deo aplikacije.

Na OpenStreetMap podlozi mogu se prikazati:

- reke;
- naselja;
- monitoring stanice;
- infrastrukturni objekti;
- poplavne zone;
- zvanicne CEMS zone;
- Geofabrik/OSM slojevi;
- ucitani GeoJSON ili shapefile slojevi;
- GeoTIFF rasteri;
- classified ML raster;
- probability ML raster;
- trenutni ML GeoJSON rezultat.

### Upravljanje slojevima

Korisnik bira koje slojeve zeli da vidi. `LayerControl` omogucava naknadno
ukljucivanje i iskljucivanje direktno na mapi.

Za sloj se mogu menjati:

- boja;
- debljina linije;
- providnost;
- velicina markera;
- atribut prema kome se objekti boje;
- atributi koji se vide u tooltip-u.

Kod velikog broja tacaka moze se koristiti klasterovanje.

### Tooltip

Klikom ili prelaskom preko zone korisnik moze videti:

- ID;
- naziv;
- risk class;
- confidence;
- povrsinu;
- izvor;
- datum detekcije.

### Filteri ML zona

ML zone se mogu filtrirati prema:

- datumu detekcije;
- risk class vrednosti;
- minimalnoj povrsini;
- minimalnom confidence-u.

### Automatski zum

Korisnik moze izabrati sloj na koji mapa automatski zumira. Ovo je korisno kada
se slojevi nalaze na razlicitim podrucjima.

## 9. Vektorski izvori

U okviru GIS stranice mogu se ucitati dodatni vektorski podaci.

Podrzani su:

- SHP;
- GeoJSON;
- GeoPackage.

Aplikacija prikazuje:

- broj objekata;
- kolone;
- CRS;
- tip geometrije;
- granice sloja;
- prazne i nevalidne geometrije.

Korisnik moze izabrati samo potrebne kolone, ograniciti broj objekata, zadati
podrucje interesa i generalizovati geometriju.

Ovo je vazno jer kompletan Geofabrik sloj Srbije moze imati veoma mnogo
objekata i nije razumno sve odjednom poslati u browser.

## 10. Spajanje spoljnih i baznih podataka

Aplikacija podrzava nekoliko primera povezivanja:

- naselja iz fajla sa naseljima u bazi prema normalizovanom nazivu;
- reke iz fajla sa rekama u bazi prema nazivu;
- objekti sa najblizim naseljem;
- zgrade sa poplavnim zonama.

Prikazuje se procenat uspesno spojenih zapisa. Nespojeni redovi se ne brisu,
vec ostaju za kontrolu kvaliteta.

Pripremljen sloj moze da se upise u posebnu PostGIS tabelu sa `gis_` prefiksom.

## 11. Rasteri na GIS mapi

Korisnik moze izabrati lokalni GeoTIFF ili uploadovati manji fajl.

Aplikacija prikazuje:

- CRS;
- rezoluciju;
- dimenzije;
- broj kanala;
- NoData vrednost;
- granice;
- osnovnu statistiku kanala.

Za prikaz se pravi smanjena PNG verzija. Originalni veliki raster se ne salje
direktno browseru.

Korisnik moze prikazati:

- jedan kanal sa paletom boja;
- RGB kombinaciju tri kanala;
- raster kao podlogu;
- raster kao providan overlay;
- vektorske slojeve preko rastera.

## 12. Prostorne analize

Ova stranica omogucava korisniku da sam izabere operaciju i slojeve.

### Overlay operacije

- Clip: zadrzavanje objekata u podrucju interesa;
- Buffer oko reke: zona zadatog rastojanja od reke;
- Buffer oko stanice: zona uticaja stanice;
- Intersection: presek zona sa infrastrukturom ili naseljima;
- Union: spajanje poplavnih zona;
- Difference: bezbedno podrucje dobijeno oduzimanjem poplava;
- Symmetric difference: delovi koji pripadaju samo jednom sloju.

### Prostorni odnosi

Korisnik moze proveriti:

- within;
- contains;
- intersects;
- overlaps;
- touches;
- crosses;
- nearest;
- distance within.

### Sta se prikazuje kao rezultat?

- opis operacije;
- broj ulaznih objekata;
- broj rezultujucih objekata;
- tabela atributa;
- mapa rezultata;
- ukupna povrsina u m2, ha i km2;
- GeoJSON download;
- CSV download;
- opcija cuvanja u PostGIS.

Pripremljeno je i pet konkretnih rezultata: river buffer, presek infrastrukture
i zona, clip naselja, bezbedno podrucje i infrastruktura blizu reka.

## 13. ML detekcija poplavljenih povrsina

ML stranica je podeljena u sedam koraka.

### Korak 1: izbor podataka

Korisnik bira ili uploaduje:

- satelitski raster;
- label masku.

Prikazuju se metadata i preview. Proverava se da li raster i maska imaju isti
CRS, dimenzije i transform. Ako nisu poravnati, maska moze da se poravna.

### Korak 2: konfiguracija kanala

Za opticki raster korisnik moze mapirati Blue, Green, Red, NIR i SWIR1 i
izabrati NDWI, MNDWI i NDVI.

Za Sen1Floods11 SAR raster aplikacija prepoznaje VV/VH i objasnjava da opticki
kanali i navedeni indeksi nisu primenljivi.

### Korak 3: trening

Korisnik podesava:

- broj stabala;
- maksimalnu dubinu;
- minimalni broj uzoraka u listu;
- test deo;
- maksimalan broj trening piksela;
- balansiranje klasa.

Posle treninga vidi:

- accuracy;
- precision;
- recall;
- F1;
- IoU;
- confusion matrix;
- feature importance.

Model i konfiguracija se cuvaju za kasniju upotrebu.

### Korak 4: predikcija

Korisnik bira sacuvan model i pokrece detekciju.

Dobija:

- classified GeoTIFF sa klasama 0, 1 i 255;
- probability GeoTIFF;
- pregled klasifikacije;
- dugmad za preuzimanje oba rastera.

### Korak 5: vektorizacija

Korisnik zadaje:

- minimalnu povrsinu poligona;
- minimalni confidence;
- da li se susedni poligoni spajaju.

Aplikacija prikazuje broj zona, ukupnu povrsinu, prosecan confidence, tabelu i
interaktivnu mapu. Rezultat se moze preuzeti kao GeoJSON.

### Korak 6: PostGIS

Pre upisa se prikazuje pregled. Korisnik unosi:

- naziv detekcije;
- izvor;
- napomenu;
- opcioni poplavni dogadjaj.

Ponovljeni upis istog naziva azurira rezultat umesto da pravi nekontrolisane
duplikate.

### Korak 7: atributi

Korisnik bira ML zonu i moze promeniti:

- naziv;
- risk class;
- confidence;
- notes;
- flood event.

Geometrija se ne menja ako korisnik menja samo atribute. Zona se moze i
obrisati uz potvrdu.

## 14. Koji podaci su trenutno stvarni?

### RHMZ

Uvezen je dnevni snapshot sa cetiri stanice:

- Novi Sad;
- Beograd;
- Sremska Mitrovica;
- Titel.

To su stvarna dnevna merenja, ali nisu kontinuirani live feed.

### Copernicus EMSR086

Uvezeno je osam zvanicnih istorijskih poligona poplave za Loznicu. Oni se mogu
videti kao poplavne zone na mapi.

### Sen1Floods11

Uvezen je stvarni Sentinel-1 VV/VH raster i rucno oznacena maska. Uzorak je iz
Bolivije i koristi se za tehnicku demonstraciju stvarnog ML toka.

## 15. Koji podaci su sinteticki?

Pocetni seed sadrzi demonstracione:

- vodostaje;
- protoke;
- temperature;
- poplavne dogadjaje;
- poplavne zone;
- procene rizika.

Postoji i sinteticki ML raster sa namerno lakim klasama. Njegove metrike 1.0
pokazuju da pipeline radi, a ne da je model savrsen u stvarnom svetu.

## 16. Sta aplikacija radi dobro?

- objedinjuje bazu, GIS, raster i ML;
- podatke prikazuje tabelarno i prostorno;
- korisnik ne mora da zna SQL;
- podrzava unos i izmenu bez rucnog pamcenja ID vrednosti;
- sprecava opasne proizvoljne SQL naredbe;
- proverava CRS i geometriju;
- ogranicava velike slojeve;
- cuva poreklo stvarnih izvora;
- daje CSV, GeoJSON i GeoTIFF izlaze;
- ima automatske testove celog toka.

## 17. Sta aplikacija jos nije?

Aplikacija nije:

- sistem koji automatski salje SMS ili sirene;
- zvanicna prognoza RHMZ-a;
- sertifikovan sistem civilne zastite;
- potpuno automatski live sistem;
- naucno validiran model za celu Srbiju;
- zamena za strucnu procenu hidrologa i GIS analiticara.

Za takvu upotrebu bili bi potrebni kontinuirani izvori, autentikacija,
korisnicke uloge, audit log, monitoring, kalibrisani alarmni pragovi i vise
nezavisnih trening i test dogadjaja iz Srbije.

## 18. Primer korisnickog scenarija

Zamislimo da sluzba zeli da proveri potencijalni rizik uz reku.

1. Na Dashboard-u vidi poslednje merenje i broj upozoravajucih statusa.
2. U SQL izvestajima prikazuje warning/critical merenja iznad praga.
3. Na GIS mapi ukljucuje reku, naselja, infrastrukturu i poplavne zone.
4. U Prostornim analizama pravi buffer od 5 km oko reke.
5. Pokrece intersection sa infrastrukturom.
6. Dobija tabelu objekata koji mogu zahtevati dodatnu kontrolu.
7. Rezultat preuzima kao GeoJSON ili cuva u PostGIS.
8. Ako ima satelitski raster i masku, pokrece ML klasifikaciju.
9. Vektorizovane zone dodaje na glavnu mapu i poredi sa infrastrukturom.

Ovaj scenario najbolje pokazuje da delovi aplikacije nisu izolovani, vec cine
jedan povezan radni tok.

## 19. Kako objasniti vrednost projekta na odbrani?

Mozes reci:

> Najveca vrednost aplikacije nije samo jedna tabela, mapa ili ML model, vec
> njihova integracija. Podatak moze da udje iz baze, fajla ili satelitskog
> rastera, da se proveri i analizira, sacuva u PostGIS i odmah prikaze korisniku
> kroz tabelu i interaktivnu mapu. Time je pokazan kompletan tok od ulaznog
> podatka do informacije koja moze da podrzi odluku.

## 20. Sta pokazati profesoru?

Preporuceni tok demonstracije:

1. Pocetna stranica i dostupnost baze.
2. Dashboard i poslednje RHMZ merenje.
3. Tabele i veze izmedju reke, stanice i merenja.
4. Dodavanje jednog privremenog zapisa kroz CRUD.
5. Izmena i bezbedno brisanje tog zapisa.
6. JOIN izvestaj `Reke i monitoring stanice`.
7. Prostorni SQL upit `Naselja blizu reka`.
8. GIS mapa sa rekama, stanicama, infrastrukturom i CEMS zonama.
9. LayerControl, tooltip i filteri.
10. Buffer oko reke i intersection sa infrastrukturom.
11. Sen1Floods11 raster i rucna maska.
12. Stvarne ML metrike i confusion matrix.
13. Classified i probability raster.
14. Vektorizacija, area/confidence filter i GeoJSON.
15. Cuvanje ili izmena zone u PostGIS-u.
16. Zavrsna napomena o stvarnim i sintetickim podacima.

## 21. Kratak opis svake stranice za usmenu odbranu

### Dashboard

Brzi pregled najvaznijih brojeva, poslednjih merenja, statusa i trendova.

### Database CRUD

Upravljanje svim glavnim podacima kroz forme, bez rucnog SQL-a.

### SQL Queries

Pripremljeni izvestaji koji povezuju tabele i odgovaraju na konkretna pitanja.

### GIS Map

Zajednicki prostorni prikaz baza, fajlova, rastera i ML rezultata.

### Spatial Analysis

Alat za buffer, clip, presek, razliku, najblize objekte i distance upite.

### ML Flood Detection

Vodjen proces od rastera i maske, preko treninga i predikcije, do poligona i
PostGIS baze.

## 22. Najvaznija ogranicenja koja treba sam da pomenes

- RHMZ unos je snapshot, ne neprekidan feed.
- CEMS zone su istorijski proizvod, ne trenutna poplava.
- Sen1Floods11 trening primer je iz Bolivije.
- CEMS Srbija zona i Sen1Floods11 raster nisu isti dogadjaj.
- Stvarni ML rezultat je test na delu istog cipa, ne validacija za Srbiju.
- Confidence modela nije isto sto i zvanicna procena rizika.
- Sinteticki seed sluzi demonstraciji funkcija.
- Sistem ne salje operativna upozorenja.

Kada sam pomenes ogranicenja, pokazujes da razumes i mogucnosti i granice
projekta.

## 23. Zakljucak

Aplikacija ima tri velike vrednosti:

1. **Organizacija podataka**: povezane tabele, poreklo i kontrolisan unos.
2. **Prostorno razumevanje**: mape, rastojanja, preseci i zone rizika.
3. **Napredna obrada**: rasteri, ML klasifikacija i pretvaranje rezultata u
   poligone koji se mogu dalje analizirati.

Projekat zato demonstrira kompletan put od sirovog podatka do pregledne
informacije na mapi, uz jasno razdvajanje demonstracionih, zvanicnih i
benchmark podataka.

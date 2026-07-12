# ER sema baze podataka

## Dijagram

```mermaid
erDiagram
    RIVERS ||--o{ SETTLEMENTS : "ima"
    RIVERS ||--o{ MONITORING_STATIONS : "prati se preko"
    RIVERS ||--o{ FLOOD_EVENTS : "ima zabelezen"
    SETTLEMENTS ||--o{ INFRASTRUCTURE_OBJECTS : "sadrzi"
    MONITORING_STATIONS ||--o{ WATER_MEASUREMENTS : "generise"
    FLOOD_EVENTS o|--o{ FLOOD_ZONES : "moze imati"

    RIVERS {
        serial id PK
        varchar name UK
        varchar river_type
        numeric length_km
        numeric average_flow_m3s
        varchar flood_risk
        text description
        geometry_linestring geom
    }

    SETTLEMENTS {
        serial id PK
        varchar name
        varchar municipality
        integer population
        numeric elevation_m
        integer river_id FK
        varchar risk_level
        geometry_point geom
    }

    MONITORING_STATIONS {
        serial id PK
        varchar station_code UK
        varchar name
        integer river_id FK
        date installation_date
        varchar station_status
        text description
        geometry_point geom
    }

    WATER_MEASUREMENTS {
        serial id PK
        integer station_id FK
        timestamp measured_at
        numeric water_level_m
        numeric flow_rate_m3s
        numeric temperature_c
        varchar alert_status
        varchar source
    }

    INFRASTRUCTURE_OBJECTS {
        serial id PK
        varchar name
        varchar object_type
        integer settlement_id FK
        integer construction_year
        integer capacity
        varchar risk_level
        geometry_point geom
    }

    FLOOD_EVENTS {
        serial id PK
        integer river_id FK
        date event_date
        varchar severity
        numeric maximum_water_level_m
        numeric affected_area_ha
        text description
        varchar data_source
    }

    FLOOD_ZONES {
        serial id PK
        integer flood_event_id FK "nullable"
        varchar zone_name UK
        varchar risk_class
        varchar source
        numeric confidence
        numeric area_ha
        timestamp detected_at
        text notes
        geometry_multipolygon geom
    }
```

## Kardinalnosti

### Reka i naselja

```text
RIVERS 1 ------ 0..N SETTLEMENTS
```

Jedna reka moze imati nijedno, jedno ili vise povezanih naselja. Svako naselje
u aplikacionoj bazi pripada tacno jednoj reci preko `settlements.river_id`.

### Reka i monitoring stanice

```text
RIVERS 1 ------ 0..N MONITORING_STATIONS
```

Jedna reka moze imati vise monitoring stanica. Svaka stanica prati jednu reku
preko `monitoring_stations.river_id`.

### Monitoring stanica i merenja

```text
MONITORING_STATIONS 1 ------ 0..N WATER_MEASUREMENTS
```

Jedna stanica moze napraviti veliki broj merenja tokom vremena. Svako merenje
pripada tacno jednoj stanici preko `water_measurements.station_id`.

### Naselje i infrastruktura

```text
SETTLEMENTS 1 ------ 0..N INFRASTRUCTURE_OBJECTS
```

Jedno naselje moze imati vise mostova, nasipa, pumpnih stanica ili drugih
objekata. Svaki objekat pripada jednom naselju preko
`infrastructure_objects.settlement_id`.

### Reka i poplavni dogadjaji

```text
RIVERS 1 ------ 0..N FLOOD_EVENTS
```

Na jednoj reci moze biti zabelezeno vise poplavnih dogadjaja. Svaki dogadjaj je
povezan sa jednom rekom preko `flood_events.river_id`.

### Poplavni dogadjaj i poplavne zone

```text
FLOOD_EVENTS 0..1 ------ 0..N FLOOD_ZONES
```

Jedan dogadjaj moze imati vise prostornih zona. `flood_event_id` u tabeli
`flood_zones` moze biti NULL, zato zona moze postojati i bez dogadjaja.

To je potrebno za:

- ML detektovane zone koje jos nisu potvrdjene;
- zvanicne CEMS poligone uvezene bez odgovarajuceg dogadjaja u lokalnoj bazi;
- rezultate prostornih analiza;
- rucno unete zone koje se kasnije povezuju sa dogadjajem.

## Kljucne oznake

- `PK` - primary key, jedinstveni identifikator reda;
- `FK` - foreign key, veza ka drugoj tabeli;
- `UK` - unique key, vrednost se ne sme ponavljati;
- `FK` uz oznaku `nullable` - strani kljuc koji moze biti NULL;
- `1` - tacno jedan povezani red;
- `0..1` - veza je opciona;
- `0..N` - moze postojati nijedan ili vise povezanih redova.

## Prostorne kolone

| Tabela | Geometrija | SRID | Znacenje |
|---|---|---:|---|
| `rivers` | LineString | 4326 | tok reke |
| `settlements` | Point | 4326 | lokacija naselja |
| `monitoring_stations` | Point | 4326 | lokacija stanice |
| `infrastructure_objects` | Point | 4326 | lokacija objekta |
| `flood_zones` | MultiPolygon | 4326 | poplavljena oblast |

Sve prostorne tabele imaju GIST indeks nad `geom` kolonom.

## Pravila referencijalnog integriteta

### RESTRICT

Reka ne moze biti obrisana dok postoje naselja, stanice ili poplavni dogadjaji
koji pokazuju na nju. Naselje ne moze biti obrisano dok sadrzi infrastrukturu.

### CASCADE

Ako se monitoring stanica obrise, njena merenja se brisu preko `ON DELETE
CASCADE`, jer merenje bez stanice nema smisla.

### SET NULL

Ako se poplavni dogadjaj obrise, povezane zone ostaju sacuvane, ali njihov
`flood_event_id` postaje NULL. Geometrija zone zato nije izgubljena.

## Jedinstvena ogranicenja

- `rivers.name` je jedinstven;
- `monitoring_stations.station_code` je jedinstven;
- kombinacija `settlements.name + municipality` je jedinstvena;
- kombinacija `station_id + measured_at` je jedinstvena za merenja;
- kombinacija `infrastructure name + settlement_id` je jedinstvena;
- kombinacija `river_id + event_date` je jedinstvena za dogadjaje;
- `flood_zones.zone_name` je jedinstven.

Ova ogranicenja omogucavaju bezbedan UPSERT i sprecavaju duplikate.

## Kratko objasnjenje za odbranu

> U centru modela se nalazi tabela reka. Na reku su povezani naselja,
> monitoring stanice i poplavni dogadjaji. Stanice generisu vremenska merenja,
> naselja sadrze infrastrukturne objekte, a poplavni dogadjaji mogu imati vise
> prostornih poplavnih zona. Flood zone moze postojati i bez dogadjaja, sto je
> vazno za ML i CEMS rezultate koji se naknadno pregledaju i povezuju. Pet
> tabela ima geometriju u EPSG:4326 i GIST prostorne indekse.

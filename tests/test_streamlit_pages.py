"""Streamlit smoke tests for the application and database pages."""

from pathlib import Path

from streamlit.testing.v1 import AppTest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_page(relative_path: str) -> AppTest:
    """Run one Streamlit file and assert it renders without an exception."""
    app = AppTest.from_file(str(PROJECT_ROOT / relative_path), default_timeout=15)
    app.run()
    assert not app.exception
    return app


def test_main_page_loads():
    app = run_page("app.py")
    assert app.title[0].value == "Monitoring recnih tokova i poplavnih zona"


def test_dashboard_loads_metrics_and_charts():
    app = run_page("pages/1_Dashboard.py")
    assert app.title[0].value == "Dashboard"
    assert len(app.metric) == 8


def test_crud_page_loads_all_tabs():
    app = run_page("pages/2_Database_CRUD.py")
    assert app.title[0].value == "Baza i CRUD"
    assert [tab.label for tab in app.tabs] == ["Prikaz", "Dodavanje", "Izmena", "Brisanje"]


def test_sql_queries_page_loads_registry():
    app = run_page("pages/3_SQL_Queries.py")
    assert app.title[0].value == "SQL izvestaji"
    assert len(app.selectbox[0].options) == 13
    app.button[0].click().run()
    assert not app.exception
    assert app.metric[0].label == "Pronadjeno redova"


def test_gis_map_page_loads_without_external_files():
    app = run_page("pages/4_GIS_Map.py")
    assert app.title[0].value == "GIS mapa"
    assert [tab.label for tab in app.tabs] == [
        "Interaktivna mapa",
        "Vektorski izvori",
        "Rasteri",
        "Spajanja i PostGIS import",
    ]


def test_spatial_analysis_page_loads():
    app = run_page("pages/5_Spatial_Analysis.py")
    assert app.title[0].value == "Prostorne analize"
    assert len(app.selectbox[0].options) == 10


def test_ml_page_loads_configuration_tabs():
    app = run_page("pages/6_ML_Flood_Detection.py")
    assert app.title[0].value == "ML detekcija poplava"
    assert [tab.label for tab in app.tabs] == [
        "1 Podaci",
        "2 Kanali",
        "3 Trening",
        "4 Predikcija",
        "5 Vektorizacija",
        "6 PostGIS",
        "7 Atributi",
    ]

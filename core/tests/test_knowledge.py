import json

import pytest

from wildcatpath_core.knowledge import catalog_source_url, metadata_json, metadata_key_for

TUITION = "https://www.cookman.edu/osas/tuition.html"


# --- metadata_key_for ------------------------------------------------------

def test_metadata_key_is_meta_plus_full_raw_key():
    # The layout the one-file test proved works (ADR 0003).
    assert metadata_key_for("raw/www/osas/tuition.html") == (
        "meta/raw/www/osas/tuition.html.metadata.json"
    )


def test_metadata_key_keeps_spaces_in_file_names():
    key = "raw/www/registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf"
    assert metadata_key_for(key) == (
        "meta/raw/www/registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf.metadata.json"
    )


def test_metadata_key_rejects_non_raw_keys():
    with pytest.raises(ValueError):
        metadata_key_for("clean/www/osas/tuition.html.md")


# --- metadata_json ---------------------------------------------------------

def test_www_page_metadata_matches_bedrock_format():
    assert json.loads(metadata_json(TUITION, "www")) == {
        "metadataAttributes": {
            "source_url": {"value": {"type": "STRING", "stringValue": TUITION}},
            "site": {"value": {"type": "STRING", "stringValue": "www"}},
        }
    }


def test_catalog_page_metadata_includes_catalog_year():
    attrs = json.loads(
        metadata_json("https://catalog.cookman.edu/x", "catalog", "2024-2025")
    )["metadataAttributes"]
    assert attrs["catalog_year"] == {"value": {"type": "STRING", "stringValue": "2024-2025"}}


def test_no_attribute_starts_with_underscore():
    # Bedrock reserves "_" names (_source_uri, _data_source_id...).
    attrs = json.loads(metadata_json("https://catalog.cookman.edu/x", "catalog", "2025-2027"))
    assert not any(name.startswith("_") for name in attrs["metadataAttributes"])


@pytest.mark.parametrize(
    "site, year",
    [
        ("blog", None),           # unknown site
        ("catalog", None),        # catalog page without a year
        ("www", "2024-2025"),     # www page with a year
        ("catalog", "2024-25"),   # short year: filters need the exact format
        ("catalog", "Fall 2024"),
    ],
)
def test_bad_site_or_catalog_year_is_rejected(site, year):
    with pytest.raises(ValueError):
        metadata_json(TUITION, site, year)


def test_metadata_over_10_kb_is_rejected():
    with pytest.raises(ValueError):
        metadata_json("https://www.cookman.edu/" + "a" * 11_000, "www")


def test_catalog_source_url_reads_the_first_line():
    text = "Source: https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017\nCatalog: ...\n\n# Computer Science"
    assert catalog_source_url(text) == "https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017"


@pytest.mark.parametrize("first_line", [
    "# Computer Science",                                  # no Source line
    "Source: https://www.cookman.edu/registrar/",          # not the catalog
    "Source: http://catalog.cookman.edu/index.php",        # not https
    "Source: https://catalog.cookman.edu/a extra words",   # junk after the address
])
def test_catalog_source_url_rejects_other_first_lines(first_line):
    with pytest.raises(ValueError):
        catalog_source_url(first_line + "\nmore text")

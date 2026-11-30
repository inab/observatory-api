"""Unit tests for the JSON-LD and CFF metadata builders.

Exercises app/helpers/makejson.py and app/helpers/makecff.py directly; needs no MongoDB.
"""
import yaml

from app.helpers import makecff
from app.helpers.makejson import build_json_ld, get_keywords, get_single_author


def test_jsonld_exports_webpage_as_url():
    meta = build_json_ld({"name": "protk", "webpage": ["https://example.org"]})
    assert meta["schema:url"] == ["https://example.org"]


def test_jsonld_exports_registration_not_mandatory():
    meta = build_json_ld({"name": "protk", "registration_not_mandatory": True})
    assert meta["schema:isAccessibleForFree"] is True


def test_organisation_author_keeps_name():
    author = get_single_author({"type": "organization", "name": "BSC"})
    assert author == {"@type": "schema:Organization", "schema:name": "BSC"}


def test_keywords_topic_without_uri_uses_term():
    topics = [
        {"vocabulary": "EDAM", "uri": "http://edamontology.org/topic_0121", "term": "Proteomics"},
        {"term": "Plain topic"},
        {"vocabulary": "EDAM", "term": "EDAM without URI"},
    ]
    assert get_keywords(topics) == ["edam:topic_0121", "Plain topic", "EDAM without URI"]


def test_identifier_unwraps_version_list():
    meta = build_json_ld({"name": "protk", "version": ["1.4.4a"], "type": ["cmd"]})
    assert meta["@id"].endswith("observatory:protk:1.4.4a/cmd")


def test_cff_without_license(monkeypatch):
    # Must not reach the license-mapping service, nor fail when no license is given
    monkeypatch.setattr(makecff, "map_license", lambda name: None)
    cff = makecff.create_cff({"name": "protk", "authors": [{"name": "Jane"}], "license": []})
    assert "title: protk" in cff
    assert "license" not in cff


# --- CFF -------------------------------------------------------------------

def _no_license_service(monkeypatch):
    calls = []
    monkeypatch.setattr(makecff, "map_license", lambda name: calls.append(name) or None)
    return calls


def test_cff_author_without_email_keeps_optional_fields(monkeypatch):
    _no_license_service(monkeypatch)
    cff = yaml.safe_load(makecff.create_cff({
        "name": "protk",
        "version": ["1.4.4a", "1.0"],
        "authors": [{"name": "Jane Doe", "email": None, "type": None}],
        "license": [{"name": "MIT", "url": "https://spdx.org/licenses/MIT.html"}],
        "repository": ["https://github.com/a/protk"],
        "webpage": ["https://example.org"],
    }))
    assert cff["authors"] == [{"given-names": "Jane", "family-names": "Doe"}]
    assert cff["version"] == "1.4.4a"
    assert cff["license"] == ["MIT"]
    assert cff["repository-code"] == "https://github.com/a/protk"
    assert "repository" not in cff
    assert cff["url"] == "https://example.org"


def test_cff_author_name_parts_and_organizations(monkeypatch):
    _no_license_service(monkeypatch)
    cff = yaml.safe_load(makecff.create_cff({
        "name": "protk",
        "authors": [
            {"name": "Yves Van de Peer", "type": "Person", "orcid": "0000-0003-4327-3730"},
            {"name": "BSC", "type": "Organization", "email": "info@bsc.es"},
        ],
    }))
    assert cff["authors"] == [
        {"given-names": "Yves", "name-particle": "Van de", "family-names": "Peer",
         "orcid": "https://orcid.org/0000-0003-4327-3730"},
        {"name": "BSC", "email": "info@bsc.es"},
    ]


def test_cff_uses_stored_spdx_id_and_falls_back_to_service(monkeypatch):
    calls = _no_license_service(monkeypatch)
    monkeypatch.setattr(makecff, "map_license", lambda name: calls.append(name) or "GPL-3.0-only")
    cff = yaml.safe_load(makecff.create_cff({
        "name": "protk",
        "authors": [{"name": "Jane Doe"}],
        "license": [{"name": "Apache-2.0", "url": "https://spdx.org/licenses/Apache-2.0.html"},
                    {"name": "GPL", "url": None}],
    }))
    assert calls == ["GPL"]
    assert cff["license"] == ["Apache-2.0", "GPL-3.0-only"]


def test_cff_abstract_keywords_and_references(monkeypatch):
    _no_license_service(monkeypatch)
    cff_string = makecff.create_cff({
        "name": "protk",
        "authors": [{"name": "Jane Doe"}],
        "description": ["Proteomics toolkit."],
        "tags": ["proteomics"],
        "topics": [{"term": "Proteomics"}],
        "operations": [{"term": "Peptide identification"}],
        "publication": [
            {"doi": "10.1093/bioinformatics/btp354", "title": "Importing ArrayExpress",
             "authors": "Kauffmann A, Huber W.", "year": "2009", "journal": "Bioinformatics"},
            {"doi": "10.1038/s41592-020-0837-5", "title": "No authors here"},
        ],
    })
    assert makecff.validate_cff_dict(cff_string)
    cff = yaml.safe_load(cff_string)
    assert cff["abstract"] == "Proteomics toolkit."
    assert cff["keywords"] == ["proteomics", "Proteomics", "Peptide identification"]
    assert cff["references"] == [{
        "type": "article", "title": "Importing ArrayExpress",
        "authors": [{"family-names": "Kauffmann", "given-names": "A"},
                    {"family-names": "Huber", "given-names": "W"}],
        "doi": "10.1093/bioinformatics/btp354", "journal": "Bioinformatics", "year": 2009,
    }]
    assert cff["identifiers"] == [{"type": "doi", "value": "10.1038/s41592-020-0837-5",
                                   "description": "Publication: No authors here"}]


def test_cff_software_doi(monkeypatch):
    _no_license_service(monkeypatch)
    cff = yaml.safe_load(makecff.create_cff({
        "name": "protk", "authors": [{"name": "Jane Doe"}], "doi": "https://doi.org/10.5281/zenodo.123",
    }))
    assert cff["doi"] == "10.5281/zenodo.123"


# --- JSON-LD ---------------------------------------------------------------

def test_jsonld_author_without_type_is_person():
    meta = build_json_ld({"name": "protk", "authors": [
        {"name": "Jane Doe", "type": None, "maintainer": True},
        {"name": "Bioc author"},
    ]})
    assert [a["@type"] for a in meta["schema:author"]] == ["schema:Person", "schema:Person"]
    assert meta["schema:maintainer"] == [{"@type": "schema:Person", "schema:name": "Jane Doe"}]


def test_jsonld_context_declares_used_prefixes():
    context = build_json_ld({"name": "protk"})["@context"]
    assert context["bioschemas"] == "https://bioschemas.org/terms/"
    assert context["edam"] == "http://edamontology.org/"


def test_jsonld_user_documentation_named_by_type():
    meta = build_json_ld({"name": "protk", "documentation": [{"type": "general", "url": "https://doc.org"}]})
    assert meta["maSMP:userDocumentation"][0]["schema:name"] == "general"


def test_jsonld_date_modified_is_last_updated_at():
    assert build_json_ld({"name": "protk", "last_updated_at": "2026-09-22T10:06:42.557050"})[
        "schema:dateModified"] == "2026-09-22T10:06:42"
    assert build_json_ld({"name": "protk", "last_updated_at": "22/05/2026 14:55:58"})[
        "schema:dateModified"] == "2026-05-22T14:55:58"
    assert "schema:dateModified" not in build_json_ld({"name": "protk"})


def test_jsonld_type_category_and_additional_type():
    meta = build_json_ld({"name": "protk", "type": ["cmd", "undefined"]})
    assert meta["schema:applicationCategory"] == ["Command-line tool"]
    assert meta["schema:additionalType"] == ["https://openebench.bsc.es/bioschemas/oebtools#cmd"]

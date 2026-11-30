import re
import urllib.parse

import requests
import yaml
from cffconvert import Citation

from app.helpers.makejson import first_value, get_description, is_organization

LICENSES_MAPPING_URL = 'https://observatory.openebench.bsc.es/licenses-mapping/map'
SPDX_URL_PREFIXES = ('https://spdx.org/licenses/', 'http://spdx.org/licenses/')

# Lower-case name particles that belong to the family name ("Yves Van de Peer").
NAME_PARTICLES = {
    'van', 'von', 'der', 'den', 'de', 'del', 'della', 'di', 'da', 'dos', 'das', 'du',
    'la', 'le', 'ten', 'ter', 'af', 'zu', 'bin', 'ibn',
}

ORCID_RE = re.compile(r'(\d{4}-\d{4}-\d{4}-\d{3}[\dX])$')
EMAIL_RE = re.compile(r'^[\S]+@[\S]+\.[\S]{2,}$')  # Same pattern as the CFF 1.2.0 schema
INITIALS_RE = re.compile(r'^[A-ZÀ-Þ][A-ZÀ-Þ.\-]{0,5}$')

# Smallest document that passes validation, used to check one fragment at a time.
_BASE = {
    'cff-version': '1.2.0',
    'message': 'If you use this software, please cite it as below.',
    'title': 'x',
    'authors': [{'name': 'x'}],
}


def validate_cff_dict(cff_string: str) -> bool:
    try:
        Citation(cff_string).validate()
        return True
    except Exception:
        return False


def _is_valid(fragment: dict) -> bool:
    return validate_cff_dict(yaml.dump({**_BASE, **fragment}, sort_keys=False, allow_unicode=True))


def map_license(license_string):
    '''Map a free-text license name to an SPDX id with the licenses-mapping service.'''
    url = f"{LICENSES_MAPPING_URL}?q={urllib.parse.quote_plus(license_string)}"
    response = requests.post(url, data={}, headers={'Content-Type': 'application/json'}, timeout=10)
    if response.status_code == 200:
        data = response.json()
        if data:
            return data.get('licenseId')
    print(f"Error when mapping license: {response.status_code} - {response.text}")
    return None


def _spdx_candidate(license_entry):
    '''The stored SPDX id: taken from an spdx.org URL when there is one, else the name.'''
    if isinstance(license_entry, str):
        return license_entry.strip() or None
    url = license_entry.get('url') or ''
    for prefix in SPDX_URL_PREFIXES:
        if url.startswith(prefix):
            spdx_id = url[len(prefix):].split('#')[0].strip('/')
            if spdx_id.endswith('.html'):
                spdx_id = spdx_id[:-len('.html')]
            if spdx_id:
                return spdx_id
    return (license_entry.get('name') or '').strip() or None


def get_licenses(licenses):
    '''SPDX ids for the tool's licenses. The licenses-mapping service is only asked about
    names that are not already a valid SPDX id.'''
    result = []
    for license_entry in licenses or []:
        if not license_entry:
            continue
        license_id = _spdx_candidate(license_entry)
        if not license_id:
            continue
        if not _is_valid({'license': license_id}):
            name = license_entry if isinstance(license_entry, str) else license_entry.get('name')
            try:
                license_id = map_license(name) if name else None
            except Exception as e:
                print(f"Error when mapping license: {e}")
                license_id = None
            if not license_id or not _is_valid({'license': license_id}):
                continue
        if license_id not in result:
            result.append(license_id)
    return result


def split_person_name(name):
    '''
    Split a full name into CFF name parts.
    "Brandon S. Gaut" -> given "Brandon S.", family "Gaut"
    "Van de Peer, Yves" / "Yves Van de Peer" -> given "Yves", particle "Van de", family "Peer"
    A single word (often a user handle) is kept as an alias.
    '''
    name = ' '.join((name or '').split())
    if not name:
        return {}
    if ',' in name:
        family, given = [part.strip() for part in name.split(',', 1)]
        parts = {'given-names': given} if given else {}
        tokens = family.split()
        particles = []
        while len(tokens) > 1 and tokens[0].lower() in NAME_PARTICLES:
            particles.append(tokens.pop(0))
    else:
        tokens = name.split()
        if len(tokens) == 1:
            return {'alias': name}
        family_start = len(tokens) - 1
        while family_start > 1 and tokens[family_start - 1].lower() in NAME_PARTICLES:
            family_start -= 1
        parts = {'given-names': ' '.join(tokens[:family_start])}
        particles = tokens[family_start:-1]
        tokens = tokens[-1:]
    if particles:
        parts['name-particle'] = ' '.join(particles)
    parts['family-names'] = ' '.join(tokens)
    return parts


def normalize_orcid(orcid):
    match = ORCID_RE.search((orcid or '').strip().rstrip('/'))
    return f"https://orcid.org/{match.group(1)}" if match else None


def build_author(author):
    '''A CFF person or entity for an Observatory author, or None if it has no usable name.'''
    name = (author.get('name') or '').strip()
    if not name or name.lower() == 'unknown':
        return None
    entry = {'name': name} if is_organization(author) else split_person_name(name)
    email = (author.get('email') or '').strip()
    if EMAIL_RE.match(email):
        entry['email'] = email
    orcid = normalize_orcid(author.get('orcid'))
    if orcid and not is_organization(author):
        entry['orcid'] = orcid
    if _is_valid({'authors': [entry]}):
        return entry
    # Drop the optional contact fields rather than the author
    entry.pop('email', None)
    entry.pop('orcid', None)
    return entry if _is_valid({'authors': [entry]}) else None


def parse_publication_authors(authors):
    '''
    Publication authors come from Europe PMC as one string, "Kauffmann A, Rayner TF, Huber W.".
    Lists (of names or {name: ...} dicts) are accepted too.
    '''
    if isinstance(authors, str):
        names = [n.strip().rstrip('.').strip() for n in authors.split(',')]
    elif isinstance(authors, list):
        names = [(a.get('name') if isinstance(a, dict) else a) or '' for a in authors]
    else:
        return []
    result = []
    for name in names:
        tokens = name.split()
        if not tokens or name.lower().startswith('et al'):
            continue
        if isinstance(authors, str) and len(tokens) > 1 and INITIALS_RE.match(tokens[-1]):
            # "Surname Initials"
            result.append({'family-names': ' '.join(tokens[:-1]), 'given-names': tokens[-1]})
        else:
            result.append(split_person_name(name))
    return [a for a in result if a]


def clean_doi(doi):
    doi = (doi or '').strip()
    for prefix in ('https://doi.org/', 'http://doi.org/', 'https://dx.doi.org/', 'http://dx.doi.org/', 'doi:'):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
    return doi or None


def build_references(publications):
    '''
    Returns (references, identifiers). A publication becomes a CFF reference when it has a
    title and authors (both required); otherwise only its DOI is kept, as an identifier.
    '''
    references, identifiers = [], []
    for publication in publications or []:
        if not isinstance(publication, dict):
            continue
        doi = clean_doi(publication.get('doi'))
        title = publication.get('title')
        authors = parse_publication_authors(publication.get('authors'))
        reference = None
        if title and authors:
            reference = {'type': 'article', 'title': title, 'authors': authors}
            if doi:
                reference['doi'] = doi
            if publication.get('journal'):
                reference['journal'] = publication['journal']
            try:
                reference['year'] = int(publication.get('year'))
            except (TypeError, ValueError):
                pass
            if not _is_valid({'references': [reference]}):
                reference = None
        if reference:
            references.append(reference)
        elif doi:
            identifier = {'type': 'doi', 'value': doi}
            if title:
                identifier['description'] = f"Publication: {title}"
            if _is_valid({'identifiers': [identifier]}):
                identifiers.append(identifier)
    return references, identifiers


def get_keywords(metadata):
    keywords = []
    for tag in metadata.get('tags') or []:
        if isinstance(tag, str) and tag.strip():
            keywords.append(tag.strip())
    for field in ('topics', 'operations'):
        for item in metadata.get(field) or []:
            term = item.get('term') if isinstance(item, dict) else item
            if isinstance(term, str) and term.strip():
                keywords.append(term.strip())
    return list(dict.fromkeys(keywords))


def first_url(values):
    for value in values or []:
        url = value.get('url') if isinstance(value, dict) else value
        if url:
            return url
    return None


def create_cff(metadata):
    cff_data = {
        'cff-version': '1.2.0',
        'message': 'If you use this software, please cite it as below.',
    }

    def dump(data):
        return yaml.dump(data, sort_keys=False, allow_unicode=True)

    def add_field(key, value):
        '''Add an optional field, leaving it out if it makes the file invalid.'''
        if value in (None, '', [], {}):
            return
        cff_data[key] = value
        if not validate_cff_dict(dump(cff_data)):
            del cff_data[key]
            print(f"Field {key} with value {value} removed due to validation error.")

    # Title (required)
    if metadata.get('name'):
        cff_data['title'] = str(metadata['name'])
    else:
        print("Error: No title provided.")
        return ""

    # Authors (required)
    authors = [a for a in (build_author(author) for author in metadata.get('authors') or []
                           if isinstance(author, dict)) if a]
    if not authors:
        print("Error: No authors provided.")
        return ""
    cff_data['authors'] = authors

    version = first_value(metadata.get('version'))
    add_field('version', str(version) if version not in (None, '') else None)

    # The software's own DOI, if the tool has one
    add_field('doi', clean_doi(metadata.get('doi')))

    add_field('abstract', get_description(metadata.get('description')))
    add_field('license', get_licenses(metadata.get('license')))
    add_field('keywords', get_keywords(metadata))
    add_field('repository-code', first_url(metadata.get('repository')))
    add_field('url', first_url(metadata.get('webpage')))

    references, identifiers = build_references(metadata.get('publication'))
    add_field('identifiers', identifiers)
    add_field('references', references)

    return dump(cff_data)

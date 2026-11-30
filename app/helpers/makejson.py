'''
TODO: Fix the following: 

1. DONE Fixed the typo in bioschemas:encodingFormat.
2. DONE Changed the incorrect property types and URLs to correct ones (schema:Person, schema:CreativeWork).
3. DONE Fixed the schema:dateModified format to the correct ISO 8601 format.


TODO: Add the following:
- codemeta:buildInstructions
- codemeta:readme
- codemeta:referencePublication
- maSMP:changelog
- maSMP:deployInstructions
- maSMP:developerInstructions
- maSMP:userDocumentation
- maSMP:versionControlSystem

TODO: Remove shema:citation
'''



from datetime import datetime

def get_description(descriptions):
    if descriptions:
        return descriptions[0]
    else:
        return ""

def remove_empty_values(d):
    """
    Remove empty values from a dictionary
    """
    return {k: v for k, v in d.items() if v}

def is_organization(author):
    '''
    Only authors explicitly typed as organisations are organisations. A missing or unknown
    type (e.g. every Bioconductor author) is far more often a person.
    '''
    return (author.get('type') or '').strip().lower() in ('organization', 'organisation')


def get_single_author(author):
    new_author = {
        "@type": "schema:Organization" if is_organization(author) else "schema:Person",
        "schema:name": author.get('name'),
        "schema:email": author.get('email')
    }
    return remove_empty_values(new_author)


def get_authors(authors):
    new_authors = []
    if authors:
        for author in authors:
            new_author = get_single_author(author)
            new_authors.append(remove_empty_values(new_author))
    
        return new_authors
    
    else:
        return ""
    

def get_license(licenses):
    new_licenses = []
    if licenses:
        for license in licenses:
            new_license = {
                "@type": "schema:CreativeWork",
                "schema:name": license.get('name'),
                "schema:url": license.get('url')
            }
            
            new_licenses.append(remove_empty_values(new_license))

        return new_licenses
    
    else:
        return ""
    
def get_keywords(topics):
    new_topics = []
    if topics:
        for topic in topics:
            uri = topic.get('uri')
            if topic.get('vocabulary') == 'EDAM' and uri and uri.startswith('http://edamontology.org/'):
                new_topics.append(f"edam:{uri.split('/')[-1]}")
            elif uri:
                new_topics.append(uri)
            elif topic.get('term'):
                # No URI: fall back to the plain term
                new_topics.append(topic.get('term'))
            
        return new_topics
    
    else:
        return ""
    


def get_citation(citations):
    '''
    Add journal information to the citation. Not in Fronttend
    '''
    new_citations = []
    if citations:
        for citation in citations:
            new_citation = []
            if citation.get('pmcid'):
                new_citation.append(f"pmcid:{citation.get('pmcid')}")
            if citation.get('pmid'):
                new_citation.append(f"pmid:{citation.get('pmid')}")
            if citation.get('doi'):
                new_citation.append({
                    "@id": f"doi:{citation.get('doi')}",
                })

            if citation.get('title'):
                new_citation.append({
                    "@type": "schema:CreativeWork",
                    "@id": f"doi:{citation.get('doi')}",
                    "schema:name": citation.get('title'),
                    #"schema:isPartOf": citation.get('journal')
                })
            
            new_citations.append(new_citation)

        return new_citations
    
    else:
        return ""


def get_reference_publication(citations):
    """
    Build a list of reference publications
    """
    refPubs = []    
    for citation in citations or []:
        name = citation.get('title')
        if citation.get('doi'):
            url = f"https://doi.org/{citation.get('doi')}"
        else:
            url = ""
        
        if name or url:
            publication = {
                "@type": "schema:CreativeWork",
                "@id": url,
                "schema:name": name,
                "schema:url": url
            }
            refPubs.append(remove_empty_values(publication))

    return refPubs

def get_userDocumentation(documentations):
    """
    Build a list of user documentation
    """
    userDocs = []
    for documentation in documentations or []:
        if documentation.get('type') == 'user' or documentation.get('type') == 'general':
            # Documentation items carry no title; their type is the best available name
            name = documentation.get('title') or documentation.get('type')
            url = documentation.get('url')
            if name or url:
                doc = {
                    "@type": "schema:CreativeWork",
                    "@id": url,
                    "schema:name": name,
                    "schema:url": url
                }
                userDocs.append(remove_empty_values(doc))

    return userDocs




    
def get_input(inputs):
    if inputs:
        items = []
        for input in inputs:
            if input.get('uri'):
                new_input = {
                    "@type": "https://bioschemas.org/FormatParameter",
                    "bioschemas:encodingFormat": f"edam:{input.get('uri').split('/')[-1]}"
                }
            else:
                new_input = {
                    "@type": "https://bioschemas.org/FormatParameter",
                    "bioschemas:encodingFormat": input.get('term')
                }

            items.append(remove_empty_values(new_input))

        return items
    
    else:
        return ""
    
    

def get_readme(documentations):
    if documentations:
        for documentation in documentations:
            if documentation.get('type') == 'readme':
                return documentation.get('url')
    else:
        return ""


def get_help(documentations):
    new_documentation = []
    if documentations:
        for documentation in documentations:
            if documentation.get('url'):
                new_doc = {
                    "@id": documentation.get('url'),
                }
                new_documentation.append(remove_empty_values(new_doc))
    else:
        return ""
    
    return new_documentation


def get_maintainer(authors):
    maintainers = []
    if authors:
        for author in authors:
            if author.get('maintainer') == True:
                maintainers.append(get_single_author(author))
        return maintainers
    else:
        return ""

def get_webpage(webpages):
    if webpages:
        return webpages
    else:
        return ""
    
# Human-readable categories for the Observatory tool types (bio.tools "toolType" labels).
APPLICATION_CATEGORIES = {
    'app': 'Desktop application',
    'cmd': 'Command-line tool',
    'db': 'Database portal',
    'lib': 'Library',
    'ontology': 'Ontology',
    'plugin': 'Plugin',
    'rest': 'Web API',
    'script': 'Script',
    'soap': 'Web service',
    'sparql': 'SPARQL endpoint',
    'suite': 'Suite',
    'web': 'Web application',
    'workbench': 'Workbench',
    'workflow': 'Workflow',
}


def get_tool_types(types):
    if isinstance(types, str):
        types = [types]
    return [t for t in types or [] if isinstance(t, str) and t in APPLICATION_CATEGORIES]


def get_type(type):
    return f'https://openebench.bsc.es/bioschemas/oebtools#{type}'


def get_additional_types(types):
    return [get_type(t) for t in get_tool_types(types)]


def get_application_categories(types):
    return [APPLICATION_CATEGORIES[t] for t in get_tool_types(types)]

def first_value(value):
    '''
    Return the first element if value is a list (e.g. version, type), else value itself
    '''
    if isinstance(value, list):
        return value[0] if value else ""
    return value if value is not None else ""

def get_identifier(meta):
    value = f"https://openebench.bsc.es/bioschemas/tools/observatory:{meta.get('name')}:{first_value(meta.get('version'))}/{first_value(meta.get('type'))}"
    return value


def get_date_modified(last_updated_at):
    '''
    The tool's last_updated_at as ISO 8601. The pipeline has stored it both as ISO
    ("2026-09-22T10:06:42.557050") and as "22/05/2026 14:55:58".
    '''
    if isinstance(last_updated_at, datetime):
        return last_updated_at.replace(microsecond=0).isoformat()
    if not isinstance(last_updated_at, str) or not last_updated_at.strip():
        return ""
    value = last_updated_at.strip()
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).replace(microsecond=0).isoformat()
    except ValueError:
        pass
    try:
        return datetime.strptime(value, "%d/%m/%Y %H:%M:%S").isoformat()
    except ValueError:
        return ""

def build_json_ld(meta):
    """
    Build JSON-LD from tool metadata
    """
    context =  {
        "schema": "https://schema.org/",
        "bs": "https://bioschemas.org/terms/",
        "bioschemas": "https://bioschemas.org/terms/",
        "edam": "http://edamontology.org/",
        "codemeta": "https://w3id.org/codemeta/",
        "rdf": "https://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "rdfs": "https://www.w3.org/2000/01/rdf-schema#",
        "maSMP": "https://discovery.biothings.io/view/maSMP/"
        }
    metadata = {
        "@context": context,
        "@type": "schema:SoftwareApplication",
        "schema:applicationSubcategory": get_keywords(meta.get('topics')),
        "schema:additionalType": get_additional_types(meta.get('type')),
        "schema:name": meta.get('name'),
        "@id": get_identifier(meta),
        "schema:url": get_webpage(meta.get('webpage')),
        "schema:description": get_description(meta.get('description')),
        "schema:applicationCategory": get_application_categories(meta.get('type')),
        "schema:operatingSystem": meta.get('os'),
        "schema:license":get_license(meta.get('license')),
        "schema:author": get_authors(meta.get('authors')),
        "schema:maintainer": get_maintainer(meta.get('authors')),
        "schema:softwareVersion" : meta.get('version'),
        "schema:codeRepository": meta.get('repository'),
        "schema:featureList": get_keywords(meta.get('operations')),
        "bioschemas:input": get_input(meta.get('input')),
        "bioschemas:output": get_input(meta.get('output')),
        "schema:downloadURL": meta.get('download'),
        "schema:softwareHelp": get_help(meta.get('documentation')),
        "schema:requirements": meta.get('dependencies'),
        "schema:isAccessibleForFree": meta.get('registration_not_mandatory'),
        "schema:dateModified": get_date_modified(meta.get('last_updated_at')),
        "codemeta:referencePublication": get_reference_publication(meta.get('publication')),
        "codemeta:readme": get_readme(meta.get('documentation')),
        "maSMP:userDocumentation": get_userDocumentation(meta.get('documentation')),
        
    }

    metadata = remove_empty_values(metadata)

    return metadata




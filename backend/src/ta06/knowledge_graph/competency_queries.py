"""All 14 SPARQL Competency Questions (CQ1-CQ9 Visual, CB1-CB5 Cultural)."""

from __future__ import annotations

from typing import Any


PREFIXES = """
PREFIX ta06: <http://ta06.ditenun.id/ontology#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX rdf:  <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""

COMPETENCY_QUERIES: dict[str, dict[str, str]] = {
    "CQ1": {
        "code": "CQ1",
        "domain": "Visual",
        "title": "Asal gambar dan fungsi modul Feature Profile",
        "sparql": PREFIXES + """
SELECT ?profileId ?designId ?imagePath ?sha256 ?originFunction WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 ta06:forDesign ?design ;
                 prov:wasDerivedFrom ?img .
        ?design ta06:designId ?designId ;
                ta06:originFunction ?originFunction .
        ?img ta06:filePath ?imagePath ;
             ta06:sha256 ?sha256 .
    }
} ORDER BY ?designId ?profileId
""",
    },
    "CQ2": {
        "code": "CQ2",
        "domain": "Visual",
        "title": "Versi metode dan parameter ekstraksi",
        "sparql": PREFIXES + """
SELECT ?profileId ?extractionMethod ?configVersion ?configHash ?parametersJson ?startedAt WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 prov:wasGeneratedBy ?act .
        ?act ta06:extractionMethod ?extractionMethod ;
             ta06:configVersion ?configVersion ;
             ta06:configHash ?configHash ;
             ta06:parametersJson ?parametersJson ;
             prov:startedAtTime ?startedAt .
    }
} ORDER BY DESC(?startedAt)
""",
    },
    "CQ3": {
        "code": "CQ3",
        "domain": "Visual",
        "title": "Status approximate dan not_recoverable beserta alasan",
        "sparql": PREFIXES + """
SELECT ?profileId ?designId ?status ?reason WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 ta06:forDesign ?design ;
                 ta06:recoverabilityStatus ?status ;
                 ta06:statusReason ?reason .
        ?design ta06:designId ?designId .
        FILTER(?status IN ("approximate", "not_recoverable"))
    }
} ORDER BY ?designId
""",
    },
    "CQ4": {
        "code": "CQ4",
        "domain": "Visual",
        "title": "Lajur kain (textile bands) dan kelompok motif",
        "sparql": PREFIXES + """
SELECT ?designId ?bandId ?bandOrder ?rowStart ?rowEnd ?motifGroupId WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:forDesign ?design ;
                 ta06:hasTextileBand ?band .
        ?design ta06:designId ?designId .
        ?band ta06:bandId ?bandId ;
              ta06:bandOrder ?bandOrder ;
              ta06:rowStart ?rowStart ;
              ta06:rowEnd ?rowEnd .
        OPTIONAL {
            ?band ta06:containsMotifGroup ?grp .
            ?grp ta06:groupId ?motifGroupId .
        }
    }
} ORDER BY ?designId ?bandOrder
""",
    },
    "CQ5": {
        "code": "CQ5",
        "domain": "Visual",
        "title": "Versi terbaru lembar pola kerja dan riwayat revisinya",
        "sparql": PREFIXES + """
SELECT ?designId ?sheetId ?version ?filePath ?generatedAt ?previousSheet WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?sheet a ta06:PatternSheet ;
               ta06:sheetId ?sheetId ;
               ta06:forDesign ?design ;
               ta06:version ?version ;
               ta06:filePath ?filePath ;
               prov:generatedAtTime ?generatedAt .
        ?design ta06:designId ?designId .
        OPTIONAL { ?sheet prov:wasRevisionOf ?previousSheet . }
    }
} ORDER BY ?designId DESC(?version)
""",
    },
    "CQ6": {
        "code": "CQ6",
        "domain": "Visual",
        "title": "Komponen motif kecil dan keragaman bentuk (S4)",
        "sparql": PREFIXES + """
SELECT ?designId ?profileId ?connectedComponents ?smallMotifCount ?shapeDiversity ?s4Value WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 ta06:forDesign ?design ;
                 ta06:hasStructuralFeature ?sf .
        ?design ta06:designId ?designId .
        ?sf ta06:featureCode "S4" ;
            ta06:featureValue ?s4Value ;
            ta06:connectedComponents ?connectedComponents ;
            ta06:smallMotifCount ?smallMotifCount ;
            ta06:shapeDiversity ?shapeDiversity .
    }
} ORDER BY ?designId
""",
    },
    "CQ7": {
        "code": "CQ7",
        "domain": "Visual",
        "title": "Keragaman pola antarbaris (S5)",
        "sparql": PREFIXES + """
SELECT ?designId ?profileId ?uniqueRowRatio ?meanAdjacentHamming WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 ta06:forDesign ?design ;
                 ta06:hasStructuralFeature ?sf .
        ?design ta06:designId ?designId .
        ?sf ta06:featureCode "S5" ;
            ta06:uniqueRowRatio ?uniqueRowRatio ;
            ta06:meanAdjacentHamming ?meanAdjacentHamming .
    }
} ORDER BY ?designId
""",
    },
    "CQ8": {
        "code": "CQ8",
        "domain": "Visual",
        "title": "Palet warna, peran warna, proporsi luas, dan kandidat kode digital",
        "sparql": PREFIXES + """
SELECT ?designId ?hexColor ?colorRole ?areaRatio ?candidateCode ?candidateDeltaE00 ?rank WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:forDesign ?design ;
                 ta06:hasPaletteColor ?pal .
        ?design ta06:designId ?designId .
        ?pal ta06:hexColor ?hexColor ;
             ta06:colorRole ?colorRole ;
             ta06:areaRatio ?areaRatio .
        OPTIONAL {
            ?pal ta06:hasDigitalCandidate ?cand .
            ?cand ta06:candidateCode ?candidateCode ;
                  ta06:deltaE00 ?candidateDeltaE00 ;
                  ta06:candidateRank ?rank .
        }
    }
} ORDER BY ?designId DESC(?areaRatio) ?rank
""",
    },
    "CQ9": {
        "code": "CQ9",
        "domain": "Visual",
        "title": "Hubungan antarfitur dan metode analisis",
        "sparql": PREFIXES + """
SELECT ?designId ?sourceCode ?targetCode ?relationMethod WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:forDesign ?design ;
                 ta06:hasFeatureRelationship ?rel .
        ?design ta06:designId ?designId .
        ?rel ta06:sourceFeature ?sf1 ;
             ta06:targetFeature ?sf2 ;
             ta06:relationMethod ?relationMethod .
        ?sf1 ta06:featureCode ?sourceCode .
        ?sf2 ta06:featureCode ?targetCode .
    }
} ORDER BY ?designId
""",
    },
    "CB1": {
        "code": "CB1",
        "domain": "Budaya",
        "title": "Daftar klaim budaya dan status pemeriksaannya",
        "sparql": PREFIXES + """
SELECT ?claimId ?ulosType ?category ?status ?statement WHERE {
    GRAPH <http://ta06.ditenun.id/graph/cultural-claims> {
        ?claim a ta06:CulturalClaim ;
               ta06:claimId ?claimId ;
               ta06:category ?category ;
               ta06:claimStatus ?status ;
               ta06:statement ?statement ;
               ta06:aboutUlosType ?ut .
        ?ut rdfs:label ?ulosType .
    }
} ORDER BY ?ulosType ?status
""",
    },
    "CB2": {
        "code": "CB2",
        "domain": "Budaya",
        "title": "Sumber dokumen, halaman/baris, kutipan, dan penilaian klaim",
        "sparql": PREFIXES + """
SELECT ?claimId ?sourceTitle ?sourceLocator ?pageOrLine ?quote ?status ?context WHERE {
    GRAPH <http://ta06.ditenun.id/graph/cultural-claims> {
        ?claim a ta06:CulturalClaim ;
               ta06:claimId ?claimId ;
               ta06:claimStatus ?status ;
               ta06:quote ?quote ;
               ta06:context ?context ;
               ta06:hasSource ?src .
        ?src ta06:sourceTitle ?sourceTitle ;
             ta06:sourceLocator ?sourceLocator .
        OPTIONAL { ?claim ta06:pageOrLine ?pageOrLine . }
    }
} ORDER BY ?claimId
""",
    },
    "CB3": {
        "code": "CB3",
        "domain": "Budaya",
        "title": "Desain, Feature Profile, dan klaim budaya terkait melalui jenis ulos",
        "sparql": PREFIXES + """
SELECT ?designId ?profileId ?ulosType ?claimId ?claimStatus ?category WHERE {
    GRAPH <http://ta06.ditenun.id/graph/visual-features> {
        ?profile a ta06:FeatureProfile ;
                 ta06:profileId ?profileId ;
                 ta06:forDesign ?design .
        ?design ta06:designId ?designId .
    }
    GRAPH <http://ta06.ditenun.id/graph/linking> {
        ?design ta06:hasUlosType ?ut .
        ?claim ta06:aboutUlosType ?ut .
    }
    GRAPH <http://ta06.ditenun.id/graph/cultural-claims> {
        ?ut rdfs:label ?ulosType .
        ?claim ta06:claimId ?claimId ;
               ta06:claimStatus ?claimStatus ;
               ta06:category ?category .
    }
} ORDER BY ?designId ?claimId
""",
    },
    "CB4": {
        "code": "CB4",
        "domain": "Budaya",
        "title": "Klaim budaya yang memenuhi syarat untuk lembar pola kerja",
        "sparql": PREFIXES + """
SELECT ?claimId ?ulosType ?category ?status ?statement ?sourceTitle WHERE {
    GRAPH <http://ta06.ditenun.id/graph/linking> {
        ?claim ta06:eligibleForPatternSheet true .
    }
    GRAPH <http://ta06.ditenun.id/graph/cultural-claims> {
        ?claim a ta06:CulturalClaim ;
               ta06:claimId ?claimId ;
               ta06:category ?category ;
               ta06:claimStatus ?status ;
               ta06:statement ?statement ;
               ta06:hasSource ?src ;
               ta06:aboutUlosType ?ut .
        ?ut rdfs:label ?ulosType .
        ?src ta06:sourceTitle ?sourceTitle .
    }
} ORDER BY ?ulosType ?claimId
""",
    },
    "CB5": {
        "code": "CB5",
        "domain": "Budaya",
        "title": "Riwayat status dan pemeriksaan klaim budaya",
        "sparql": PREFIXES + """
SELECT ?claimId ?previousStatus ?newStatus ?reviewer ?evidenceNote ?changedAt WHERE {
    GRAPH <http://ta06.ditenun.id/graph/cultural-claims> {
        ?ev a ta06:ClaimStatusEvent ;
            ta06:forClaim ?claim ;
            ta06:newStatus ?newStatus ;
            ta06:reviewer ?reviewer ;
            ta06:evidenceNote ?evidenceNote ;
            prov:endedAtTime ?changedAt .
        ?claim ta06:claimId ?claimId .
        OPTIONAL { ?ev ta06:previousStatus ?previousStatus . }
    }
} ORDER BY ?claimId DESC(?changedAt)
""",
    },
}


def list_competency_queries() -> list[dict[str, Any]]:
    return [
        {
            "code": q["code"],
            "domain": q["domain"],
            "title": q["title"],
            "sparql": q["sparql"].strip(),
        }
        for q in COMPETENCY_QUERIES.values()
    ]

# SPDX-License-Identifier: AGPL-3.0-only
"""Science & Research proposal registry. No imports of optional engines,
network, process creation, installation, grants, or production activation.

A model may propose an intent ID; the trusted caller supplies the exact
reviewed version and artifact handles. Existing CapabilityCall and
FixtureGateway remain the only policy fixture boundary. A digest does not
validate a recipe's contents; actual execution requires a separate review.
"""
from dataclasses import dataclass
from types import MappingProxyType

from capabilities import CAPABILITIES, CapabilityCall
from gateway import Refused


@dataclass(frozen=True)
class ScienceTool:
    intent: str
    adapter: str
    operation: str
    source: str
    domain: str


_TOOLS = (
    ScienceTool("math_animation", "manim", "render_scene",
                "https://github.com/ManimCommunity/manim", "visualization"),
    ScienceTool("dem_documentation", "yade_mcp", "api_lookup",
                "https://github.com/yusong652/yade-mcp", "granular"),
    ScienceTool("granular_simulation", "yade_mcp", "dem_recipe",
                "https://github.com/yusong652/yade-mcp", "granular"),
    ScienceTool("fits_analysis", "astropy", "inspect_fits",
                "https://github.com/astropy/astropy", "astrophysics"),
    ScienceTool("cosmology", "astropy", "cosmology",
                "https://github.com/astropy/astropy", "astrophysics"),
    ScienceTool("orbital_dynamics", "rebound", "orbit_recipe",
                "https://github.com/hannorein/rebound", "astrophysics"),
    ScienceTool("quantum_dynamics", "qutip", "open_system_recipe",
                "https://github.com/qutip/qutip", "quantum"),
    ScienceTool("quantum_circuit", "qiskit", "circuit_recipe",
                "https://github.com/Qiskit/mcp-servers", "quantum"),
    ScienceTool("symbolic_math", "sympy", "symbolic_recipe",
                "https://github.com/sympy/sympy", "mathematics"),
    ScienceTool("relativity", "einsteinpy", "tensor_recipe",
                "https://docs.einsteinpy.org/", "mathematical_physics"),
    ScienceTool("field_theory", "cadabra", "field_theory_recipe",
                "https://cadabra.science/", "mathematical_physics"),
    ScienceTool("formal_proof", "lean", "verify_theorem",
                "https://lean-lang.org/", "mathematics"),
    ScienceTool("numerical_physics", "scipy", "numerical_recipe",
                "https://scipy.org/", "numerical"),
    ScienceTool("equation_discovery", "pysr", "symbolic_regression_recipe",
                "https://github.com/astroautomata/PySR", "scientific_ml"),
    ScienceTool("astronomy_catalog", "astroquery_mcp", "public_catalog_search",
                "https://github.com/NASA-IMPACT/astroquery-mcp", "astrophysics"),
    ScienceTool("literature_search", "scix_mcp", "public_literature_search",
                "https://github.com/adsabs/scix-mcp", "research"),
    ScienceTool("research_notebook", "jupyter_mcp", "notebook_recipe",
                "https://github.com/datalayer/jupyter-mcp-server", "research"),
    ScienceTool("eso_observations", "eso_archive", "public_observation_search",
                "https://archive.eso.org/programmatic/", "astrophysics"),
    ScienceTool("eso_catalogues", "eso_archive", "public_catalogue_search",
                "https://archive.eso.org/programmatic/", "astrophysics"),
    ScienceTool("eso_sky_model", "eso_skycalc", "public_sky_model",
                "https://www.eso.org/sci/software/pipelines/skytools/skycalc", "observing"),
    ScienceTool("eso_reduction", "eso_edps", "reduction_recipe",
                "https://www.eso.org/sci/software/edps.html", "observing"),
    ScienceTool("esa_sky", "esa_esasky", "public_sky_search",
                "https://sky.esa.int/", "astrophysics"),
    ScienceTool("gaia_catalogue", "esa_gaia", "public_gaia_search",
                "https://gea.esac.esa.int/archive/", "astrophysics"),
    ScienceTool("euclid_catalogue", "esa_euclid", "public_euclid_search",
                "https://eas.esac.esa.int/sas/", "cosmology"),
    ScienceTool("esa_planetary", "esa_psa", "public_planetary_search",
                "https://psa.esa.int/psa/", "planetary"),
    ScienceTool("esa_neo", "esa_neocc", "public_neo_lookup",
                "https://neo.ssa.esa.int/en/neo-toolkit", "planetary"),
    ScienceTool("spice_geometry", "spiceypy", "geometry_recipe",
                "https://www.cosmos.esa.int/web/spice/", "planetary"),
    ScienceTool("jpl_ephemeris", "jpl_horizons", "public_ephemeris",
                "https://ssd-api.jpl.nasa.gov/doc/horizons.html", "planetary"),
    ScienceTool("jpl_small_body", "jpl_sbdb", "public_orbit_lookup",
                "https://ssd-api.jpl.nasa.gov/doc/sbdb.html", "planetary"),
    ScienceTool("mpc_observations", "mpc", "public_observation_search",
                "https://docs.minorplanetcenter.net/mpc-ops-docs/apis/get-obs/", "planetary"),
    ScienceTool("nist_spectra", "nist_asd", "public_line_search",
                "https://www.nist.gov/pml/atomic-spectra-database", "quantum"),
    ScienceTool("cern_data", "cern_open_data", "public_dataset_search",
                "https://opendata.cern/", "particle_physics"),
    ScienceTool("inspire_literature", "inspire_hep", "public_literature_search",
                "https://inspirehep.net/", "particle_physics"),
    ScienceTool("scix_citations", "scix_mcp", "public_citation_search",
                "https://scixplorer.org/", "research"),
    ScienceTool("scix_related_data", "scix_mcp", "public_related_data_search",
                "https://scixplorer.org/", "research"),
    ScienceTool("scix_bibliography", "scix_mcp", "public_bibliography_lookup",
                "https://scixplorer.org/", "research"),
    ScienceTool("arxiv_search", "arxiv", "public_preprint_search",
                "https://info.arxiv.org/help/api/index.html", "research"),
    ScienceTool("crossref_search", "crossref", "public_doi_search",
                "https://www.crossref.org/documentation/retrieve-metadata/rest-api/", "research"),
    ScienceTool("openalex_search", "openalex", "public_scholarly_search",
                "https://help.openalex.org/api/", "research"),
    ScienceTool("zenodo_search", "zenodo", "public_dataset_search",
                "https://developers.zenodo.org/", "research"),
    ScienceTool("simbad_lookup", "cds_simbad", "public_object_lookup",
                "https://simbad.cds.unistra.fr/simbad/", "astrophysics"),
    ScienceTool("vizier_catalogue", "cds_vizier", "public_catalogue_search",
                "https://vizier.cds.unistra.fr/", "astrophysics"),
    ScienceTool("mast_observations", "nasa_mast", "public_observation_search",
                "https://archive.stsci.edu/", "astrophysics"),
    ScienceTool("irsa_observations", "nasa_irsa", "public_observation_search",
                "https://irsa.ipac.caltech.edu/", "astrophysics"),
    ScienceTool("heasarc_observations", "nasa_heasarc", "public_observation_search",
                "https://heasarc.gsfc.nasa.gov/docs/archive/apis.html", "astrophysics"),
    ScienceTool("exoplanet_catalogue", "nasa_exoplanet", "public_catalogue_search",
                "https://exoplanetarchive.ipac.caltech.edu/docs/program_interfaces.html", "astrophysics"),
)
SCIENCE_TOOLS = MappingProxyType({tool.intent: tool for tool in _TOOLS})


def propose(intent, version, args):
    """Return a closed, checked proposal; never select/launch a backend.
    No generic code, shell command, URL, secret, install or remote fallback.
    """
    if type(intent) is not str or intent not in SCIENCE_TOOLS:
        raise Refused("unsupported_science_intent")
    tool = SCIENCE_TOOLS[intent]
    call = CapabilityCall(tool.adapter, version, tool.operation, args)
    return call.checked()


def route_info(intent):
    if type(intent) is not str or intent not in SCIENCE_TOOLS:
        raise Refused("unsupported_science_intent")
    tool = SCIENCE_TOOLS[intent]
    action, classification, fields = CAPABILITIES[(tool.adapter, tool.operation)]
    return (tool, action, classification, fields, "PROPOSED_ACTIVATION_HOLD")

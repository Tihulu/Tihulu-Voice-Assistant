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
    ScienceTool("ds9_fits_view", "ds9", "view_fits",
                "https://ds9.si.edu/doc/ref/", "visualization"),
    ScienceTool("ds9_regions", "ds9", "region_recipe",
                "https://ds9.si.edu/doc/ref/xpa.html", "visualization"),
    ScienceTool("aladin_layers", "aladin", "layer_recipe",
                "https://aladin.cds.unistra.fr/", "visualization"),
    ScienceTool("topcat_crossmatch", "stilts", "crossmatch_recipe",
                "https://www.star.bris.ac.uk/~mbt/stilts/", "astrophysics"),
    ScienceTool("aspro_observability", "aspro2", "observability_recipe",
                "https://jmmc-opendev.github.io/aspro-doc/aspro-doc.html", "interferometry"),
    ScienceTool("aspro_observables", "aspro2", "observable_recipe",
                "https://jmmc-opendev.github.io/aspro-doc/aspro-doc.html", "interferometry"),
    ScienceTool("searchcal_calibrators", "jmmc_searchcal", "public_calibrator_search",
                "https://www.jmmc.fr/", "interferometry"),
    ScienceTool("oifits_search", "jmmc_oidb", "public_oifits_search",
                "https://oidb.jmmc.fr/", "interferometry"),
    ScienceTool("oifits_inspect", "oifits_explorer", "inspect_recipe",
                "https://oifits.org/docs/software/", "interferometry"),
    ScienceTool("litpro_fit", "litpro", "fit_recipe",
                "https://oifits.org/docs/software/", "interferometry"),
    ScienceTool("oimaging_reconstruct", "oimaging", "reconstruct_recipe",
                "https://oifits.org/docs/software/", "interferometry"),
    ScienceTool("pmoired_fit", "pmoired", "fit_recipe",
                "https://github.com/amerand/PMOIRED", "interferometry"),
    ScienceTool("chandra_observations", "chandra_cda", "public_observation_search",
                "https://cxc.harvard.edu/cda/", "xray"),
    ScienceTool("chandra_sources", "chandra_csc", "public_source_search",
                "https://cxc.harvard.edu/csc/", "xray"),
    ScienceTool("suzaku_observations", "jaxa_darts", "public_suzaku_search",
                "https://darts.isas.jaxa.jp/", "xray"),
    ScienceTool("jwst_observations", "mast_jwst", "public_observation_search",
                "https://archive.stsci.edu/", "astrophysics"),
    ScienceTool("esa_jwst_observations", "esa_jwst", "public_observation_search",
                "https://www.cosmos.esa.int/web/jwst", "astrophysics"),
    ScienceTool("xmm_observations", "esa_xmm", "public_observation_search",
                "https://www.cosmos.esa.int/web/xmm-newton", "xray"),
    ScienceTool("heasarc_caldb", "heasarc_caldb", "public_calibration_lookup",
                "https://heasarc.gsfc.nasa.gov/docs/heasarc/caldb/", "calibration"),
    ScienceTool("chandra_caldb", "chandra_caldb", "public_calibration_lookup",
                "https://cxc.harvard.edu/caldb/", "calibration"),
    ScienceTool("jwst_crds", "stsci_crds", "public_reference_lookup",
                "https://jwst-crds.stsci.edu/", "calibration"),
    ScienceTool("xmm_ccf", "esa_ccf", "public_calibration_lookup",
                "https://www.cosmos.esa.int/web/xmm-newton", "calibration"),
    ScienceTool("ciao_reprocess", "ciao", "reprocess_recipe",
                "https://cxc.harvard.edu/ciao/", "xray"),
    ScienceTool("ciao_spectrum", "ciao", "spectrum_recipe",
                "https://cxc.harvard.edu/ciao/", "xray"),
    ScienceTool("suzaku_reprocess", "heasoft", "suzaku_recipe",
                "https://heasarc.gsfc.nasa.gov/docs/software/lheasoft/help/suzaku.html", "xray"),
    ScienceTool("xspec_fit", "xspec", "fit_recipe",
                "https://heasarc.gsfc.nasa.gov/docs/software/", "xray"),
    ScienceTool("xmm_reprocess", "xmm_sas", "reprocess_recipe",
                "https://www.cosmos.esa.int/web/xmm-newton/sas", "xray"),
    ScienceTool("jwst_reprocess", "jwst_pipeline", "reprocess_recipe",
                "https://jwst-pipeline.readthedocs.io/en/stable/", "astrophysics"),
    ScienceTool("hst_reprocess", "drizzlepac", "reprocess_recipe",
                "https://www.stsci.edu/scientific-community/software/", "astrophysics"),
    ScienceTool("vo_registry", "pyvo", "public_registry_search",
                "https://pyvo.readthedocs.io/en/stable/", "astrophysics"),
    ScienceTool("skyview_images", "nasa_skyview", "public_image_search",
                "https://skyview.gsfc.nasa.gov/", "astrophysics"),
    ScienceTool("gaia_xp", "gaiaxpy", "spectrum_recipe",
                "https://gaiaxpy.readthedocs.io/", "astrophysics"),
    ScienceTool("casa_reduction", "casa", "reduction_recipe",
                "https://casadocs.readthedocs.io/", "radio"),
    ScienceTool("astroplan_visibility", "astroplan", "visibility_recipe",
                "https://astroplan.readthedocs.io/", "observing"),
    ScienceTool("satellite_orbit", "skyfield", "orbit_recipe",
                "https://rhodesmill.org/skyfield/earth-satellites.html", "planetary"),
    ScienceTool("celestrak_catalogue", "celestrak", "public_orbit_search",
                "https://celestrak.org/", "planetary"),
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

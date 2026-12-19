"""Monitored layers and source datasets (handoff A2 / B1).

Dataset IDs marked UNRESOLVED are product IDs whose dataset ID must be resolved with
`python manage.py resolve_datasets` (Copernicus Toolbox describe) and set through the
environment. Ingestion skips them until then; processing works with whatever ID the
assets carry.

Every number here is a prototype placeholder to be agreed with the team and checked by
backtest. None of them is a toxicity or harvest-safety threshold.
"""
import os
from dataclasses import dataclass, field

UNRESOLVED = "UNRESOLVED:"


def env(name, default):
    return os.getenv(name) or default


@dataclass(frozen=True)
class Dataset:
    key: str                 # handoff letter (A..I)
    dataset_id: str
    variables: tuple
    role: str                # "daily" (rolling lookback) or "history" (backfill only)
    layer: str
    optional_variables: tuple = ()

    @property
    def resolved(self):
        return not self.dataset_id.startswith(UNRESOLVED)


@dataclass(frozen=True)
class Layer:
    key: str
    label: str
    variable: str
    units: str
    primary: str                     # daily dataset id
    history: tuple                   # baseline datasets, preferred first
    positive: bool = True            # reject values <= 0
    kelvin_to_celsius: bool = False
    anomaly: str = "ratio"           # "ratio" (value / Q50) or "delta" (value - Q50)
    events: bool = False             # polygonise candidate blooms
    heatwave: bool = False           # Hobday et al. (2016) marine heatwaves
    colormap: str = "viridis"
    display_range: tuple = (0.0, 1.0)
    thresholds: dict = field(default_factory=dict)


DEFAULT_THRESHOLDS = {
    "min_coverage": 0.30,            # below: NO_DATA
    "min_baseline_fraction": 0.50,   # share of zone water pixels with an accepted baseline
    "priority_share_q95": 0.10,      # share of valid pixels above Q95 ...
    "priority_cluster_pixels": 2,    # ... and a candidate cluster of at least 2 px
    "vigilance_share_q90": 0.10,     # share of valid pixels above Q90
    "rising_days": 3,                # median anomaly rising over 3 valid days ...
    "rising_min_ratio": 1.2,         # ... ending at least this far above normal (value / Q50)
    "rising_min_delta": 0.5,         # ... or, for SST, this many degC above Q50
    "proximity_min_pixels": 5,       # a nearby candidate bloom raises the status only from this size
    "smoothing_valid_days": 3,       # keep the highest status of the last 3 valid days
    "smoothing_max_age_days": 10,    # ... looked up within this many calendar days
}

CHL_NRT = "cmems_obs-oc_atl_bgc-plankton_nrt_l3-olci-1km_P1D"
CHL_MY = "cmems_obs-oc_atl_bgc-plankton_my_l3-olci-1km_P1D"
SPM_NRT = "cmems_obs-oc_atl_bgc-transp_nrt_l3-multi-1km_P1D"
SPM_MY = env("ALGASAT_SPM_MY_DATASET_ID", UNRESOLVED + "cmems_obs-oc_atl_bgc-transp_my_l3-multi-1km_P1D")
SST_NRT = env("ALGASAT_SST_NRT_DATASET_ID", UNRESOLVED + "SST_ATL_SST_L4_NRT_OBSERVATIONS_010_025")
SST_REP = env("ALGASAT_SST_REP_DATASET_ID", UNRESOLVED + "SST_ATL_SST_L4_REP_OBSERVATIONS_010_026")
SST_VARIABLE = env("ALGASAT_SST_VARIABLE", "analysed_sst")

LAYERS = {
    "chl": Layer("chl", "Chlorophyll-a", "CHL", "mg m-3", CHL_NRT, (CHL_MY, CHL_NRT), events=True,
                 colormap="viridis", display_range=(0.05, 20.0), thresholds=dict(DEFAULT_THRESHOLDS)),
    "sst": Layer("sst", "Sea surface temperature", SST_VARIABLE, "degC", SST_NRT, (SST_REP, SST_NRT),
                 positive=False, kelvin_to_celsius=True, anomaly="delta", heatwave=True,
                 colormap="RdYlBu_r", display_range=(12.0, 28.0), thresholds=dict(DEFAULT_THRESHOLDS)),
    "spm": Layer("spm", "Suspended matter", "SPM", "g m-3", SPM_NRT, (SPM_MY, SPM_NRT),
                 colormap="YlOrBr", display_range=(0.1, 50.0), thresholds=dict(DEFAULT_THRESHOLDS)),
}

# Ingestion order follows the MVP priority in A1.
DATASETS = [
    Dataset("A", CHL_NRT, ("CHL",), "daily", "chl"),
    Dataset("B", CHL_MY, ("CHL",), "history", "chl"),
    Dataset("G", SST_NRT, (SST_VARIABLE,), "daily", "sst", optional_variables=("analysis_error",)),
    Dataset("H", SST_REP, (SST_VARIABLE,), "history", "sst"),
    Dataset("F", SPM_NRT, ("SPM",), "daily", "spm"),
    Dataset("I", SPM_MY, ("SPM",), "history", "spm"),
]

# Product IDs to resolve with `resolve_datasets`.
PRODUCTS_TO_RESOLVE = {
    "ALGASAT_SST_NRT_DATASET_ID": "SST_ATL_SST_L4_NRT_OBSERVATIONS_010_025",
    "ALGASAT_SST_REP_DATASET_ID": "SST_ATL_SST_L4_REP_OBSERVATIONS_010_026",
    "ALGASAT_SPM_MY_DATASET_ID": "OCEANCOLOUR_ATL_BGC_L3_MY_009_113",
}

STATUSES = ("NO_DATA", "NORMAL", "VIGILANCE", "PRELEVEMENT_PRIORITAIRE")
SEVERITY = {"NORMAL": 0, "VIGILANCE": 1, "PRELEVEMENT_PRIORITAIRE": 2}
ZONE_KINDS = ("farm", "desalination_intake", "coastal_site", "project_site")


def layer(key):
    try:
        return LAYERS[key]
    except KeyError:
        raise ValueError(f"unknown layer {key!r}; expected one of {sorted(LAYERS)}") from None


def layer_for_dataset(dataset_id):
    for item in LAYERS.values():
        if dataset_id == item.primary:
            return item
    return None


def dataset(key_or_id):
    for item in DATASETS:
        if key_or_id in (item.key, item.dataset_id):
            return item
    raise ValueError(f"unknown dataset {key_or_id}")

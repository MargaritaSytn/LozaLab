"""Default detection rules copied into every new farm (Vision & Scope, table 2.1).

Thresholds are only starting values: the farm agronomist adjusts them per plot.
"""

from app.models.enums import Metric

DEFAULT_RULES: list[dict] = [
    {
        "code": "R-01",
        "name_uk": "Низька вологість ґрунту",
        "name_en": "Low soil moisture",
        "metric": Metric.SOIL_MOISTURE,
        "weight": 40,
        "params": {"threshold": 18, "op": "lt", "min_duration_h": 6, "reference_range": 10},
    },
    {
        "code": "R-02",
        "name_uk": "Надмірна вологість ґрунту",
        "name_en": "Excess soil moisture",
        "metric": Metric.SOIL_MOISTURE,
        "weight": 20,
        "params": {"threshold": 40, "op": "gt", "min_duration_h": 24, "reference_range": 10},
    },
    {
        "code": "R-03",
        "name_uk": "Спека",
        "name_en": "Heat",
        "metric": Metric.AIR_TEMPERATURE,
        "weight": 35,
        "params": {"threshold": 35, "op": "ge", "min_duration_h": 3, "reference_range": 5},
    },
    {
        "code": "R-04",
        "name_uk": "Ризик заморозку",
        "name_en": "Frost risk",
        "metric": Metric.AIR_TEMPERATURE,
        "weight": 50,
        # Frost damages buds within minutes, so the coldest reading of the hour counts.
        "params": {
            "threshold": 1,
            "op": "le",
            "statistic": "min",
            "season": ["04-01", "10-31"],
            "reference_range": 5,
        },
    },
    {
        "code": "R-05",
        "name_uk": "Тривале змочування листя",
        "name_en": "Prolonged leaf wetness",
        "metric": Metric.LEAF_WETNESS,
        "weight": 30,
        "params": {
            "min_wet_hours": 6,
            "t_min": 10,
            "t_max": 25,
            "rh_min": 90,
            "reference_range": 6,
        },
    },
    {
        "code": "R-06",
        "name_uk": "Різка зміна вологості ґрунту",
        "name_en": "Sharp soil moisture change",
        "metric": Metric.SOIL_MOISTURE,
        "weight": 15,
        "params": {"delta_pp": 8, "window_h": 24},
    },
    {
        "code": "R-07",
        "name_uk": "Відхилення від інших ділянок",
        "name_en": "Deviation from other plots",
        "metric": None,
        "weight": 25,
        "params": {"z_threshold": 2, "min_duration_h": 3},
    },
    {
        "code": "R-08",
        "name_uk": "Відхилення від сезонної норми",
        "name_en": "Deviation from seasonal norm",
        "metric": None,
        "weight": 20,
        "params": {"sigma_threshold": 2, "min_history_seasons": 1},
    },
    {
        "code": "R-09",
        "name_uk": "Технічна несправність вузла",
        "name_en": "Node technical fault",
        "metric": None,
        "weight": 15,
        "params": {"missing_intervals": 3, "stuck_hours": 6},
    },
]

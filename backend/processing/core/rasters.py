"""Cloud-Optimized GeoTIFF outputs (EPSG:4326, native grid, No Data preserved)."""
import os
import tempfile

import numpy as np
import rasterio
from rasterio.shutil import copy as rio_copy


def write_cog(path, values, grid, nodata, units, description, tags):
    """Write a single-band COG. `values` must be north-up on `grid`."""
    profile = {
        "driver": "GTiff", "width": grid.shape[1], "height": grid.shape[0], "count": 1,
        "dtype": values.dtype.name, "crs": "EPSG:4326", "transform": grid.transform, "nodata": nodata,
    }
    fd, tmp = tempfile.mkstemp(suffix=".tif")
    os.close(fd)
    try:
        with rasterio.open(tmp, "w", **profile) as dst:
            dst.write(values, 1)
            dst.set_band_description(1, description)
            dst.update_tags(**{k: str(v) for k, v in tags.items()})
            dst.update_tags(1, units=units)
            if units:
                dst.units = (units,)
        rio_copy(tmp, path, driver="COG", compress="DEFLATE", overview_resampling="nearest")
    finally:
        os.remove(tmp)
    return {"crs": "EPSG:4326", "transform": list(grid.transform)[:6], "width": grid.shape[1],
            "height": grid.shape[0], "bounds": grid.bounds, "nodata": "nan" if nodata is not None and np.isnan(nodata) else str(nodata),
            "units": units}


def write_preview_png(path, values, colormap, display_range, log_scale=False, categorical=None):
    """Colourised PNG for map overlays (north-up, EPSG:4326 bounds). NaN / No Data = transparent.

    categorical: {value: "#rrggbb"} for class rasters.
    """
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import colormaps
    from PIL import Image

    height, width = values.shape
    rgba = np.zeros((height, width, 4), np.uint8)
    if categorical:
        for value, colour in categorical.items():
            mask = values == value
            rgba[mask] = [int(colour[i:i + 2], 16) for i in (1, 3, 5)] + [220]
    else:
        low, high = display_range
        data = values.astype(np.float64)
        valid = np.isfinite(data)
        if log_scale:
            data = np.log10(np.clip(data, low, high))
            low, high = np.log10(low), np.log10(high)
        scaled = np.clip((data - low) / (high - low), 0, 1)
        colours = (colormaps[colormap](np.where(valid, scaled, 0)) * 255).astype(np.uint8)
        rgba[valid] = colours[valid]
        rgba[valid, 3] = 230
    Image.fromarray(rgba, "RGBA").save(path)

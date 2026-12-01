# Tihulu-Jarvis Science & Research — inspect a synthetic FITS exposure

“What is the median pixel value in the second science image?” This offline example uses Astropy's FITS reader and the existing `fits_analysis` catalog entry. Both image extensions are named `SCI`. Selecting extension version 2 yields a 2-row, 3-column image. One stored pixel is undefined. The other five physical values range from 100 to 125 Jy, with a median of 110 Jy. Version 1 has a median of 2600 Jy. The unit comes from the selected extension. These are descriptive pixel statistics of synthetic data. They are unsuitable for inferring a source flux or its uncertainty.

The receipt printed to stdout includes the source SHA-256, extension identity, dimensions in NumPy axis order, package versions, unit, missing-pixel count and statistics. The `pixel_transform` object records BITPIX, the effective BSCALE and BZERO, and the stored integer BLANK code (JSON null when absent). These values let a reader reconstruct physical pixels from the identified source bytes. The fixture accepts tiny uncompressed signed 16-bit and float32 image extensions. The integer blank code is masked in storage coordinates before applying scaling in float64. Floating-point nonfinite pixels are excluded. Duplicate EXTNAME or EXTVER cards on a possible match, ambiguous extensions, missing or duplicated units and images with no finite pixels produce an error.

With Astropy 7.1.1 and NumPy 2.2.6 available, run from the repository root:

```sh
PYTHONPATH=experiments:src python experiments/astropy_fits/reference.py
PYTHONPATH=experiments:src python -m unittest discover -s experiments/astropy_fits -v
```

The example accepts no paths or network inputs. Its typed proposal identifies the established adapter. Integrating a private observation in chat still requires the existing file review, execution grant, job owner and result publication. This experiment supplies a numerical reference for that integration.

Upstream: [Astropy](https://github.com/astropy/astropy) (BSD-3-Clause), [FITS image handling](https://docs.astropy.org/en/stable/io/fits/usage/image.html), [NumPy](https://github.com/numpy/numpy) (BSD-3-Clause).

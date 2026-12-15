Windows x64 portable runtime

CPython 3.13.14 embeddable distribution, from Python.org:
https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip

CPython and the PyPI wheels allow the Windows x64 launcher to run offline.
CPython's license is next to python.exe. Wheel license and metadata
directories are retained in site-packages. dependencies.csv identifies
the original wheels by name and SHA-256.

To reproduce the directory using a downloaded embeddable ZIP and a
complete Win x64 cp313 wheelhouse, run tools/prepare_windows_runtime.py.
